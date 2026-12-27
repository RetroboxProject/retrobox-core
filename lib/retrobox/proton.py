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
from typing import Final

from retrobox.paths import DATA_DIR

_logger = logging.getLogger(__name__)

# umu downloads (and keeps up to date) the latest release of these
CODENAMES: Final[tuple[str, ...]] = ("GE-Proton", "UMU-Latest")
_AUTO_VALUES: Final = frozenset({"", "auto"})

# the Steam app a Proton build asks for in its toolmanifest.vdf -> umu's folder for it
_RUNTIMES: Final[dict[str, str]] = {
    "1628350": "steamrt3",
    "4183110": "steamrt4",
    "4185400": "steamrt4-arm64",
}


def _data_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def search_dirs() -> list[Path]:
    """The folders that may hold Proton builds, in order of preference."""
    home = Path.home()
    data = _data_home()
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
    GE-Proton (which umu then downloads) when there is none.
    """
    builds = installed()
    if runner not in _AUTO_VALUES:
        if runner in CODENAMES:
            return runner
        if runner in builds:
            return str(builds[runner])
        _logger.warning("Proton build %r is not installed: using AUTO", runner)
    path = newest(builds)
    return str(path) if path else CODENAMES[0]


def local_build(value: str) -> Path | None:
    """The folder of an installed build for a ``PROTONPATH``; None if there is none."""
    if value == "GE-Proton":
        return newest({k: v for k, v in installed().items() if k.startswith(value)})
    folders = (folder / value for folder in search_dirs()) if value in CODENAMES else ()
    return next((path for path in (*folders, Path(value)) if path.is_absolute()
                 and is_proton(path)), None)


def needs_download(value: str) -> bool:
    """Whether umu has to download Proton, or its Steam runtime, for a ``PROTONPATH``."""
    build = local_build(value)
    if build is None:
        return True
    manifest = (build / "toolmanifest.vdf").read_text(encoding="utf-8", errors="replace")
    app = re.search(r'"require_tool_appid"\s+"(\d+)"', manifest)
    runtime = _RUNTIMES.get(app[1]) if app else None
    # umu moves the whole runtime into place once it is unpacked
    return runtime is not None and not (
        _data_home() / "umu" / runtime / "pressure-vessel"
    ).is_dir()


def choices() -> list[str]:
    """What the PROTON VERSION option offers, after AUTO."""
    return [*CODENAMES, *sorted(installed(), key=version_key, reverse=True)]


def main() -> int:
    """Print the choices, one per line."""
    sys.stdout.write("".join(f"{name}\n" for name in choices()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
