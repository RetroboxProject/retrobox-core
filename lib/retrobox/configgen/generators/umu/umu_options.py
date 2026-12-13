"""The options of a Windows game as the environment Proton and GE-Proton read."""

from __future__ import annotations

import logging
import shutil
from typing import TYPE_CHECKING, Final

from retrobox.configgen.utils import vulkan
from retrobox.paths import LOGS

if TYPE_CHECKING:
    from retrobox.configgen.config import SystemConfig

_logger = logging.getLogger(__name__)

# (option, value) -> variables. AUTO (unset) leaves Proton's own default.
_VARIABLES: Final[dict[tuple[str, str], dict[str, str]]] = {
    ("dxvk", "0"): {"PROTON_USE_WINED3D": "1"},
    ("fps_limit", "1"): {"DXVK_CONFIG": "dxgi.maxFrameRate = 60; d3d9.maxFrameRate = 60"},
    ("enable_hidraw", "0"): {"PROTON_DISABLE_HIDRAW": "1"},
    ("dxvk_hud", "1"): {"DXVK_HUD": "1"},
    ("d7vk", "0"): {"PROTON_NO_D7VK": "1"},
    ("ntsync", "0"): {"PROTON_NO_NTSYNC": "1"},
    ("fsr", "1"): {"WINE_FULLSCREEN_FSR": "1"},
    ("fsr", "0"): {"WINE_FULLSCREEN_FSR": "0"},
    ("wayland_driver", "native"): {"PROTON_ENABLE_WAYLAND": "1"},
    ("wayland_driver", "xwayland"): {"PROTON_ENABLE_WAYLAND": "0"},
    ("enable_nvapi", "1"): {"PROTON_FORCE_NVAPI": "1"},
    ("enable_nvapi", "0"): {"PROTON_DISABLE_NVAPI": "1"},
    ("hide_nvidia_gpu", "1"): {"PROTON_HIDE_NVIDIA_GPU": "1"},
    ("allow_xim", "0"): {"PROTON_NO_XIM": "1"},
    ("force_large_adress", "1"): {"PROTON_FORCE_LARGE_ADDRESS_AWARE": "1"},
    ("force_large_adress", "0"): {"PROTON_FORCE_LARGE_ADDRESS_AWARE": "0"},
    ("heap_delay_free", "1"): {"PROTON_HEAP_DELAY_FREE": "1"},
    ("wine_debug", "1"): {"PROTON_LOG": "1", "UMU_LOG": "1"},
}

# Reflex needs NVAPI: these win over enable_nvapi
_REFLEX: Final[dict[str, str]] = {"PROTON_FORCE_NVAPI": "1", "DXVK_NVAPI_VKREFLEX": "1"}


def _lacks_vulkan() -> bool:
    """Whether no GPU here has a Vulkan driver, so DXVK cannot work.

    Without ``vulkaninfo`` there is no way to tell: the options are left as they are.
    """
    if shutil.which("vulkaninfo") is None:
        _logger.warning("vulkaninfo (vulkan-tools) is missing: cannot check for Vulkan")
        return False
    return not vulkan.is_available()


def option_environment(config: SystemConfig) -> dict[str, str]:
    """The variables of the game's options."""
    environment: dict[str, str] = {}
    for option in sorted({name for name, _ in _VARIABLES}):
        value = str(config.get_str(option, "auto"))
        environment.update(_VARIABLES.get((option, value), {}))
    if config.get_bool("enable_vkreflex"):
        environment.pop("PROTON_DISABLE_NVAPI", None)
        environment.update(_REFLEX)
    # whatever DXVK is set to: Direct3D goes through OpenGL (and D7VK is off too)
    if _lacks_vulkan():
        _logger.info("no GPU with Vulkan: using WineD3D")
        environment["PROTON_USE_WINED3D"] = "1"
    if "PROTON_LOG" in environment:
        environment["PROTON_LOG_DIR"] = str(LOGS)
    return environment
