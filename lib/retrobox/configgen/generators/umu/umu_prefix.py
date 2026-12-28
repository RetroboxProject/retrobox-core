"""The Wine prefix of a Windows game, and what Proton needs to open it."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Final

from retrobox import proton

from . import umu_paths
from .umu_options import option_environment

if TYPE_CHECKING:
    from retrobox.configgen.config import SystemConfig

GAME_ID: Final = "retrobox"
"""umu's id of a game without one. Any but umu's own ("default"), with which each window
would have the class of its program: Proton gives all of them ``steam_app_<id>``."""


def prefix_of(system: str, rom: Path) -> Path:
    """The prefix of a game: the game itself, or a folder of its own."""
    # a .wsquashfs arrives here already mounted, as a folder
    if rom.is_dir() and rom.suffix.lower() in (".wine", ".wsquashfs"):
        return rom
    return umu_paths.PREFIXES / system / rom.name


def environment(config: SystemConfig, prefix: Path) -> dict[str, str]:
    """The variables that open a prefix with the Proton and the options of its game."""
    wow64 = config.get_bool("wow64", not proton.has_32bit_graphics())
    return {
        **option_environment(config),
        "PROTONPATH": proton.resolve(str(config.get_str("wine-runner", "auto"))),
        "WINEPREFIX": str(prefix),
        "GAMEID": f"umu-{GAME_ID}",
        "PROTON_USE_WOW64": "1" if wow64 else "0",
    }


def drop_broken_links(prefix: Path) -> None:
    """Remove the links to nowhere among the Windows files of a prefix.

    batocera links its DXVK there. Without batocera they are broken, and Proton
    fails when it puts its own DLLs over them.
    """
    for folder, _, files in os.walk(prefix / "drive_c" / "windows"):
        for path in (Path(folder, name) for name in files):
            if path.is_symlink() and not path.exists():
                path.unlink()
