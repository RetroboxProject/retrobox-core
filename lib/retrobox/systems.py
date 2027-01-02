"""The systems: what ``systems/<maker>/<system>.yaml`` says of each one.

This is the only reader of those files. A system is known by the name of its
file, wherever it is in the folder, and the file of a higher layer
(``/etc/retrobox``, then ``~/.config/retrobox``) is merged over the shipped one:
it only needs the keys that change, and ``null`` takes a key out::

    snes:
      default: libretro/snes9x   # what runs its games: emulator/core
      emulators:
        ares: null               # not offered any more
        libretro:
          bsnes:
            incompatible_extensions: [.zip]
            options:             # the options of its games, when it runs them
              bezel: none
      android: [snes9x_libretro]   # who plays it on Android, the default first
      android_default: bsnes_libretro   # the default there, to not say the whole list again
      android_extension: [.sfc]    # its extensions there, when they are not the same
      deleted: true            # the system is not there (without the file it is again as it came)

What is of Android is for RetroStation (see ``dev/make_catalog.py``), and its
emulators are in ``share/android/emulators.yaml``. Retrobox does not use it, but
the files of the user are the same there (in ``systems`` of its data folder).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Final

import yaml

from retrobox.paths import IGNORED_SYSTEMS, layered_dirs

try:
    _Loader = yaml.CSafeLoader
except AttributeError:  # PyYAML built without libyaml
    _Loader = yaml.SafeLoader  # type: ignore[misc]

_logger = logging.getLogger(__name__)

System = dict[str, Any]

_DEFAULT_OPTIONS: Final = "defaults.yml"


def _merge(base: System, over: Mapping[str, Any]) -> System:
    """``base`` with ``over`` on it: the mappings are joined and None takes a key out."""
    merged = dict(base)
    for key, value in over.items():
        if value is None:
            merged.pop(key, None)
        elif isinstance(value, Mapping):
            inner = merged.get(key)
            merged[key] = _merge(inner if isinstance(inner, dict) else {}, value)
        else:
            merged[key] = value
    return merged


def _read(path: Path, key: str) -> System:
    """What a file says under ``key``, its only one (empty, with an error, if it is wrong)."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
    except (OSError, yaml.YAMLError) as error:
        _logger.error("Could not read %s: %s", path, error)
        return {}
    if not isinstance(data, dict) or not isinstance(data.get(key), dict):
        _logger.error("Ignoring %s: it has to be a mapping under '%s'", path, key)
        return {}
    return data[key]


def load_system(name: str, folders: Iterable[Path] | None = None) -> System:
    """One system, empty if there is none with that name.

    Args:
        name: The system's name.
        folders: Where to look, lowest priority first (None: ``systems`` of every layer).
    """
    system: System = {}
    for folder in layered_dirs("systems") if folders is None else folders:
        for path in sorted(folder.rglob(f"{name}.yaml")):
            system = _merge(system, _read(path, name))
    return system


def load_systems(
    folders: Iterable[Path] | None = None, *, ignored: bool = False
) -> dict[str, System]:
    """Every system by name, in the order of the shipped folders, without the deleted ones.

    Args:
        folders: Where to look, lowest priority first (None: ``systems`` of every layer).
        ignored: Whether to include the ones of ``[core] ignore_systems``.
    """
    systems: dict[str, System] = {}
    for folder in layered_dirs("systems") if folders is None else folders:
        for path in sorted(folder.rglob("*.yaml")):
            name = path.stem
            if ignored or name.lower() not in IGNORED_SYSTEMS:
                systems[name] = _merge(systems.get(name, {}), _read(path, name))
    return {
        name: system for name, system in systems.items()
        if system and not system.get("deleted")
    }


def on_desktop(system: Mapping[str, Any]) -> bool:
    """Whether a system is for the desktop: not if it only has emulators of Android."""
    return "emulators" in system or "android" not in system


def default_options() -> System:
    """The options that every game has unless something changes them (``defaults.yml``)."""
    options: System = {}
    for folder in layered_dirs("systems"):
        if (path := folder / _DEFAULT_OPTIONS).is_file():
            options = _merge(options, _read(path, "options"))
    return options


def default_emulator(system: Mapping[str, Any]) -> tuple[str, str]:
    """The emulator and the core of a system, unless another one is chosen."""
    emulators = system.get("emulators") or {}
    emulator, _, core = str(system.get("default") or "").partition("/")
    if core in (emulators.get(emulator) or {}):
        return emulator, core
    # the default was taken out, or there is none: the first one
    return next(((name, next(iter(cores), "")) for name, cores in emulators.items()), ("", ""))


def core_settings(system: Mapping[str, Any], emulator: str, core: str) -> System:
    """What a system says of one of its cores (empty if it is not one of them)."""
    cores = (system.get("emulators") or {}).get(emulator) or {}
    return cores.get(core) or {}
