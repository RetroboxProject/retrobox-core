"""Games of several discs, kept in one folder.

A folder named ``<game>.dcx`` (Dreamcast), ``<game>.ps2x`` (PlayStation 2),
``<game>.gcx`` (GameCube) or ``<game>.wiix`` (Wii) holds the game's discs and,
usually, an ``.m3u`` playlist of them. EmulationStation lists the folder as one
game (a folder whose name ends in one of the system's extensions is a game).

How the game is started depends on the emulator:

* one with playlists (Flycast, Dolphin, the PCSX2 core) plays the folder's
  playlist (``playlist``), as it plays any ``.m3u``;
* one without them (Redream, standalone PCSX2) boots the first disc
  (``first_disc``) and changes discs from its own menu.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final

from retrobox.configgen.exceptions import RetroboxException

if TYPE_CHECKING:
    from pathlib import Path

PLAYLIST_SUFFIX: Final = ".m3u"
FOLDER_DISCS: Final = {
    ".dcx": (".chd", ".gdi", ".cdi", ".cue"),
    ".ps2x": (".iso", ".chd", ".cso", ".bin", ".img", ".mdf", ".nrg", ".gz", ".dump"),
    ".gcx": (".rvz", ".iso", ".gcm", ".gcz", ".ciso"),
    ".wiix": (".rvz", ".iso", ".wbfs", ".gcz", ".ciso"),
}
"""The disc images each kind of folder may hold, in no particular order."""

_DIGITS: Final = re.compile(r"(\d+)")


def is_disc_folder(rom: Path) -> bool:
    """Whether ``rom`` is a folder of discs (whatever the case of its suffix)."""
    return rom.suffix.lower() in FOLDER_DISCS and rom.is_dir()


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
    """The playlist of a disc folder: ``<game>.m3u`` if there is one, else the first .m3u."""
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
    """The playlist to play a disc folder with.

    Raises:
        RetroboxException: When the folder has no .m3u.
    """
    found = find_playlist(folder)
    if found is None:
        raise RetroboxException(
            f"{folder.name} has no .m3u playlist: this emulator plays a disc folder "
            "through its playlist (one disc per line)."
        )
    return found


def first_disc(folder: Path) -> Path:
    """The disc to boot a disc folder with: the playlist's first, else the first disc file.

    Raises:
        RetroboxException: When the folder holds no disc.
    """
    if (found := find_playlist(folder)) is not None and (discs := _playlist_discs(found)):
        return discs[0]
    suffixes = FOLDER_DISCS[folder.suffix.lower()]
    discs = _files(folder, suffixes)
    if not discs:
        raise RetroboxException(f"{folder.name} holds no disc ({', '.join(suffixes)}).")
    return discs[0]


def resolve(rom: Path, playlists: bool = True) -> Path:
    """What an emulator plays for ``rom``: itself, unless it is a disc folder."""
    if not is_disc_folder(rom):
        return rom
    return playlist(rom) if playlists else first_disc(rom)
