"""The options of the games: games.ini, its layers and the old es_settings.cfg."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import run_python

_LOAD = """
import json
from retrobox.utils.game_settings import load_game_settings
print(json.dumps({name: options for name, options in load_game_settings().items() if options}))
"""

_LAUNCH = """
import json
from argparse import Namespace
from pathlib import Path
from retrobox.configgen.Emulator import Emulator
emulator = Emulator(type("Args", (Namespace,), {"__getattr__": lambda self, name: None})(
    system="psx"), Path("/games/psx/Demos/Half-Life: #1 [!] (España).m3u"))
print(json.dumps({key: value for key, value in emulator.config.items()}))
"""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _config(root: Path) -> Path:
    return root / "home" / ".config" / "retrobox"


def _load(root: Path) -> dict[str, dict[str, str]]:
    return json.loads(run_python(root, _LOAD).stdout)


def test_layers(tmp_path: Path) -> None:
    """What the menus write is over every other file, also to cancel what they say."""
    system = tmp_path / "etc/retrobox"
    _write(system / "games.ini", "[psx]\ncore = a\nratio = a\nsmooth = 1\nbezel = none\n")
    _write(system / "games.ini.d/20-switch.ini", "[psx]\ncore = b\nratio = b\n")
    _write(system / "games.ini.d/readme.txt", "not read")
    _write(_config(tmp_path) / "games.ini.d/mine.ini", "[psx]\nratio = c\nrewind = 1\n")
    _write(_config(tmp_path) / "games.ini", "[psx]\nsmooth = auto\nrewind = 0\n")
    assert _load(tmp_path) == {
        "psx": {"core": "b", "ratio": "c", "bezel": "none", "rewind": "0"}
    }


def test_old_settings_until_there_is_a_file(tmp_path: Path) -> None:
    """es_settings.cfg has them until Retrostation writes the first games.ini."""
    _write(_config(tmp_path) / "frontend/.emulationstation/es_settings.cfg", """<config>
        <string name="Language" value="es_ES" />
        <bool name="global.retroachievements" value="true" />
        <string name="psx.core" value="swanstation" />
        <string name="psx[&quot;A.B [!].m3u&quot;].bezel.tattoo" value="0" />
        <string name="psx.folder[&quot;/games/psx&quot;].ratio" value="4/3" />
    </config>""")
    assert _load(tmp_path) == {
        "global": {"retroachievements": "true"},
        "psx": {"core": "swanstation"},
        "psx/A.B [!].m3u": {"bezel.tattoo": "0"},
        "psx//games/psx": {"ratio": "4/3"},
    }
    _write(_config(tmp_path) / "games.ini", "[psx]\ncore = pcsx_rearmed\n")
    assert _load(tmp_path) == {"psx": {"core": "pcsx_rearmed"}}


def test_the_closest_section_wins(tmp_path: Path) -> None:
    """A game, then its folder, its system and every game."""
    _write(_config(tmp_path) / "games.ini", """
[global]
ratio = global
smooth = global
bezel = global
rewind = global
[psx]
smooth = system
bezel = system
rewind = system
[psx//games/psx/Demos]
bezel = folder
rewind = folder
[psx/Half-Life: 1 [!] (España).m3u]
rewind = game
""")
    config = json.loads(run_python(tmp_path, _LAUNCH).stdout)
    assert [config[name] for name in ("ratio", "smooth", "bezel", "rewind")] == [
        "global", "system", "folder", "game"
    ]
