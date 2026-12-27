"""Retrobox project startup script.

Manages arguments, prepares the environment, generates configurations,
and launches the frontend (EmulationStation).

The ROM folder of every system is created if it is missing, with an
``_info.txt`` that says what goes in it (see retrobox.startup.frontend_conf.roms_dirs).

Installed PC games (Steam, Heroic, Lutris) are synced into their
EmulationStation ROM directories before startup as retrobox.ini says
([core] steam_sync, heroic_sync, lutris_sync: none, on-base-dir or
follow-roms-dir; none by default).

While EmulationStation runs, so do the daemons the installed components
declare in their manifest (see retrobox.components.services), such as the
overlay's input daemon (``retrobox-inputd``), which opens the overlay and maps
the game's controllers to keys while a game runs.

The list of the BIOS files that batocera knows is brought meanwhile (see
retrobox.batocera_bios).

Every argument is forwarded to EmulationStation untouched (``retrobox --
ARGS...``). Before anything else, what Retrobox needs is checked and what is
missing is reported (see retrobox.doctor.startup_warnings), without stopping.
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys
import types
from pathlib import Path

# retrobox.ini (layered: /etc/retrobox + ~/.config/retrobox) is loaded by
# retrobox.paths._base at import time, BEFORE its Final constants are
# computed. No separate call is needed before this import.
from retrobox.paths import (
    BIN_DIR,
    ES_EXECUTABLE,
    ES_FEATURES_CFG,
    ES_FEATURES_TMP,
    ES_GAME_INFO,
    ES_INI_CFG,
    ES_INI_TMP,
    ES_SYSTEMS_CFG,
    ES_SYSTEMS_TMP,
    ES_WM_CLASS,
    FRONTEND_DIR,
    FRONTEND_SEED_DIR,
    FRONTEND_HOME,
    LOGS,
    RETROBOX_ROOTDIR,
    RUNTIME_DIR,
    _USER_ES_DIR,
    DirectoryCreationError,
    mkdir_if_not_exists,
)
from retrobox.batocera_bios import update_in_background as update_batocera_bios
from retrobox.configgen.utils.logger import setup_logging
from retrobox.credentials import apply_pending
from retrobox.utils.frontend import frontend_environment
from retrobox.utils.processes import is_emulationstation_running
from retrobox.cores import migrate_legacy_cores
from retrobox.doctor import startup_warnings
from retrobox.launcher.hooks import call_retrohook
from retrobox.startup.frontend_conf.audio_settings import ensure_audio_mixer
from retrobox.startup.frontend_conf.console_mode import apply_console_mode
from retrobox.startup.frontend_conf.es_ini_generator import (
    ensure_ini_directories,
    generate_emulationstation_ini,
)
from retrobox.startup.frontend_conf.features_list_generator import generate_es_features
from retrobox.startup.frontend_conf.system_list_generator import generate_es_systems
from retrobox.startup.frontend_conf.pcgames_utils import sync_pcgames
from retrobox.startup.frontend_conf.roms_dirs import create_roms_dirs
from retrobox.components.services import start_services, stop_services

_logger = logging.getLogger(__name__)

# What EmulationStation leaves when it quits to be started again
_RESTART_REQUEST = Path("/tmp/restart.please")

# Global flag to ensure teardown runs only once
_TEARDOWN_DONE: bool = False

def seed_user_es_dir() -> None:
    """
    Copy the default user-level EmulationStation files shipped with the
    install (frontend/.emulationstation, e.g. collections) into the user's
    EmulationStation home, without overwriting anything already there.

    The shipped copy is read-only; the writable home lives in the data
    directory. If both ever coincide (RETROBOX_DATADIR pointing at the
    frontend dir) there is nothing to copy.
    """
    seed_dir = FRONTEND_SEED_DIR
    if not seed_dir.is_dir() or seed_dir.resolve() == _USER_ES_DIR.resolve():
        return

    for source in seed_dir.rglob("*"):
        if not source.is_file():
            continue
        target = _USER_ES_DIR / source.relative_to(seed_dir)
        if target.exists() or target.is_symlink():
            continue
        mkdir_if_not_exists(target.parent)
        shutil.copy2(source, target)


def setup_emulationstation_config(console_mode: bool) -> None:
    """
    Ensure the user's EmulationStation configuration directory exists
    and generate all necessary configuration files (ini, systems, features).
    """
    if not _USER_ES_DIR.is_dir():
        mkdir_if_not_exists(_USER_ES_DIR)
    seed_user_es_dir()
    # ES only honours a key of emulationstation.ini (log=, decorations=,
    # themes=...) if its directory already exists, so create them all first.
    ensure_ini_directories()

    generate_emulationstation_ini()
    generate_es_systems()
    generate_es_features()
    # EmulationStation changes the volume through an ALSA mixer: make it the
    # sound server's one (it must be done before ES starts, it rewrites the file).
    ensure_audio_mixer()
    # Console mode: the full quit menu and no quitting EmulationStation, or not
    # (the --console argument to retrobox).
    apply_console_mode(console_mode)
    # Credentials set while EmulationStation ran (it rewrites the file on exit)
    apply_pending()
    # RetroArch's cores used to be inside its app/ folder: move them next to it.
    migrate_legacy_cores()


def run_emulationstation(args: list[str], console_mode: bool) -> int:
    """
    Execute the EmulationStation binary with the provided arguments.

    Args:
        args: List of command-line arguments to pass to EmulationStation.
        console_mode: Pass --console through to the console mode setup (no
            other way to turn it on).

    Returns:
        The return code of the EmulationStation process.
    """
    setup_emulationstation_config(console_mode)

    call_retrohook(
        "_frontend",
        "emulationstation",
        "on-frontend-start",
        args,
    )

    if not ES_EXECUTABLE.is_file():
        _logger.error("EmulationStation binary not found at %s", ES_EXECUTABLE)
        return 1

    es_env = frontend_environment()
    # Same window class whatever the binary is called, so that the desktop
    # entry (StartupWMClass) and the task bar recognise the window.
    es_env["SDL_VIDEO_X11_WMCLASS"] = ES_WM_CLASS
    es_env["SDL_VIDEO_WAYLAND_WMCLASS"] = ES_WM_CLASS

    _logger.info("Starting EmulationStation")

    services = start_services(es_env)
    try:
        result = subprocess.run(
            [str(ES_EXECUTABLE), "--fullscreen-borderless", "--home", str(FRONTEND_HOME),
             *map(str, args)],
            cwd=str(FRONTEND_DIR),
            env=es_env,
            check=False,
        )
    finally:
        stop_services(services)

    # EmulationStation has rewritten its settings on exit: now the credentials set meanwhile go in
    apply_pending()

    call_retrohook(
        "_frontend",
        "emulationstation",
        "on-frontend-stop",
        args,
    )

    return result.returncode


def teardown() -> None:
    """
    Clean up temporary files, symlinks, and runtime directories
    after EmulationStation exits. Ensures it only runs once.
    """
    global _TEARDOWN_DONE  # pylint: disable=global-statement
    if _TEARDOWN_DONE:
        return
    _TEARDOWN_DONE = True

    paths_to_clean = [
        ES_SYSTEMS_CFG,
        ES_FEATURES_CFG,
        ES_SYSTEMS_TMP,
        ES_FEATURES_TMP,
        ES_INI_CFG,
        ES_INI_TMP,
        ES_GAME_INFO,
        Path("/tmp/emulationstation.ready"),
        Path("/tmp/gameoverlay_ui.txt"),
        RUNTIME_DIR,
    ]

    for path in paths_to_clean:
        if path.is_symlink() or path.is_file():
            path.unlink(missing_ok=True)
        elif path.is_dir():
            shutil.rmtree(path, ignore_errors=True)



def _handle_sigterm(signum: int, frame: types.FrameType | None) -> None:
    """
    Signal handler for SIGTERM to ensure a clean exit with the
    appropriate status code.
    """
    raise SystemExit(128 + signum)

def _take_restart_request() -> bool:
    """Whether EmulationStation has asked to be restarted (once: it is removed)."""
    try:
        _RESTART_REQUEST.unlink()
    except OSError:  # there is none, or it is of another user
        return False
    return True


def main() -> int:
    """Run the Retrobox startup script, logging to stdout/stderr and
    LOGS/retrobox-startup.log.

    See _main() for what it does. When EmulationStation asks to be restarted,
    all of Retrobox is: it may have just been updated.
    """
    with setup_logging(LOGS / "retrobox-startup.log"):
        status = _main()

    if _take_restart_request():
        os.chdir("/")  # the folder it was in may be the one of the old version
        command = str(BIN_DIR / "retrobox")
        os.execv(command, [command, "--", *sys.argv[1:]])
    return status


def _main() -> int:
    """Run the main entry point for the Retrobox startup script.

    Reports what is missing (see startup_warnings()), syncs the installed PC
    games as retrobox.ini says (see sync_pcgames()) and passes every argument
    straight through to the "emulationstation" binary.

    Returns:
        The exit code of the application.
    """

    signal.signal(signal.SIGTERM, _handle_sigterm)

    args = sys.argv[1:]
    console_mode = bool(args and args[0] == "--console")
    if console_mode:
        args = args[1:]
    for warning in startup_warnings():
        _logger.warning("%s", warning)

    if not RETROBOX_ROOTDIR.is_dir():
        _logger.error("Invalid Retrobox directory: %s", RETROBOX_ROOTDIR)
        return 1

    if is_emulationstation_running(ES_EXECUTABLE):
        _logger.error("Retrobox (EmulationStation) is already running.")
        return 1

    try:
        sync_pcgames()
    except DirectoryCreationError as exc:
        # Notification already sent by safe_mkdir; just exit cleanly.
        _logger.error("Aborting startup: %s", exc)
        return 1

    create_roms_dirs()
    update_batocera_bios()

    try:
        return run_emulationstation(args, console_mode)
    finally:
        teardown()


if __name__ == "__main__":
    raise SystemExit(main())
