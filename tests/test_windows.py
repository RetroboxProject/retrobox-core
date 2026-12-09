"""Finding the game's window when EmulationStation stays open behind it."""

from __future__ import annotations

import json
import os
from pathlib import Path

from retrobox.launcher import windows

WLRCTL_LIST = """\
emulationstation: EmulationStation
dolphin-emu: Dolphin 2503 | Game
retrobox-overlay: Retrobox
org.mozilla.firefox: Mozilla Firefox
"""


def test_parse_wlrctl_list_reads_app_id_and_title() -> None:
    """A title may hold colons; a line without one is not a window."""
    parsed = windows.parse_wlrctl_list("a: Title: with colon\nnonsense\n: no app id\n")
    assert parsed == [windows.Toplevel("a", "Title: with colon")]


def test_game_toplevels_leave_out_retroboxs_own() -> None:
    """With EmulationStation in front, the game is the window that is not Retrobox's."""
    own = windows.own_app_ids({})
    found = windows.game_toplevels(windows.parse_wlrctl_list(WLRCTL_LIST), own)
    assert [w.app_id for w in found] == ["dolphin-emu", "org.mozilla.firefox"]


def test_own_app_ids_can_be_extended() -> None:
    """The environment adds to the list, in any case."""
    assert "my-es" in windows.own_app_ids({"RETROBOX_OWN_APP_IDS": "My-ES, "})
    assert "emulationstation" in windows.own_app_ids({})
    assert "retrobox-emulationstation" in windows.own_app_ids({})


def test_x11_windows_are_those_of_the_games_processes() -> None:
    """Only the windows of the game's own processes are picked."""
    listing = "0x1 0 4242 pc Game\n0x2 0 0 pc EmulationStation\n0x3 -1 9 pc other\n"
    assert windows.x11_windows(listing, {4242}) == ["0x1"]


def _home(tmp_path: Path, pid: int, focused: bool) -> Path:
    file = tmp_path / "home.json"
    file.write_text(json.dumps({"version": 1, "pid": pid, "focused": focused}), encoding="utf-8")
    return file


def test_es_in_front_needs_a_live_frontend_that_says_so(tmp_path: Path) -> None:
    """A frontend that is gone, unreadable or not focused is not in front."""
    assert windows.es_in_front(_home(tmp_path, os.getpid(), True))
    assert not windows.es_in_front(_home(tmp_path, os.getpid(), False))
    assert not windows.es_in_front(_home(tmp_path, 2**22 + 12345, True))  # gone
    assert not windows.es_in_front(tmp_path / "missing.json")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    assert not windows.es_in_front(tmp_path / "bad.json")


def test_es_pid_is_that_of_a_live_frontend(tmp_path: Path) -> None:
    """The pid comes from home.json, focused or not; a gone or unreadable one is none."""
    assert windows.es_pid(_home(tmp_path, os.getpid(), False)) == os.getpid()
    assert windows.es_pid(_home(tmp_path, 2**22 + 12345, True)) is None
    assert windows.es_pid(tmp_path / "missing.json") is None


def test_es_app_ids_default_and_override() -> None:
    """EmulationStation's window is 'emulationstation' unless the environment says otherwise."""
    assert windows.es_app_ids({}) == ["retrobox-emulationstation"]
    assert windows.es_app_ids({"RETROBOX_ES_APP_ID": " my-es "}) == ["my-es"]


def test_focus_es_names_the_frontend_window(monkeypatch) -> None:
    """On wlroots there is no process to search: its app_id is the one asked to focus."""
    calls: list[list[str]] = []

    def fake_run(argv, env):  # pylint: disable=unused-argument
        calls.append(list(argv))
        return type("Done", (), {"returncode": 0, "stdout": ""})()

    monkeypatch.setattr(windows, "run", fake_run)
    monkeypatch.setattr(windows.shutil, "which", lambda name: name if name == "wlrctl" else None)
    assert windows.focus_es(4242, {})
    assert calls == [["wlrctl", "window", "focus", "app_id:retrobox-emulationstation"]]
