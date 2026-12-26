"""The power profile a game asks for (power-profiles-daemon's), only while it runs.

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
_COMMAND: Final = "powerprofilesctl"


def _ask(*arguments: str) -> str | None:
    """What it says; None (and why, in the log) when it fails."""
    try:
        return subprocess.run(
            (_COMMAND, *arguments),
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            timeout=15,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as err:
        reason = (getattr(err, "stderr", None) or "").strip() or err
        _logger.warning("%s %s: %s", _COMMAND, " ".join(arguments), reason)
        return None


@contextlib.contextmanager
def power_profile(wanted: str) -> Iterator[None]:
    """The computer with this power profile; as it is when it is none of them."""
    wanted = wanted.strip().lower()
    previous = _ask("get") if wanted in _PROFILES and shutil.which(_COMMAND) else None
    if previous in (None, "", wanted) or _ask("set", wanted) is None:
        yield
        return
    _logger.info("power profile: %s (it was %s)", wanted, previous)
    try:
        yield
    finally:
        _ask("set", str(previous))
