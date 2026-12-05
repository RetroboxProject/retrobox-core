""".dcx games: a Dreamcast game of several discs, kept in one folder.

A ``.dcx`` is not a file format but a folder named ``<game>.dcx`` that holds
the game's discs (``.chd``, ``.gdi``, ``.cdi`` or ``.cue``) and, usually, an
``.m3u`` playlist of them. EmulationStation lists the folder as one game (a
folder whose name ends in one of the system's extensions is a game).

How the game is started depends on the emulator:

* Redream has no playlists: it boots the first disc (``first_disc``) and
  lists only the folder's discs in its library, to change them from its menu;
* the others (Flycast, standalone or libretro core) play the folder's
  playlist (``playlist``), as they play any ``.m3u``.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final

from retrobox.configgen.exceptions import RetroboxException

if TYPE_CHECKING:
    from pathlib import Path

DCX_SUFFIX: Final = ".dcx"
PLAYLIST_SUFFIX: Final = ".m3u"
DISC_SUFFIXES: Final = (".chd", ".gdi", ".cdi", ".cue")
"""The disc images a .dcx may hold, in no particular order."""

_DIGITS: Final = re.compile(r"(\d+)")


def is_dcx(rom: Path) -> bool:
    """Whether ``rom`` is a .dcx game (a folder, whatever the case of its suffix)."""
    return rom.suffix.lower() == DCX_SUFFIX and rom.is_dir()


def _natural_key(path: Path) -> list[int | str]:
    """Sort key that puts "Disc 2" before "Disc 10"."""
    return [int(part) if part.isdigit() else part.lower()
            for part in _DIGITS.split(path.name)]


def _files(folder: Path, suffixes: tuple[str, ...]) -> list[Path]:
    """The files of ``folder`` (not its subfolders) with one of ``suffixes``, in natural order."""
    return sorted(
        (entry for entry in folder.iterdir()
         if entry.is_file() and entry.suffix.lower() in suffixes),
        key=_natural_key,
    )


def find_playlist(folder: Path) -> Path | None:
    """The playlist of a .dcx: ``<game>.m3u`` if there is one, else the first .m3u."""
    playlists = _files(folder, (PLAYLIST_SUFFIX,))
    for candidate in playlists:
        if candidate.stem.lower() == folder.stem.lower():
            return candidate
    return playlists[0] if playlists else None


def _playlist_discs(m3u: Path) -> list[Path]:
    """The discs a playlist lists that exist (relative lines are from its folder)."""
    try:
        lines = m3u.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    discs = []
    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        disc = m3u.parent / entry
        if disc.is_file():
            discs.append(disc)
    return discs


def playlist(folder: Path) -> Path:
    """The playlist to play a .dcx with.

    Raises:
        RetroboxException: When the folder has no .m3u.
    """
    found = find_playlist(folder)
    if found is None:
        raise RetroboxException(
            f"{folder.name} has no .m3u playlist: this emulator plays a .dcx "
            "through its playlist (one disc per line)."
        )
    return found


def first_disc(folder: Path) -> Path:
    """The disc to boot a .dcx with: the playlist's first, else the first disc file.

    Raises:
        RetroboxException: When the folder holds no disc.
    """
    if (found := find_playlist(folder)) is not None and (discs := _playlist_discs(found)):
        return discs[0]
    discs = _files(folder, DISC_SUFFIXES)
    if not discs:
        raise RetroboxException(
            f"{folder.name} holds no disc ({', '.join(DISC_SUFFIXES)})."
        )
    return discs[0]


def resolve(rom: Path) -> Path:
    """What an emulator with playlists plays for ``rom``: a .dcx's playlist, else ``rom``."""
    return playlist(rom) if is_dcx(rom) else rom
