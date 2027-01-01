"""Copy the favorite games of a ROMs folder to another one.

The favorites are the ones marked in the gamelist.xml of each system (see
retrobox.utils.es_settings.gamelist_path). FROM is
a ROMs folder (one folder per system) or the folder of a single system; the
copy keeps the same layout. The discs and tracks of playlists and disc images
go with them, and so do the games that are folders.
"""

from __future__ import annotations

import logging
import os
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TYPE_CHECKING, Final

from retrobox.utils.es_settings import gamelist_path

from .discs import referenced_files

if TYPE_CHECKING:
    import argparse
    from collections.abc import Iterator

_logger = logging.getLogger(__name__)

_MIB: Final = 1024 * 1024
# FAT and exFAT keep modification times with a 2 second precision
_MTIME_SLACK: Final = 2


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """The options of ``retrobox-romtools export-favorites``."""
    parser.add_argument("destination", nargs="?", type=Path, metavar="DESTINATION",
                        help="where to copy the games; not needed with --list")
    parser.add_argument("--from", dest="source", type=Path, metavar="FROM",
                        help="a ROMs or system folder (default: the ROMs of Retrobox)")
    parser.add_argument("-l", "--list", action="store_true",
                        help="only list the favorite games")
    parser.add_argument("-n", "--dry-run", action="store_true",
                        help="list the files that would be copied")


def _systems(source: Path) -> list[Path]:
    """The system folders of ``source``: itself, or those inside it with a gamelist."""
    if gamelist_path(source).is_file():
        return [source]
    return sorted(folder for folder in source.iterdir() if gamelist_path(folder).is_file())


def favorites(system: Path) -> list[Path]:
    """The favorite games of a system, as paths relative to its folder."""
    try:
        tree = ET.parse(gamelist_path(system))
    except ET.ParseError as err:
        _logger.warning("%s: broken gamelist.xml (%s), skipped", system.name, err)
        return []
    games = set()
    for game in tree.getroot().iter("game"):
        path = game.findtext("path")
        if not path or (game.findtext("favorite") or "").strip().lower() != "true":
            continue
        relative = Path(os.path.normpath(path))
        if relative.is_absolute() or relative.parts[0] in (".", ".."):
            _logger.warning("%s: %s is outside the system folder, skipped", system.name, path)
            continue
        games.add(relative)
    return sorted(games)


def _files(system: Path, game: Path) -> Iterator[Path]:
    """Every file of a game, relative to the system folder."""
    path = system / game
    if path.is_dir():
        found = [file for file in path.rglob("*") if file.is_file()]
    else:
        found = [path, *referenced_files(path)]
    for file in found:
        relative = Path(os.path.relpath(file, system))
        if relative.parts[0] == "..":
            _logger.warning("%s: %s is outside the system folder, skipped", system.name, file)
        elif not file.is_file():
            _logger.warning("%s: missing file %s", system.name, relative)
        else:
            yield relative


def _copy(source: Path, target: Path) -> bool:
    """Copy a file, unless the target is already the same. Permissions are not copied."""
    origin = source.stat()
    if target.is_file():
        copy = target.stat()
        if copy.st_size == origin.st_size and abs(copy.st_mtime - origin.st_mtime) <= _MTIME_SLACK:
            return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    os.utime(target, (origin.st_atime, origin.st_mtime))
    return True


def _source_folder(source: Path | None) -> Path:
    """``source``, or the ROMs folder of Retrobox."""
    if source is not None:
        return source
    from retrobox.paths import ROMS  # pylint: disable=import-outside-toplevel
    return ROMS


def run(args: argparse.Namespace) -> int:
    """List or copy the favorites of every system."""
    if args.destination is None and not args.list:
        raise ValueError("say where to copy the games, or use --list")
    source = _source_folder(args.source)
    systems = _systems(source)
    if not systems:
        raise ValueError(f"no gamelist.xml for {source} nor for its folders")
    if not args.list and args.destination.resolve().is_relative_to(source.resolve()):
        raise ValueError("the destination can't be inside the source folder")
    single = systems == [source]
    games = copied = total = 0
    for system in systems:
        target = None if args.list else args.destination / ("" if single else system.name)
        for game in favorites(system):
            games += 1
            if target is None:
                print(game if single else Path(system.name) / game)
                continue
            for file in _files(system, game):
                total += (system / file).stat().st_size
                if args.dry_run:
                    print(target / file)
                else:
                    copied += _copy(system / file, target / file)
    if not args.list:
        done = "would be copied" if args.dry_run else f"exported ({copied} files copied)"
        print(f"{games} favorite games, {total // _MIB} MiB {done}")
    return 0
