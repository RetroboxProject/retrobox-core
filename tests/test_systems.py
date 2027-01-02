"""The reader of the systems: how the layers are joined and what runs a game."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import run_python
from retrobox.systems import core_settings, default_emulator, load_system, load_systems

_SHIPPED = """
demo:
  fullname: Demo
  extension: [.a, .b]
  default: ares/demo
  emulators:
    ares:
      demo: {}
    libretro:
      one: {}
      two:
        options: {bezel: none}
"""

_LAUNCH = """
import json
from retrobox.configgen.Emulator import Emulator
from retrobox.launcher.cli import build_argument_parser
args = build_argument_parser().parse_args({arguments!r})
config = Emulator(args, args.rom).config
print(json.dumps([config.emulator, config.core, config.get("force_no_bezel", None)]))
"""


def _launched(root: Path, *arguments: str) -> list[str | bool]:
    """The emulator, the core and an option of the game that a command line starts."""
    code = _LAUNCH.format(arguments=list(arguments))
    return json.loads(run_python(root, code).stdout)


@pytest.fixture(name="layers")
def fixture_layers(tmp_path: Path) -> list[Path]:
    """A shipped folder with a system, and the one of the user, empty."""
    shipped, user = tmp_path / "shipped", tmp_path / "user"
    (shipped / "maker").mkdir(parents=True)
    user.mkdir()
    (shipped / "maker" / "demo.yaml").write_text(_SHIPPED, encoding="utf-8")
    return [shipped, user]


def test_a_file_of_the_user_only_has_what_changes(layers: list[Path]) -> None:
    """It is joined with the shipped one, whatever folder it is in, and null takes a key out."""
    (layers[1] / "elsewhere").mkdir()
    (layers[1] / "elsewhere" / "demo.yaml").write_text(
        "demo:\n  default: libretro/two\n  emulators:\n    ares: null\n", encoding="utf-8"
    )
    systems = load_systems(layers)
    assert list(systems) == ["demo"]
    assert systems["demo"] == load_system("demo", layers)
    assert systems["demo"]["fullname"] == "Demo"
    assert list(systems["demo"]["emulators"]) == ["libretro"]
    assert default_emulator(systems["demo"]) == ("libretro", "two")


def test_a_wrong_file_is_left_out(layers: list[Path], caplog: pytest.LogCaptureFixture) -> None:
    """A file that cannot be read, or that is of another system, changes nothing."""
    (layers[1] / "demo.yaml").write_text("demo: [\n", encoding="utf-8")
    (layers[1] / "other.yaml").write_text("demo:\n  fullname: No\n", encoding="utf-8")
    assert load_systems(layers) == load_systems(layers[:1])
    assert "demo.yaml" in caplog.text and "other.yaml" in caplog.text


def test_default_emulator(layers: list[Path]) -> None:
    """The one of ``default``; the first one when that is not offered."""
    system = load_system("demo", layers)
    assert default_emulator(system) == ("ares", "demo")
    assert default_emulator({**system, "default": "gone/core"}) == ("ares", "demo")
    assert default_emulator({}) == ("", "")
    assert core_settings(system, "libretro", "two") == {"options": {"bezel": "none"}}
    assert core_settings(system, "libretro", "none") == {}


@pytest.mark.parametrize(("arguments", "expected"), [
    ((), ["ppsspp", "ppsspp", True]),
    # what the menu leaves empty
    (("-emulator", "-core"), ["ppsspp", "ppsspp", True]),
    # the options are the ones of the core that runs the game, not of the default one
    (("-emulator", "libretro", "-core", "ppsspp"), ["libretro", "ppsspp", False]),
    (("-emulator", "libretro"), ["libretro", "ppsspp", False]),
])
def test_what_runs_a_game(tmp_path: Path, arguments: tuple[str, ...],
                          expected: list[str | bool]) -> None:
    """The choice of the menu, and the default one without it."""
    assert _launched(tmp_path, "-system", "psp", "-rom", "/games/a.iso", *arguments) == expected


def test_the_menu_entry_of_an_emulator(tmp_path: Path) -> None:
    """The name of a ``.menu`` is the emulator that it opens."""
    arguments = ("-system", "emuconfig", "-rom", "/menu/flycast.menu", "-emulator", "-core")
    assert _launched(tmp_path, *arguments)[0] == "flycast"


def test_a_system_of_the_frontend_alone(tmp_path: Path) -> None:
    """One of ``es_systems_*.cfg``, without a YAML: the menu says what runs it."""
    chosen = ("-emulator", "libretro", "-core", "mgba")
    started = _launched(tmp_path, "-system", "mine", "-rom", "/games/a.bin", *chosen)
    assert started[:2] == ["libretro", "mgba"]


def test_deleted(tmp_path: Path) -> None:
    """A file takes a system out of the lists, and another one over it brings it back."""
    layers = [tmp_path / name for name in ("share", "etc", "home")]
    for folder, text in zip(layers, ("fullname: Snes", "deleted: true", "deleted: false")):
        folder.mkdir()
        (folder / "snes.yaml").write_text(f"snes:\n  {text}\n", encoding="utf-8")
    assert "snes" in load_systems(layers[:1])
    assert "snes" not in load_systems(layers[:2])
    assert "snes" in load_systems(layers)
