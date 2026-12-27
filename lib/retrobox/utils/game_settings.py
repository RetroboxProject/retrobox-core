"""The options of the games, which are the ones of games.ini.

Each section is what they are for: ``[global]`` for every game, ``[psx]`` for a
system, ``[psx/Game.m3u]`` for a game and ``[psx//games/psx/Demos]`` for a
folder (its whole path). The menus write the file of the user::

    [psx]
    core = swanstation

    [psx/Game (Spain).m3u]
    ratio = 4/3
"""

from __future__ import annotations

import re
from typing import Final

from retrobox.paths import ES_SETTINGS_CFG, GAMES_INI, SYSCONF_DIR
from retrobox.paths._base import _ini_files, _load_layered_ini
from retrobox.utils.es_settings import read_es_settings

GameSettings = dict[str, dict[str, str]]

# What the menus write for "not chosen", and what cancels the option of a lower file
_UNSET: Final = frozenset({"", "auto", "default"})

# How es_settings.cfg names them: psx.core, psx["Game.m3u"].ratio, psx.folder["/games/psx"].ratio
_OLD_NAME: Final = re.compile(
    r'(?P<system>[^.\[]+)(?:(?:\.folder)?\["(?P<game>.+)"\])?\.(?P<option>.+)'
)


def load_game_settings() -> GameSettings:
    """The options that are set, by section.

    /etc/retrobox and ~/.config/retrobox can have a games.ini and a
    games.ini.d. The games.ini of the user is read the last, so nothing is
    over what is chosen in the menus.
    """
    files = _ini_files(SYSCONF_DIR, GAMES_INI.parent, name=GAMES_INI.name)
    files.sort(key=lambda path: path == GAMES_INI)
    parser = _load_layered_ini(files)
    settings = {section: dict(parser.items(section)) for section in parser.sections()}
    if not GAMES_INI.is_file():
        _add_old_settings(settings)
    return {
        section: {name: value for name, value in options.items() if value not in _UNSET}
        for section, options in settings.items()
    }


def _add_old_settings(settings: GameSettings) -> None:
    """The options of es_settings.cfg, where they were until Retrostation moves them."""
    for name, value in read_es_settings(ES_SETTINGS_CFG).items():
        if match := _OLD_NAME.fullmatch(name):
            section = "/".join(filter(None, match.group("system", "game")))
            settings.setdefault(section, {})[match["option"]] = value
