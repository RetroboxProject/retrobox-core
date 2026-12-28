"""retrobox-winetricks: the prefix of each game and the command umu gets."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from retrobox import proton, proton_download, winetricks
from retrobox.configgen.config import SystemConfig
from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.generators.umu import umu_paths


@pytest.fixture(name="roms", autouse=True)
def fixture_roms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A roms/windows with one game, and another folder for the prefixes."""
    roms = tmp_path / "windows"
    (roms / "duck.wine" / "drive_c").mkdir(parents=True)
    monkeypatch.setattr(umu_paths, "WINDOWS_ROMS", roms)
    monkeypatch.setattr(umu_paths, "PREFIXES", tmp_path / "prefixes")
    monkeypatch.setattr(winetricks.game_state, "read_state", lambda: None)
    return roms


def test_a_game_is_a_path_or_a_name(
    tmp_path: Path, roms: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Any folder with a Windows inside is a prefix; the other games have one apart."""
    duck = roms / "duck.wine"
    assert winetricks.find_prefix("duck.wine") == (duck, duck)
    monkeypatch.chdir(tmp_path)
    assert winetricks.find_prefix("windows/duck.wine/") == (duck, duck)

    (roms / "game.exe").touch()
    with pytest.raises(RetroboxException, match="start the game once"):
        winetricks.find_prefix("game.exe")
    made = tmp_path / "prefixes" / "windows" / "game.exe"
    (made / "drive_c").mkdir(parents=True)
    assert winetricks.find_prefix("game.exe") == (roms / "game.exe", made)


def test_what_cannot_be_changed_is_an_error(roms: Path) -> None:
    """A squashfs is read-only."""
    (roms / "game.wsquashfs").touch()
    with pytest.raises(RetroboxException, match="read-only"):
        winetricks.find_prefix("game.wsquashfs")
    with pytest.raises(RetroboxException, match="not found"):
        winetricks.find_prefix("goose.wine")


def test_not_while_the_game_runs(roms: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two containers cannot share a prefix."""
    state = SimpleNamespace(
        is_alive=lambda: True, exit_env={"WINEPREFIX": [str(roms / "duck.wine")]}
    )
    monkeypatch.setattr(winetricks.game_state, "read_state", lambda: state)
    with pytest.raises(RetroboxException, match="running"):
        winetricks.run("duck.wine", [])


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [(["--force", "dotnet40", "a b"], "--force|dotnet40|a b|"), ([], "-q|--gui|")],
)
def test_winetricks_gets_the_arguments_as_they_are(
    tmp_path: Path, roms: Path, monkeypatch: pytest.MonkeyPatch,
    arguments: list[str], expected: str,
) -> None:
    """umu runs a script that has them inside, with the Proton chosen for the game."""
    build = tmp_path / "GE-Proton9-27"
    (build / "protonfixes").mkdir(parents=True)
    for name in ("proton", "toolmanifest.vdf", "protonfixes/winetricks"):
        (build / name).touch()
    monkeypatch.setattr(proton, "search_dirs", lambda: [tmp_path])
    monkeypatch.setattr(proton_download, "ready", lambda _: True)
    monkeypatch.setattr(type(umu_paths.UMU), "require", lambda _: Path("/umu-run"))
    config = SystemConfig({"wine-runner": build.name})
    monkeypatch.setattr(winetricks, "Emulator", lambda *_: SimpleNamespace(config=config))
    calls: list[tuple[list[str], dict[str, str]]] = []
    monkeypatch.setattr(os, "execvpe", lambda _, command, env: calls.append((command, env)))

    winetricks.run("duck.wine", arguments)
    command, environment = calls.pop()
    assert command[:2] == ["/umu-run", "waitforexitandrun"]
    assert environment["PROTONPATH"] == str(build)
    assert environment["WINEPREFIX"] == str(roms / "duck.wine")

    fake = tmp_path / "bin" / "winetricks"
    fake.parent.mkdir()
    fake.write_text("#!/bin/sh\nprintf '%s|' \"$@\"\nexit 3\n", encoding="utf-8")
    fake.chmod(0o755)
    path = f"{fake.parent}:{os.environ['PATH']}"
    # umu adds the -q
    done = subprocess.run(
        [command[2], "-q", *command[3:]], env={"PATH": path, "WINESERVER": "true"},
        capture_output=True, text=True, check=False,
    )
    assert (done.stdout, done.returncode) == (expected, 3)
    assert not Path(command[2]).parent.exists()
