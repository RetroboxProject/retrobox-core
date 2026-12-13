"""Flycast pauses through its menu key."""

from retrobox.configgen.generators.flycast.flycastGenerator import FlycastGenerator
from retrobox.configgen.hotkeys import HotkeyAction


def test_pause_is_the_menu_key():
    """Tab opens Flycast's menu (the game stops) and closes it again."""
    bindings = FlycastGenerator().hotkey_bindings(None)
    assert bindings[HotkeyAction.PAUSE].codes == ("KEY_TAB",)


def test_the_game_pauses_itself_when_unfocused():
    """Retrobox's patched build pauses on focus loss, so Home does not press the key."""
    assert FlycastGenerator().pauses_when_unfocused(None) is True
