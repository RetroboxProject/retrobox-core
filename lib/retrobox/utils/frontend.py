"""How EmulationStation is started, wherever it comes from.

It is an ordinary program when retrostation is installed from its package, and
an AppImage in the tarball of all of Retrobox (``components/emulationstation``).
"""

from __future__ import annotations

import os
import shutil
from typing import Final

from retrobox.paths import ES_EXECUTABLE

_APPIMAGE_MAGIC: Final = b"AI\x02"  # at the byte 8
_FUSE_DEVICE: Final = "/dev/fuse"


def is_appimage() -> bool:
    """Whether EmulationStation is an AppImage."""
    try:
        with ES_EXECUTABLE.open("rb") as stream:
            return stream.read(11)[8:] == _APPIMAGE_MAGIC
    except OSError:
        return False


def has_fuse() -> bool:
    """Whether an AppImage can be mounted, which is how it starts."""
    return os.access(_FUSE_DEVICE, os.R_OK | os.W_OK) and any(
        shutil.which(name) for name in ("fusermount3", "fusermount")
    )


def frontend_environment() -> dict[str, str]:
    """The environment for EmulationStation: this process's, and what it needs over it."""
    env = {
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
    if is_appimage() and not has_fuse():
        # it unpacks itself in a temporary folder instead, at every start
        env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    return env
