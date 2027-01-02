"""The systems: what ``systems/<maker>/<system>.yaml`` says of each one.

They are read by ``definitions.py``: the file of a higher layer only needs the
keys that change, and ``null`` takes a key out::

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
emulators are in ``emulator_defs``, as the others. Retrobox does not use it, but
the files of the user are the same there (in ``systems`` of its data folder).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Final

from retrobox.definitions import Definition as System
from retrobox.definitions import load, load_all, merge, read_file
from retrobox.emulators import deleted_emulators
from retrobox.paths import IGNORED_SYSTEMS, layered_dirs

_KIND: Final = "systems"
_DEFAULT_OPTIONS: Final = "defaults.yml"


def load_system(name: str, folders: Iterable[Path] | None = None) -> System:
    """One system, empty if there is none with that name.

    Args:
        name: The system's name.
        folders: Where to look, lowest priority first (None: ``systems`` of every layer).
    """
    return load(_KIND, name, folders)


def load_systems(
    folders: Iterable[Path] | None = None, *, ignored: bool = False
) -> dict[str, System]:
    """Every system by name, without the deleted ones, nor the deleted emulators in them.

    Args:
        folders: Where to look, lowest priority first (None: ``systems`` of every layer).
        ignored: Whether to include the ones of ``[core] ignore_systems``.
    """
    gone = deleted_emulators()
    systems = {
        name: _without(system, gone) for name, system in load_all(_KIND, folders).items()
        if not system.get("deleted") and (ignored or name.lower() not in IGNORED_SYSTEMS)
    }
    return {name: system for name, system in systems.items() if system}


def _without(system: System, gone: set[str]) -> System:
    """A system without the emulators and the cores (``<emulator>_<core>``) that are in ``gone``:
    empty if nothing else plays it."""
    emulators = system.get("emulators")
    if not gone or not emulators:
        return system
    left = {
        emulator: {core: value for core, value in cores.items() if f"{emulator}_{core}" not in gone}
        for emulator, cores in emulators.items() if emulator not in gone
    }
    offered = {emulator: cores for emulator, cores in left.items() if cores}
    return {**system, "emulators": offered} if offered else {}


def on_desktop(system: Mapping[str, Any]) -> bool:
    """Whether a system is for the desktop: not if it only has emulators of Android."""
    return "emulators" in system or "android" not in system


def default_options() -> System:
    """The options that every game has unless something changes them (``defaults.yml``)."""
    options: System = {}
    for folder in layered_dirs("systems"):
        if (path := folder / _DEFAULT_OPTIONS).is_file():
            options = merge(options, read_file(path, "options"))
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
