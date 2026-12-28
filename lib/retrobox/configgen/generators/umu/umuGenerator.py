"""Generator for Windows games: Proton, run through umu-launcher.

The ``windows`` system takes batocera's game formats:

``.exe``        a program, with a prefix of its own
``.pc``         a game folder (``autorun.cmd``), with a prefix of its own
``.wine``       a game installed in a prefix: the folder is the prefix
``.wtgz``       a ``.wine`` folder in a tarball, unpacked on the first run
``.wsquashfs``  a ``.wine`` folder in a squashfs, mounted (see the launcher)

``windows_installers`` runs an installer (``.exe``, ``.msi``, ``.iso``) in a new
``.wine`` prefix of the ``windows`` system.
"""

# the module name follows the <emulator>Generator convention of generators/importer.py
# pylint: disable=invalid-name

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Final

from retrobox import proton, proton_download
from retrobox.configgen import Command
from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.generators.Generator import Generator
from retrobox.configgen.utils.pc_launchers import launcher_environment
from retrobox.launcher import boot_screen
from retrobox.launcher.process import run_step
from retrobox.paths import LOGS

from . import umu_autorun, umu_dxvk, umu_paths
from .umu_options import option_environment

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from retrobox.configgen.controller import Controllers
    from retrobox.configgen.Emulator import Emulator

_logger = logging.getLogger(__name__)

INSTALLERS_SYSTEM: Final = "windows_installers"

EXIT_TIMEOUT: Final = 10.0
"""Seconds a Windows game has to quit after SIGTERM."""

_LOG: Final = LOGS / "windows-setup.log"

_GAME_ID: Final = "retrobox"
"""umu's id of a game without one. Any but umu's own ("default"), with which each window
would have the class of its program: Proton gives all of them ``steam_app_<id>``."""

_SEVEN_ZIP: Final = ("7zz", "7z", "7za")


def _run_step(headline: str, command: Sequence[str]) -> None:
    """Run a slow preparation step, shown on the boot screen.

    Raises:
        RetroboxException: The step failed or was cancelled.
    """
    boot_screen.headline(headline, can_cancel=True)
    run_step(command, _LOG)


def _unpack_wtgz(archive: Path, prefix: Path) -> None:
    """Unpack a ``.wtgz`` into its prefix; a failed unpack leaves nothing."""
    if prefix.exists():
        return
    prefix.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".unpack-", dir=prefix.parent))
    try:
        _run_step("boot.unpack", ["tar", "-xvzf", str(archive), "-C", str(work)])
        work.rename(prefix)
    except OSError as err:
        raise RetroboxException(f"Cannot unpack {archive.name}: {err}") from err
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _drop_broken_links(prefix: Path) -> None:
    """Remove the links to nowhere among the Windows files of a prefix.

    batocera links its DXVK there. Without batocera they are broken, and Proton
    fails when it puts its own DLLs over them.
    """
    for folder, _, files in os.walk(prefix / "drive_c" / "windows"):
        for path in (Path(folder, name) for name in files):
            if path.is_symlink() and not path.exists():
                path.unlink()


def _setup_program(folder: Path) -> Path | None:
    """The ``setup.exe`` at the top of an unpacked disc, whatever its case."""
    return next(
        (path for path in sorted(folder.iterdir()) if path.name.lower() == "setup.exe"), None
    )


def _virtual_desktop(resolution: Mapping[str, int]) -> list[str]:
    """The arguments that run a program inside a Wine desktop of the screen's size."""
    return ["explorer", f"/desktop=Wine,{resolution['width']}x{resolution['height']}"]


class UmuGenerator(Generator):
    """Run a Windows game, or an installer, with umu-run."""

    def __init__(self) -> None:
        self._prefix: Path | None = None
        self._exit_command: list[str] = []

    # the signature is fixed by the Generator interface
    # pylint: disable-next=too-many-arguments,too-many-positional-arguments
    def generate(self, system, rom, playersControllers, metadata, wheels, gameResolution):
        """Return the ``umu-run`` command of the game."""
        umu = str(umu_paths.UMU.require())
        installing = system.name == INSTALLERS_SYSTEM
        prefix = self._prefix_of(system, rom, installing)
        self._prefix = prefix

        _LOG.unlink(missing_ok=True)
        boot_screen.open_screen(f"steam_app_{_GAME_ID}")
        environment = self._environment(system, playersControllers, prefix)
        if rom.suffix.lower() == ".wtgz" and not installing:
            _unpack_wtgz(rom, prefix)
        _drop_broken_links(prefix)
        # Steam's runtime container does not show every disk: add the game's
        environment["PRESSURE_VESSEL_FILESYSTEMS_RW"] = f"{rom.parent}:{prefix}"
        build: umu_dxvk.Build | None = None
        if installing:
            # an installer needs no DXVK, and must run on any machine
            environment["PROTON_USE_WINED3D"] = "1"
        elif system.config.get_str("dxvk", "auto") != "0":
            build = self._select_dxvk(environment)
        self._prepare_proton(umu, prefix, environment)
        if build:
            environment["PROTONPATH"] = str(
                umu_dxvk.shadow(Path(environment["PROTONPATH"]), build)
            )

        arguments, directory, extra = (self._installer if installing else self._game)(rom, prefix)
        environment.update(extra)
        if system.config.get_bool("virtual_desktop"):
            arguments = [*_virtual_desktop(gameResolution), *arguments]

        environment["STEAM_COMPAT_INSTALL_PATH"] = str(directory)
        self._exit_command = [
            "env", f"WINEPREFIX={prefix}",
            f"{environment['PROTONPATH']}/files/bin/wineserver", "-k",
        ]
        boot_screen.game_starts()
        # the launcher starts the command from the current folder
        os.chdir(directory)
        return Command.Command(array=[umu, *arguments], env=environment)

    @staticmethod
    def _environment(system: Emulator, controllers: Controllers, prefix: Path) -> dict:
        """The variables of umu and Proton."""
        return {
            **launcher_environment(system, controllers),
            **option_environment(system.config),
            "PROTONPATH": proton.resolve(str(system.config.get_str("wine-runner", "auto"))),
            "WINEPREFIX": str(prefix),
            "GAMEID": f"umu-{_GAME_ID}",
            "PROTON_USE_WOW64": "0" if proton.has_32bit_graphics() else "1",
        }

    @staticmethod
    def _prefix_of(system: Emulator, rom: Path, installing: bool) -> Path:
        """The Wine prefix of a game."""
        if installing:
            return umu_paths.WINDOWS_ROMS / f"{rom.stem}.wine"
        # a .wsquashfs arrives here already mounted, as a folder
        if rom.is_dir() and rom.suffix.lower() in (".wine", ".wsquashfs"):
            return rom
        return umu_paths.PREFIXES / system.name / rom.name

    @staticmethod
    def _select_dxvk(environment: dict) -> umu_dxvk.Build | None:
        """Check that DXVK works here; the forced build to use, if there is one.

        Raises:
            RetroboxException: No DXVK works on this GPU.
        """
        build, device = umu_dxvk.select(proton.local_build(environment["PROTONPATH"]))
        environment.update(umu_dxvk.environment_for(build, device))
        return build

    @staticmethod
    def _prepare_proton(umu: str, prefix: Path, environment: dict) -> None:
        """Have the prefix made, and Proton and Steam's runtime installed and up to date.

        ``PROTONPATH`` becomes the folder of the build, so that umu downloads
        nothing once the game starts.

        Raises:
            RetroboxException: Something the game needs is missing.
        """
        value = environment["PROTONPATH"]
        # Proton writes it once the prefix is its own: a system.reg may be another Wine's
        made = prefix / "version"
        ready = proton_download.ready(value)
        update = not ready or proton_download.outdated(value)
        if update or not made.exists():
            prefix.mkdir(parents=True, exist_ok=True)
            # not umu's "createprefix": it runs no program, so Proton always ends with an error
            command = [
                "env", *(f"{key}={text}" for key, text in environment.items() if text is not None),
                sys.executable, "-m", "retrobox.proton_download", value, umu, "cmd", "/c", "exit",
            ]
            try:
                _run_step("boot.download" if update else "boot.prepare", command)
            except RetroboxException:
                # an update can wait: the game runs with what is installed
                if not ready or not made.exists():
                    raise
                _logger.warning("Proton was not updated")
        runner = proton.local_build(value)
        if runner is None:
            raise RetroboxException("Proton was not downloaded: see windows-setup.log")
        environment.update(PROTONPATH=str(runner), UMU_RUNTIME_UPDATE="0")

    def _game(self, rom: Path, prefix: Path) -> tuple[list[str], Path, dict[str, str]]:
        """(arguments of umu-run, folder to run from, variables) of a game."""
        if rom.suffix.lower() == ".exe" and rom.is_file():
            return [str(rom)], rom.parent, {}

        folder = rom if rom.suffix.lower() == ".pc" else prefix
        if folder == prefix:
            umu_autorun.create_for_prefix(prefix)
        autorun = umu_autorun.read(folder)
        directory = folder / autorun.directory
        arguments = list(autorun.command)
        if not arguments and folder != prefix:
            found = umu_autorun.game_executables(folder)
            if len(found) == 1:
                directory = folder / found[0].parent
                arguments = [found[0].name]
        if not directory.is_dir():
            raise RetroboxException(f"{umu_autorun.AUTORUN}: no folder '{autorun.directory}'")
        # nothing to run: the file manager, to start the program by hand
        return arguments or ["explorer"], directory, autorun.environment

    @staticmethod
    def _installer(rom: Path, prefix: Path) -> tuple[list[str], Path, dict[str, str]]:
        """(arguments of umu-run, folder to run from, variables) of an installer."""
        suffix = rom.suffix.lower()
        if suffix == ".msi":
            return ["msiexec", "-i", str(rom)], rom.parent, {}
        if suffix != ".iso":
            return [str(rom)], rom.parent, {}

        disc = umu_paths.PREFIXES / "discs" / rom.stem
        done = disc.with_name(f"{disc.name}.unpacked")
        if not done.exists():
            seven_zip = next(filter(None, map(shutil.which, _SEVEN_ZIP)), None)
            if seven_zip is None:
                raise RetroboxException("Install 7-Zip to run .iso installers")
            shutil.rmtree(disc, ignore_errors=True)
            disc.mkdir(parents=True)
            _run_step(
                "boot.unpack",
                ["sh", "-c", '"$1" x -y -o"$2" "$3" && : > "$4"', "sh",
                 seven_zip, str(disc), str(rom), str(done)],
            )
        # the disc stays in D: for the installers (and games) that look for it
        drive = prefix / "dosdevices" / "d:"
        drive.parent.mkdir(parents=True, exist_ok=True)
        drive.unlink(missing_ok=True)
        drive.symlink_to(disc)
        setup = _setup_program(disc)
        return ([str(setup)] if setup else ["explorer", "d:"]), disc, {}

    def writesToRom(self, config):
        """Wine writes into its prefix, which may be the game."""
        return True

    def getInGameRatio(self, config, gameResolution, rom):
        """A PC game fills the screen."""
        return gameResolution["width"] / gameResolution["height"]

    def exit_env(self, system, rom):
        """Every process of the game carries its prefix (Proton uses its pfx/ link)."""
        if self._prefix is None:
            return {}
        prefix = str(self._prefix)
        return {"WINEPREFIX": [prefix, f"{prefix}/", f"{prefix}/pfx", f"{prefix}/pfx/"]}

    def exit_command(self):
        """As in batocera: the wineserver ends every program of the prefix at once."""
        return self._exit_command

    def exit_code_counts(self):
        """As in batocera: Windows programs end with any code, and umu's is 241 once closed."""
        return False

    def exit_timeout(self, config):
        """Wine games take a while to close."""
        return EXIT_TIMEOUT
