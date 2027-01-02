"""Write the catalog of RetroStation: what it reads where there is no Retrobox.

RetroStation does not read YAML, and on Android there is no Python. So what
``share/systems`` and ``share/emulator_defs`` say is put in one XML file, which
CI publishes in the branch ``catalog`` each time that it changes::

    python3 dev/make_catalog.py catalog.xml

It is the list of systems of EmulationStation (``%ROMS%`` is the folder of the
ROMs), where each system also says who plays it on Android, and then the
emulators of Android. Systems that only make sense inside Retrobox are left out.

The ``version`` is the time of the last commit that changed it: RetroStation
uses the newest one that it has. The ``format`` is in ``catalog_generator.py``:
RetroStation ignores the ones it does not know.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Final

REPO_ROOT: Final = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

# pylint: disable=wrong-import-position  # the ones of this checkout
from retrobox.emulators import load_emulators
from retrobox.startup.frontend_conf.catalog_generator import catalog_text
from retrobox.startup.frontend_conf.system_list_generator import append_system
from retrobox.systems import System, load_systems

SYSTEMS: Final = REPO_ROOT / "share" / "systems"
EMULATORS: Final = REPO_ROOT / "share" / "emulator_defs"
# What a console can be, as RetroStation offers it
TYPES: Final = ("console", "portable", "computer", "arcade")
# What the catalog is made from, for its version
SOURCES: Final = (
    "share/systems", "share/emulator_defs", "dev/make_catalog.py",
    "lib/retrobox/definitions.py", "lib/retrobox/systems.py", "lib/retrobox/emulators.py",
    "lib/retrobox/startup/frontend_conf/catalog_generator.py",
    "lib/retrobox/startup/frontend_conf/system_list_generator.py",
)
RETROBOX_ONLY: Final = frozenset({"steam", "lutris", "heroic"})
RETROBOX_ONLY_FOLDER: Final = "retrobox"
# What starts a game on a desktop without Retrobox's list of systems (its launcher, in the PATH)
COMMAND: Final = (
    "retrobox-launch %CONTROLLERSCONFIG% -system %SYSTEM% -rom %ROM% "
    "-gameinfoxml %GAMEINFOXML% -systemname %SYSTEMNAME% -emulator %EMULATOR% -core %CORE%"
)


def _version() -> str:
    """When what it is made from changed for the last time, in seconds."""
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), "log", "-1", "--format=%ct", "--", *SOURCES],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def shared_systems() -> dict[str, System]:
    """The systems that are not only for Retrobox, by name."""
    folders = [path for path in sorted(SYSTEMS.iterdir())
               if path.is_dir() and path.name != RETROBOX_ONLY_FOLDER]
    systems = load_systems(folders, ignored=True)
    return {name: systems[name] for name in sorted(systems) if name not in RETROBOX_ONLY}


def _command(value: str | list[str]) -> str:
    """A command, or the ones that are tried in order, as RetroStation separates them."""
    return value if isinstance(value, str) else " ;; ".join(value)


def android_emulators() -> dict[str, dict[str, Any]]:
    """What the emulators of Android say of it, by name."""
    emulators = load_emulators([EMULATORS])
    return {name: emulators[name]["android"] for name in emulators if "android" in emulators[name]}


def _append_android(root: ET.Element, emulators: dict[str, dict[str, Any]]) -> None:
    """Append the emulators of Android: the one of libretro is for all its cores."""
    ET.SubElement(root, "types").text = " ".join(TYPES)
    for name, emulator in emulators.items():
        node = ET.SubElement(root, name if name == "libretro" else "emulator")
        if name != "libretro":
            ET.SubElement(node, "name").text = name
            ET.SubElement(node, "label").text = emulator["label"]
        ET.SubElement(node, "command").text = _command(emulator["command"])
        for package, apk in emulator.get("apks", {}).items():
            attributes = {key: value for key, value in apk.items() if key != "url"}
            ET.SubElement(root, "apk", package=package, **attributes).text = apk["url"]


def build(version: str) -> str:
    """The text of the catalog."""
    root = ET.Element("systemList", version=version)
    for name, system in shared_systems().items():
        node = append_system(root, name, system, f"%ROMS%/{name}", COMMAND)
        for key in ("android", "android_extension"):
            if key in system:
                ET.SubElement(node, key).text = " ".join(system[key])
    _append_android(root, android_emulators())
    return catalog_text(root)


def main() -> int:
    """Write the catalog."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("output", type=Path)
    parser.parse_args().output.write_text(build(_version()), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
