"""The Proton builds umu-launcher can run Windows games with.

``python3 -m retrobox.proton`` (``bin/retrobox-wine-runners``) lists them one
per line: it fills EmulationStation's PROTON VERSION option, the way
``batocera-wine-runners`` does in batocera.
"""

from __future__ import annotations

import logging
import os
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Final, NamedTuple

from retrobox.paths import DATA_DIR

_logger = logging.getLogger(__name__)


class Codename(NamedTuple):
    """A Proton whose last release is used."""

    repository: str  # of GitHub
    prefix: str  # of the names of its builds


# downloaded, and kept up to date, by retrobox.proton_download
CODENAMES: Final[dict[str, Codename]] = {
    "GE-Proton": Codename("GloriousEggroll/proton-ge-custom", "GE-Proton"),
    "UMU-Latest": Codename("Open-Wine-Components/umu-proton", "UMU-Proton"),
}
_AUTO_VALUES: Final = frozenset({"", "auto"})

# where the 32-bit libraries are: Debian and Ubuntu, Arch, Fedora
LIBRARY_DIRS: Final[tuple[Path, ...]] = (
    Path("/usr/lib/i386-linux-gnu"), Path("/usr/lib32"), Path("/usr/lib"),
)


def data_home() -> Path:
    """The user's data folder, as umu and Steam find it."""
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def search_dirs() -> list[Path]:
    """The folders that may hold Proton builds, in order of preference."""
    home = Path.home()
    data = data_home()
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    steam_roots = (
        data / "Steam",
        home / ".steam" / "root",
        home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
    )
    return [
        DATA_DIR / "wine-runners",
        *(root / "compatibilitytools.d" for root in steam_roots),
        data / "umu" / "compatibilitytools",
        config / "heroic" / "tools" / "proton",
        Path("/usr/share/steam/compatibilitytools.d"),
        # Valve's own Proton, installed as a Steam "game"
        *(root / "steamapps" / "common" for root in steam_roots),
    ]


def is_proton(folder: Path) -> bool:
    """Whether a folder is a Proton build umu can use."""
    return (folder / "proton").is_file() and (folder / "toolmanifest.vdf").is_file()


def version_key(name: str) -> list[tuple[int, int | str]]:
    """Sort key that compares the numbers of a name as numbers."""
    return [(1, int(part)) if part.isdigit() else (0, part.lower())
            for part in re.split(r"(\d+)", name) if part]


def installed(folders: Iterable[Path] | None = None) -> dict[str, Path]:
    """The installed builds, by name; the first folder that has a name wins."""
    found: dict[str, Path] = {}
    for folder in search_dirs() if folders is None else folders:
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.name not in CODENAMES and is_proton(entry):
                found.setdefault(entry.name, entry)
    return found


def newest(builds: dict[str, Path]) -> Path | None:
    """The newest GE-Proton installed, else the newest build of any kind."""
    if not builds:
        return None
    preferred = [name for name in builds if name.startswith("GE-Proton")] or list(builds)
    return builds[max(preferred, key=version_key)]


def resolve(runner: str) -> str:
    """The ``PROTONPATH`` for the value of the PROTON VERSION option.

    A codename stays as it is and an installed build becomes its path. AUTO,
    and a build that is gone, give the newest installed one, or the latest
    GE-Proton (still to be downloaded) when there is none.
    """
    builds = installed()
    if runner not in _AUTO_VALUES:
        if runner in CODENAMES:
            return runner
        if runner in builds:
            return str(builds[runner])
        _logger.warning("Proton build %r is not installed: using AUTO", runner)
    path = newest(builds)
    return str(path) if path else "GE-Proton"


def local_build(value: str) -> Path | None:
    """The folder of an installed build for a ``PROTONPATH``; None if there is none."""
    if value in CODENAMES:
        prefix = CODENAMES[value].prefix
        return newest({k: v for k, v in installed().items() if k.startswith(prefix)})
    path = Path(value)
    return path if path.is_absolute() and is_proton(path) else None


def has_32bit_graphics() -> bool:
    """Whether the system has its graphics driver for 32-bit programs too.

    Steam's runtime takes the drivers from the system. Without that one, the 32-bit
    games only work with Wine's WoW64 mode, which runs them on the 64-bit driver.
    """
    nvidia = Path("/proc/driver/nvidia").exists()
    pattern = "libGLX_nvidia.so.0" if nvidia else "dri/*_dri.so"
    return any(
        _is_32bit(library) for folder in LIBRARY_DIRS for library in folder.glob(pattern)
    )


def _is_32bit(library: Path) -> bool:
    try:
        with library.open("rb") as stream:
            return stream.read(5) == b"\x7fELF\x01"
    except OSError:
        return False


def choices() -> list[str]:
    """What the PROTON VERSION option offers, after AUTO."""
    return [*CODENAMES, *sorted(installed(), key=version_key, reverse=True)]


def main() -> int:
    """Print the choices, one per line."""
    sys.stdout.write("".join(f"{name}\n" for name in choices()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
