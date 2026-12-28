"""The hotkeys' feature lookups against the shipped feature files."""

from pathlib import Path
from types import SimpleNamespace

from retrobox.configgen.config import SystemConfig
from retrobox.configgen.hotkeys import (
    PAD_SECTION,
    UNIVERSAL_ACTIONS,
    Exec,
    HotkeyAction,
    _has_osk_feature,
    common_bindings,
    load_table,
    osk_enabled,
)


def test_the_browsers_have_the_osk() -> None:
    """Chrome and Firefox list ``osk`` in their feature files."""
    assert _has_osk_feature("chrome", "chrome")
    assert _has_osk_feature("firefox", None)


def test_other_emulators_do_not() -> None:
    """An emulator (or core) whose feature file lacks it, or that has none, has no osk."""
    assert not _has_osk_feature("libretro", "snes9x")
    assert not _has_osk_feature("no-such-emulator", None)


def test_any_game_has_the_osk_while_it_is_a_mouses() -> None:
    """Unless the option turns it off."""
    def enabled(**options: str) -> bool:
        config = SystemConfig({"emulator": "libretro", "core": "snes9x", **options})
        return osk_enabled(SimpleNamespace(config=config), as_mouse=True)  # type: ignore[arg-type]

    assert enabled()
    assert not enabled(osk="0")


def test_a_line_can_be_kept_to_some_emulators(tmp_path: Path) -> None:
    """``emulators`` keeps a line to those emulators (one name may stand alone);
    without it, it is everyone's; a line with a bad one is dropped."""
    table = tmp_path / "hotkeys.yaml"
    table.write_text(
        "pad:\n"
        "  - {action: exit, trigger: [hotkey, start]}\n"
        "  - {action: menu, trigger: [hotkey, b], emulators: [libretro]}\n"
        "  - {action: pause, trigger: [hotkey, a], emulators: libretro}\n"
        "  - {action: reset, trigger: [hotkey, y], emulators: 3}\n",
        encoding="utf-8",
    )
    missing = tmp_path / "missing.yaml"

    def actions(emulator: str | None) -> list[str]:
        entries = load_table(PAD_SECTION, missing, table, emulator=emulator)
        return [entry.action.value for entry in entries]

    assert actions("libretro") == ["exit", "menu", "pause"]
    assert actions("pcsx2") == ["exit"]
    assert actions(None) == ["exit", "menu", "pause"]


def test_hotkeys_a_and_b_go_to_the_frontend_and_no_emulator_menu_has_a_combination() -> None:
    """Hotkey+A brings EmulationStation back on its Home screen and Hotkey+B on the game's,
    for every emulator; the menus of RetroArch and Redream open from the overlay, so the
    table has no line for them. Hotkey+X is no longer a screenshot."""
    table = load_table()
    for action, button in ((HotkeyAction.HOME, "a"), (HotkeyAction.NOW_PLAYING, "b")):
        found = [entry for entry in table if entry.action is action]
        assert [(entry.trigger, entry.emulators) for entry in found] == [(("hotkey", button), ())]
    assert not [entry for entry in table if entry.trigger == ("hotkey", "x")]
    for emulator in ("libretro", "redream", None):
        assert not [entry for entry in load_table(emulator=emulator)
                    if entry.action is HotkeyAction.MENU]


def test_every_emulator_can_go_home() -> None:
    """The binding is common: ``retrobox-home``, and a gamepad profile cannot take it over."""
    for action, section in ((HotkeyAction.HOME, "home"), (HotkeyAction.NOW_PLAYING, "now-playing")):
        binding = common_bindings()[action]
        assert isinstance(binding, Exec)
        assert binding.argv[0].endswith("retrobox-home")
        assert binding.argv[1:] == ("--section", section)
        assert action in UNIVERSAL_ACTIONS
