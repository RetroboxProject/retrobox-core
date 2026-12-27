"""The BIOS files that batocera knows, brought up to date each time Retrobox starts.

batocera keeps the BIOS of its systems in ``batocera-systems``, a Python script
of batocera.linux: its list is read, and the script is never run. Retrobox
declares its own (see :mod:`retrobox.bios`), which is the one that says what an
emulator cannot run without; this list only adds to it the files and the dumps
that batocera has learnt of since.

It is kept in the data directory, as batocera has it, so the last one that was
read is there with no network.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import threading
import time
import urllib.request
from collections.abc import Collection
from functools import lru_cache
from typing import Any, Final

from retrobox.paths import DATA_DIR

_logger = logging.getLogger(__name__)

SOURCE_URL: Final = (
    "https://raw.githubusercontent.com/batocera-linux/batocera.linux/master/"
    "package/batocera/core/batocera-scripts/scripts/batocera-systems"
)
_FILE: Final = DATA_DIR / "batocera-bios.json"
_TIMEOUT_S: Final = 30
# When it is tried, in seconds: a console starts before its network does
_WAITS: Final = (0, 15, 60)
# path prefixes of batocera's list that are not for Retrobox's emulators
_NOT_OURS: Final = ("xroar/", "openmsx/", "../saves/", "saves/")
# where Retrobox's emulators read what batocera keeps elsewhere
_OUR_PATHS: Final = {"ps2/": "pcsx2/bios/"}


def read_systems(script: str) -> dict[str, Any]:
    """The ``systems`` dictionary in the text of batocera-systems.

    Raises:
        ValueError, SyntaxError: When there is none.
    """
    start = script.index("{", script.index("systems = {"))
    depth = 0
    for index in range(start, len(script)):
        depth += {"{": 1, "}": -1}.get(script[index], 0)
        if depth == 0:
            return ast.literal_eval(script[start:index + 1])
    raise ValueError("no systems dictionary in batocera-systems")


def download() -> dict[str, Any]:
    """The systems that batocera has now (OSError when it cannot be read)."""
    with urllib.request.urlopen(SOURCE_URL, timeout=_TIMEOUT_S) as response:
        return read_systems(response.read().decode("utf-8"))


def files_of(entry: dict[str, Any], emulators: Collection[str]) -> dict[str, tuple[str, ...]]:
    """The files of one of its systems, relative to the BIOS folder, with their MD5s.

    The ones for an emulator that is not in ``emulators`` are left out. A zip
    counts as one file, without MD5: the MD5 of a set changes from one MAME
    version (or one repack) to another while its content still works.
    """
    files: dict[str, tuple[str, ...]] = {}
    for bios_file in entry["biosFiles"]:
        path = bios_file["file"].removeprefix("bios/")
        if path.startswith(_NOT_OURS) or bios_file.get("emulator", "") not in ("", *emulators):
            continue
        for theirs, ours in _OUR_PATHS.items():
            if path.startswith(theirs):
                path = ours + path.removeprefix(theirs)
        md5 = bios_file.get("md5") or []
        known = () if path.endswith(".zip") else (md5 if isinstance(md5, list) else [md5])
        files[path] = tuple(dict.fromkeys((*files.get(path, ()), *map(str.lower, known))))
    return files


def update() -> bool:
    """Bring the list; what there was stays when it cannot be read."""
    try:
        systems = download()
        for entry in systems.values():  # what is saved can be read
            files_of(entry, ())
        temporary = _FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(systems), encoding="utf-8")
        os.replace(temporary, _FILE)
    except (OSError, ValueError, SyntaxError, AttributeError, LookupError, TypeError) as error:
        _logger.info("The BIOS list of batocera could not be updated: %s", error)
        return False
    _logger.info("The BIOS list of batocera is up to date (%d systems)", len(systems))
    return True


def update_in_background() -> None:
    """update(), without anything waiting for it."""
    def run() -> None:
        for wait in _WAITS:
            time.sleep(wait)
            if update():
                break

    threading.Thread(target=run, name="batocera-bios", daemon=True).start()


@lru_cache(maxsize=1)
def saved_systems() -> dict[str, Any]:
    """The last list that was brought (empty: none yet)."""
    try:
        return json.loads(_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
