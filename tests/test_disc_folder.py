"""Folders of discs, played by disc or by playlist."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.generators.redream import redreamGenerator
from retrobox.configgen.generators.redream.redreamGenerator import RedreamGenerator
from retrobox.configgen.hotkeys import HotkeyAction, Keys
from retrobox.configgen.input import Input
from retrobox.configgen.utils import disc_folder


def _game(tmp_path: Path, files: dict[str, str], name: str = "Shenmue.dcx") -> Path:
    folder = tmp_path / name
    folder.mkdir()
    for file, text in files.items():
        (folder / file).write_text(text, encoding="utf-8")
    return folder


def test_only_folders_are_disc_folders(tmp_path: Path) -> None:
    """A file with the suffix of a disc folder is not one."""
    (tmp_path / "file.dcx").write_text("", encoding="utf-8")
    assert disc_folder.is_disc_folder(_game(tmp_path, {}, "Game.DCX"))
    assert not disc_folder.is_disc_folder(tmp_path / "file.dcx")
    assert disc_folder.resolve(tmp_path / "file.dcx") == tmp_path / "file.dcx"


def test_playlist_prefers_the_games_own(tmp_path: Path) -> None:
    """<game>.m3u wins over any other playlist of the folder."""
    game = _game(tmp_path, {"a.m3u": "", "Shenmue.m3u": ""})
    assert disc_folder.resolve(game) == game / "Shenmue.m3u"


def test_playlist_missing_raises(tmp_path: Path) -> None:
    """Without an .m3u, the emulators with playlists can't play it."""
    game = _game(tmp_path, {"Disc 1.chd": ""})
    with pytest.raises(RetroboxException):
        disc_folder.resolve(game)


def test_first_disc_follows_the_playlist(tmp_path: Path) -> None:
    """The playlist's first existing disc, comments and missing lines skipped."""
    game = _game(tmp_path, {
        "Shenmue.m3u": "# discs\nmissing.chd\nDisc 2.chd\nDisc 1.chd\n",
        "Disc 1.chd": "",
        "Disc 2.chd": "",
    })
    assert disc_folder.first_disc(game) == game / "Disc 2.chd"


def test_first_disc_in_natural_order(tmp_path: Path) -> None:
    """Without a playlist: the first disc file, "Disc 2" before "Disc 10"."""
    game = _game(tmp_path, {"Disc 10.chd": "", "Disc 2.gdi": "", "track01.bin": ""})
    assert disc_folder.first_disc(game) == game / "Disc 2.gdi"


def test_first_disc_missing_raises(tmp_path: Path) -> None:
    """A folder without discs is no game."""
    with pytest.raises(RetroboxException):
        disc_folder.first_disc(_game(tmp_path, {"notes.txt": ""}))


def test_redream_boots_the_first_disc(tmp_path: Path) -> None:
    """Redream gets a disc, never the playlist."""
    game = _game(tmp_path, {"Shenmue.m3u": "Disc 1.chd\n", "Disc 1.chd": ""})
    assert RedreamGenerator().resolve_rom(SimpleNamespace(), game) == game / "Disc 1.chd"


def _controller(hotkey_id: str) -> SimpleNamespace:
    inputs = {
        "a": Input(name="a", type="button", id="0", value="1"),
        "select": Input(name="select", type="button", id="6", value="1"),
        "hotkey": Input(name="hotkey", type="button", id=hotkey_id, value="1"),
        "up": Input(name="up", type="hat", id="0", value="1"),
        "l2": Input(name="l2", type="axis", id="2", value="1"),
    }
    return SimpleNamespace(index=0, guid="guid", inputs=inputs)


def test_select_opens_the_menu_with_a_dedicated_hotkey() -> None:
    """Select is Redream's menu when the hotkey is a button of its own."""
    profile = redreamGenerator._profile(_controller("8"))  # pylint: disable=protected-access
    assert "menu:joy6," in profile
    assert "b:joy0," in profile and "dpad_up:hat0," in profile and "ltrig:+axis2," in profile
    assert profile.endswith("exit:f10")


def test_select_is_no_menu_when_it_is_the_hotkey() -> None:
    """Where Select is the hotkey, the menu is left to the overlay's entry."""
    profile = redreamGenerator._profile(_controller("6"))  # pylint: disable=protected-access
    assert "menu:" not in profile
    bindings = RedreamGenerator().hotkey_bindings(SimpleNamespace())
    assert bindings[HotkeyAction.MENU] == Keys(("KEY_ESC",))


def test_redream_menu_is_offered_by_the_overlay(monkeypatch: pytest.MonkeyPatch) -> None:
    """The overlay's "Emulator menu" entry presses Redream's menu key, only for
    an emulator that opts in (not through a hotkey combination)."""
    # pylint: disable-next=import-outside-toplevel
    from retrobox.launcher import control

    monkeypatch.setattr(control, "_create_keyboard", object)
    bindings = {HotkeyAction.MENU: Keys(("KEY_ESC",))}
    assert RedreamGenerator().overlay_menu(SimpleNamespace())
    assert "menu" in control.Control(bindings=bindings, overlay_menu=True).actions()
    assert "menu" not in control.Control(bindings=bindings).actions()


@pytest.mark.parametrize("name, disc", [
    ("Game.ps2x", "Disc 1.bin"), ("Game.gcx", "Disc 1.rvz"), ("Game.wiix", "Disc 1.wbfs"),
])
def test_each_folder_boots_the_discs_of_its_console(tmp_path: Path, name: str, disc: str) -> None:
    """Without playlists the first disc of the console's formats is booted."""
    game = _game(tmp_path, {disc: "", "cover.png": ""}, name)
    assert disc_folder.resolve(game, playlists=False) == game / disc
