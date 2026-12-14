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

import argparse
import logging
import os
import sys
import time

from retrobox.configgen.utils.logger import OK, setup_logging
from retrobox.paths import LOGS

from . import windows
from .windows import HOME_FILE
from .game_state import read_state
from .suspend import suspend

_logger = logging.getLogger(__name__)

# time for the pause key to reach the game before the frontend takes the focus
_PAUSE_SETTLE = 0.2


SECTIONS = ("home", "now-playing")
SECTION_FILE = "home-section"
"""Where it asks for a section, next to ``home.json``: EmulationStation reads it
(once, and only while it is fresh) when it gets the focus."""


def _ask_section(section: str) -> None:
    """Say which of EmulationStation's screens the focus goes to."""
    try:
        HOME_FILE.with_name(SECTION_FILE).write_text(section + "\n", encoding="utf-8")
    except OSError:
        _logger.warning("could not write the section for the frontend", exc_info=True)


def main(argv: list[str] | None = None) -> int:
    """Entry point; returns the exit status."""
    parser = argparse.ArgumentParser(prog="retrobox-home", description=__doc__)
    parser.add_argument("--section", choices=SECTIONS, default="now-playing",
                        help="the screen of the frontend to show (default: now-playing)")
    args = parser.parse_args(argv)

    with setup_logging(LOGS / "retrobox-home.log"):
        pid = windows.es_pid()
        if pid is None:
            _logger.info("no frontend in Home mode: nothing to do")
            return 0

        if windows.es_in_front():
            _logger.info("EmulationStation is already in front")
            return 0

        _ask_section(args.section)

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
