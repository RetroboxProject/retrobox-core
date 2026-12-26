"""The power profile a game asks for, only while it runs.

A game with no profile chosen changes nothing: the power of the computer is the
desktop's. One with it is given back as it was found.
"""

from __future__ import annotations

import contextlib
import logging
import shutil
import subprocess
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterator

_logger = logging.getLogger(__name__)

_PROFILES: Final = ("power-saver", "balanced", "performance")
_NVIDIA_POWERD: Final = "nvidia-powerd"
"""NVIDIA's Dynamic Boost daemon: the "performance" of the laptops that have it."""


def _run(*command: str) -> str | None:
    """What the command says; None (and why, in the log) when it fails."""
    try:
        return subprocess.run(
            command,
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            timeout=15,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as err:
        reason = (getattr(err, "stderr", None) or "").strip() or err
        _logger.warning("%s: %s", " ".join(command), reason)
        return None


@contextlib.contextmanager
def _profile(wanted: str) -> Iterator[None]:
    """power-profiles-daemon's profile."""
    previous = _run("powerprofilesctl", "get") if shutil.which("powerprofilesctl") else None
    if previous in (None, "", wanted) or _run("powerprofilesctl", "set", wanted) is None:
        yield
        return
    _logger.info("power profile: %s (it was %s)", wanted, previous)
    try:
        yield
    finally:
        _run("powerprofilesctl", "set", str(previous))


def _nvidia_powerd_is_stopped() -> bool:
    if not shutil.which(_NVIDIA_POWERD) or not shutil.which("systemctl"):
        return False
    command = ("systemctl", "is-active", "--quiet", _NVIDIA_POWERD)
    return subprocess.run(command, check=False).returncode != 0


@contextlib.contextmanager
def _nvidia_powerd() -> Iterator[None]:
    """nvidia-powerd running (system/polkit has the rule that needs no password)."""
    systemctl = ("systemctl", "--no-ask-password")
    if not _nvidia_powerd_is_stopped() or _run(*systemctl, "start", _NVIDIA_POWERD) is None:
        yield
        return
    try:
        yield
    finally:
        _run(*systemctl, "stop", _NVIDIA_POWERD)


@contextlib.contextmanager
def power_profile(wanted: str) -> Iterator[None]:
    """The computer with this power profile; as it is when it is none of them."""
    wanted = wanted.strip().lower()
    if wanted not in _PROFILES:
        yield
        return
    boost = _nvidia_powerd() if wanted == "performance" else contextlib.nullcontext()
    with _profile(wanted), boost:
        yield
