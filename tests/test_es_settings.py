"""EmulationStation's settings: the user's, over the defaults of the machine."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import run_python
from retrobox.utils.es_settings import write_es_setting

_LOAD = """
import json
from retrobox.utils.es_settings import confirm_is_east, load_es_settings
print(json.dumps([load_es_settings(), confirm_is_east()]))
"""


def test_defaults_of_the_machine(tmp_path: Path) -> None:
    """retrostation.cfg and its folder, under the user's settings and in the own sessions alone."""
    system = tmp_path / "etc" / "retrobox"
    write_es_setting(system / "retrostation.cfg", "string", "Language", "en_US")
    write_es_setting(system / "retrostation.cfg", "bool", "InvertButtons", "false")
    write_es_setting(system / "retrostation.cfg.d" / "switch.cfg", "bool", "InvertButtons", "true")
    user = tmp_path / "home/.config/retrobox/frontend/.emulationstation/es_settings.cfg"
    write_es_setting(user, "string", "Language", "es_ES")

    def load(session: str) -> list:
        return json.loads(run_python(tmp_path, _LOAD, {"RETROBOX_SESSION": session}).stdout)

    assert load("labwc") == [{"Language": "es_ES", "InvertButtons": "true"}, True]
    assert load("") == [{"Language": "es_ES"}, False]
