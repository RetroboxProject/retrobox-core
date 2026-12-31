"""The pad profiles of a game: its own one, and the one of its other mode."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from retrobox.configgen.config import SystemConfig
from retrobox.configgen.hotkeys import Exec, HotkeyAction, Native
from retrobox.launcher import pad_profile
from retrobox.paths import PAD_PROFILES

APPS = PAD_PROFILES / "apps.keys"
# what the emulator reads itself from the controller, as RetroArch does
BINDINGS = {
    HotkeyAction.EXIT: Native(("KEY_ESC",)),
    HotkeyAction.REWIND: Native(("KEY_F1",)),
    HotkeyAction.RESET: Native(),
}


@pytest.fixture(name="profiles")
def fixture_profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Write the profiles of a game with this one of its own; what session.json says."""
    monkeypatch.setattr(pad_profile, "SESSION_PAD_PROFILE", tmp_path / "session.keys")
    monkeypatch.setattr(pad_profile, "OTHER_PAD_PROFILE", tmp_path / "other.keys")
    monkeypatch.setattr(pad_profile, "USER_PAD_PROFILES", tmp_path / "user")
    monkeypatch.setattr(pad_profile, "in_own_session", lambda: True)
    monkeypatch.setattr(pad_profile, "confirm_is_east", lambda: False)

    generator = SimpleNamespace(hotkey_bindings=lambda _system: BINDINGS)
    system = SimpleNamespace(config=SystemConfig({"emulator": "libretro", "core": "snes9x"}))
    return lambda base: pad_profile.session_profiles(generator, system, base)  # type: ignore


def _mappings(path: str | None) -> list[dict[str, Any]]:
    assert path
    return json.loads(Path(path).read_text(encoding="utf-8"))["actions_player1"]


def _trigger_of(mappings: list[dict[str, Any]], target: str) -> object:
    return next(m["trigger"] for m in mappings if str(m.get("target", "")).endswith(target))


def test_a_game_becomes_a_mouse(profiles) -> None:
    """With the profile of the apps, and the shortcuts the emulator no longer gets."""
    said = profiles(None)
    assert said["other_mode"] == "mouse"
    other = _mappings(said["other_profile"])
    assert "mouse" in [m["type"] for m in other]
    assert _trigger_of(other, "retrobox-emukill") == ["hotkey", "start"]
    assert ["KEY_F1"] in [m["target"] for m in other if "target" in m]
    assert "reset" not in [m.get("description") for m in other]
    # the on-screen keyboard opens over any game that is a mouse's
    assert _trigger_of(other, "retrobox-overlay --osk") == ["hotkey", "y"]
    assert "osk" not in [m.get("description") for m in _mappings(said["pad_profile"])]


def test_an_app_becomes_a_controller(profiles, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the shortcuts are left."""
    monkeypatch.setitem(BINDINGS, HotkeyAction.EXIT, Exec(("retrobox-emukill",)))
    said = profiles(APPS)
    assert said["other_mode"] == "pad"
    assert "mouse" in [m["type"] for m in _mappings(said["pad_profile"])]
    assert {m["type"] for m in _mappings(said["other_profile"])} == {"exec"}


def test_a_profile_that_is_a_mouse_opens_the_keyboard(profiles) -> None:
    """Its own pointer counts as much as the mouse mode."""
    said = profiles(APPS)
    assert _trigger_of(_mappings(said["pad_profile"]), "retrobox-overlay --osk") == ["hotkey", "y"]


def test_only_in_a_console_session(profiles, monkeypatch: pytest.MonkeyPatch) -> None:
    """On a desktop there is a mouse already."""
    monkeypatch.setattr(pad_profile, "in_own_session", lambda: False)
    assert set(profiles(APPS)) == {"pad_profile"}


@pytest.mark.parametrize(("east", "click", "back"), [(False, "b", "a"), (True, "a", "b")])
def test_the_click_is_the_button_that_confirms(
    profiles, monkeypatch: pytest.MonkeyPatch, east: bool, click: str, back: str
) -> None:
    """As in EmulationStation."""
    monkeypatch.setattr(pad_profile, "confirm_is_east", lambda: east)
    mappings = _mappings(profiles(APPS)["pad_profile"])
    assert _trigger_of(mappings, "BTN_LEFT") == click
    assert _trigger_of(mappings, "retrobox-webapp-back") == back


def test_where_the_profile_of_a_game_is(tmp_path: Path) -> None:
    """Where EmulationStation writes it, for a file, a folder and a squashed game."""
    def find(*roms: Path) -> Path | None:
        return pad_profile.find_profile(roms, "no-such-system", "no-such-emulator", "")

    folder = tmp_path / "Zuma.wine"
    folder.mkdir()
    image = tmp_path / "Zuma.wsquashfs"
    image.touch()
    mounted = tmp_path / "mounted" / "Zuma.wsquashfs"
    mounted.mkdir(parents=True)
    assert find(folder) is find(image, mounted) is None

    for rom in (folder, mounted):
        (rom / "padto.keys").touch()
    assert find(folder) == folder / "padto.keys"
    assert find(image, mounted) == mounted / "padto.keys"

    (tmp_path / "Zuma.wsquashfs.keys").touch()
    assert find(image, mounted) == tmp_path / "Zuma.wsquashfs.keys"
