"""The systems of the catalog (see ``catalog_generator.py``), from their definitions."""
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final
import xml.etree.ElementTree as ET

from retrobox.paths import (
    BIN_DIR,
    DATA_DIR,
    RECORDINGS,
    RETROBOX_ROOTDIR,
    SCREENSHOTS,
    SHARE_DIR,
    ROMS,
)
from retrobox.startup.frontend_conf.pcgames_paths import PCGAMES_SYSTEMS, pcgames_roms_dir
from retrobox.systems import default_emulator, load_systems, on_desktop

# bin/retrobox-launch picks the right interpreter (the install's own venv, if
# any) and sets up PYTHONPATH, so the command needs no python of its own.
EMULAUNCHER_COMMAND: Final = BIN_DIR / "retrobox-launch"
DEFAULT_COMMAND = [
    str(EMULAUNCHER_COMMAND),
    "%CONTROLLERSCONFIG%",
    "-system", "%SYSTEM%",
    "-rom", "%ROM%",
    "-gameinfoxml", "%GAMEINFOXML%",
    "-systemname", "%SYSTEMNAME%",
    # the menu knows which one is chosen, and which ones take this game (both are empty
    # for a system without emulators)
    "-emulator", "%EMULATOR%",
    "-core", "%CORE%",
]
# Keys of a system that are not copied as they are: for Retrobox itself, or written apart.
RETROBOX_ONLY_KEYS: Final = frozenset({
    "disc_drive", "bios", "default", "path", "command", "deleted",
    "android", "android_default", "android_extension",
})


def _append_emulators(parent: ET.Element, system: Mapping[str, Any]) -> None:
    """Append the emulators of a system, with their cores."""
    default = default_emulator(system)
    for emulator, cores in (system.get("emulators") or {}).items():
        emulator_node = ET.SubElement(parent, "emulator", name=emulator)
        for core, settings in cores.items():
            core_node = ET.SubElement(emulator_node, "core")
            core_node.text = core
            if (emulator, core) == default:
                core_node.set("default", "true")
            if incompatible := settings.get("incompatible_extensions"):
                core_node.set("incompatible_extensions", " ".join(incompatible))


# The placeholders a system's ``path`` may use. EmulationStation does not
# resolve relative paths (they would follow its working directory), so every
# path is made absolute here.
PATH_PLACEHOLDERS: Final[Mapping[str, Path]] = {
    "data": DATA_DIR,
    "roms": ROMS,
    "screenshots": SCREENSHOTS,
    "recordings": RECORDINGS,
    "share": SHARE_DIR,
    "root": RETROBOX_ROOTDIR,
}


def expand_system_path(text: str) -> Path:
    """A system's ``path`` from its YAML, as the absolute path ES gets.

    ``{data}``, ``{roms}``, ``{screenshots}``, ``{recordings}``, ``{share}``
    and ``{root}`` stand for Retrobox's folders (as retrobox.ini or the
    environment set them), and ``~`` for the home; what is still relative is
    taken from the data folder.

    Raises:
        ValueError: The path names a placeholder that doesn't exist.
    """
    expanded = text
    for name, folder in PATH_PLACEHOLDERS.items():
        expanded = expanded.replace(f"{{{name}}}", str(folder))
    if "{" in expanded and "}" in expanded:
        raise ValueError(f"unknown placeholder in path {text!r} "
                         f"(known: {', '.join(PATH_PLACEHOLDERS)})")
    path = Path(expanded).expanduser()
    return path if path.is_absolute() else DATA_DIR / path


def system_roms_path(sys_name: str, sys_content: Mapping[str, Any]) -> Path:
    """The folder EmulationStation reads a system's games from (its ``path``).

    Args:
        sys_name: The system's name.
        sys_content: The settings of the system, as its YAML has them.

    Returns:
        The PC-games folder of the store systems (where their sync writes), the
        ``path`` of the YAML if it has one (see ``expand_system_path``), else
        ``<roms_dir>/<system>``.
    """
    if sys_name in PCGAMES_SYSTEMS:
        # Must match where the PC-games sync writes ([core] <system>_sync).
        return pcgames_roms_dir(sys_name)
    if path := sys_content.get("path"):
        return expand_system_path(str(path))
    return ROMS / sys_name


def append_system(root: ET.Element, name: str, system: Mapping[str, Any], path: str,
                  command: str = " ".join(DEFAULT_COMMAND)) -> ET.Element:
    """Append the ``<system>`` of a system, and return it.

    Args:
        root: The ``<systemList>``.
        name: The system's name.
        system: Its settings, as ``retrobox.systems`` gives them.
        path: The folder of its games.
        command: What starts them, unless the system has its own.
    """
    node = ET.SubElement(root, "system")
    ET.SubElement(node, "name").text = name
    ET.SubElement(node, "path").text = path
    ET.SubElement(node, "command").text = system.get("command", command)
    for key, value in system.items():
        if key == "emulators":
            _append_emulators(ET.SubElement(node, key), system)
        elif key not in RETROBOX_ONLY_KEYS:
            text = " ".join(value) if isinstance(value, list) else str(value)
            ET.SubElement(node, key).text = text
    return node


def build_systems() -> ET.Element:
    """The ``<systemList>`` of Retrobox.

    Raises:
        FileNotFoundError: If there are no systems.
    """
    systems = load_systems()
    if not systems:
        raise FileNotFoundError("No systems found in any configuration layer")

    root = ET.Element("systemList")
    for name, system in systems.items():
        if on_desktop(system):
            append_system(root, name, system, str(system_roms_path(name, system)))
    return root
