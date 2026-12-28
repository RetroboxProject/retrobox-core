"""The screen that covers the start of a Windows game: a fake blue screen.

``open_screen()`` shows it over EmulationStation, in a process of its own
(``retrobox.bsod``), and ``write()`` adds to its text. It closes by itself once the
game has a window; ``close()`` is for a game that never had one. If it cannot be
opened, or was closed, everything here does nothing: a game does not need it.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Final

from retrobox.settingsui.i18n import Translator
from retrobox.utils.es_settings import load_es_settings

_logger = logging.getLogger(__name__)

_CANCELLED: Final = 10
"""``retrobox.bsod.CANCELLED``, without loading SDL here."""


@dataclass
class _State:
    """The last screen opened."""

    process: subprocess.Popen[bytes] | None = None
    window_class: str = ""


_state = _State()


def open_screen(window_class: str) -> None:
    """Show the screen, in a window of that class (``app_id`` in Wayland)."""
    close()
    _state.window_class = window_class
    environment = {
        **os.environ,
        # Wine's windows are of X11 too: all of them are the same for the window manager
        "SDL_VIDEODRIVER": "x11,wayland",
        "SDL_VIDEO_X11_WMCLASS": window_class,
        "SDL_VIDEO_WAYLAND_WMCLASS": window_class,
    }
    try:
        # pylint: disable-next=consider-using-with
        _state.process = subprocess.Popen(
            [sys.executable, "-m", "retrobox.bsod"],
            env=environment, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        )
    except OSError:
        _logger.exception("cannot open the boot screen")
        return
    assert _state.process.stdin is not None
    # the game never waits for the screen
    os.set_blocking(_state.process.stdin.fileno(), False)


def write(data: bytes) -> None:
    """Add what a program prints to the screen."""
    process = _state.process
    if process is None or process.stdin is None or process.poll() is not None:
        return
    try:
        os.write(process.stdin.fileno(), data)
    except (BlockingIOError, BrokenPipeError):
        pass


def headline(text: str, *, can_cancel: bool = False) -> None:
    """Change the headline: ``text`` is a key of settingsui/i18n."""
    translate = Translator(load_es_settings().get("Language", ""), extra_dirs=[])
    cancel = translate("boot.cancel") if can_cancel else ""
    write(f"\x1b]0;{translate(text)}\x07\x1b]1;{cancel}\x07".encode())


def cancelled() -> bool:
    """Whether the user closed the screen to cancel."""
    return _state.process is not None and _state.process.poll() == _CANCELLED


def game_starts() -> None:
    """From now on, the screen waits for the game's window."""
    if cancelled():  # what was cancelled was not necessary
        open_screen(_state.window_class)
    headline("boot.start")


def close() -> None:
    """Close the screen, if it is still open."""
    process, _state.process = _state.process, None
    if process is None:
        return
    if process.stdin is not None:
        process.stdin.close()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
