"""Redream (Dreamcast): writes redream.cfg and runs the game."""

# The method and argument names are the Generator interface.
# pylint: disable=invalid-name

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from retrobox.paths import mkdir_if_not_exists

from ... import Command
from ...controller import generate_sdl_game_controller_config
from ...hotkeys import HotkeyAction, Keys
from ...utils import dcx
from ..Generator import Generator
from .redream_paths import _REDREAM_ROMS, REDREAM, REDREAM_CFG, REDREAM_DIR

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from ...controller import Controller, Controllers
    from ...Emulator import Emulator
    from ...hotkeys import Bindings
    from ...input import Input

# EmulationStation input -> Redream button
_BUTTONS: Final = {
    "a": "b",
    "b": "a",
    "x": "y",
    "y": "x",
    "start": "start",
    "select": "menu",
    "pageup": "turbo",
}
_DPAD: Final = ("up", "down", "left", "right")
_HATS: Final = {"up": 0, "down": 1, "left": 2, "right": 3}
# Redream numbers the left stick axes itself
_STICK: Final = {"joystick1left": ("ljoy_left", "ljoy_right", 0),
                 "joystick1up": ("ljoy_up", "ljoy_down", 1)}
_TRIGGERS: Final = {"l2": "ltrig", "r2": "rtrig"}

# Redream reads this one wrong (Nintendo Switch Pro Controller)
_SWITCH_PRO_GUID: Final = "030000007e0500000920000011810000"
_SWITCH_PRO_BINDINGS: Final = (
    "b:joy1,a:joy0,dpad_down:hat1,ljoy_left:-axis0,ljoy_right:+axis0,ljoy_up:-axis1,"
    "ljoy_down:+axis1,ltrig:joy6,dpad_left:hat2,rtrig:joy7,dpad_right:hat3,turbo:joy8,"
    "start:joy9,dpad_up:hat0,y:joy2,x:joy3,"
)
# The keys Redream listens to: F10 quits (written into every profile), Escape
# opens its menu
_EXIT_KEY: Final = "f10"
_MENU_KEY: Final = "KEY_ESC"


def _select_is_hotkey(controller: Controller) -> bool:
    """Whether the controller's hotkey is its Select (no dedicated hotkey button)."""
    select = controller.inputs.get("select")
    hotkey = controller.inputs.get("hotkey")
    return (select is not None and hotkey is not None
            and (select.type, select.id) == (hotkey.type, hotkey.id))


def _bindings(pad_input: Input, skip_menu: bool) -> Iterator[str]:
    """Redream's bindings (``name:source``) for one input of a controller."""
    name, kind, ident = pad_input.name, pad_input.type, pad_input.id
    if kind == "button":
        if name in _BUTTONS and not (skip_menu and name == "select"):
            yield f"{_BUTTONS[name]}:joy{ident}"
        if name in _TRIGGERS:  # triggers that are buttons
            yield f"{_TRIGGERS[name]}:joy{ident}"
        if name in _DPAD:  # a d-pad of buttons
            yield f"dpad_{name}:joy{ident}"
    elif kind == "hat" and name in _HATS:
        yield f"dpad_{name}:hat{_HATS[name]}"
    elif kind == "axis":
        if name in _TRIGGERS:
            yield f"{_TRIGGERS[name]}:+axis{ident}"
        elif name in _STICK:
            negative, positive, axis = _STICK[name]
            yield f"{negative}:-axis{axis}"
            yield f"{positive}:+axis{axis}"


def _profile(controller: Controller) -> str:
    """The ``profile<N>=`` line of a controller.

    Where the hotkey is Select, Select does not open Redream's menu: it would
    open with every hotkey combination (and the overlay's Hotkey+A). The menu
    is then only the overlay's "Emulator menu" entry (see ``hotkey_bindings``).
    """
    head = (f"profile{controller.index}=name:{controller.guid},"
            "type:controller,deadzone:12,crosshair:1,")
    if controller.guid == _SWITCH_PRO_GUID:
        body = _SWITCH_PRO_BINDINGS
    else:
        skip_menu = _select_is_hotkey(controller)
        body = "".join(f"{binding},"
                       for pad_input in controller.inputs.values()
                       for binding in _bindings(pad_input, skip_menu))
    return f"{head}{body}exit:{_EXIT_KEY}"


def _controller_lines(controllers: Controllers) -> Iterator[str]:
    """The port and profile lines of the first four controllers (one profile per GUID)."""
    written: set[str] = set()
    for controller in controllers[:4]:
        yield (f"port{controller.index}=dev:{4 + controller.index},"
               f"desc:{controller.guid},type:controller")
        if controller.guid not in written:
            written.add(controller.guid)
            yield _profile(controller)


class RedreamGenerator(Generator):
    """Redream: a portable emulator configured by its redream.cfg."""

    def resolve_rom(self, system: Emulator, rom: Path) -> Path:
        """A .dcx boots its first disc: Redream has no playlists."""
        return dcx.first_disc(rom) if dcx.is_dcx(rom) else rom

    def generate(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self, system, rom, playersControllers, metadata, guns, wheels, gameResolution
    ):
        mkdir_if_not_exists(REDREAM_DIR)
        config = system.config
        # the library of a .dcx game is its folder: only its discs, to change
        # them from the menu
        gamedir = rom.parent if rom.parent.suffix.lower() == dcx.DCX_SUFFIX else _REDREAM_ROMS
        width, height = gameResolution["width"], gameResolution["height"]
        lines = [
            f"gamedir={gamedir}",
            "mode=exclusive fullscreen",
            "fullmode=exclusive fullscreen",
            *_controller_lines(playersControllers),
            # [video]
            f"width={width}",
            f"height={height}",
            f"fullwidth={width}",
            f"fullheight={height}",
            f"res={config.get('redreamResolution', '2')}",
            f"aspect={config.get('redreamRatio', '4:3')}",
            f"frameskip={config.get('redreamFrameSkip', '0')}",
            f"vsync={config.get('redreamVsync', '0')}",
            f"renderer={config.get('redreamRender', 'hle_perstrip')}",
            # [system]
            f"region={config.get('redreamRegion', 'usa')}",
            f"language={config.get('redreamLanguage', 'english')}",
            f"broadcast={config.get('redreamBroadcast', 'ntsc')}",
            f"cable={config.get('redreamCable', 'vga')}",
        ]
        REDREAM_CFG.write_text("\n".join(lines) + "\n", encoding="utf-8")

        return Command.Command(
            array=[REDREAM.require(), rom],
            env={
                "SDL_GAMECONTROLLERCONFIG": generate_sdl_game_controller_config(playersControllers),
                "SDL_JOYSTICK_HIDAPI": "0",
                "SDL_AUDIODRIVER": "alsa",
            },
        )

    def overlay_menu(self, system: Emulator) -> bool:
        """Redream's menu is the overlay's "Emulator menu" entry."""
        return True

    def hotkey_bindings(self, system: Emulator) -> Bindings:
        """Redream's menu on its Escape key, pressed by the overlay's Menu entry
        (no hotkey combination opens it: it would collide with the overlay's)."""
        return {HotkeyAction.MENU: Keys((_MENU_KEY,))}

    def getInGameRatio(self, config, gameResolution, rom):
        if config.get("redreamRatio") in ("16:9", "stretch"):
            return 16 / 9
        return 4 / 3
