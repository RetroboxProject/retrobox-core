"""RetroArch's menu takes the mouse and the touch screen."""

from __future__ import annotations

from retrobox.configgen.generators.libretro import libretroConfig


def test_the_menu_accepts_the_mouse_and_touch() -> None:
    """Both are off in RetroArch unless the configuration turns them on."""
    fixed = libretroConfig._FIXED_RETROARCH_SETTINGS  # pylint: disable=protected-access
    assert fixed["menu_mouse_enable"] == '"true"'
    assert fixed["menu_pointer_enable"] == '"true"'
