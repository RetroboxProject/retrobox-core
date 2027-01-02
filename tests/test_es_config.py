"""The shipped systems and emulator options, and the catalog built from them."""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml

from conftest import SHARE_DIR
from retrobox.definitions import read_file
from retrobox.configgen.generators import get_generator
from retrobox.paths import DATA_DIR, RECORDINGS, SCREENSHOTS
from retrobox.paths import SHARE_DIR as INSTALLED_SHARE_DIR
from retrobox.startup.frontend_conf.catalog_generator import generate_catalog
from retrobox.startup.frontend_conf.features_list_generator import build_features
from retrobox.startup.frontend_conf.system_list_generator import expand_system_path
from retrobox.systems import default_emulator, on_desktop

SYSTEM_FILES = sorted((SHARE_DIR / "systems").rglob("*.yaml"))
EMULATOR_FILES = sorted((SHARE_DIR / "emulator_defs").glob("*.yaml"))

def _load(path: Path) -> tuple[str, dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and len(data) == 1, f"{path}: one system per file"
    name, content = next(iter(data.items()))
    assert isinstance(content, dict), f"{path}: the system's settings must be a mapping"
    return name, content


SYSTEMS = dict(_load(path) for path in SYSTEM_FILES)


@pytest.mark.parametrize("path", SYSTEM_FILES, ids=lambda path: path.stem)
def test_system_key_matches_file_name(path: Path) -> None:
    """The key of a system file is its name, and its file is named after it."""
    name, _ = _load(path)
    assert name == path.stem


def test_system_names_are_unique() -> None:
    """No two files define the same system."""
    names = Counter(_load(path)[0] for path in SYSTEM_FILES)
    assert [name for name, count in names.items() if count > 1] == []


def test_every_system_has_extensions() -> None:
    """A system with emulators says which files it runs."""
    missing = [
        name for name, content in SYSTEMS.items()
        if content.get("emulators") and not content.get("extension")
    ]
    assert missing == []


def test_every_system_has_a_default_emulator() -> None:
    """The default of a system with emulators is one of its cores."""
    wrong = [
        name for name, content in SYSTEMS.items()
        if content.get("emulators")
        and "/".join(default_emulator(content)) != content.get("default")
    ]
    assert wrong == []


@pytest.mark.parametrize(
    "emulator",
    sorted({emu for content in SYSTEMS.values() for emu in content.get("emulators") or {}}),
)
def test_every_emulator_has_a_generator(emulator: str) -> None:
    """Each emulator a system offers can be built (its generator imports and is concrete)."""
    assert get_generator(emulator) is not None


@pytest.mark.parametrize("path", EMULATOR_FILES, ids=lambda path: path.stem)
def test_emulator_files_load(path: Path) -> None:
    """Every file of emulator_defs says something under its name."""
    assert read_file(path)


@pytest.fixture(name="catalog", scope="module")
def fixture_catalog(tmp_path_factory: pytest.TempPathFactory) -> ET.Element:
    """The catalog that RetroStation reads."""
    output = tmp_path_factory.mktemp("catalog") / "catalog.xml"
    generate_catalog(output)
    root = ET.parse(output).getroot()
    assert (root.tag, root.get("format")) == ("systemList", "1")
    return root


def test_catalog_systems(catalog: ET.Element) -> None:
    """It lists every system with emulators, each with a path and a command."""
    listed = {system.findtext("name"): system for system in catalog.findall("system")}
    assert set(listed) == {name for name, system in SYSTEMS.items() if on_desktop(system)}
    for name, system in listed.items():
        # ES doesn't resolve relative paths: they would follow its working directory
        assert Path(system.findtext("path") or "").is_absolute(), f"{name}: path not absolute"
        assert "{" not in (system.findtext("path") or ""), f"{name}: unexpanded placeholder"
        assert system.findtext("command"), f"{name}: no command"


def test_catalog_keeps_one_default(catalog: ET.Element) -> None:
    """The default core of a system survives into the XML."""
    snes = next(system for system in catalog.findall("system") if system.findtext("name") == "snes")
    defaults = [
        (emulator.get("name"), core.text)
        for emulator in snes.iter("emulator")
        for core in emulator.iter("core")
        if core.get("default") == "true"
    ]
    assert defaults == [default_emulator(SYSTEMS["snes"])]


def test_features(catalog: ET.Element, caplog: pytest.LogCaptureFixture) -> None:
    """The options of the emulators build without warnings.

    The generator itself warns about names outside the menu vocabulary and
    about shared features that are referenced but never defined.
    """
    with caplog.at_level(logging.WARNING):
        features = build_features()
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings == []
    emulators = {element.get("name") for element in features.findall("emulator")}
    assert {"libretro", "dolphin", "pcsx2", "ppsspp", "cemu"} <= emulators
    assert {element.get("name") for element in catalog.findall("features/emulator")} == emulators


def test_global_features_are_not_repeated(catalog: ET.Element) -> None:
    """Each option of all the games is once in the menu."""
    values = [feature.get("value") for feature in catalog.findall("features/globalFeatures/*")]
    assert [value for value, count in Counter(values).items() if count > 1] == []


def test_features_warn_about_undefined_shared_features(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """The warning the previous test relies on is really raised (and captured)."""
    options = tmp_path / "emulator_defs"
    options.mkdir()
    (options / "_global_config.yaml").write_text(
        (SHARE_DIR / "emulator_defs" / "_global_config.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (options / "fake.yaml").write_text(
        "fake:\n  sharedFeatures:\n  - no_such_feature\n", encoding="utf-8"
    )
    with caplog.at_level(logging.WARNING):
        build_features([options])
    assert any("no_such_feature" in record.getMessage() for record in caplog.records)


def test_standalone_emulators_offer_achievements(catalog: ET.Element) -> None:
    """PCSX2, Dolphin and Flycast carry the cheevos feature (ES hashes their games)."""
    features = {
        element.get("name"): (element.get("features") or "").split(",")
        for element in catalog.findall("features/emulator")
    }
    for emulator in ("pcsx2", "dolphin", "flycast"):
        assert "cheevos" in features[emulator], emulator


def test_retrobox_systems_use_the_data_folders(catalog: ET.Element) -> None:
    """Image viewer, recordings, library and apps live in the user's data folders."""
    paths = {
        system.findtext("name"): system.findtext("path") for system in catalog.findall("system")
    }
    assert paths["imageviewer"] == str(SCREENSHOTS)
    assert paths["recordings"] == str(RECORDINGS)
    assert paths["library"] == str(DATA_DIR / "library")
    assert paths["apps"] == str(DATA_DIR / "apps")
    assert paths["linuxapps"] == str(DATA_DIR / "linuxapps")
    assert paths["emuconfig"] == str(INSTALLED_SHARE_DIR / "es_menu")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("{screenshots}", SCREENSHOTS),
        ("{data}/library", DATA_DIR / "library"),
        ("games/extra", DATA_DIR / "games" / "extra"),
        ("/srv/games", Path("/srv/games")),
    ],
)
def test_expand_system_path(text: str, expected: Path) -> None:
    """Placeholders become Retrobox's folders; relative paths start at the data folder."""
    assert expand_system_path(text) == expected


def test_expand_system_path_home_and_unknown() -> None:
    """``~`` is the home; an unknown placeholder is an error, not a literal folder."""
    assert expand_system_path("~/games") == Path.home() / "games"
    with pytest.raises(ValueError, match="unknown placeholder"):
        expand_system_path("{nowhere}/games")
