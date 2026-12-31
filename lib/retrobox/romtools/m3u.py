"""Write an .m3u playlist for every game of several discs of a folder.

The discs are the images whose name has "(Disc N)" or "(Disk N)"; the
playlist takes what comes before that: "Game (Europe) (Disc 1).chd" and
"Game (Europe) (Disc 2).chd" make "Game (Europe).m3u".
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    import argparse

_logger = logging.getLogger(__name__)

_DISC: Final = re.compile(r"^(.*?)\(\s*dis[ck]\s*(\d+)\s*\)", re.IGNORECASE)
# When a disc is there in several formats, the first of these is listed
_SUFFIXES: Final = (".chd", ".rvz", ".cue", ".gdi", ".cdi", ".iso")


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """The options of ``retrobox-romtools m3u``."""
    parser.add_argument("folders", nargs="*", type=Path, default=[Path()], metavar="FOLDER",
                        help="folders with the discs (default: the current one)")
    parser.add_argument("-f", "--force", action="store_true",
                        help="overwrite the playlists that already exist")
    parser.add_argument("-n", "--dry-run", action="store_true",
                        help="say what would be written, without writing it")


def find_playlists(folder: Path) -> dict[str, list[str]]:
    """The playlists ``folder`` needs: name of each one and its discs, in order."""
    games: dict[str, dict[int, list[Path]]] = {}
    for file in folder.iterdir():
        match = _DISC.match(file.stem)
        if match and file.suffix.lower() in _SUFFIXES and file.is_file():
            name = " ".join(match[1].split())
            games.setdefault(name, {}).setdefault(int(match[2]), []).append(file)
    playlists = {}
    for name, discs in sorted(games.items()):
        if not name or len(discs) < 2:
            continue
        if any(len({file.stem for file in files}) > 1 for files in discs.values()):
            _logger.warning("%s: several different files for one disc, skipped", name)
            continue
        playlists[f"{name}.m3u"] = [
            min(files, key=lambda file: _SUFFIXES.index(file.suffix.lower())).name
            for _number, files in sorted(discs.items())
        ]
    return playlists


def run(args: argparse.Namespace) -> int:
    """Write the playlists of every folder."""
    for folder in args.folders:
        for name, discs in find_playlists(folder).items():
            playlist = folder / name
            if playlist.exists() and not args.force:
                print(f"Exists, kept: {playlist}")
                continue
            print(f"{'Would write' if args.dry_run else 'Writing'}: {playlist}")
            if not args.dry_run:
                playlist.write_text("".join(f"{disc}\n" for disc in discs),
                                    encoding="utf-8", errors="surrogateescape")
    return 0
