"""Looking for processes of Retrobox's components."""

from __future__ import annotations

import os
from pathlib import Path


def is_emulationstation_running(es_binary: Path) -> bool:
    """
    Check if an EmulationStation process is already alive (from any
    Retrobox instance) by inspecting /proc directly.

    This avoids relying on a pidfile that could become stale (e.g., after
    a SIGKILL that bypasses teardown()).

    Args:
        es_binary: The Path to the EmulationStation binary to check against.

    Returns:
        True if a matching process is found, False otherwise.
    """
    current_pid = os.getpid()
    try:
        proc_entries = list(Path("/proc").iterdir())
    except (FileNotFoundError, PermissionError):
        return False

    for entry in proc_entries:
        if not entry.name.isdigit():
            continue

        pid = int(entry.name)
        if pid == current_pid:
            continue

        try:
            cmdline = (entry / "cmdline").read_bytes()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue

        if not cmdline:
            continue

        argv0 = cmdline.split(b"\0", 1)[0]
        if Path(argv0.decode(errors="replace")).name == es_binary.name:
            return True

    return False
