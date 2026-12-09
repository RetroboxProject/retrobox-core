"""Finding and signalling the processes of the running game."""

from __future__ import annotations

import logging
import os
import signal
from collections.abc import Iterable, Mapping, Sequence

_logger = logging.getLogger(__name__)


def environ_of(pid: int) -> dict[bytes, bytes]:
    """Environment of a process; empty when it is gone or belongs to someone else."""
    try:
        with open(f"/proc/{pid}/environ", "rb") as source:
            raw = source.read()
    except OSError:
        return {}
    pairs = (item.partition(b"=") for item in raw.split(b"\0") if item)
    return {name: value for name, _, value in pairs}


def find_env_processes(exit_env: Mapping[str, Sequence[str]]) -> set[int]:
    """Pids of the processes whose environment matches any entry of ``exit_env``."""
    wanted = {
        name.encode(): {value.encode() for value in values}
        for name, values in exit_env.items()
        if values
    }
    if not wanted:
        return set()

    own = os.getpid()
    found: set[int] = set()
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit() or int(entry.name) == own:
            continue
        environ = environ_of(int(entry.name))
        if any(environ.get(name) in values for name, values in wanted.items()):
            found.add(int(entry.name))
    return found


def signal_pids(pids: Iterable[int], sig: signal.Signals) -> set[int]:
    """Send a signal to every pid; return the ones that still existed."""
    reached = set()
    for pid in pids:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            continue
        except PermissionError:
            _logger.warning("not allowed to signal pid %d", pid)
            continue
        reached.add(pid)
    return reached


def group_exists(pgid: int) -> bool:
    """Tell whether a live (not zombie) process is still in the group.

    ``killpg(pgid, 0)`` is not enough: it also succeeds while only zombies
    are left, and those wait for a parent that may take its time.
    """
    return bool(group_pids(pgid))


def group_pids(pgid: int) -> set[int]:
    """Pids of the live (not zombie) processes of a process group."""
    # after the command name in /proc/PID/stat: state ppid pgrp ...
    pids = set()
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/stat", encoding="utf-8") as source:
                stat = source.read()
        except OSError:
            continue
        fields = stat[stat.rfind(")") + 2:].split()
        if len(fields) > 2 and fields[2] == str(pgid) and fields[0] != "Z":
            pids.add(int(entry.name))
    return pids
