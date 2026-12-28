"""Run winetricks in the prefix of a Windows game (``bin/retrobox-winetricks``).

It is the winetricks of the Proton the game runs with, started by umu as the
game is. umu has a ``winetricks`` command, but it only takes verbs: it has no
menu, hides the output, and does nothing once one of the verbs is installed,
even with ``--force``. So umu gets a script of that name with the whole command
inside: Proton knows winetricks by its name, and umu cannot see the arguments.
"""

from __future__ import annotations

import argparse
import logging
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Final

from retrobox import proton, proton_download
from retrobox.configgen.Emulator import Emulator
from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.generators.umu import umu_paths, umu_prefix
from retrobox.launcher import game_state
from retrobox.launcher.cli import build_argument_parser

if TYPE_CHECKING:
    from collections.abc import Sequence

_SYSTEM: Final = "windows"

# It deletes itself, and drops the -q that umu adds. Wine saves the registry when its
# server ends, some seconds later: wait for it, as the container may not.
_SCRIPT: Final = """#!/bin/sh
rm -r "${{0%/*}}"
unset WINETRICKS_SUPER_QUIET
winetricks {arguments}
status=$?
"${{WINESERVER}}" -w
exit "${{status}}"
"""

# as GE-Proton opens it: its messages are windows, that way they close by themselves
_MENU: Final = ("-q", "--gui")


def find_prefix(game: str) -> tuple[Path, Path]:
    """(game, its prefix) for a path, or for the name of a game in roms/windows.

    Raises:
        RetroboxException: It has no prefix that can be changed.
    """
    path = Path(game).absolute()
    if not path.exists():
        path = umu_paths.WINDOWS_ROMS / game
    if not path.exists():
        raise RetroboxException(f"{game}: not found, here or in {umu_paths.WINDOWS_ROMS}")
    if path.suffix.lower() == ".wsquashfs":
        raise RetroboxException(f"{path.name} is read-only: unpack it as a .wine folder")
    # any other folder with a Windows inside is a prefix too
    prefix = path if (path / "drive_c").is_dir() else umu_prefix.prefix_of(_SYSTEM, path)
    if not (prefix / "drive_c").is_dir():
        raise RetroboxException(f"{path.name} has no prefix yet: start the game once")
    return path, prefix


def _check_not_running(prefix: Path) -> None:
    state = game_state.read_state()
    if state and state.is_alive() and str(prefix) in state.exit_env.get("WINEPREFIX", []):
        raise RetroboxException("the game is running: close it first")


def _install_proton(umu: str, environment: dict[str, str]) -> Path:
    """The Proton of the game, downloaded if it is missing, along with Steam's runtime.

    Raises:
        RetroboxException: It is not there, or has no winetricks.
    """
    value = environment["PROTONPATH"]
    if not proton_download.ready(value):
        subprocess.run(
            [sys.executable, "-m", "retrobox.proton_download", value, umu, "cmd", "/c", "exit"],
            env={**os.environ, **environment}, check=False,
        )
    build = proton.local_build(value)
    if build is None:
        raise RetroboxException("Proton was not downloaded")
    if not (build / "protonfixes" / "winetricks").is_file():
        raise RetroboxException(f"{build.name} has no winetricks: use a GE-Proton or UMU-Proton")
    return build


def _write_script(arguments: Sequence[str]) -> Path:
    """The script umu runs. It is in /tmp, which Steam's container shares."""
    # umu changes the current folder: a verb of the user needs its whole path
    absolute = [str(Path(arg).absolute()) if arg.endswith(".verb") else arg for arg in arguments]
    script = Path(tempfile.mkdtemp(prefix="retrobox-", dir="/tmp"), "winetricks")
    script.write_text(_SCRIPT.format(arguments=shlex.join(absolute or _MENU)), "utf-8")
    script.chmod(0o700)
    return script


def run(game: str, arguments: Sequence[str]) -> None:
    """Become winetricks, in the prefix of a game.

    Raises:
        RetroboxException: The game, its prefix or its Proton are not ready.
    """
    rom, prefix = find_prefix(game)
    _check_not_running(prefix)
    umu = str(umu_paths.UMU.require())
    options = build_argument_parser().parse_args(["-system", _SYSTEM, "-rom", str(rom)])
    environment = umu_prefix.environment(Emulator(options, rom).config, prefix)
    environment["PROTONPATH"] = str(_install_proton(umu, environment))
    environment["UMU_RUNTIME_UPDATE"] = "0"
    environment["PRESSURE_VESSEL_FILESYSTEMS_RW"] = str(prefix)
    # from SSH, the windows go to the screen of the machine
    environment.setdefault("DISPLAY", os.environ.get("DISPLAY") or ":0")
    umu_prefix.drop_broken_links(prefix)
    # with Proton's verb first umu does not check the arguments, but it wants one
    command = [umu, "waitforexitandrun", str(_write_script(arguments)), "run"]
    os.execvpe(umu, command, {**os.environ, **environment})


def main() -> int:
    """``retrobox-winetricks GAME [ARGUMENTS]``."""
    parser = argparse.ArgumentParser(
        prog="retrobox-winetricks",
        description="Run winetricks in the prefix of a Windows game.",
        epilog="Example: retrobox-winetricks duck.wine -q dotnet40",
    )
    parser.add_argument("game", help="a path, or the name of a game in roms/windows")
    parser.add_argument(
        "arguments", nargs=argparse.REMAINDER, help="those of winetricks; without any, its menu"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="retrobox-winetricks: %(message)s")
    try:
        run(args.game, args.arguments)
    except RetroboxException as err:
        sys.stderr.write(f"retrobox-winetricks: {err}\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
