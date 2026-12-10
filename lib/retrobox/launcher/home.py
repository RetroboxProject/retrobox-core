"""Bring EmulationStation back to the front: ``retrobox-home``.

Run as ``python3 -m retrobox.launcher.home``.

The Home button of a console: EmulationStation's Home mode keeps the frontend
open behind a running game (see ``retrobox.launcher.resume`` for the way back to
the game). This asks the display to put the frontend's window in front, as
``windows`` describes for each kind of display. It reads ``home.json``, which
EmulationStation publishes while a game runs, so nothing happens when there is
no frontend in Home mode.

Exit status: 0 when the frontend's window was asked to come to the front (or
there is none to bring), 1 when no way of finding its window worked.
"""

from __future__ import annotations

import logging
import os
import sys
import time

from retrobox.configgen.utils.logger import OK, setup_logging
from retrobox.paths import LOGS

from . import windows
from .game_state import read_state
from .suspend import suspend

_logger = logging.getLogger(__name__)

# time for the pause key to reach the game before the frontend takes the focus
_PAUSE_SETTLE = 0.2


def main() -> int:
    """Entry point; returns the exit status."""
    with setup_logging(LOGS / "retrobox-home.log"):
        pid = windows.es_pid()
        if pid is None:
            _logger.info("no frontend in Home mode: nothing to do")
            return 0

        if windows.es_in_front():
            _logger.info("EmulationStation is already in front")
            return 0

        # an emulator that pauses with a key of its own needs the focus for it: still the game's
        state = read_state()
        if state is not None and state.is_alive() and suspend(state, focused=True) == "paused":
            time.sleep(_PAUSE_SETTLE)

        if windows.focus_es(pid, dict(os.environ)):
            _logger.log(OK, "EmulationStation's window is in front")
            return 0

        _logger.warning("could not find the window of EmulationStation (pid %s)", pid)
        return 1


if __name__ == "__main__":
    sys.exit(main())
