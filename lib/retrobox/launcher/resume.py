"""Bring the running game back to the front: ``retrobox-resume``.

Run as ``python3 -m retrobox.launcher.resume``.

EmulationStation's Home mode keeps the frontend open behind a running game. Its
shortcut for going back to the game (Hotkey + B, setting ``HomeResumeButton``)
runs this command (setting ``HomeResumeCommand``). It reads ``session.json`` (see
``game_state``) and asks the display to put the game's window in front, as
``windows`` describes for each kind of display. Nothing happens when no game is
running.

Exit status: 0 when the game's window was asked to come to the front (or no game
runs), 1 when no way of finding its window worked.
"""

from __future__ import annotations

import logging
import sys

from retrobox.configgen.utils.logger import OK, setup_logging
from retrobox.paths import LOGS

from . import windows
from .emukill import _session_env
from .procs import find_env_processes, group_pids
from .game_state import read_state

_logger = logging.getLogger(__name__)


def main() -> int:
    """Entry point; returns the exit status."""
    with setup_logging(LOGS / "retrobox-resume.log"):
        state = read_state()
        if state is None or not state.is_alive():
            _logger.info("no game running: nothing to do")
            return 0

        env = _session_env()
        pids = group_pids(state.pgid) | find_env_processes(state.exit_env)
        if windows.focus_game(pids, env):
            _logger.log(OK, "the game's window is in front")
            return 0

        _logger.warning("could not find the window of %s (%s)", state.rom, state.emulator)
        return 1


if __name__ == "__main__":
    sys.exit(main())
