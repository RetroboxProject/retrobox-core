"""How EmulationStation is started."""

from __future__ import annotations

import os


def frontend_environment() -> dict[str, str]:
    """The environment for EmulationStation: this process's, and what it needs over it."""
    return {
        **os.environ,
        # SDL2's native Wayland backend instead of XWayland, with x11 as the
        # fallback in case it fails to initialize for any reason
        "SDL_VIDEODRIVER": "wayland,x11",
        # Controllers through the kernel's evdev devices, not SDL's HIDAPI drivers:
        # HIDAPI numbers the buttons of some pads (Switch, DualShock 4, DualSense)
        # its own way, and es_input.cfg (from which every emulator's controls are
        # written) must use the numbering of evdev, which RetroArch's udev driver
        # and the overlay (its menu and its input daemon) read. Everything started
        # from EmulationStation inherits it; the emulators that want HIDAPI (Dolphin,
        # Eden, Ryujinx...) turn it back on in their generator, with their own
        # controller ids.
        "SDL_JOYSTICK_HIDAPI": "0",
    }
