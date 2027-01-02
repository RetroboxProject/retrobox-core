from __future__ import annotations

import logging
import os
import shlex
import stat
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import InitVar, dataclass, field
from typing import TYPE_CHECKING, Any
from pathlib import Path

from retrobox.paths import _SHADERS_DIR, configure_emulator
from retrobox.systems import core_settings, default_emulator, default_options, load_system
from retrobox.utils.es_settings import load_es_settings
from retrobox.utils.game_settings import load_game_settings

from .config import Config, SystemConfig
from .exceptions import MissingEmulator
from .utils import shadersets

if TYPE_CHECKING:
    from argparse import Namespace
    from pathlib import Path


_logger = logging.getLogger(__name__)

def _choose(args: Namespace, rom: Path, system: Mapping[str, Any],
            settings: Mapping[str, str]) -> tuple[str, str]:
    """The emulator and the core of a game: the ones of the command line (what the menu
    chose), else the ones of its options, else the ones of its system."""
    if rom.suffix == ".menu":
        emulator, _, core = rom.stem.partition("_")
        return emulator, core
    emulator, core = default_emulator(system)
    chosen = args.emulator or settings.get("emulator") or emulator
    if chosen != emulator:
        emulator = chosen
        core = next(iter((system.get("emulators") or {}).get(emulator) or {}), "")
    return emulator, args.core or settings.get("core") or core


def _system_config(args: Namespace, rom: Path) -> dict[str, Any]:
    """The options of a game: the default ones, the ones its system has for the core that
    runs it, and the ones of the menu (for all the games, a system, a folder and a game)."""
    # sanitize rule by EmulationStation
    # see FileData::getConfigurationName() on batocera-emulationstation
    gsname = rom.name.replace('=', '').replace('#', '')
    _logger.info('game settings name: %s', gsname)

    sections = load_game_settings()
    settings: dict[str, str] = {}
    for section in ('global', args.system, f'{args.system}/{rom.parent}',
                    f'{args.system}/{gsname}'):
        settings.update(sections.get(section, {}))

    system = load_system(args.system)
    emulator, core = _choose(args, rom, system, settings)
    config: dict[str, Any] = {}
    if rom.suffix != ".menu":
        config.update(default_options())
        # whether the platform has an optical drive (the overlay's disc tray)
        if 'disc_drive' in system:
            config['disc_drive'] = system['disc_drive']
        config.update(core_settings(system, emulator, core).get('options', {}))
    return {**config, **settings, 'emulator': emulator, 'core': core}


def generate_bash_wrapper(
    emu_name: str,
    emu_bin: Path,
    emu_args: list[str],
    unset_vars: list[str] | None = None,
    force_x11: bool = False,
    ) -> str:
    """This function is used to wrap emulator commands to bash scripts.
    Useful when an emulator needs to run on a pure shell context
    to retain environment variables or something else.
    Created as a workaround for running emulators with OpenGL
    and MangoHud (a combo that doesn't work by default on AppImage emulators).
    """

    env_lines = 'export SHARUN_ALLOW_LD_PRELOAD=1\n'
    if force_x11:
        env_lines += "export SDL_VIDEODRIVER=x11\n"
        env_lines += "export GDK_BACKEND=x11\n"
        env_lines += "export WAYLAND_DISPLAY=\n"

    if unset_vars:
        for var in unset_vars:
            env_lines += f'unset {shlex.quote(var)}\n'

    quoted_args = " ".join(shlex.quote(str(a)) for a in emu_args)
    script = f"""#!/usr/bin/env bash
set -uo pipefail
trap 'rm -f -- "$0"' EXIT
{env_lines}
{shlex.quote(str(emu_bin))} {quoted_args}
exit $?
"""
    fd, path = tempfile.mkstemp(prefix=f"{emu_name}_wrapper_", suffix=".sh")
    os.write(fd, script.encode())
    os.close(fd)
    os.chmod(path, stat.S_IRWXU)
    return path

@dataclass(slots=True)
class Emulator:
    args: InitVar[Namespace]
    rom: InitVar[Path]

    name: str = field(init=False)
    config: SystemConfig = field(init=False)
    renderconfig: Config = field(init=False)
    game_info_xml: str = field(init=False)
    __es_game_info: dict[str, str] | None = field(init=False, default=None)

    @property
    def es_game_info(self) -> Mapping[str, str]:
        if self.__es_game_info is not None:
            return self.__es_game_info

        self.__es_game_info = {}
        vals = self.__es_game_info

        try:
            tree = ET.parse(self.game_info_xml)
            root = tree.getroot()
            for child in root:
                for metadata in child:
                    vals[metadata.tag] = metadata.text or ''
        except Exception:
            _logger.debug("An error occurred while reading ES metadata")

        return vals

    def __post_init__(self, args: Namespace, rom: Path, /) -> None:
        self.name = args.system
        self.game_info_xml = args.gameinfoxml

        system_data = _system_config(args, rom)

        if not system_data['emulator'] and not configure_emulator(rom):
            _logger.error('no emulator defined. exiting.')
            raise MissingEmulator

        # "system.language", as a few emulators have an option named "language"
        if language := load_es_settings().get('Language'):
            system_data['system.language'] = language

        if 'use_wheels' not in system_data and args.wheel:
            system_data['use_wheels'] = True
        elif 'use_wheels' in system_data:
            if args.wheel:
                _logger.warning("use_wheels manually set to '%s' to flagged game (auto-detection overridden)", system_data['use_wheels'])
            else:
                _logger.info("use_wheels manually set to '%s' to flagless game", system_data['use_wheels'])

        # network options
        if args.netplaymode is not None:
            system_data['netplay.mode'] = args.netplaymode

        if args.netplaypass is not None:
            system_data['netplay.password'] = args.netplaypass

        if args.netplayip is not None:
            system_data['netplay.server.ip'] = args.netplayip

        if args.netplayport is not None:
            system_data['netplay.server.port'] = args.netplayport

        if args.netplaysession is not None:
            system_data['netplay.server.session'] = args.netplaysession

        # autosave arguments
        if args.state_slot is not None:
            system_data['state_slot'] = args.state_slot

        if args.autosave is not None:
            system_data['autosave'] = args.autosave

        if args.state_filename is not None:
            system_data['state_filename'] = args.state_filename

        self.config = SystemConfig(system_data)

        # base rendering defaults + the game's shader set (AUTO: the default
        # set), see shadersets
        render_data: dict[str, Any] = shadersets.rendering_defaults(
            _SHADERS_DIR, args.system, self.config.get('shaderset', '')
        )

        self.renderconfig = Config(render_data)
