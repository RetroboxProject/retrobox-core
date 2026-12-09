"""Scraper credentials: ``retrobox --credentials``.

ScreenScraper, IGDB and SteamGridDB credentials live in EmulationStation's
es_settings.cfg, which it rewrites when it exits: a value written while it runs
would be lost. So a value set while EmulationStation runs waits in a small file
and goes into es_settings.cfg when it has exited (the launcher does it, see
``apply_pending``), or as EmulationStation is about to start.

Run as ``python3 -m retrobox.credentials``::

    retrobox --credentials list
    retrobox --credentials set NAME [VALUE]   # no VALUE: asked for, not echoed
"""

from __future__ import annotations

import getpass
import json
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from retrobox.paths import ES_EXECUTABLE, ES_SETTINGS_CFG, STATE_DIR
from retrobox.utils.es_settings import read_es_settings, write_es_setting
from retrobox.utils.processes import is_emulationstation_running

_logger = logging.getLogger(__name__)

CREDENTIALS: Final[dict[str, str]] = {
    "screenscraper-user": "ScreenScraperUser",
    "screenscraper-password": "ScreenScraperPass",
    "igdb-client-id": "IGDBClientID",
    "igdb-secret": "IGDBSecret",
    "steamgriddb-key": "SteamGridDBApiKey",
}
"""The credential names of the command line, and the EmulationStation setting of each."""

PENDING_FILE: Final = STATE_DIR / "pending_credentials.json"
"""Values that wait for EmulationStation to exit (the file is private to the user)."""


def _frontend_running() -> bool:
    """Whether EmulationStation is alive (it would overwrite es_settings.cfg on exit)."""
    return is_emulationstation_running(ES_EXECUTABLE)


def _read_pending(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items() if key in CREDENTIALS.values()}


def _write_pending(path: Path, values: Mapping[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(dict(values), file)
    os.replace(temporary, path)


def apply_pending(settings_path: Path = ES_SETTINGS_CFG, pending_path: Path = PENDING_FILE) -> int:
    """Move the waiting values into es_settings.cfg; how many were written.

    EmulationStation must not be running. The values are kept (and ``-1`` is
    returned) when the file cannot be written, to try again at the next start.
    """
    values = _read_pending(pending_path)
    if not values:
        pending_path.unlink(missing_ok=True)
        return 0
    for setting, value in values.items():
        write_es_setting(settings_path, "string", setting, value)
    # write_es_setting says nothing when the value was there already: read it back
    stored = read_es_settings(settings_path)
    if any(stored.get(setting) != value for setting, value in values.items()):
        _logger.warning("Cannot write the scraper credentials into %s", settings_path)
        return -1
    pending_path.unlink(missing_ok=True)
    _logger.info("Scraper credentials set: %s", ", ".join(sorted(values)))
    return len(values)


def set_credential(
    name: str,
    value: str,
    running: bool,
    settings_path: Path = ES_SETTINGS_CFG,
    pending_path: Path = PENDING_FILE,
) -> bool:
    """Set one credential; True when it is already in es_settings.cfg.

    False means it waits for EmulationStation to exit (``running``).
    """
    setting = CREDENTIALS[name]
    waiting = _read_pending(pending_path)
    waiting[setting] = value
    _write_pending(pending_path, waiting)
    if running:
        return False
    return apply_pending(settings_path, pending_path) > 0


def describe(
    settings_path: Path = ES_SETTINGS_CFG, pending_path: Path = PENDING_FILE
) -> list[str]:
    """One line per credential: whether it is set, and whether a new value waits."""
    stored = read_es_settings(settings_path)
    waiting = _read_pending(pending_path)
    lines = []
    for name, setting in CREDENTIALS.items():
        state = "set" if stored.get(setting) else "empty"
        if setting in waiting:
            state += ", new value waits for EmulationStation to exit"
        lines.append(f"{name}: {state}")
    return lines


def _usage() -> str:
    names = ", ".join(CREDENTIALS)
    return (
        "usage: retrobox --credentials list\n"
        "       retrobox --credentials set NAME [VALUE]\n"
        f"NAME is one of: {names}\n"
        "Without VALUE it is asked for (not shown), or read from the input when piped."
    )


def _ask(name: str) -> str:
    if sys.stdin.isatty():
        return getpass.getpass(f"{name}: ")
    return sys.stdin.readline()


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the exit status."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["list"]:
        print("\n".join(describe()))
        return 0
    if len(args) in (2, 3) and args[0] == "set":
        name = args[1]
        if name not in CREDENTIALS:
            print(f"retrobox: unknown credential '{name}'\n{_usage()}", file=sys.stderr)
            return 2
        value = (args[2] if len(args) == 3 else _ask(name)).strip()
        if not value:
            print("retrobox: empty value, nothing changed", file=sys.stderr)
            return 2
        if set_credential(name, value, _frontend_running()):
            print(f"{name} saved")
        else:
            print(f"{name} will be saved when EmulationStation exits")
        return 0
    print(_usage(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
