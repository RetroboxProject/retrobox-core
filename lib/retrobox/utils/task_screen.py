"""Run installers and downloads on EmulationStation's task screen.

Retrobox has no screen of its own for them: ``emulationstation --task`` shows
the question, the installer's output (and takes the keyboard for it, e.g. for
a sudo password) and the buttons, in the frontend's own look. It runs in a
process of its own, so none of it stays resident while a game runs. Without
the frontend installed nothing is run: whoever prefers that installs and
updates the emulators and the default content by hand
(``retrobox --install-emulator NAME``, ``retrobox --download theme``...).

The overlay still tells whether L1 and R1, or Ctrl and Shift, are held down
(``--held``), which is how a game's start asks for its emulator to be installed again.

Exit status of the screen: 0 done, 10 declined (or a download cancelled),
11 failed, 12 no screen could be opened.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from typing import TYPE_CHECKING, Final

from retrobox.paths import ES_EXECUTABLE, FRONTEND_HOME


if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

_logger = logging.getLogger(__name__)

EXIT_INSTALLED: Final = 0
EXIT_DECLINED: Final = 10
EXIT_FAILED: Final = 11
EXIT_UNAVAILABLE: Final = 12

OVERLAY_COMMAND: Final = "retrobox-overlay"
"""The overlay's command, found through ``PATH``."""

_FORCE_REINSTALL: Final = "RETROBOX_REINSTALL_EMULATOR"
_HELD_TIMEOUT_S: Final = 5
_HELP_TIMEOUT_S: Final = 5


def _overlay_path() -> str | None:
    """The overlay's executable, if it is installed."""
    return shutil.which(OVERLAY_COMMAND)


def _frontend_path() -> str | None:
    """The frontend's executable, if it is installed and knows the task screen.

    A frontend older than the task screen ignores ``--task`` and starts
    entirely, so its ``--help`` is how to tell.
    """
    if not ES_EXECUTABLE.is_file():
        return None
    try:
        usage = subprocess.run(
            [str(ES_EXECUTABLE), "--help"],
            check=False,
            capture_output=True,
            text=True,
            timeout=_HELP_TIMEOUT_S,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if "--task" not in usage:
        _logger.warning("%s is too old for the task screen: update it", ES_EXECUTABLE)
        return None
    return str(ES_EXECUTABLE)


def task_screen_available() -> bool:
    """Whether the frontend is installed and can show the task screen."""
    return _frontend_path() is not None


def run_task(  # pylint: disable=too-many-arguments
    label: str,
    log_path: Path,
    command: Sequence[str],
    *,
    check: Path | None = None,
    download: bool = False,
    reinstall: bool = False,
) -> int:
    """Show the task screen running ``command`` and wait for it.

    Args:
        label: What is installed or downloaded, as shown to the user.
        log_path: Where the output of ``command`` is saved.
        command: The installer or downloader to run.
        check: A file that must exist once ``command`` has worked.
        download: ``command`` downloads ``label``: run it right away and close
            when it works, instead of asking first.
        reinstall: ``label`` is installed: offer to install it again.

    Returns:
        The screen's exit status (see the module docstring); EXIT_UNAVAILABLE
        when the frontend is not installed or could not show the screen.
    """
    frontend = _frontend_path()
    if frontend is None:
        _logger.warning("no task screen (%s missing or too old): %s", ES_EXECUTABLE, label)
        return EXIT_UNAVAILABLE
    screen = [
        frontend, "--fullscreen-borderless", "--home", str(FRONTEND_HOME),
        "--task", "--label", label, "--log", str(log_path),
    ]
    if check is not None:
        screen += ["--check", str(check)]
    if download:
        screen.append("--download")
    if reinstall:
        screen.append("--reinstall")
    screen += ["--", *command]
    # Controllers through the kernel's evdev devices, as for the frontend itself
    env = {**os.environ, "SDL_VIDEODRIVER": "wayland,x11", "SDL_JOYSTICK_HIDAPI": "0"}
    try:
        status = subprocess.run(screen, check=False, env=env).returncode
    except OSError:
        _logger.exception("cannot start the task screen")
        return EXIT_UNAVAILABLE
    _logger.debug("task screen exited with status %s", status)
    if status not in (EXIT_INSTALLED, EXIT_DECLINED, EXIT_FAILED):
        # 12, or a crash
        return EXIT_UNAVAILABLE
    return status


def reinstall_requested() -> bool:
    """True when L1 and R1, or Ctrl and Shift, are held (or the environment variable is set).

    The overlay reads the controllers' state from the kernel, nothing needs a
    window or the focus. Call it right away when a game starts, while the
    button that launched it is likely still down.
    """
    if os.environ.get(_FORCE_REINSTALL, "") not in ("", "0"):
        _logger.info("%s is set: asking for a reinstall", _FORCE_REINSTALL)
        return True
    overlay = _overlay_path()
    if overlay is None:
        return False
    try:
        held = subprocess.run(
            [overlay, "--held"], check=False, timeout=_HELD_TIMEOUT_S, capture_output=True
        ).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        _logger.debug("cannot ask the overlay whether the reinstall chord is held", exc_info=True)
        return False
    if held:
        _logger.info("the reinstall chord is held: asking for a reinstall")
    return held
