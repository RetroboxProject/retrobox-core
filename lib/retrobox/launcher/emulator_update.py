"""Install an emulator again without risking the working copy.

Run by the frontend's task screen as its command (``python3 -m
retrobox.launcher.emulator_update <emulator>``) when L1 and R1 were held while
a game started. The emulator's own installer runs with
``RETROBOX_EMULATORS_DIR`` pointing at a staging folder
(``<emulators>/.update-<installer>/``), so it builds or downloads the new
version there and never sees the installed one. Only when it succeeds and the
new executable is found in it is the installed folder replaced:

1. user data is carried over from the installed folder into the new one:
   every top-level entry the new install doesn't have (saves, NVRAM...; not
   the AppImages of older layouts), and
   the emulator's ``keep`` paths (``config`` and the like), which win over
   what the installer shipped;
2. the installed folder is renamed aside, the new one moved into its place,
   and the old one deleted. If the move fails, the old folder is put back.

On any failure the staging folder is deleted and the installed emulator is
left exactly as it was. The output goes to the task screen's terminal.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

from retrobox.paths import BIN_DIR, EMULATORS, LOGS

from .emulator_setup import detector_of, installable

if TYPE_CHECKING:
    from collections.abc import Iterable
    from types import FrameType

    from retrobox.configgen.utils.emulator_binary import EmulatorBinary

    from .emulator_setup import Installable

# caches under <emulators>/ that installers reuse between runs: shared with the
# staging folder instead of being downloaded again (vita3k's Qt, ~300 MB)
_SHARED_CACHES: Final = ("_qt6",)

_STAGING_PREFIX: Final = ".update-"

EXIT_NO_INSTALLER: Final = 3
"""``--info`` status for an emulator Retrobox cannot install."""


class _Interrupted(Exception):
    """The screen was closed (SIGTERM/SIGHUP) while the installer ran."""


def _say(message: str) -> None:
    print(f"[retrobox] {message}", flush=True)


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.exists():
        shutil.rmtree(path, ignore_errors=True)


def _copy(source: Path, destination: Path) -> None:
    _remove(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, destination, symlinks=True)
    else:
        shutil.copy2(source, destination, follow_symlinks=False)


def _carry_user_data(installed: Path, staged: Path, keep: Iterable[str]) -> None:
    """Copy the user data of the installed folder into the staged one."""
    if not installed.is_dir():
        return
    kept = set()
    for name in keep:
        source = installed / name
        if source.exists() or source.is_symlink():
            _copy(source, staged / name)
            kept.add(Path(name).parts[0])
    for child in installed.iterdir():
        # an AppImage there is a program of an older layout, not user data
        if child.suffix.lower() == ".appimage":
            continue
        if child.name not in kept and not (staged / child.name).exists():
            _copy(child, staged / child.name)


def _swap(installed: Path, staged: Path) -> None:
    """Put ``staged`` where ``installed`` is, keeping the old one until it worked."""
    backup = installed.with_name(f".{installed.name}.old")
    _remove(backup)
    installed.parent.mkdir(parents=True, exist_ok=True)
    had_installed = installed.exists()
    if had_installed:
        installed.rename(backup)
    try:
        shutil.move(staged, installed)  # a rename when on the same filesystem
    except OSError:
        _remove(installed)
        if had_installed:
            backup.rename(installed)
        raise
    _remove(backup)


def _on_signal(signum: int, _frame: FrameType | None) -> None:
    raise _Interrupted(signum)


def _run_installer(installer: str, staging: Path) -> int:
    for name in _SHARED_CACHES:
        if (EMULATORS / name).is_dir():
            (staging / name).symlink_to(EMULATORS / name)
    environment = {**os.environ, "RETROBOX_EMULATORS_DIR": str(staging)}
    command = [str(BIN_DIR / "retrobox"), "--install-emulator", installer]
    try:
        with subprocess.Popen(command, env=environment) as process:
            try:
                return process.wait()
            except _Interrupted:
                process.terminate()
                process.wait()
                raise
    finally:
        # a cache the installer created this time is kept for the next one
        for name in _SHARED_CACHES:
            created = staging / name
            if created.is_dir() and not created.is_symlink() and not (EMULATORS / name).exists():
                shutil.move(created, EMULATORS / name)


def _resolve(emulator: str) -> tuple[Installable, EmulatorBinary] | None:
    """The entry of ``emulator`` and how its executable is found."""
    entry = installable(emulator)
    detector = detector_of(entry) if entry else None
    if entry is None or detector is None:
        _say(f"'{emulator}' has no installer in Retrobox.")
        return None
    return entry, detector


def update(emulator: str) -> int:
    """Install ``emulator`` again in a staging folder and swap it in on success.

    Returns:
        0 when the new version is in place; 1 otherwise (the installed one is
        untouched).
    """
    resolved = _resolve(emulator)
    if resolved is None:
        return 1
    entry, detector = resolved
    unit = Path(detector.folder)
    installed = EMULATORS / unit
    staging = EMULATORS / f"{_STAGING_PREFIX}{entry.installer}"

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGHUP, _on_signal)
    _remove(staging)  # leftovers of an interrupted attempt
    staging.mkdir(parents=True)
    try:
        _say(f"Installing {entry.label} in {staging}; the installed version is not "
             "touched until the new one works.")
        status = _run_installer(entry.installer, staging)
        if status:
            _say(f"The installer failed (status {status}): {entry.label} was not changed.")
            return 1
        if detector.find_in(staging / unit) is None:
            _say(f"The installer finished but no {entry.label} executable is in "
                 f"{staging / unit}: {entry.label} was not changed.")
            return 1

        # from here on the swap must not be cut halfway
        for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(signum, signal.SIG_IGN)
        _say("Keeping the configuration and data of the installed version...")
        _carry_user_data(installed, staging / unit, entry.keep)
        _say(f"Replacing {installed}...")
        _swap(installed, staging / unit)
    except _Interrupted:
        _say(f"Interrupted: {entry.label} was not changed.")
        return 1
    except OSError as error:
        _say(f"Could not put the new version in place ({error}): {entry.label} was not changed.")
        return 1
    finally:
        _remove(staging)
    _say(f"{entry.label} was installed again.")
    return 0


def info(emulator: str) -> int:
    """Print what the task screen shows for ``emulator``: its name, then its log file.

    Returns:
        0 when Retrobox can install ``emulator`` again; 3 when it has no installer.
    """
    entry = installable(emulator)
    if entry is None or detector_of(entry) is None:
        return EXIT_NO_INSTALLER
    print(entry.label)
    print(LOGS / f"emusetup-{entry.installer}.log")
    return 0


def main(argv: list[str] | None = None) -> int:
    """``python3 -m retrobox.launcher.emulator_update [--info] <emulator>``."""
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) == 2 and arguments[0] == "--info":
        return info(arguments[1])
    if len(arguments) != 1 or arguments[0].startswith("-"):
        print("usage: python3 -m retrobox.launcher.emulator_update [--info] <emulator>",
              file=sys.stderr)
        return 2
    return update(arguments[0])


if __name__ == "__main__":
    sys.exit(main())
