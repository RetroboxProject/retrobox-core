"""Which emulators Retrobox can install, and whether a game's emulator is missing.

Only emulators with an installer in ``tools/emulators/`` are handled. Whether
one is installed is decided by the same :class:`EmulatorBinary` its generator
runs, read from the generator's own paths module so the two never drift
apart: an emulator found anywhere (Retrobox's install, an AppImage of the
user, the distribution's package) counts as installed.

Offering the install is the frontend's business, not the launcher's:
EmulationStation asks ``retrobox --emulator-install-info NAME`` (this module's
``main``) before it starts a game, and runs the installer on its own task screen
when the emulator is missing. Updating an installed emulator (L1 and R1 held)
goes the same way, through ``emulator_update``. A game started by anything else
just fails the usual way when its emulator is missing.
"""

from __future__ import annotations

import logging
import sys
from importlib import import_module
from typing import Final, NamedTuple

from retrobox.configgen.utils.emulator_binary import EmulatorBinary
from retrobox.paths import LOGS, RETROBOX_ROOTDIR

_logger = logging.getLogger(__name__)

EXIT_NOTHING_TO_OFFER: Final = 3
"""Status for an emulator that is installed, or that Retrobox cannot install.

Not 1, which is also Python's own when it fails: the frontend remembers this
answer and must not take a failure for it.
"""

# what a reinstall keeps from the installed folder by default (relative to it)
_KEEP_DEFAULT: Final = ("config",)


class Installable(NamedTuple):
    """An emulator Retrobox can install, and how a reinstall treats its folder."""

    installer: str  # tools/emulators/<installer>.sh
    label: str
    module: str  # under retrobox.configgen.generators
    attribute: str  # the EmulatorBinary of the generator, in that module
    # paths inside <emulators>/<folder> whose installed copy survives a
    # reinstall, winning over what the installer ships (user-edited configuration...)
    keep: tuple[str, ...] = _KEEP_DEFAULT


_RETROARCH = Installable("retroarch", "RetroArch", "libretro.libretroPaths", "RETROARCH")
_DOLPHIN = Installable("dolphin-emu", "Dolphin", "dolphin.dolphin_paths", "DOLPHIN")
_EDEN = Installable("eden", "Eden", "eden.edenPaths", "EDEN")
_RYUJINX = Installable("ryujinx", "Ryujinx", "ryujinx.ryujinxPaths", "RYUJINX")

# emulator name (as in the systems' yaml) -> installer
_INSTALLABLE: Final[dict[str, Installable]] = {
    "libretro": _RETROARCH,
    "ares": Installable("ares", "ares", "ares.ares_paths", "ARES"),
    "cemu": Installable("cemu", "Cemu", "cemu.cemuPaths", "CEMU"),
    "dolphin": _DOLPHIN,
    "dolphin-emu": _DOLPHIN,
    "dosbox": Installable("dosbox", "DOSBox", "dosbox.dosbox_paths", "DOSBOX"),
    "eden": _EDEN,
    "eden-emu": _EDEN,
    "flycast": Installable("flycast", "Flycast", "flycast.flycastPaths", "FLYCAST"),
    "mupen64plus": Installable(
        "mupen64plus", "Mupen64Plus", "mupen64plus.mupen64plus_paths", "MUPEN64PLUS"
    ),
    "pcsx2": Installable("pcsx2", "PCSX2", "pcsx2.pcsx2_paths", "PCSX2"),
    "ppsspp": Installable("ppsspp", "PPSSPP", "ppsspp.ppssppPaths", "PPSSPP"),
    "redream": Installable(
        "redream", "Redream", "redream.redream_paths", "REDREAM", keep=("redream.cfg",)
    ),
    "rpcs3": Installable("rpcs3", "RPCS3", "rpcs3.rpcs3Paths", "RPCS3"),
    "ryujinx": _RYUJINX,
    "ryujinx-emu": _RYUJINX,
    "scummvm": Installable("scummvm", "ScummVM", "scummvm.scummvm_paths", "SCUMMVM"),
    "keisho": Installable("keisho", "Keisho", "keisho.keisho_paths", "KEISHO"),
    # EmulationStation's Kodi app (Kodi.kodi) asks for it: the Flatpak
    # on x86_64, a build elsewhere; its data is in ~/.kodi or the Flatpak's, not app/
    "kodi": Installable("kodi", "Kodi", "kodi.kodi_paths", "KODI", keep=()),
    "supermodel": Installable(
        "supermodel3", "Supermodel", "supermodel.supermodel_paths", "SUPERMODEL",
        keep=("Config/Supermodel.ini", "NVRAM", "Saves"),
    ),
    "umu": Installable("umu", "umu-launcher", "umu.umu_paths", "UMU"),
    "vita3k": Installable("vita3k", "Vita3K", "vita3k.vita3k_paths", "VITA3K"),
}


def installable(emulator: str) -> Installable | None:
    """The installer entry of ``emulator`` (as in the systems' yaml), if it has one."""
    return _INSTALLABLE.get(emulator)


def installables() -> list[Installable]:
    """Every emulator Retrobox can install, once each, by installer name."""
    unique = {entry.installer: entry for entry in _INSTALLABLE.values()}
    return [unique[name] for name in sorted(unique)]


def detector_of(entry: Installable) -> EmulatorBinary | None:
    """How the generator of ``entry`` finds its executable (None if it can't be read)."""
    try:
        module = import_module(f"retrobox.configgen.generators.{entry.module}")
        detector = getattr(module, entry.attribute)
    except (ImportError, AttributeError):
        _logger.exception("cannot locate the executable of %s", entry.label)
        return None
    return detector if isinstance(detector, EmulatorBinary) else None


def _installer_available(entry: Installable) -> bool:
    return (RETROBOX_ROOTDIR / "tools" / "emulators" / f"{entry.installer}.sh").is_file()


def _missing(emulator: str) -> Installable | None:
    """The installer of ``emulator`` when it can be installed and is not found anywhere."""
    entry = _INSTALLABLE.get(emulator)
    if entry is None:
        return None
    detector = detector_of(entry)
    if detector is None or detector.find() is not None:
        return None
    if not _installer_available(entry):
        _logger.warning("%s is missing and its installer is not available", entry.label)
        return None
    return entry


def install_info(emulator: str) -> tuple[str, str, str] | None:
    """What the task screen needs to install ``emulator``, when it is missing.

    Returns:
        ``(label, log file, installer name)``, or None when there is nothing to
        offer: the emulator is installed, or Retrobox has no installer for it.
    """
    entry = _missing(emulator)
    if entry is None:
        return None
    return entry.label, str(LOGS / f"emusetup-{entry.installer}.log"), entry.installer


def main(argv: list[str] | None = None) -> int:
    """``python3 -m retrobox.launcher.emulator_setup <emulator>``.

    Prints the label, the log file and the installer name, one per line, and
    returns 0 when the emulator is missing and can be installed. Otherwise
    returns EXIT_NOTHING_TO_OFFER and prints its executable, if it is there (the
    frontend asks again once that file is gone).
    """
    arguments = sys.argv[1:] if argv is None else argv
    if len(arguments) != 1 or arguments[0].startswith("-"):
        print("usage: python3 -m retrobox.launcher.emulator_setup <emulator>", file=sys.stderr)
        return 2
    info = install_info(arguments[0])
    if info is None:
        entry = installable(arguments[0])
        detector = detector_of(entry) if entry else None
        if found := detector.find() if detector else None:
            print(found)
        return EXIT_NOTHING_TO_OFFER
    print("\n".join(info))
    return 0


if __name__ == "__main__":
    sys.exit(main())
