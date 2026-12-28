"""Ending the game: the signals go first, the window is the way out of what ignores them."""

from __future__ import annotations

import signal
from pathlib import Path

import pytest

from retrobox.launcher import emukill, windows
from retrobox.launcher.game_state import GameState

LISTING = """\
0x01200003  0 4242   pc Dolphin
0x01400007  0 4243   pc Dolphin | Game
0x01600001  0 0      pc EmulationStation
0x01800002 -1 9999   pc other
"""


def _state() -> GameState:
    return GameState(
        pid=4242, pgid=4242, start_time=1, launcher_pid=1, system="gc",
        emulator="dolphin", core="", rom="game.iso",
    )


def test_x11_windows_pick_those_of_the_game() -> None:
    """Only the windows of the game's processes; a window of no process is left alone."""
    assert windows.x11_windows(LISTING, {4242, 4243}) == ["0x01200003", "0x01400007"]
    assert not windows.x11_windows(LISTING, {1})
    assert not windows.x11_windows("", {4242})


class _Game:  # pylint: disable=too-few-public-methods
    """A game that is alive until something ends it, and the record of what was done."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, quits_on: str | None) -> None:
        self.alive = True
        self.signals: list[signal.Signals] = []
        self.asked = 0
        self.quits_on = quits_on
        monkeypatch.setattr(emukill, "group_exists", lambda _pgid: self.alive)
        monkeypatch.setattr(emukill, "find_env_processes", lambda _env: set())
        monkeypatch.setattr(emukill.os, "killpg", self._killpg)
        monkeypatch.setattr(emukill, "ask_windows_to_close", self._ask)

    def _killpg(self, _pgid: int, sig: signal.Signals) -> None:
        self.signals.append(sig)
        if self.quits_on == sig.name or sig == signal.SIGKILL:
            self.alive = False

    def _ask(self, _state: GameState) -> int:
        self.asked += 1
        if self.quits_on == "window":
            self.alive = False
        return 1


def _fast_state() -> GameState:
    state = _state()
    state.exit_timeout = 0.6
    return state


def test_a_game_that_quits_on_sigterm_is_not_asked_anything_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The processes are ended first: no window is asked to close, nothing is waited for."""
    game = _Game(monkeypatch, "SIGTERM")
    emukill.end_game(_fast_state())
    assert game.signals == [signal.SIGTERM]
    assert not game.asked


def test_a_game_that_ignores_sigterm_is_asked_through_its_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After the grace the window is asked to close, and that is enough."""
    monkeypatch.setattr(emukill, "TERM_GRACE", 0.1)
    game = _Game(monkeypatch, "window")
    emukill.end_game(_fast_state())
    assert game.signals == [signal.SIGTERM]
    assert game.asked == 1


def test_a_game_that_resists_everything_is_killed(monkeypatch: pytest.MonkeyPatch) -> None:
    """SIGTERM, the window, and at the end of the timeout SIGKILL."""
    monkeypatch.setattr(emukill, "TERM_GRACE", 0.1)
    game = _Game(monkeypatch, None)
    emukill.end_game(_fast_state())
    assert game.signals == [signal.SIGTERM, signal.SIGKILL]
    assert game.asked == 1


def test_the_games_own_way_of_ending_goes_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """When it is enough there are no signals; when it fails, they do it."""
    monkeypatch.setattr(emukill, "TERM_GRACE", 0.1)
    game = _Game(monkeypatch, "SIGTERM")
    state = _fast_state()
    state.exit_command = [str(tmp_path / "missing")]
    emukill.end_game(state)
    assert game.signals == [signal.SIGTERM]

    game = _Game(monkeypatch, None)
    done = tmp_path / "done"
    state.exit_command = ["touch", str(done)]
    monkeypatch.setattr(emukill, "group_exists", lambda _pgid: not done.exists())
    emukill.end_game(state)
    assert not game.signals


def test_a_failing_window_tool_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """A tool that cannot start (or hangs) means no request, never an exception."""
    def broken(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError("wmctrl")

    monkeypatch.setattr(windows.subprocess, "run", broken)
    assert emukill.ask_windows_to_close(_state()) == 0


def test_ask_to_close_never_takes_the_focused_window_with_es_in_front(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """EmulationStation's Home mode: the focused window is the frontend's, not the game's."""
    asked: list[set[int]] = []
    monkeypatch.setattr(emukill.windows, "es_in_front", lambda: True)
    monkeypatch.setattr(
        emukill.windows, "close_game", lambda pids, env: asked.append(set(pids)) or 1
    )
    monkeypatch.setattr(emukill, "group_pids", lambda pgid: {4242})
    monkeypatch.setattr(emukill, "find_env_processes", lambda exit_env: set())
    monkeypatch.setattr(
        emukill, "_close_wayland_window", lambda env: pytest.fail("closed the focused window")
    )

    assert emukill.ask_windows_to_close(_state()) == 1
    assert asked == [{4242}]
