"""Finding, fronting and closing the game's window, on whatever the display runs.

EmulationStation can stay open behind a game (its Home mode, see
``retrobox.launcher.resume``), so "the focused window" is no longer the game's:
the game's window has to be found. What can be known depends on the display:

* X11, XWayland windows included: every window has its process (``wmctrl -lp``),
  so the game's are the ones of its process group.
* KDE Plasma on Wayland: KWin tells the process of a window; ``kdotool`` asks it.
* wlroots compositors (labwc...): a window is only an ``app_id`` and a title,
  without its process. The game's window is the one that is none of Retrobox's
  own (EmulationStation, the overlay), see ``own_app_ids``.

``es_in_front()`` tells whether EmulationStation is the window in front: the
file ``home.json`` that it publishes next to ``session.json`` says so, and
``focus_es()`` is the way back to it (the Home button of a console).
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from retrobox.paths import RUNTIME_DIR

_logger = logging.getLogger(__name__)

HOME_FILE: Final = RUNTIME_DIR / "home.json"
# a compositor's answer to its tools is quick; never wait longer
TOOL_TIMEOUT: Final = 2.0
# the windows that are Retrobox's, not the game's (EmulationStation sets its app_id
# from its program name; RETROBOX_OWN_APP_IDS adds to the list, comma separated)
DEFAULT_OWN_APP_IDS: Final = ("emulationstation", "retrobox-overlay", "retrobox")
# EmulationStation's window on a wlroots compositor, where a window has no process
# to find it by; RETROBOX_ES_APP_ID names it when the frontend's build sets another
DEFAULT_ES_APP_ID: Final = "emulationstation"


@dataclass(frozen=True)
class Toplevel:
    """A window as a wlroots compositor lists it."""

    app_id: str
    title: str


def own_app_ids(environ: Mapping[str, str] | None = None) -> frozenset[str]:
    """The ``app_id`` of Retrobox's own windows, in lower case."""
    environ = os.environ if environ is None else environ
    extra = [part.strip().lower() for part in environ.get("RETROBOX_OWN_APP_IDS", "").split(",")]
    return frozenset(DEFAULT_OWN_APP_IDS) | {part for part in extra if part}


def parse_wlrctl_list(output: str) -> list[Toplevel]:
    """The windows in the output of ``wlrctl window list``: ``<app_id>: <title>`` per line."""
    windows = []
    for line in output.splitlines():
        app_id, separator, title = line.partition(":")
        app_id = app_id.strip()
        if separator and app_id:
            windows.append(Toplevel(app_id, title.strip()))
    return windows


def game_toplevels(windows: Sequence[Toplevel], own: Collection[str]) -> list[Toplevel]:
    """The windows that are not Retrobox's own, in the order they were listed."""
    return [window for window in windows if window.app_id.lower() not in own]


def es_pid(runtime_file=HOME_FILE) -> int | None:
    """The process of EmulationStation's Home mode, or None when it publishes none alive."""
    try:
        data = json.loads(runtime_file.read_text(encoding="utf-8"))
        pid = int(data["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        os.kill(pid, 0)  # a stale file of a frontend that is gone says nothing
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    return pid


def es_in_front(runtime_file=HOME_FILE) -> bool:
    """Whether EmulationStation says it is the window in front (its Home mode)."""
    if es_pid(runtime_file) is None:
        return False
    try:
        return bool(json.loads(runtime_file.read_text(encoding="utf-8"))["focused"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def es_app_ids(environ: Mapping[str, str] | None = None) -> list[str]:
    """The ``app_id`` EmulationStation's window has on a wlroots compositor."""
    environ = os.environ if environ is None else environ
    return [environ.get("RETROBOX_ES_APP_ID", "").strip() or DEFAULT_ES_APP_ID]


def run(argv: Sequence[str], env: Mapping[str, str]) -> subprocess.CompletedProcess[str] | None:
    """Run a window tool: its result, or None when it is missing, fails to start or hangs."""
    try:
        return subprocess.run(
            list(argv),
            env=dict(env),
            capture_output=True,
            text=True,
            check=False,
            timeout=TOOL_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError) as err:
        _logger.warning("%s: %s", argv[0], err)
        return None


def _ok(result: subprocess.CompletedProcess[str] | None) -> bool:
    return result is not None and result.returncode == 0


# --- X11 (and XWayland) ------------------------------------------------------

def x11_windows(listing: str, pids: Collection[int]) -> list[str]:
    """Ids of the windows of ``pids`` in the output of ``wmctrl -lp``.

    A line is ``<id> <desktop> <pid> <host> <title>``; a window of no process
    (pid 0) or of another one is not the game's.
    """
    ids = []
    for line in listing.splitlines():
        fields = line.split(None, 3)
        if len(fields) >= 3 and fields[2].isdigit() and int(fields[2]) in pids:
            ids.append(fields[0])
    return ids


def _x11(action: str, pids: Collection[int], env: Mapping[str, str]) -> int:
    """``-ia`` (activate) or ``-ic`` (close) on the windows of ``pids``; how many accepted."""
    if not pids or not shutil.which("wmctrl"):
        return 0
    listing = run(["wmctrl", "-lp"], env)
    if not _ok(listing):
        return 0
    assert listing is not None
    return sum(
        _ok(run(["wmctrl", action, window], env)) for window in x11_windows(listing.stdout, pids)
    )


# --- KDE Plasma on Wayland ---------------------------------------------------

def _kde(action: str, pids: Collection[int], env: Mapping[str, str]) -> int:
    """``windowactivate`` or ``windowclose`` (kdotool) on the windows of ``pids``."""
    if not pids or not shutil.which("kdotool"):
        return 0
    done = 0
    for pid in sorted(pids):
        found = run(["kdotool", "search", "--pid", str(pid)], env)
        if not _ok(found):
            continue
        assert found is not None
        for window in found.stdout.split():
            done += _ok(run(["kdotool", action, window], env))
    return done


# --- wlroots -----------------------------------------------------------------

def _wlroots(action: str, env: Mapping[str, str], app_ids: Sequence[str] | None) -> int:
    """``focus`` or ``close`` with wlrctl, on the game's window.

    ``app_ids`` names it when the launcher knows (``window_app_id`` of
    ``session.json``); otherwise it is the window that is not Retrobox's own.
    """
    if not shutil.which("wlrctl"):
        return 0
    wanted = list(app_ids or [])
    if not wanted:
        listing = run(["wlrctl", "window", "list"], env)
        if not _ok(listing):
            return 0
        assert listing is not None
        found = game_toplevels(parse_wlrctl_list(listing.stdout), own_app_ids(env))
        wanted = [window.app_id for window in found]
    done = 0
    for app_id in dict.fromkeys(wanted):
        done += _ok(run(["wlrctl", "window", action, f"app_id:{app_id}"], env))
    return done


# --- what the callers use ------------------------------------------------------

def _desktop_is_kde(env: Mapping[str, str]) -> bool:
    return "kde" in env.get("XDG_CURRENT_DESKTOP", "").lower()


def focus_game(
    pids: Collection[int], env: Mapping[str, str], app_ids: Sequence[str] | None = None
) -> bool:
    """Bring the game's window to the front: whether a tool accepted to."""
    if _x11("-ia", pids, env):
        return True
    if _desktop_is_kde(env) and _kde("windowactivate", pids, env):
        return True
    return bool(_wlroots("focus", env, app_ids))


def close_game(
    pids: Collection[int], env: Mapping[str, str], app_ids: Sequence[str] | None = None
) -> int:
    """Ask the game's windows to close, as the window's X button does; how many accepted.

    With EmulationStation in front, "the focused window" would be EmulationStation
    itself: the game's window is looked for instead (see the module's notes).
    """
    asked = _x11("-ic", pids, env)
    if asked:
        return asked
    if _desktop_is_kde(env):
        asked = _kde("windowclose", pids, env)
        if asked:
            return asked
    return _wlroots("close", env, app_ids)


def focus_es(pid: int, env: Mapping[str, str]) -> bool:
    """Bring EmulationStation's window to the front: whether a tool accepted to.

    ``pid`` is the frontend's (see ``es_pid``). It is the same chain as for the
    game, only that on a wlroots compositor the window is named, not searched.
    """
    return focus_game({pid}, env, es_app_ids(env))
