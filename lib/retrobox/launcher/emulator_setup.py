"""Offer to install the emulator of a game when it is missing, or again on request.

Only emulators with an installer in ``tools/emulators/`` are handled. Whether
one is installed is decided by the same :class:`EmulatorBinary` its generator
runs, read from the generator's own paths module so the two never drift
apart: an emulator found anywhere (Retrobox's install, an AppImage of the
user, the distribution's package) is not offered again. The screen itself is
the frontend's task screen (``emulationstation --task``), a process of its own:
the launcher just waits for its verdict. Without the frontend nothing is
offered or installed (the emulators are then installed and updated by hand,
``retrobox --install-emulator``) and the game is launched anyway.

Updating an installed emulator (L1 and R1 held as the game starts) is not part of
the launch: EmulationStation sees the chord and runs ``emulator_update`` on its
own task screen instead of launching anything.
"""

from __future__ import annotations

import logging
from importlib import import_module
from typing import Final, NamedTuple

from retrobox.configgen.utils.emulator_binary import EmulatorBinary
from retrobox.paths import BIN_DIR, LOGS, RETROBOX_ROOTDIR
from retrobox.utils.task_screen import EXIT_DECLINED, EXIT_FAILED, run_task

_logger = logging.getLogger(__name__)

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
    "keisho": Installable("keisho", "Keisho", "keisho.keisho_paths", "KEISHO"),
    # EmulationStation's Kodi entry (retrobox-kodi-launch asks for it): the Flatpak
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


def ensure_emulator(emulator: str) -> bool:
    """Offer to install ``emulator`` if it is missing.

    Args:
        emulator: The emulator of the game (``system.config.emulator``).

    Returns:
        False when the game must not be launched (the user said no, or the
        installation failed and the user has seen why); True otherwise,
        including when no screen could be shown (no frontend installed): the
        launch then goes on and fails the usual way.
    """
    entry = _missing(emulator)
    if entry is None:
        return True
    _logger.info("%s is not installed: offering to install it", entry.label)

    status = run_task(
        entry.label,
        LOGS / f"emusetup-{entry.installer}.log",
        [str(BIN_DIR / "retrobox"), "--install-emulator", entry.installer],
    )
    _logger.info("emulator setup screen exited with status %s", status)
    # installed, or no screen at all (any other status): go on with the launch
    return status not in (EXIT_DECLINED, EXIT_FAILED)
