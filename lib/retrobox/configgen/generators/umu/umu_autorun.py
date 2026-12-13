"""batocera's ``autorun.cmd``: what to run inside a ``.pc`` or ``.wine`` folder.

One ``KEY=value`` per line:

``CMD``     the program and its arguments, quoted as in a shell
``DIR``     the folder to run it from, relative to the game's folder
``LANG``    the locale of the game (``ja_JP.UTF-8``)
``ENV``     ``NAME=value`` pairs, separated by spaces
``GAMEID``  the umu-database id, so that umu applies the game's fixes
``STORE``   the store of that id (``gog``, ``egs``...)

``SAVEDIR`` and ``SAVEFILES`` of batocera are ignored.
"""

from __future__ import annotations

import logging
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from retrobox.configgen.exceptions import RetroboxException

_logger = logging.getLogger(__name__)

AUTORUN: Final = "autorun.cmd"

# programs that are part of Windows, an installer or an uninstaller, not a game
_NOT_A_GAME: Final = re.compile(
    r"(^|/)(windows|windows media player|windows nt|internet explorer|common files)/"
    r"|(^|/)program files( \(x86\))?/steam/"
    r"|(^|/)(unins\w{0,6}|install(..)?|setup|unwise(..)?|vc_?redist[^/]*|dxsetup)\.exe$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Autorun:
    """What an ``autorun.cmd`` asks for."""

    command: list[str] = field(default_factory=list)
    directory: str = ""
    environment: dict[str, str] = field(default_factory=dict)


def _lines(path: Path) -> dict[str, str]:
    """The first value of each key of the file."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as err:
        raise RetroboxException(f"Cannot read {path}: {err}") from err
    values: dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.strip().partition("=")
        if separator and value and not key.startswith("#"):
            values.setdefault(key.strip(), value.strip())
    return values


def _split(text: str, path: Path) -> list[str]:
    try:
        return shlex.split(text)
    except ValueError as err:
        raise RetroboxException(f"Bad quoting in {path}: {err}") from err


def read(folder: Path) -> Autorun:
    """The ``autorun.cmd`` of a folder; an empty one if it has none."""
    path = folder / AUTORUN
    if not path.is_file():
        return Autorun()
    values = _lines(path)
    directory = values.get("DIR", "").strip("\"'")
    text = values.get("CMD", "")
    # an unquoted file name with spaces is taken whole
    command = [text] if text and (folder / directory / text).is_file() else _split(text, path)

    environment: dict[str, str] = {}
    for pair in _split(values.get("ENV", ""), path):
        name, separator, value = pair.partition("=")
        if separator and name:
            environment[name] = value
        else:
            _logger.warning("%s: ignoring '%s' in ENV", path, pair)
    if language := values.get("LANG"):
        environment.update(LANG=language, LC_ALL=language)
    for key in ("GAMEID", "STORE"):
        if key in values:
            environment[key] = values[key]
    return Autorun(command, directory, environment)


def game_executables(folder: Path, roots: tuple[str, ...] = (".",)) -> list[Path]:
    """The programs under ``roots`` that may be the game, relative to ``folder``."""
    found: set[Path] = set()
    for root in roots:
        for path in (folder / root).glob("**/*"):
            if path.suffix.lower() != ".exe" or not path.is_file():
                continue
            relative = path.relative_to(folder)
            # inside a prefix, everything under drive_c/windows is Wine's own
            if not _NOT_A_GAME.search(relative.as_posix().removeprefix("drive_c/")):
                found.add(relative)
    return sorted(found)


def create_for_prefix(prefix: Path) -> None:
    """Write the ``autorun.cmd`` of a ``.wine`` folder that has none.

    With one candidate it runs it; with several it lists them, commented, for
    the user to choose. Nothing is written when there is none.
    """
    path = prefix / AUTORUN
    if path.exists():
        return
    candidates = game_executables(
        prefix,
        ("drive_c/Program Files", "drive_c/Program Files (x86)", "drive_c/GOG Games",
         "drive_c/Games"),
    )
    if not candidates:
        return
    lines: list[str] = []
    if len(candidates) > 1:
        lines.append("# Several programs found: uncomment the DIR and CMD of the game.")
    prefix_mark = "#" if len(candidates) > 1 else ""
    for executable in candidates:
        lines.append(f"{prefix_mark}DIR={executable.parent.as_posix()}")
        lines.append(f"{prefix_mark}CMD={shlex.quote(executable.name)}")
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as err:
        _logger.warning("Cannot write %s: %s", path, err)
