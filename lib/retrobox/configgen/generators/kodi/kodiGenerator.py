"""Generator for Kodi as an app: the ``.kodi`` entry of the *Apps* system."""

# the module name follows the <emulator>Generator convention of generators/importer.py
# pylint: disable=invalid-name

from __future__ import annotations

from typing import TYPE_CHECKING

from retrobox.configgen import Command
from retrobox.configgen.generators.Generator import Generator

from . import kodi_addons, kodiConfig

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from retrobox.configgen.config import SystemConfig
    from retrobox.configgen.controller import Controllers
    from retrobox.configgen.Emulator import Emulator
    from retrobox.configgen.gun import Guns
    from retrobox.configgen.typedefs import DeviceInfoMapping, Resolution


class KodiGenerator(Generator):
    """Run Kodi like any other app: a game session of its own, started by ``retrobox-launch``."""

    def generate(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        system: Emulator,
        rom: Path,
        playersControllers: Controllers,
        metadata: Mapping[str, str],
        guns: Guns,
        wheels: DeviceInfoMapping,
        gameResolution: Resolution,
    ) -> Command.Command:
        """Write Kodi's controller configuration and enable its add-ons; return what starts it.

        Fails (before anything is written) when no Kodi is installed: EmulationStation
        offers to install it before it launches.
        """
        # raises RetroboxException when no Kodi is installed
        userdata = kodiConfig.kodi_userdata()
        kodiConfig.write_kodi_config(playersControllers, userdata)
        kodi_addons.enable_addons(userdata)
        return Command.Command(array=[str(kodiConfig.KODI_LAUNCHER)], env={})

    def hasInternalMangoHUDCall(self) -> bool:
        """Kodi gets neither the HUD nor a bezel."""
        return True

    def hotkeys_opt_in(self) -> bool:
        """Kodi has its own menus: pad hotkeys are only mapped if the overlay is turned on."""
        return True
