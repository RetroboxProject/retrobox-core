"""End the game being played: ``retrobox-emukill`` (``python3 -m retrobox.launcher.emukill``).

Retrobox's counterpart of ``batocera-es-swissknife --emukill``. It reads
``session.json`` (see ``game_state``) and, in this order:

0. runs the game's own way of ending, if it has one (``exit_command``: the
   wineserver's, for Windows games), and gives it ``TERM_GRACE`` seconds;
1. sends SIGTERM to the processes marked by the game's ``exit_env``: the
   ones a running client started outside the launcher (a Steam, Heroic or
   Lutris game, its Wine/Proton processes and wineserver included);
2. sends SIGTERM to the game's process group (the emulator, or the wrapper
   that waits for the client's game): emulators turn it into a quit that
   saves and flushes, and it takes no waiting;
3. only if the game is still there after ``TERM_GRACE`` seconds, asks its
   windows to close, as the X button of the window does (through the window
   manager: ``wmctrl -c`` on X11, ``wlrctl`` on Wayland): the way out of an
   emulator that ignores SIGTERM;
4. kills with SIGKILL whatever is still there after ``exit_timeout``.

The client's processes go first so that the wrapper, which returns to the
frontend as soon as the game is gone, does not bring EmulationStation back
over a game that is still closing. SIGKILL is the last resort.

It first moves the launch to ``ending`` (see ``launch_phase``): the overlay
closes and stays away until the launcher is done.

Nothing happens when no game is running, so a stray press in the frontend
is harmless, and a second press while the first one is working is ignored.
"""

from __future__ import annotations

import errno
import fcntl
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Mapping
from typing import Final

from retrobox.configgen.utils.logger import OK, setup_logging
from retrobox.paths import LOGS, RUNTIME_DIR

from . import windows
from .game_state import GameState, read_state
from .launch_phase import Phase, set_phase
from .procs import find_env_processes, group_exists, group_pids, signal_pids
from .suspend import release as release_suspended

_logger = logging.getLogger(__name__)

_LOCK_FILE: Final = RUNTIME_DIR / "emukill.lock"
_POLL_SECONDS: Final = 0.1
# how long the game has to quit after SIGTERM before its windows are asked to close
TERM_GRACE: Final = 2.0


def _close_x11_windows(pids: Collection[int], env: Mapping[str, str]) -> int:
    """Ask the windows of ``pids`` to close (EWMH ``_NET_CLOSE_WINDOW``); how many."""
    if not shutil.which("wmctrl"):
        return 0
    listing = windows.run(["wmctrl", "-lp"], env)
    if listing is None or listing.returncode != 0:
        return 0
    asked = 0
    for window in windows.x11_windows(listing.stdout, pids):
        result = windows.run(["wmctrl", "-ic", window], env)
        asked += int(result is not None and result.returncode == 0)
    return asked


def _close_wayland_window(env: Mapping[str, str]) -> int:
    """Ask the focused window to close, through the compositor; how many.

    Wayland tells nobody which process owns a window, so this is the one that
    has the focus: the game's, as the overlay is away while the game ends.
    """
    if not shutil.which("wlrctl"):
        return 0
    result = windows.run(["wlrctl", "window", "close", "state:focused"], env)
    return int(result is not None and result.returncode == 0)


def _session_env() -> dict[str, str]:
    """The environment to reach the display with: the caller's, with the usual
    places of the console's session for what a service (the input daemon) lacks."""
    env = dict(os.environ)
    env.setdefault("DISPLAY", ":0")
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env.setdefault("WAYLAND_DISPLAY", "wayland-0")
    return env


def ask_windows_to_close(state: GameState) -> int:
    """Ask the game's windows to close, the way the window's X button does.

    Returns how many requests were accepted (0: nothing was asked, the signals
    are next). X11 first, by process (XWayland windows included); on Wayland a
    native window is only known as the focused one.
    """
    env = _session_env()
    pids = group_pids(state.pgid) | find_env_processes(state.exit_env)
    if windows.es_in_front():
        # EmulationStation is the window in front, not the game: "the focused window"
        # would be EmulationStation's. Look for the game's own.
        return windows.close_game(pids, env)
    asked = _close_x11_windows(pids, env) if pids else 0
    if not asked and os.path.exists(f"{env['XDG_RUNTIME_DIR']}/{env['WAYLAND_DISPLAY']}"):
        asked = _close_wayland_window(env)
    return asked


def _wait(gone: Callable[[], bool], deadline: float) -> bool:
    """Poll until ``gone()`` is true or the deadline passes; return ``gone()``."""
    while not gone():
        if time.monotonic() >= deadline:
            return False
        time.sleep(_POLL_SECONDS)
    return True


def _wait_gone(state: GameState, gone: Callable[[], bool], deadline: float) -> bool:
    """Wait for the game to quit after SIGTERM; True when it did.

    After ``TERM_GRACE`` it is asked to close its windows (once), the way
    out of an emulator that ignores SIGTERM, and given what is left of the time.
    """
    if _wait(gone, min(deadline, time.monotonic() + TERM_GRACE)):
        return True
    if ask_windows_to_close(state):
        _logger.info("still there: its windows were asked to close")
    return _wait(gone, deadline)


def _end_env_processes(state: GameState, deadline: float) -> None:
    """Stop the game's processes started outside the launcher."""
    pids = signal_pids(find_env_processes(state.exit_env), signal.SIGTERM)
    if not pids:
        return
    _logger.info("SIGTERM sent to %d process(es) of the game: %s", len(pids), sorted(pids))
    if _wait_gone(state, lambda: not find_env_processes(state.exit_env), deadline):
        return
    # rescanned: a launcher may have started more of them meanwhile
    left = signal_pids(find_env_processes(state.exit_env), signal.SIGKILL)
    _logger.warning("SIGKILL sent to %d process(es) still running: %s", len(left), sorted(left))


def _end_process_group(state: GameState, deadline: float) -> None:
    """Stop the emulator (or the wrapper) and everything in its process group."""
    if not group_exists(state.pgid):
        return
    try:
        os.killpg(state.pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    _logger.info("SIGTERM sent to process group %d (%s)", state.pgid, state.emulator)
    if _wait_gone(state, lambda: not group_exists(state.pgid), deadline):
        return
    try:
        os.killpg(state.pgid, signal.SIGKILL)
    except ProcessLookupError:
        return
    _logger.warning("SIGKILL sent to process group %d", state.pgid)


def _run_exit_command(state: GameState) -> None:
    """End the game its own way; the signals are next if it is still there."""
    if not state.exit_command:
        return
    try:
        subprocess.run(state.exit_command, check=False, timeout=state.exit_timeout,
                       stdout=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as err:
        _logger.warning("the exit command failed: %s", err)
        return
    gone = _wait(
        lambda: not group_exists(state.pgid) and not find_env_processes(state.exit_env),
        time.monotonic() + TERM_GRACE,
    )
    _logger.info("exit command: the game %s", "is gone" if gone else "is still there")


def end_game(state: GameState) -> None:
    """Stop every process of the game, gently first."""
    _run_exit_command(state)
    deadline = time.monotonic() + state.exit_timeout
    _end_env_processes(state, deadline)
    # the group gets a full timeout of its own: its wrapper may only now be
    # noticing that the game is gone
    _end_process_group(state, max(deadline, time.monotonic() + state.exit_timeout))


def _take_lock() -> int | None:
    """Hold the emukill lock; None when another emukill already holds it."""
    fd = os.open(_LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as err:
        os.close(fd)
        if err.errno in (errno.EAGAIN, errno.EACCES):
            return None
        raise
    return fd


def main() -> int:
    """Entry point; returns the exit status."""
    with setup_logging(LOGS / "retrobox-emukill.log"):
        state = read_state()
        if state is None or not state.is_alive():
            _logger.info("no game running: nothing to do")
            return 0

        lock = _take_lock()
        if lock is None:
            _logger.info("already ending the game")
            return 0
        try:
            _logger.info("ending %s (%s, %s)", state.rom, state.system, state.emulator)
            # the overlay closes and stays away until the launcher is done
            set_phase(Phase.ENDING, state.launcher_pid)
            # a game paused for the frontend is resumed so that it ends as usual
            release_suspended(state)
            end_game(state)
            _logger.log(OK, "game ended")
        finally:
            os.close(lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
