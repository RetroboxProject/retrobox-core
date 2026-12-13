"""Which DXVK a Windows game runs with, and forcing one over Proton's.

``share/dxvk`` of Retrobox takes builds laid out like batocera's
``system/wine/dxvk``, one folder per build (or a single one at the top)::

    share/dxvk/1.10.3/x32/*.dll
    share/dxvk/1.10.3/x64/*.dll
    share/dxvk/1.10.3/vulkan      (optional: the Vulkan it needs, "1.1")

Proton copies its own DXVK into the prefix on every launch, so a forced build
cannot just be put there: the game runs with a "shadow" of the Proton folder,
made of links to it except for the replaced DLLs.
"""

from __future__ import annotations

import logging
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from retrobox import proton
from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.utils import vulkan
from retrobox.paths import DATA_DIR, RETROBOX_ROOTDIR

_logger = logging.getLogger(__name__)

DXVK_DIR: Final = RETROBOX_ROOTDIR / "share" / "dxvk"
SHADOWS: Final = DATA_DIR / "proton-dxvk"

Version = tuple[int, int]

# DXVK 2 and later need Vulkan 1.3; the 1.x series (and DXVK-Sarek) 1.1
_MODERN: Final[Version] = (1, 3)
_LEGACY: Final[Version] = (1, 1)

_ARCHES: Final = {"x64": "x86_64-windows", "x32": "i386-windows"}
_REQUIRED: Final = ("d3d9", "d3d10core", "d3d11", "dxgi")
# the folders of a Proton build (under files/lib/wine) whose DLLs can be replaced
_COMPONENTS: Final = ("dxvk", "vkd3d-proton", "d7vk", "nvapi")


@dataclass(frozen=True)
class Build:
    """A DXVK of ``share/dxvk``."""

    path: Path
    requires: Version

    def has(self, arch: str, dll: str) -> bool:
        """Whether it brings ``<arch>/<dll>.dll``."""
        return (self.path / arch / f"{dll}.dll").is_file()


def parse_version(text: str) -> Version | None:
    """The first ``major.minor`` of a text."""
    match = re.search(r"(\d+)\.(\d+)", text)
    return (int(match[1]), int(match[2])) if match else None


def _requirement(path: Path) -> Version:
    """The Vulkan a build needs: its ``vulkan`` file, else told by its name."""
    declared = path / "vulkan"
    if declared.is_file():
        if version := parse_version(declared.read_text(encoding="utf-8", errors="replace")):
            return version
        _logger.warning("%s: not a version", declared)
    name = parse_version(path.name)
    return _MODERN if name and name[0] >= 2 and "sarek" not in path.name.lower() else _LEGACY


def forced_builds() -> list[Build]:
    """The usable builds of ``share/dxvk``, newest first."""
    if not DXVK_DIR.is_dir():
        return []
    folders = [DXVK_DIR, *(path for path in DXVK_DIR.iterdir() if path.is_dir())]
    found: list[Build] = []
    for folder in folders:
        if not any((folder / arch).is_dir() for arch in _ARCHES):
            continue
        build = Build(folder, _requirement(folder))
        # a half build would be mixed with Proton's DLLs, which does not work
        if all(build.has(arch, dll) for arch in _ARCHES for dll in _REQUIRED):
            found.append(build)
        else:
            _logger.warning("%s: ignored, x32 and x64 need %s", folder, ", ".join(_REQUIRED))
    return sorted(found, key=lambda build: proton.version_key(build.path.name), reverse=True)


def bundled_requirement(runner: Path | None) -> Version:
    """The Vulkan the DXVK of a Proton build needs (unknown: a modern one)."""
    if runner is None:
        return _MODERN
    try:
        text = (runner / "files" / "lib" / "wine" / "dxvk" / "version").read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return _MODERN
    match = re.search(r"\(v(\d+)\.", text)
    return _LEGACY if match and match[1] == "1" else _MODERN


def device_version() -> Version | None:
    """The Vulkan of the GPU; None when there is no way to tell.

    Raises:
        RetroboxException: No GPU has a Vulkan driver.
    """
    if shutil.which("vulkaninfo") is None:
        _logger.warning("vulkaninfo (vulkan-tools) is missing: cannot check for Vulkan")
        return None
    version = parse_version(vulkan.get_version())
    if version is None:
        raise RetroboxException(
            "DXVK needs Vulkan and no GPU here has a Vulkan driver: turn the DXVK option off"
        )
    return version


def select(runner: Path | None) -> tuple[Build | None, Version | None]:
    """(forced build to use, or None for Proton's own; Vulkan of the GPU).

    Args:
        runner: The Proton build, None when umu has yet to download it.

    Raises:
        RetroboxException: Neither a forced build nor Proton's works here.
    """
    device = device_version()
    builds = forced_builds()
    for build in builds:
        if device is None or build.requires <= device:
            return build, device
    needed = bundled_requirement(runner)
    if device is not None and needed > device:
        raise RetroboxException(
            f"This DXVK needs Vulkan {needed[0]}.{needed[1]} and the GPU has "
            f"{device[0]}.{device[1]}: add an older one to share/dxvk or turn DXVK off"
        )
    return None, device


def environment_for(build: Build | None, device: Version | None) -> dict[str, str]:
    """The Proton variables that go with the chosen DXVK."""
    environment: dict[str, str] = {}
    # Direct3D 8 of a newer DXVK does not work on top of an older d3d9
    if build and not all(build.has(arch, "d3d8") for arch in _ARCHES):
        environment["PROTON_NO_D8VK"] = "1"
    # D7VK (DirectDraw) needs Vulkan 1.3, unless the build brings its own ddraw
    if device and device < _MODERN and not (build and build.has("x32", "ddraw")):
        environment["PROTON_NO_D7VK"] = "1"
    return environment


def _overrides(build: Build) -> dict[Path, Path]:
    """Path inside the Proton folder -> the DLL that replaces it."""
    replaced: dict[Path, Path] = {}
    for arch, proton_arch in _ARCHES.items():
        for dll in (build.path / arch).glob("*.dll"):
            for component in _COMPONENTS:
                replaced[Path("files", "lib", "wine", component, proton_arch, dll.name)] = dll
    return replaced


def _mirror(source: Path, target: Path, replaced: dict[Path, Path], inside: Path) -> None:
    """Link ``source`` into ``target``, copying the replaced files instead."""
    target.mkdir()
    for entry in source.iterdir():
        relative = inside / entry.name
        if relative in replaced:
            # a copy: Steam's container may not show Retrobox's folder
            shutil.copy2(replaced[relative], target / entry.name)
        elif entry.is_dir() and any(relative in path.parents for path in replaced):
            _mirror(entry, target / entry.name, replaced, relative)
        else:
            (target / entry.name).symlink_to(entry)


def shadow(runner: Path, build: Build) -> Path:
    """A copy of the Proton build ``runner`` that uses the DLLs of ``build``.

    Raises:
        RetroboxException: The build has another layout, or cannot be copied.
    """
    if not (runner / "files" / "lib" / "wine" / "dxvk" / "x86_64-windows").is_dir():
        raise RetroboxException(f"Cannot replace the DXVK of {runner.name}: pick a newer Proton")
    target = SHADOWS / f"{runner.name}+{build.path.name}"
    try:
        SHADOWS.mkdir(parents=True, exist_ok=True)
        # made anew each time: cheap, and never stale
        if target.exists():
            shutil.rmtree(target)
        _mirror(runner, target, _overrides(build), Path())
    except OSError as err:
        raise RetroboxException(f"Cannot prepare {target.name}: {err}") from err
    return target
