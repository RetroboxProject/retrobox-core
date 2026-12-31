"""Convert .cue, .gdi and .iso disc images to CHD, and CHD back to them.

It needs chdman (the mame-tools package); the CHDMAN environment variable
names another one.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Final

from .discs import referenced_files

if TYPE_CHECKING:
    import argparse

_logger = logging.getLogger(__name__)

_IMAGES: Final = (".cue", ".gdi", ".iso")
_MIB: Final = 1024 * 1024
# A 99 minute CD in raw sectors: anything bigger is a DVD (or a GD-ROM, .gdi)
_CD_LIMIT_MIB: Final = 870


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """The options of ``retrobox-romtools chd``."""
    parser.add_argument("files", nargs="+", type=Path, metavar="FILE",
                        help=".cue, .gdi or .iso to compress, or .chd to extract")
    parser.add_argument("--to", choices=[suffix.lstrip(".") for suffix in _IMAGES],
                        help="what to extract a .chd to (default: iso for DVDs, else cue)")
    parser.add_argument("--dvd", action="store_true",
                        help="compress as a DVD image (PS2, PSP...) instead of a CD one")
    parser.add_argument("--cd-limit", type=int, default=_CD_LIMIT_MIB, metavar="MIB",
                        help="largest .cue or .iso taken as a CD (default: %(default)s MiB)")
    parser.add_argument("-f", "--force", action="store_true",
                        help="overwrite the files that already exist")


def _is_dvd(chdman: str, image: Path) -> bool:
    """Whether a CHD was made from a DVD."""
    info = subprocess.run([chdman, "info", "-i", str(image)], check=False,
                          capture_output=True, text=True, errors="replace")
    return "Tag='DVD '" in info.stdout


def _size(image: Path) -> int:
    """The bytes of an image: of its tracks for a .cue, its own for an .iso."""
    if image.suffix.lower() == ".iso":
        return image.stat().st_size
    return sum(track.stat().st_size for track in referenced_files(image) if track.is_file())


def _command(chdman: str, image: Path, args: argparse.Namespace) -> tuple[str, Path]:
    """The chdman command for ``image`` and the file it writes."""
    suffix = image.suffix.lower()
    if suffix == ".chd":
        dvd = _is_dvd(chdman, image)
        target = args.to or ("iso" if dvd else "cue")
        if dvd and target != "iso":
            raise ValueError(f"{image.name} is a DVD: it can only be extracted to iso")
        return "extractdvd" if dvd else "extractcd", image.with_suffix(f".{target}")
    if suffix not in _IMAGES:
        raise ValueError(f"{image.name}: only {', '.join(_IMAGES)} and .chd are supported")
    if args.dvd:
        if suffix != ".iso":
            raise ValueError(f"{image.name}: --dvd is only for .iso images")
        return "createdvd", image.with_suffix(".chd")
    if suffix != ".gdi" and (size := _size(image)) > args.cd_limit * _MIB:
        raise ValueError(f"{image.name} takes {size // _MIB} MiB, too much for a CD: "
                         "if it is a DVD, use --dvd")
    return "createcd", image.with_suffix(".chd")


def run(args: argparse.Namespace) -> int:
    """Convert every file, after checking all of them."""
    chdman = shutil.which(os.environ.get("CHDMAN", "chdman"))
    if chdman is None:
        raise ValueError("chdman not found: install the mame-tools package")
    missing = [str(file) for file in args.files if not file.is_file()]
    if missing:
        raise ValueError(f"no such file: {', '.join(missing)}")
    jobs = [(file, *_command(chdman, file, args)) for file in args.files]
    failed = 0
    for source, command, output in jobs:
        if output.exists() and not args.force:
            print(f"Exists, kept: {output}")
            continue
        print(f"{command}: {source} -> {output}")
        overwrite = ["--force"] if args.force else []
        result = subprocess.run(
            [chdman, command, "-i", str(source), "-o", str(output), *overwrite], check=False
        )
        if result.returncode != 0:
            _logger.error("chdman failed with %s", source)
            failed += 1
    return 1 if failed else 0
