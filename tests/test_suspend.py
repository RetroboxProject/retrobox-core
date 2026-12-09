"""Pausing the game while EmulationStation is in front."""

from __future__ import annotations

import signal
from pathlib import Path

import pytest

from retrobox.launcher import suspend
from retrobox.launcher.game_state import GameState


def _state() -> GameState:
    return GameState(
        pid=4242, pgid=4242, start_time=7, launcher_pid=1, system="gc",
        emulator="dolphin", core="", rom="game.iso",
    )


class _World:  # pylint: disable=too-few-public-methods
    """What the game's side does, and the record of what was asked of it."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, answer: str) -> None:
        self.requests: list[str] = []
        self.signals: list[signal.Signals] = []
        self.answer = answer
        monkeypatch.setattr(suspend, "STATE_FILE", tmp_path / "suspended.json")
        monkeypatch.setattr(suspend, "send_request", self._request)
        monkeypatch.setattr(suspend, "group_pids", lambda _pgid: {4242, 4243})
        monkeypatch.setattr(suspend, "find_env_processes", lambda _env: set())
        monkeypatch.setattr(suspend, "signal_pids", self._signal)

    def _request(self, line: str) -> str:
        self.requests.append(line)
        if self.answer == "oserror":
            raise OSError("no channel")
        return self.answer if line == "suspend" else "ok"

    def _signal(self, pids: set[int], sig: signal.Signals) -> set[int]:
        self.signals.append(sig)
        return set(pids)


def test_an_emulator_that_pauses_on_its_pipe_is_paused_and_resumed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No signals: the emulator pauses itself, and it is resumed when it was this that paused it."""
    world = _World(monkeypatch, tmp_path, "ok paused")
    assert suspend.suspend(_state()) == "pipe"
    assert suspend.suspend(_state()) == "already"
    assert suspend.release(_state())
    assert world.requests == ["suspend", "resume"]
    assert not world.signals


def test_a_game_paused_by_its_player_stays_paused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``ok already``: nothing is marked, so nothing is released."""
    world = _World(monkeypatch, tmp_path, "ok already")
    assert suspend.suspend(_state()) == "already"
    assert not suspend.release(_state())
    assert world.requests == ["suspend"]


@pytest.mark.parametrize("answer", ["error no pause without the focus", "oserror"])
def test_without_a_native_pause_the_processes_are_stopped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, answer: str
) -> None:
    """SIGSTOP on the game's processes, SIGCONT when it is released."""
    world = _World(monkeypatch, tmp_path, answer)
    assert suspend.suspend(_state()) == "stop"
    assert suspend.release(_state())
    assert world.signals == [signal.SIGSTOP, signal.SIGCONT]
    assert not (tmp_path / "suspended.json").exists()


def test_the_mark_of_an_earlier_game_does_not_release_this_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A stale file (the launcher died) is dropped without touching the new game."""
    world = _World(monkeypatch, tmp_path, "ok paused")
    suspend.suspend(_state())
    newer = _state()
    newer.start_time = 99
    assert not suspend.release(newer)
    assert world.requests == ["suspend"]


def test_sync_follows_the_frontend(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """In front: paused. Away: released. The call itself says nothing of which."""
    world = _World(monkeypatch, tmp_path, "ok paused")
    monkeypatch.setattr(suspend, "read_state", _state)
    monkeypatch.setattr(GameState, "is_alive", lambda _self: True)
    front = {"value": True}
    monkeypatch.setattr(suspend.windows, "es_in_front", lambda: front["value"])

    suspend.sync()
    front["value"] = False
    suspend.sync()
    suspend.sync()
    assert world.requests == ["suspend", "resume"]
