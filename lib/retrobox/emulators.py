"""The emulators: what ``emulator_defs/<emulator>.yaml`` says of each one.

They are read as the systems are (see ``definitions.py``). A core that has
options of its own has a file too, ``<emulator>_<core>.yaml``::

    pcsx2:
      features: [cheevos]      # the options of its games, as the menu shows them
      sharedFeatures: [hud]    # (see features_list_generator.py)
      groups: {}
      android:                 # the one of Android, which can be another program
        label: NetherSX2
        command: android-am start -n xyz.aethersx2.android/.EmulationActivity -e bootPath %ROMURI%
      deleted: true            # not offered in any system

How an emulator is started on the desktop is not here, but in its generator.
What is under ``android`` is for RetroStation (see ``dev/make_catalog.py``), where
the files of the user are the same (in ``emulator_defs`` of its data folder). An
emulator that only has that is not for the desktop.

``command`` has the words of "am start", and what stands for the game: %ROM% (its
path), %ROMURI% (a content:// of the frontend, for the emulators that cannot read
the folder), %ROMDOCUMENT% (the same as the picker of Android gives it), %TITLEID%
(the ID of an installed game of PS Vita), %ROMTARGET% (the first line of a file of
ScummVM), %SYSTEM% (the folder of the console) and %CORE%. With "--min-version N" it
is only for the app from that version (its code) on. It can be a list: the first one
whose app is installed is the one that starts. That is only for the builds of
RetroArch and for the activities of one app: any other package is an emulator of its
own, even a fork. When the game is the one of the last time, the options that clear
what the emulator has open are left out, so that it goes on with it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Final

from retrobox.definitions import Definition, load, load_all
from retrobox.paths import SHARE_DIR, layered_dirs

_KIND: Final = "emulator_defs"


def load_emulator(emulator: str, core: str = "") -> Definition:
    """An emulator, or one of its cores: empty if it has no file."""
    return load(_KIND, f"{emulator}_{core}" if core else emulator)


def load_emulators(folders: Iterable[Path] | None = None) -> dict[str, Definition]:
    """Every emulator and core with a file, by its name, without the deleted ones."""
    return {
        name: emulator for name, emulator in load_all(_KIND, folders).items()
        if not emulator.get("deleted")
    }


def deleted_emulators() -> set[str]:
    """The emulators and cores that the user has taken out (none of the shipped ones is)."""
    folders = [folder for folder in layered_dirs(_KIND) if folder.parent != SHARE_DIR]
    return {name for name, emulator in load_all(_KIND, folders).items() if emulator.get("deleted")}


def on_desktop(emulator: Mapping[str, Any]) -> bool:
    """Whether an emulator is for the desktop: not if all that it has is of Android."""
    return set(emulator) != {"android"}
