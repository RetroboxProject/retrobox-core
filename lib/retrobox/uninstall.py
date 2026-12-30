"""Your side of ``install.sh --uninstall``: the emulators there are, and the folders that go.

install.sh runs it while the program is still there::

    python3 -m retrobox.uninstall emulators
        the installers (tools/emulators/) whose emulator is installed
    python3 -m retrobox.uninstall folders [--settings] [--data]
        removes the state and the cache, and also the settings and the data if asked for

A folder that holds one that stays (ROMs in a folder of their own, for instance) stays too.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path
from typing import Final

from retrobox import paths

# The folder of an emulator is not always named as its installer is.
_EMULATOR_RE: Final = re.compile(r'^EMULATOR="([^"]+)"', re.MULTILINE)


def installed_emulators(installers: Path, emulators: Path) -> list[str]:
    """Names of the installers in ``installers`` whose emulator has a folder in ``emulators``."""
    names = []
    for script in sorted(installers.glob("*.sh")):
        found = _EMULATOR_RE.search(script.read_text(encoding="utf-8"))
        if found and (emulators / found[1]).is_dir():
            names.append(script.stem)
    return names


def _holds(folder: Path, other: Path) -> bool:
    return other.resolve().is_relative_to(folder.resolve())


def _remove(folder: Path, staying: list[Path]) -> None:
    """Remove ``folder``, unless one of the ``staying`` ones is in it."""
    if not folder.exists() and not folder.is_symlink():
        return
    inside = next((other for other in staying if _holds(folder, other)), None)
    if inside is not None:
        print(f"left {folder}: {inside} is in it")
        return
    note = " (the link, not what it points to)" if folder.is_symlink() else ""
    # what is mounted in it is not part of it
    command = ["rm", "-rf", "--one-file-system", "--", str(folder)]
    if subprocess.run(command, check=False).returncode:
        print(f"could not remove all of {folder}")
    else:
        print(f"removed {folder}{note}")


def remove_folders(settings: bool, data: bool) -> None:
    """Remove the state and the cache and, if asked for, the settings and the data."""
    games = [paths.ROMS, paths.SAVES, paths.BIOS]
    going = [paths.STATE_DIR, paths.CACHE]
    staying = [Path.home()]
    (going if settings else staying).append(paths.CONFIG_DIR)
    if data:
        going.append(paths.DATA_DIR)
        # games that are somewhere else are never removed
        staying += [folder for folder in games if not _holds(paths.DATA_DIR, folder)]
    else:
        staying += [paths.DATA_DIR, *games]

    for folder in going:
        _remove(folder, staying)
    if not settings:
        print(f"your settings are still in {paths.CONFIG_DIR}")
    if not data:
        print(f"your data is still in {paths.DATA_DIR}")


def main(argv: list[str] | None = None) -> None:
    """Command line: see the module's documentation."""
    parser = argparse.ArgumentParser(prog="python3 -m retrobox.uninstall")
    parser.add_argument("what", choices=("emulators", "folders"))
    parser.add_argument("--settings", action="store_true")
    parser.add_argument("--data", action="store_true")
    args = parser.parse_args(argv)
    if args.what == "emulators":
        for name in installed_emulators(paths.RETROBOX_ROOTDIR / "tools" / "emulators",
                                        paths.EMULATORS):
            print(name)
    else:
        remove_folders(args.settings, args.data)


if __name__ == "__main__":
    main()
