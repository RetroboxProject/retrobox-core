"""Mount batocera's ``.wsquashfs`` games (a squashed ``.wine`` folder) without root.

squashfuse mounts the image and fuse-overlayfs puts a writable layer, kept in
the game's saves, on top of it. The files of the merged folder belong to the
user, as Wine requires of its prefix.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from retrobox.configgen.exceptions import RetroboxException
from retrobox.paths import SQUASHFS_DIR

if TYPE_CHECKING:
    from collections.abc import Iterator

_logger = logging.getLogger(__name__)


def _tool(*names: str) -> str:
    for name in names:
        if path := shutil.which(name):
            return path
    raise RetroboxException(f"Install {names[0]} to run .wsquashfs games")


def _mount(command: list[str], image: Path) -> None:
    try:
        subprocess.run(command, check=True)
    except (OSError, subprocess.CalledProcessError) as err:
        raise RetroboxException(f"Unable to mount {image.name}: {err}") from err


def _unmount(mount_point: Path) -> None:
    """Unmount and remove a mount point; a busy one is detached (lazy unmount)."""
    fusermount = _tool("fusermount3", "fusermount")
    for flags in (["-u"], ["-u", "-z"]):
        if subprocess.run([fusermount, *flags, str(mount_point)], check=False).returncode == 0:
            break
    try:
        mount_point.rmdir()
    except OSError:
        _logger.warning("Cannot remove %s", mount_point)


@contextmanager
def mount_wsquashfs(image: Path, saves: Path) -> Iterator[Path]:
    """The writable prefix of a ``.wsquashfs``, named after the image.

    Args:
        image: The squashfs file.
        saves: Where the changes of the game are kept.

    Raises:
        RetroboxException: A tool is missing or a mount failed.
    """
    squashfuse = _tool("squashfuse")
    overlayfs = _tool("fuse-overlayfs")
    lower = SQUASHFS_DIR / "wine" / image.stem
    merged = SQUASHFS_DIR / "wine" / image.name
    upper = saves / "upper"
    work = saves / "work"
    for folder in (lower, merged, upper, work):
        folder.mkdir(parents=True, exist_ok=True)

    _mount([squashfuse, str(image), str(lower)], image)
    try:
        options = (
            f"lowerdir={lower},upperdir={upper},workdir={work},"
            f"squash_to_uid={os.getuid()},squash_to_gid={os.getgid()}"
        )
        _mount([overlayfs, "-o", options, str(merged)], image)
        previous = Path.cwd()
        try:
            yield merged
        finally:
            # the game's folder is inside the mount: leave it first
            os.chdir(previous)
            _unmount(merged)
    finally:
        _unmount(lower)
