"""Base class of the emulator generators."""

# The method and argument names are the interface every generator implements.
# pylint: disable=invalid-name

from __future__ import annotations

from abc import ABCMeta, abstractmethod
from typing import TYPE_CHECKING

from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.utils import disc_folder
from retrobox.launcher.game_state import DEFAULT_EXIT_TIMEOUT

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from ..typedefs import DeviceInfoMapping, Resolution
    from ..Command import Command
    from ..config import SystemConfig
    from ..controller import Controllers
    from ..Emulator import Emulator
    from ..hotkeys import Bindings

# pylint: disable=unused-argument  # the defaults ignore what the overrides use


class Generator(metaclass=ABCMeta):
    """What the launcher needs from the generator of an emulator."""

    plays_playlists = True  # whether the emulator can be given an .m3u

    @abstractmethod
    def generate(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        system: Emulator,
        rom: Path,
        playersControllers: Controllers,
        metadata: Mapping[str, str],
        wheels: DeviceInfoMapping,
        gameResolution: Resolution,
    ) -> Command:
        """Write the emulator configuration and return the command to run it."""

    def check_if_exists(self, what: Path, emuname: str) -> None:
        """Raise a RetroboxException if a path the emulator needs does not exist."""
        if not what.exists():
            raise RetroboxException(f"Path for {emuname} does not exist: {what}")


    def resolve_rom(self, system: Emulator, rom: Path) -> Path:
        """The file the emulator is given for ``rom`` (``generate()`` and the session get it).

        A folder of discs (``.dcx``, ``.ps2x``...) is played through its
        ``.m3u`` playlist, or by its first disc when the emulator has no
        playlists. Raises a RetroboxException when the game cannot be played.
        """
        return disc_folder.resolve(rom, self.plays_playlists)

    def executionDirectory(self, config: SystemConfig, rom: Path) -> Path | None:
        """Return the folder to run the emulator from, or None to keep the current one."""
        return None

    def writesToRom(self, config: SystemConfig) -> bool:
        """Tell whether the emulator writes into the ROM area (DOS, Amiga and Wine do)."""
        return False

    def supportsInternalBezels(self) -> bool:
        """Tell whether the emulator draws its own bezels (MAME, libretro).

        When it does, the one of MangoHud is not displayed.
        """
        return False

    def allows_bezel(self, config: SystemConfig) -> bool:
        """Tell whether a bezel image can be drawn over this emulator.

        Override it when the emulator forces a ratio or a stretch the bezel
        does not fit. Only the bezel image is dropped: ``force_no_bezel`` is
        for the user, to drop everything.
        """
        return True

    def hasInternalMangoHUDCall(self) -> bool:
        """Tell whether the generator handles MangoHud itself (cemu, openmsx).

        The launcher then draws neither the HUD nor the bezel.
        """
        return False

    def getInGameRatio(self, config: SystemConfig, gameResolution: Resolution, rom: Path) -> float:
        """Return the aspect ratio of the game image (generators should override it)."""
        return 4 / 3

    def usesOpenGLDirectPreload(self, config) -> bool:
        """Tell whether MangoHud must be preloaded for an OpenGL emulator."""
        return False

    def exit_env(self, system: Emulator, rom: Path) -> Mapping[str, Sequence[str]]:
        """Environment variables, and their values, that mark the game's processes.

        Only needed when the game is started by a client that may already run
        (Steam, Heroic, Lutris): its processes are then not in the emulator's
        process group, and ``retrobox-emukill`` finds them by environment.
        Called after ``generate()``.
        """
        return {}

    def exit_timeout(self, config: SystemConfig) -> float:
        """Seconds the game has to quit after SIGTERM before it is killed."""
        return DEFAULT_EXIT_TIMEOUT

    def exit_command(self) -> list[str]:
        """A program that ends the game better than a signal; empty when there is none.

        ``retrobox-emukill`` runs it first. Called after ``generate()``.
        """
        return []

    def exit_code_counts(self) -> bool:
        """Whether another exit code than 0 means that the game failed.

        Not where it is whatever the game chooses to end with. What fails before the
        game is an exception of ``generate()`` in any case.
        """
        return True

    def savestates(self, system: Emulator, rom: Path) -> dict[str, object] | None:
        """Where the game's save states are, for the overlay's slot pages.

        None when the emulator's states cannot be handled by slot. Else
        ``dir`` and ``name`` (states are RetroArch's: ``<dir>/<name>.state``
        for slot 0, ``.state<N>`` for the others and ``.state.auto`` for the
        automatic one, -1, with a ``.png`` preview next to each; the overlay
        saves in slots 0 to 9), ``slot`` (the emulator's slot when the game
        starts) and ``autoload`` (whether the emulator loads the automatic
        state on start: the overlay's Quit saves it then). Needs
        ``pipe_commands`` for the slots. Called after ``generate()``.
        """
        return None

    def pipe_commands(self, system: Emulator) -> Mapping[str, str]:
        """Commands the emulator takes on its command pipe (``Command.stdin_fifo``).

        Keyed by hotkey action (``HotkeyAction`` values) and, for save state
        slots, ``slot_load`` (with ``{slot}``), ``slot_plus`` and
        ``slot_minus``; ``status`` asks whether the game is paused (answered
        ``<command> PAUSED|PLAYING ...`` on standard output). The control
        channel (launcher/control.py) prefers these to key chords.
        """
        return {}

    def pauses_when_unfocused(self, system: Emulator) -> bool:
        """Tell whether the emulator pauses itself when its window loses the focus.

        True for the ones whose generator turns that option on: the launcher then
        does not pause them to go Home, which would take their own pause back.
        """
        return False

    def overlay_menu(self, system: Emulator) -> bool:
        """Tell whether the overlay offers the emulator's own menu.

        RetroArch does through its command pipe (``pipe_commands``). An
        emulator without one says True when its ``hotkey_bindings()`` bind
        ``HotkeyAction.MENU`` to a key chord: the control channel presses it.
        """
        return False

    def hotkeys_opt_in(self) -> bool:
        """Tell whether the pad hotkeys are only mapped when the overlay is turned on.

        False (the default): every game gets them. A plain app (the *Linux
        apps* system) says True: it gets none, nor the overlay, until the
        user turns the overlay on for it.
        """
        return False

    def hotkey_bindings(self, system: Emulator) -> Bindings:
        """How the emulator performs the standard hotkey actions.

        Added to (or replacing) ``hotkeys.common_bindings()``: leaving the
        game and screenshots work everywhere without this. Map
        an action to ``None`` to leave its combination free, to ``Native``
        when the generator writes the combination into the emulator's own
        configuration.
        """
        return {}
