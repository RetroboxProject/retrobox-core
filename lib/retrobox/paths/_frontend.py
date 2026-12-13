"""retrobox.paths constants for the frontend (EmulationStation).

Covers the binary's location, generated configuration files, and
resource metadata (guns/wheels/gamesdb).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Final

from ._base import CONFIG_DIR, DATA_DIR, RETROBOX_ROOTDIR, RUNTIME_DIR
from ._components import component_root

# FRONTEND_DIR: the (read-only) frontend install: binary, resources and the
# themes installed by theme packages (retrobox-core ships none). It is the
# root of the `emulationstation` component when one is installed from its
# tarball (components/emulationstation), else <install dir>/frontend, where
# the retrostation package puts it.
# FRONTEND_SEED_DIR: retrobox-core's own seed of EmulationStation's home
# (collections...), copied into FRONTEND_HOME; it is not the frontend's.
# FRONTEND_HOME: EmulationStation's writable home (settings, generated
# es_systems.cfg, gamelists, collections), seeded from FRONTEND_DIR. It is
# configuration, so it lives under ~/.config/retrobox.
# THEMES_DIR / MUSIC_DIR: user content, under ~/.local/share/retrobox. The
# themes installed system-wide in FRONTEND_DIR/themes (e.g. by a retrobox theme
# package) are found by EmulationStation itself through `system.themes` in
# emulationstation.ini; nothing is linked.
FRONTEND_DIR: Final = component_root("emulationstation") or RETROBOX_ROOTDIR / "frontend"
FRONTEND_SEED_DIR: Final = RETROBOX_ROOTDIR / "frontend" / ".emulationstation"
FRONTEND_HOME: Final = CONFIG_DIR / "frontend"
THEMES_DIR: Final = DATA_DIR / "themes"
MUSIC_DIR: Final = DATA_DIR / "music"

_USER_ES_DIR: Final = FRONTEND_HOME / ".emulationstation"
# X11 WM_CLASS / Wayland app_id of every Retrobox window (EmulationStation and
# the emulator setup screen); StartupWMClass of retrobox.desktop.
ES_WM_CLASS: Final = "retrobox-emulationstation"
ES_SETTINGS_CFG: Final = _USER_ES_DIR / "es_settings.cfg"
ES_FEATURES_CFG: Final = _USER_ES_DIR / "es_features.cfg"
ES_SYSTEMS_CFG: Final = _USER_ES_DIR / "es_systems.cfg"
ES_FEATURES_TMP: Final = RUNTIME_DIR / "es_features.cfg"
ES_SYSTEMS_TMP: Final = RUNTIME_DIR / "es_systems.cfg"
ES_INPUT_CFG: Final = _USER_ES_DIR / "es_input.cfg"
ES_INI_TMP: Final = RUNTIME_DIR / "emulationstation.ini"
ES_INI_CFG: Final = _USER_ES_DIR / "emulationstation.ini"
# The resolved menu theme, which EmulationStation writes on every game launch
# (retrobox-emulationstation patch 0006) for retrobox-overlay.
ES_MENU_THEME: Final = RUNTIME_DIR / "es-menu-theme.json"
# RetroArch's command pipe (its standard input), driven by the control channel
RETROARCH_COMMANDS: Final = RUNTIME_DIR / "retroarch.cmd"
# The game's control channel (launcher/control.py), for retrobox-overlay
CONTROL_SOCKET: Final = RUNTIME_DIR / "control.sock"
# The game being launched, written by EmulationStation (%GAMEINFOXML%).
ES_GAME_INFO: Final = Path("/tmp/game.xml")
# The retrostation package installs it in FRONTEND_DIR and links it as `retrostation`
# (and `retrobox-emulationstation`, the old name) in the PATH; the PATH name is the fallback when
# it lives elsewhere (e.g. a distro package with another prefix).
ES_EXECUTABLE: Final = (
    FRONTEND_DIR / "emulationstation"
    if (FRONTEND_DIR / "emulationstation").exists()
    else Path(shutil.which("retrobox-emulationstation") or FRONTEND_DIR / "emulationstation")
)

# EmulationStation's and configgen's resources (system)
_ES_RESOURCES_DIR: Final = FRONTEND_DIR / "resources"
ES_WHEELS_METADATA: Final = _ES_RESOURCES_DIR / "wheelgames.xml"
ES_GAMES_METADATA: Final = _ES_RESOURCES_DIR / "gamesdb.xml"
# Where EmulationStation looks for its ":/" resources (e.g. its default font).
ES_RESOURCE_DIRS: Final = (_ES_RESOURCES_DIR, _USER_ES_DIR / "resources")
