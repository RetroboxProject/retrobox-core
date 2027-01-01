"""Read EmulationStation's settings, set a value of its es_settings.cfg, and the
confirm button it uses.

EmulationStation (Linux build) names the face buttons of es_input.cfg by
position: ``a`` is the east button and ``b`` the south one. Its "Switch
confirm & cancel buttons" option (``InvertButtons``) decides which one
confirms: off (the default) the south button confirms and the east one goes
back, as on Xbox controllers; on, the east button confirms, as on Nintendo
controllers. Everything else Retrobox shows (the RetroArch menus, the setup
screen) follows the same choice, so the buttons behave the same everywhere.
"""

from __future__ import annotations

import logging
import os
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr
from pathlib import Path
from typing import Final

from retrobox.paths import ES_SETTINGS_CFG, FRONTEND_MEDIA_DIR, ROMS, SYSCONF_DIR
from retrobox.paths._base import _ini_files

_logger = logging.getLogger(__name__)

# The sessions of retrobox-console-settings, as Retrostation knows them (isRetroboxSession)
_OWN_SESSIONS: Final = ("labwc", "openbox")

_NEW_FILE = '<?xml version="1.0"?>\n<config>\n</config>\n'


def in_own_session() -> bool:
    """Whether this is a session of retrobox-console-settings: Retrobox is the whole interface."""
    return os.environ.get("RETROBOX_SESSION") in _OWN_SESSIONS


def read_es_settings(path: Path) -> dict[str, str]:
    """Every ``<type name="..." value="..."/>`` of es_settings.cfg.

    The file may have no single root element (older EmulationStation), so its
    content is wrapped in one before parsing.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    text = re.sub(r"<\?xml[^>]*\?>", "", text, count=1)
    try:
        root = ET.fromstring(f"<settings>{text}</settings>")
    except ET.ParseError:
        return {}
    return {
        element.get("name", ""): element.get("value", "")
        for element in root.iter()
        if element.get("name") is not None and element.get("value") is not None
    }


def load_es_settings(path: Path = ES_SETTINGS_CFG) -> dict[str, str]:
    """The settings that EmulationStation has: the ones of the user, over the ones
    of the machine (retrostation.cfg and retrostation.cfg.d, in /etc/retrobox),
    which are only for the sessions where it is the whole interface.
    """
    settings: dict[str, str] = {}
    if in_own_session():
        for file in _ini_files(SYSCONF_DIR, name="retrostation.cfg"):
            settings |= read_es_settings(file)
    return settings | read_es_settings(path)


def gamelist_path(system_dir: Path) -> Path:
    """The gamelist.xml of the system whose games are in ``system_dir``.

    RetroStation keeps the ones of the ROMs of Retrobox with their media, unless
    its library is the one compatible with Batocera (``OwnLibrary`` off). Any
    other folder of games has its own inside.
    """
    if (system_dir.parent.resolve() == ROMS.resolve()
            and load_es_settings().get("OwnLibrary") != "false"):
        return FRONTEND_MEDIA_DIR / system_dir.name / "gamelist.xml"
    return system_dir / "gamelist.xml"


def confirm_is_east() -> bool:
    """True when the east button confirms (``InvertButtons`` on), as on Nintendo pads."""
    return load_es_settings().get("InvertButtons", "").strip().lower() == "true"


def write_es_setting(path: Path, kind: str, name: str, value: str) -> bool:
    """Set one value of es_settings.cfg (``<kind name="name" value="value" />``).

    The entry of that name is replaced, or added at the end; the rest of the
    file is kept as it is. EmulationStation must not be running: it rewrites
    the file when it exits.

    Args:
        path: The es_settings.cfg to update (created if missing).
        kind: Its type in the file: ``bool``, ``int`` or ``string``.
        name: The setting.
        value: Its value, as EmulationStation writes it (``true``/``false``...).

    Returns:
        True if the file changed.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = _NEW_FILE
    except OSError as err:
        _logger.warning("Cannot read %s: %s", path, err)
        return False

    line = f"<{kind} name={quoteattr(name)} value={quoteattr(value)} />"
    entry = re.compile(rf"<\w+\s+name=([\"']){re.escape(name)}\1[^>]*/>")
    if entry.search(text):
        content = entry.sub(lambda _match: line, text)
    elif "</config>" in text:
        head, _, tail = text.rpartition("</config>")
        content = f"{head.rstrip(chr(10))}\n\t{line}\n</config>{tail}"
    else:  # older EmulationStation: no single root element, just the settings
        body = text.rstrip("\n")
        content = f"{body}\n{line}\n" if body else f"{line}\n"
    if content == text:
        return False

    temporary = path.with_name(f"{path.name}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(content, encoding="utf-8")
        os.replace(temporary, path)
    except OSError as err:
        _logger.warning("Cannot write %s: %s", path, err)
        temporary.unlink(missing_ok=True)
        return False
    return True
