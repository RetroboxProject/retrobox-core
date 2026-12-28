"""Standard hotkeys: the actions, how an emulator performs them, and which combination fires them.

Three pieces, kept apart so that each changes on its own:

* ``HotkeyAction``: the closed list of actions a hotkey can ask for;
* the table (``share/pad2key/hotkeys.yaml``, or the user's copy): which
  controller combination (``pad``) or key chord (``keyboard``) asks for
  which action, the same for every emulator;
* the bindings: how one emulator performs each action. Every generator gets
  ``common_bindings()`` and adds or replaces its own with
  ``Generator.hotkey_bindings()``.

A binding is one of:

* ``Keys``: a key chord the emulator listens to, pressed by the pad mapper's
  virtual keyboard (the overlay's input daemon, ``retrobox-inputd``);
* ``Exec``: a command, run by the pad mapper;
* ``Native``: the emulator reads the combination from the controller itself
  (its generator writes it to the emulator's configuration), so the pad
  mapper must not fire it too;
* ``None``: the emulator cannot do it; the combination is left free.
"""

from __future__ import annotations

import enum
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from retrobox.paths import BIN_DIR, HOTKEYS_TABLE, USER_HOTKEYS_TABLE, layered_file
from retrobox.utils.features_yaml import load_feature_yaml

if TYPE_CHECKING:
    from retrobox.configgen.Emulator import Emulator

_logger = logging.getLogger(__name__)

class HotkeyAction(enum.StrEnum):
    """What a hotkey can ask for.

    ``OVERLAY`` stays for the users' tables that still name it, but no
    emulator binds it: retrobox-overlay's daemon opens the overlay itself
    (a tap on a dedicated hotkey, or Hotkey+A where the hotkey is Select),
    everywhere in Retrobox.

    ``OSK`` opens retrobox-overlay's on-screen keyboard; only emulators whose
    feature file lists ``osk`` bind it, and any game while the controller is
    a mouse in it (see ``osk_enabled``).

    ``HOME`` brings EmulationStation back to the front, on its Home screen
    (``retrobox-home --section home``), and ``NOW_PLAYING`` on the screen of
    the game that runs (``--section now-playing``), for the frontend's Home
    mode; every emulator gets both.
    """

    OVERLAY = "overlay"
    OSK = "osk"
    EXIT = "exit"
    HOME = "home"
    NOW_PLAYING = "now_playing"
    MENU = "menu"
    PAUSE = "pause"
    RESET = "reset"
    SAVE_STATE = "save_state"
    LOAD_STATE = "load_state"
    SLOT_PREV = "slot_prev"
    SLOT_NEXT = "slot_next"
    REWIND = "rewind"
    FAST_FORWARD = "fast_forward"
    SCREENSHOT = "screenshot"
    TRANSLATE = "translate"
    SWAP_SCREENS = "swap_screens"
    NEXT_LAYOUT = "next_layout"
    DISK_NEXT = "disk_next"
    DISK_PREV = "disk_prev"
    DISK_EJECT = "disk_eject"
    TOGGLE_BEZEL = "toggle_bezel"


@dataclass(frozen=True)
class Keys:
    """A key chord (evdev names, e.g. ``("KEY_LEFTSHIFT", "KEY_F3")``)."""

    codes: tuple[str, ...]


@dataclass(frozen=True)
class Exec:
    """A command line (argv, no shell)."""

    argv: tuple[str, ...]


@dataclass(frozen=True)
class Native:
    """The emulator handles the combination itself.

    ``keys`` is the emulator's keyboard shortcut for the same action, when
    it has one: the pad mapper ignores it, the overlay presses it.
    """

    keys: tuple[str, ...] = ()


type Binding = Keys | Exec | Native
type Bindings = Mapping[HotkeyAction, Binding | None]


@dataclass(frozen=True)
class HotkeyEntry:
    """One line of the table: a combination and the action it asks for.

    ``emulators`` keeps the line to those emulators (``libretro`` for
    RetroArch); empty, it is every emulator's.
    """

    action: HotkeyAction
    trigger: tuple[str, ...]
    tap: bool = False
    emulators: tuple[str, ...] = ()

    def applies_to(self, emulator: str | None) -> bool:
        """Whether the line is for ``emulator`` (None: whichever, the line is kept)."""
        return not self.emulators or emulator is None or emulator in self.emulators


# Key names as emulators spell them -> evdev key names
_KEY_ALIASES: dict[str, str] = {
    "shift": "KEY_LEFTSHIFT",
    "ctrl": "KEY_LEFTCTRL",
    "control": "KEY_LEFTCTRL",
    "alt": "KEY_LEFTALT",
    "esc": "KEY_ESC",
    "escape": "KEY_ESC",
    "return": "KEY_ENTER",
    "enter": "KEY_ENTER",
    "space": "KEY_SPACE",
    "tab": "KEY_TAB",
    "backspace": "KEY_BACKSPACE",
    "period": "KEY_DOT",
    "plus": "KEY_EQUAL",
    "minus": "KEY_MINUS",
    "insert": "KEY_INSERT",
}


def evdev_key(name: str) -> str:
    """The evdev name of a key as emulators spell it (``Shift``, ``F5``, ``Escape``, ``O``)."""
    clean = name.strip().strip("`")
    alias = _KEY_ALIASES.get(clean.lower())
    if alias is not None:
        return alias
    if len(clean) >= 2 and clean[0] in "fF" and clean[1:].isdigit():
        return f"KEY_F{int(clean[1:])}"
    if len(clean) == 1 and clean.isalnum():
        return f"KEY_{clean.upper()}"
    raise ValueError(f"unknown key name {name!r}")


def keys_of(names: list[str]) -> Keys:
    """A chord from key names as emulators spell them."""
    return Keys(tuple(evdev_key(name) for name in names))


def common_bindings(
    system: Emulator | None = None, *, as_mouse: bool = False
) -> dict[HotkeyAction, Binding | None]:
    """What every emulator gets: leaving the game, going home or to its screen, screenshots.

    ``system`` and ``as_mouse`` (the controller is a mouse) say whether the
    on-screen keyboard is one of them (see ``osk_enabled``).
    """
    bindings: dict[HotkeyAction, Binding | None] = {
        HotkeyAction.EXIT: Exec((str(BIN_DIR / "retrobox-emukill"),)),
        HotkeyAction.HOME: Exec((str(BIN_DIR / "retrobox-home"), "--section", "home")),
        HotkeyAction.NOW_PLAYING: Exec(
            (str(BIN_DIR / "retrobox-home"), "--section", "now-playing")
        ),
        HotkeyAction.SCREENSHOT: Exec((str(BIN_DIR / "retrobox-screenshot"),)),
    }
    if system is not None and osk_enabled(system, as_mouse=as_mouse):
        bindings[HotkeyAction.OSK] = Exec((OVERLAY_COMMAND, "--osk"))
    return bindings


UNIVERSAL_ACTIONS: frozenset[HotkeyAction] = frozenset(
    {
        HotkeyAction.EXIT,
        HotkeyAction.HOME,
        HotkeyAction.NOW_PLAYING,
        HotkeyAction.SCREENSHOT,
        HotkeyAction.OSK,
    }
)
"""The commands that mean the same everywhere: they take their combination from
a gamepad profile that maps it to something else (an app's Alt+F4, say)."""

OVERLAY_COMMAND = "retrobox-overlay"
"""The overlay's command, found through ``PATH``."""

OSK_FEATURE = "osk"
"""The feature that lists an emulator's feature file as one the on-screen keyboard works with."""

FEATURES_DIR = "emulator_options"
"""Where the feature files are, in each configuration layer: ``<emulator>.yaml``
for an emulator, ``<emulator>_<core>.yaml`` for one of its cores (the files
es_features.cfg is generated from)."""


def _features(name: str) -> list[Any]:
    """The ``features`` of the feature file ``name`` (empty when there is none)."""
    path = layered_file(f"{FEATURES_DIR}/{name}")
    if path is None:
        return []
    try:
        with path.open(encoding="utf-8") as file:
            data = load_feature_yaml(file)
    except (OSError, yaml.YAMLError) as err:
        # best effort: a broken feature file must never prevent the game from starting
        _logger.warning("cannot read the features of %s: %s", path, err)
        return []
    features = data.get("features") if isinstance(data, dict) else None
    return features if isinstance(features, list) else []


def _has_osk_feature(emulator: str, core: str | None) -> bool:
    """Whether the feature file of the emulator, or of its core, lists ``osk``."""
    names = [f"{emulator}.yaml"] + ([f"{emulator}_{core}.yaml"] if core else [])
    return any(OSK_FEATURE in _features(name) for name in names)


def osk_enabled(system: Emulator, *, as_mouse: bool = False) -> bool:
    """Whether the on-screen keyboard may open over this game.

    The emulator's (or its core's) feature file must list ``osk``, unless the
    controller is a mouse in it (``as_mouse``), and the ``osk`` setting
    (global, per system or per game, on by default) must not turn it off;
    published in session.json.
    """
    config = system.config
    works = as_mouse or _has_osk_feature(config.emulator, config.core)
    return works and config.get_bool(OSK_FEATURE, True)


def overlay_enabled(system: Emulator) -> bool:
    """Whether the overlay may open over this game (``overlay``: global, per
    system or per game, on by default); published in session.json."""
    return system.config.get_bool("overlay", True)


def _parse_entry(raw: Any, index: int, source: Path) -> HotkeyEntry | None:
    """Check one table line; None (and a warning) when it is invalid."""
    error = None
    entry = None
    if not isinstance(raw, dict):
        error = "not a mapping"
    else:
        trigger = raw.get("trigger")
        tap = bool(raw.get("tap", False))
        emulators = raw.get("emulators", [])
        if isinstance(trigger, str):
            trigger = [trigger]
        if isinstance(emulators, str):
            emulators = [emulators]
        try:
            action = HotkeyAction(raw.get("action"))
        except ValueError:
            error = f"unknown action {raw.get('action')!r}"
        else:
            if not trigger or not all(isinstance(name, str) for name in trigger):
                error = "'trigger' must be a list of input names"
            elif tap and len(trigger) != 1:
                error = "'tap' needs a single input"
            elif not isinstance(emulators, list) or not all(
                isinstance(name, str) for name in emulators
            ):
                error = "'emulators' must be a list of emulator names"
            else:
                entry = HotkeyEntry(
                    action=action, trigger=tuple(trigger), tap=tap, emulators=tuple(emulators)
                )
    if error is not None:
        _logger.warning("%s, hotkey #%d: %s: ignored", source, index, error)
    return entry


PAD_SECTION = "pad"
KEYBOARD_SECTION = "keyboard"


def _read_table(path: Path, section: str) -> list[HotkeyEntry] | None:
    """The entries of one section of a table file; None when it is missing or unreadable."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, yaml.YAMLError) as err:
        _logger.warning("cannot read the hotkeys table %s: %s", path, err)
        return None
    if not isinstance(data, dict):
        _logger.warning("%s: a mapping is expected", path)
        return None
    if section not in data:
        return None
    if not isinstance(data[section], list):
        _logger.warning("%s: '%s' must be a list", path, section)
        return None
    entries = (_parse_entry(raw, index, path) for index, raw in enumerate(data[section]))
    valid = [entry for entry in entries if entry is not None]
    if section == KEYBOARD_SECTION:
        valid = [entry for entry in valid if _keyboard_trigger_ok(entry, path)]
    return valid


def _keyboard_trigger_ok(entry: HotkeyEntry, source: Path) -> bool:
    """Keyboard triggers are evdev key names (``KEY_LEFTSHIFT``, ``KEY_ESC``...)."""
    if all(name.startswith("KEY_") for name in entry.trigger):
        return True
    _logger.warning("%s: keyboard hotkey %r: evdev key names expected: ignored",
                    source, entry.trigger)
    return False


def load_table(
    section: str = PAD_SECTION,
    user_table: Path = USER_HOTKEYS_TABLE,
    default_table: Path = HOTKEYS_TABLE,
    *,
    emulator: str | None = None,
) -> list[HotkeyEntry]:
    """One section of the hotkeys table (``pad`` or ``keyboard``), with
    ``emulator``'s lines only when it is given (see ``HotkeyEntry``).

    The user's table wins when it has the section (and is readable); the
    shipped one gives the sections it lacks.
    """
    for path in (user_table, default_table):
        entries = _read_table(path, section)
        if entries is not None:
            _logger.debug("hotkeys table, %s: %s", section, path)
            return [entry for entry in entries if entry.applies_to(emulator)]
    return []
