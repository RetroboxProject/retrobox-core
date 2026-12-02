"""Settings pages brought by the components (the overlay's overlay.ini page)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from retrobox.paths._components import read_manifest
from retrobox.settings.component_pages import PageError, all_pages, component_pages, load_page
from retrobox.settings.model import SettingsModel
from retrobox.settings.schema import PAGES, Kind, Limits, Page
from retrobox.settingsui.i18n import Translator

OVERLAY = Path(__file__).parent / "data" / "components" / "overlay"
OVERLAY_INI = "overlay.ini"
_ONE_SETTING = "id: x\nini: a.ini\ngroups: [{{id: g, settings: [{{section: s, key: k, {}}}]}}]\n"


def _overlay(tmp_path: Path) -> list:
    root = tmp_path / "overlay"
    shutil.copytree(OVERLAY, root)
    component = read_manifest(root / "component.ini", from_tarball=True)
    assert component is not None
    return [component]


def _page(tmp_path: Path) -> Page:
    pages = component_pages(_overlay(tmp_path))
    assert len(pages) == 1
    return pages[0]


def _setting(page: Page, setting_id: str):
    return next(s for g in page.groups for s in g.settings if s.id == setting_id)


def _model(tmp_path: Path, page: Page, system: str = "", user: str = "") -> SettingsModel:
    etc, config = tmp_path / "etc", tmp_path / "config"
    etc.mkdir()
    config.mkdir()
    if system:
        (etc / OVERLAY_INI).write_text(system, encoding="utf-8")
    if user:
        (config / OVERLAY_INI).write_text(user, encoding="utf-8")
    return SettingsModel(etc, config, ini=page.ini, dropins=page.dropins)


def test_the_overlay_page_comes_from_its_component(tmp_path: Path) -> None:
    """Its own file, no drop-ins, before the core's Advanced page."""
    page = _page(tmp_path)
    assert (page.id, page.ini, page.dropins) == ("overlay", OVERLAY_INI, False)
    assert page.component == "overlay"
    assert "overlay" not in {core.id for core in PAGES}
    ids = [p.id for p in all_pages(_overlay(tmp_path / "again"))]
    assert ids[-2:] == ["overlay", "advanced"]
    assert _setting(page, "overlay.dim").limits == Limits(0, 1, 0.05)
    assert _setting(page, "sounds.volume").limits == Limits(0, 100, 5, "%")
    assert _setting(page, "overlay.take_keyboard").choices == ("auto", "yes", "no")


def test_values_layer_and_save_to_the_user_file(tmp_path: Path) -> None:
    """System-wide values are inherited; changes go to the user's overlay.ini only."""
    page = _page(tmp_path)
    model = _model(
        tmp_path, page, system="[sounds]\nvolume = 30\n", user="[clock]\nsize = small\n"
    )
    volume, size = _setting(page, "sounds.volume"), _setting(page, "clock.size")
    assert model.inherited(volume) == "30"
    assert model.value(size) == "small"
    model.set(volume, "80")
    model.apply()
    text = (tmp_path / "config" / OVERLAY_INI).read_text(encoding="utf-8")
    assert "volume = 80" in text
    assert "size = small" in text
    assert not (tmp_path / "config" / "retrobox.ini").exists()


def test_the_same_value_written_otherwise_is_no_change(tmp_path: Path) -> None:
    """``1.00`` is the default ``1``, ``ffffffff`` the default ``FFFFFFFF``."""
    page = _page(tmp_path)
    model = _model(tmp_path, page)
    model.set(_setting(page, "touch.row_scale"), "1.00")
    model.set(_setting(page, "clock.color"), "ffffffff")
    model.set(_setting(page, "overlay.animation_ms"), "150")
    assert not model.dirty


def test_no_drop_ins_for_a_component_file(tmp_path: Path) -> None:
    """A page without drop-ins reads no overlay.ini.d: nothing there locks a setting."""
    page = _page(tmp_path)
    model = _model(tmp_path, page)
    dropins = tmp_path / "config" / f"{OVERLAY_INI}.d"
    dropins.mkdir()
    (dropins / "x.ini").write_text("[sounds]\nvolume = 10\n", encoding="utf-8")
    model = SettingsModel(tmp_path / "etc", tmp_path / "config", ini=OVERLAY_INI, dropins=False)
    assert model.locked_by(_setting(page, "sounds.volume")) is None


def test_every_setting_has_a_text_and_the_core_wins(tmp_path: Path) -> None:
    """The component's texts are found; a key of the core's own is never replaced."""
    components = _overlay(tmp_path)
    page = component_pages(components)[0]
    i18n = components[0].settings_i18n
    texts = yaml.safe_load((i18n / "en.yaml").read_text(encoding="utf-8"))
    assert f"page.{page.id}" in texts
    for group in page.groups:
        assert f"group.{group.id}" in texts
        for setting in group.settings:
            assert setting.id in texts, setting.id
            if setting.kind in (Kind.INTEGER, Kind.DECIMAL):
                assert setting.limits is not None, setting.id
            for choice in setting.choices:
                assert f"choice.{choice}" in texts, choice
    (i18n / "en.yaml").write_text(
        (i18n / "en.yaml").read_text(encoding="utf-8") + 'window.title: "Hijacked"\n',
        encoding="utf-8",
    )
    english = Translator(language="en", extra_dirs=[i18n])
    spanish = Translator(language="es", extra_dirs=[i18n])
    assert english("page.overlay") == "Overlay"
    assert english("window.title") == "Retrobox settings"
    assert english("group.overlay_clock") == "Clock"
    assert spanish("group.overlay_clock") == "Reloj"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("id: x\nini: retrobox.ini\ngroups: [{id: g, settings: []}]\n", "bad ini"),
        ("id: X Y\nini: a.ini\ngroups: [{id: g}]\n", "bad page id"),
        ("id: x\nini: a.ini\ngroups: []\n", "no groups"),
        (_ONE_SETTING.format("kind: integer"), "limits"),
        (_ONE_SETTING.format("kind: nope"), "unknown kind"),
        ("- not a mapping\n", "not a mapping"),
    ],
)
def test_bad_pages_are_refused(tmp_path: Path, text: str, reason: str) -> None:
    """A page that can't be used says why (and component_pages leaves it out)."""
    path = tmp_path / "page.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(PageError, match=reason):
        load_page(path, "x")
