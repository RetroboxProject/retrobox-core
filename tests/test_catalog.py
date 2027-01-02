"""The catalog that is published for RetroStation."""

from __future__ import annotations

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from conftest import REPO_ROOT

_SPEC = importlib.util.spec_from_file_location("make_catalog", REPO_ROOT / "dev/make_catalog.py")
assert _SPEC and _SPEC.loader
make_catalog = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(make_catalog)

ROOT = ET.fromstring(make_catalog.build("7"))
SYSTEMS = {system.findtext("name"): system for system in ROOT.iter("system")}
EMULATORS = yaml.safe_load(Path(make_catalog.ANDROID).read_text(encoding="utf-8"))["emulators"]


def test_header() -> None:
    """RetroStation looks at the format and the version before anything else."""
    assert (ROOT.tag, ROOT.get("format"), ROOT.get("version")) == ("systemList", "1", "7")


def test_systems() -> None:
    """The ones of the desktop, of Android and of both; not the ones of Retrobox alone."""
    snes, ngage, ps4 = SYSTEMS["snes"], SYSTEMS["ngage"], SYSTEMS["ps4"]
    assert snes.find("emulators") is not None
    assert (snes.findtext("android") or "").startswith("snes9x_libretro")
    assert ngage.find("emulators") is None and ngage.findtext("android") == "eka2l1"
    assert ps4.find("emulators") is not None and ps4.find("android") is None
    assert SYSTEMS["windows"].findtext("android_extension") == ".desktop"
    assert not {"steam", "apps", "emuconfig"} & set(SYSTEMS)


def test_every_emulator_of_android_can_be_started() -> None:
    """Each one is a core of RetroArch or has an entry, and every entry is used."""
    named = set(" ".join(android.text or "" for android in ROOT.iter("android")).split())
    assert {name for name in named if not name.endswith("_libretro")} == set(EMULATORS)
    commands = [element.text or "" for element in ROOT.iter("command")
                if "android-am" in (element.text or "")]
    assert len(commands) == len(EMULATORS) + 1
    assert all(one.strip().startswith("android-am start ")
               for command in commands for one in command.split(";;"))


def test_the_ones_of_android_have_what_they_need() -> None:
    """A type that RetroStation offers, and the extensions of their games."""
    types = (ROOT.findtext("types") or "").split()
    for name, system in SYSTEMS.items():
        if system.find("android") is not None:
            assert system.findtext("hardware") in types, name
            assert (system.findtext("extension") or "").startswith("."), name
