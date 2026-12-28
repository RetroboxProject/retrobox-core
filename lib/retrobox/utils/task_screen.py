"""Run installers and downloads on EmulationStation's task screen.

Retrobox has no screen of its own for them: ``emulationstation --task`` shows
the question, the installer's output (and takes the keyboard for it) and the
buttons, in the frontend's own look. It runs in a process of its own, so none
of it stays resident while a game runs. Without
the frontend installed nothing is run: whoever prefers that installs and
updates the emulators by hand (``retrobox --install-emulator NAME``).

Only what a Windows game needs before it starts uses it from here: EmulationStation
shows its task screen itself for the rest (emulators missing or to update, the system update).

With ``hold``, the screen does not close when the command works: it stays over
EmulationStation while the game starts, and closes by itself once the game's window
is in front. ``release()`` closes it when there is no such window: the game failed.

Exit status of the screen: 0 done, 10 declined (or a download cancelled),
11 failed, 12 no screen could be opened.
"""

from __future__ import annotations

import logging
import subprocess
from typing import TYPE_CHECKING, Final

from retrobox.paths import ES_EXECUTABLE, FRONTEND_HOME
from retrobox.utils.frontend import frontend_environment


if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

_logger = logging.getLogger(__name__)

EXIT_INSTALLED: Final = 0
EXIT_DECLINED: Final = 10
EXIT_FAILED: Final = 11
EXIT_UNAVAILABLE: Final = 12

_HELP_TIMEOUT_S: Final = 5

_READY: Final = "ready"
"""What a held screen prints when its command has worked."""

_held: list[subprocess.Popen[str]] = []


def _frontend_usage() -> str | None:
    """The frontend's ``--help``, if it is installed and knows the task screen.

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
            env=frontend_environment(),
            timeout=_HELP_TIMEOUT_S,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if "--task" not in usage:
        _logger.warning("%s is too old for the task screen: update it", ES_EXECUTABLE)
        return None
    return usage


def _show(screen: Sequence[str]) -> int:
    """Run the screen until it closes, or until its command has worked if it is held."""
    # pylint: disable-next=consider-using-with
    process = subprocess.Popen(
        screen, env=frontend_environment(), stdout=subprocess.PIPE, text=True, errors="replace"
    )
    assert process.stdout is not None
    for line in process.stdout:
        if line.strip() == _READY:
            _held.append(process)
            return EXIT_INSTALLED
    process.stdout.close()
    return process.wait()


def release() -> None:
    """Close the screens that are still held."""
    while _held:
        process = _held.pop()
        process.terminate()
        process.communicate()


def run_task(  # pylint: disable=too-many-arguments
    label: str,
    log_path: Path,
    command: Sequence[str],
    *,
    check: Path | None = None,
    download: bool = False,
    hold: bool = False,
) -> int:
    """Show the task screen running ``command`` and wait for it.

    Args:
        label: What is installed or downloaded, as shown to the user.
        log_path: Where the output of ``command`` is saved.
        command: The installer or downloader to run.
        check: A file that must exist once ``command`` has worked.
        download: ``command`` downloads ``label``: run it right away and close
            when it works, instead of asking first.
        hold: with ``download``, keep the screen until the game shows (see the
            module docstring) and return as soon as ``command`` has worked.

    Returns:
        The screen's exit status (see the module docstring); EXIT_UNAVAILABLE
        when the frontend is not installed or could not show the screen.
    """
    usage = _frontend_usage()
    if usage is None:
        _logger.warning("no task screen (%s missing or too old): %s", ES_EXECUTABLE, label)
        return EXIT_UNAVAILABLE
    screen = [
        str(ES_EXECUTABLE), "--fullscreen-borderless", "--home", str(FRONTEND_HOME),
        "--task", "--label", label, "--log", str(log_path),
    ]
    if check is not None:
        screen += ["--check", str(check)]
    if download:
        screen.append("--download")
        # (an older frontend does not know it, and would not open the screen)
        if hold and "--hold" in usage:
            screen.append("--hold")
    screen += ["--", *command]
    try:
        status = _show(screen)
    except OSError:
        _logger.exception("cannot start the task screen")
        return EXIT_UNAVAILABLE
    _logger.debug("task screen exited with status %s", status)
    if status not in (EXIT_INSTALLED, EXIT_DECLINED, EXIT_FAILED):
        # 12, or a crash
        return EXIT_UNAVAILABLE
    return status
