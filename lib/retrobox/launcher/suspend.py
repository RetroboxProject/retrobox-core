"""Pause the game while EmulationStation is in front: ``retrobox-suspend``.

Run as ``python3 -m retrobox.launcher.suspend sync``.

EmulationStation's Home mode keeps the frontend open behind a running game, and
the game must not go on (playing, sounding) while the frontend has the screen.
``sync`` looks at ``home.json`` (EmulationStation publishes there whether it is
the window in front) and puts the game in the matching state, so the order in
which two calls end up running does not matter:

* frontend in front: the game is paused. An emulator that can pause on its
  command pipe (RetroArch) pauses itself, as the overlay does; any other
  one gets SIGSTOP, on its processes (see ``procs``), which is what the
  frontend of a console does when it takes the screen;
* otherwise: the game goes on, if it was this command that paused it (a game
  paused by its player stays paused).

What was done is kept in ``suspended.json`` next to ``session.json``;
``retrobox-emukill`` releases the game before it ends it, since a stopped
process does not even see SIGTERM.

Exit status: 0 whatever it did, as this is housekeeping that must not trouble anyone.
"""

from __future__ import annotations

import fcntl
import json
import logging
import os
import signal
import sys
from typing import Final

from retrobox.configgen.utils.logger import OK, setup_logging
from retrobox.paths import LOGS, RUNTIME_DIR

from . import windows
from .control import send_request
from .game_state import GameState, read_state
from .procs import find_env_processes, group_pids, signal_pids

_logger = logging.getLogger(__name__)

STATE_FILE: Final = RUNTIME_DIR / "suspended.json"
_LOCK_FILE: Final = RUNTIME_DIR / "suspend.lock"


def _read_marker() -> dict | None:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_marker(state: GameState, method: str, pids: set[int]) -> None:
    marker = {"start_time": state.start_time, "pid": state.pid, "method": method,
              "pids": sorted(pids)}
    temporary = STATE_FILE.with_name(f"{STATE_FILE.name}.tmp")
    temporary.write_text(json.dumps(marker), encoding="utf-8")
    os.replace(temporary, STATE_FILE)


def _game_pids(state: GameState) -> set[int]:
    return group_pids(state.pgid) | find_env_processes(state.exit_env)


def suspend(state: GameState) -> str:
    """Pause the game; the method used (``pipe``, ``stop``) or ``already``."""
    marker = _read_marker()
    if marker is not None and marker.get("start_time") == state.start_time:
        return "already"
    try:
        answer = send_request("suspend")
    except OSError as err:
        _logger.info("no control channel (%s): stopping the processes", err)
        answer = "error"
    if answer == "ok paused":
        _write_marker(state, "pipe", set())
        return "pipe"
    if answer == "ok already":
        return "already"
    pids = _game_pids(state)
    reached = signal_pids(pids, signal.SIGSTOP)
    _write_marker(state, "stop", reached)
    _logger.info("SIGSTOP sent to %d process(es)", len(reached))
    return "stop"


def release(state: GameState | None = None) -> bool:
    """Let the game go on, if this paused it; whether something was done."""
    marker = _read_marker()
    if marker is None:
        return False
    STATE_FILE.unlink(missing_ok=True)
    if state is not None and marker.get("start_time") != state.start_time:
        return False  # the mark of an earlier game
    if marker.get("method") == "pipe":
        try:
            send_request("resume")
        except OSError as err:
            _logger.warning("could not resume the game: %s", err)
        return True
    pids = {int(pid) for pid in marker.get("pids", [])}
    if state is not None:
        # whatever the game started since is stopped too, or stays behind
        pids |= _game_pids(state)
    signal_pids(pids, signal.SIGCONT)
    return True


def sync() -> None:
    """Put the game in the state the frontend's position calls for."""
    state = read_state()
    if state is None or not state.is_alive():
        STATE_FILE.unlink(missing_ok=True)
        return
    if windows.es_in_front():
        _logger.log(OK, "frontend in front: game %s", suspend(state))
    elif release(state):
        _logger.log(OK, "game released")


def main(argv: list[str] | None = None) -> int:
    """Entry point; returns the exit status."""
    args = sys.argv[1:] if argv is None else argv
    if args != ["sync"]:
        print("usage: retrobox-suspend sync", file=sys.stderr)
        return 2
    with setup_logging(LOGS / "retrobox-suspend.log"):
        RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        with open(_LOCK_FILE, "w", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # two calls at once end up one after the other
            sync()
    return 0


if __name__ == "__main__":
    sys.exit(main())
