"""The emulators: what ``emulator_defs`` says of each one, and of its cores."""

from __future__ import annotations

from pathlib import Path

import pytest

from retrobox import definitions, emulators
from retrobox.systems import default_emulator, load_systems

_SYSTEM = """demo:
  default: libretro/one
  emulators:
    libretro: {one: {}, two: {}}
    ares: {demo: {}}
"""


@pytest.fixture(name="layers")
def fixture_layers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A shipped folder and the one of the user, as the layers of the definitions."""
    layers = (tmp_path / "share", tmp_path / "user")
    for layer in layers:
        (layer / "emulator_defs").mkdir(parents=True)

    def layered_dirs(kind: str) -> list[Path]:
        return [layer / kind for layer in layers]

    monkeypatch.setattr(definitions, "layered_dirs", layered_dirs)
    monkeypatch.setattr(emulators, "layered_dirs", layered_dirs)
    monkeypatch.setattr(emulators, "SHARE_DIR", layers[0])
    return layers


def _write(layer: Path, name: str, text: str) -> None:
    (layer / "emulator_defs" / f"{name}.yaml").write_text(f"{name}:\n  {text}\n", encoding="utf-8")


def test_a_file_of_the_user_only_has_what_changes(layers: tuple[Path, Path]) -> None:
    """It is joined with the shipped one, and a core has a file of its own."""
    _write(layers[0], "ares", "{features: [osk], android: {label: Ares, command: start}}")
    _write(layers[0], "ares_demo", "{features: [cheevos]}")
    _write(layers[1], "ares", "android: {label: Mine}")
    assert emulators.load_emulator("ares") == {
        "features": ["osk"], "android": {"label": "Mine", "command": "start"}}
    assert emulators.load_emulator("ares", "demo") == {"features": ["cheevos"]}
    assert not emulators.load_emulator("nobody")


def test_only_of_android(layers: tuple[Path, Path]) -> None:
    """An emulator that only has what is of Android is not for the desktop."""
    _write(layers[0], "winlator", "android: {command: start}")
    _write(layers[0], "pcsx2", "{features: [cheevos], android: {command: start}}")
    found = emulators.load_emulators()
    assert [name for name in found if emulators.on_desktop(found[name])] == ["pcsx2"]


@pytest.mark.parametrize(
    ("deleted", "left", "default"),
    [
        (["ares"], {"libretro": {"one": {}, "two": {}}}, ("libretro", "one")),
        (["libretro_one"], {"libretro": {"two": {}}, "ares": {"demo": {}}}, ("libretro", "two")),
        (["libretro"], {"ares": {"demo": {}}}, ("ares", "demo")),
    ],
)
def test_deleted(
    layers: tuple[Path, Path], tmp_path: Path,
    deleted: list[str], left: dict[str, object], default: tuple[str, str],
) -> None:
    """One that is taken out is not in any system, and another one is the default."""
    (tmp_path / "demo.yaml").write_text(_SYSTEM, encoding="utf-8")
    for name in deleted:
        _write(layers[1], name, "deleted: true")
    demo = load_systems([tmp_path])["demo"]
    assert demo["emulators"] == left
    assert default_emulator(demo) == default


def test_a_system_goes_away_with_its_last_emulator(
    layers: tuple[Path, Path], tmp_path: Path
) -> None:
    """Nothing could start its games."""
    (tmp_path / "demo.yaml").write_text(_SYSTEM, encoding="utf-8")
    _write(layers[1], "libretro", "deleted: true")
    _write(layers[1], "ares", "deleted: true")
    assert not load_systems([tmp_path])
