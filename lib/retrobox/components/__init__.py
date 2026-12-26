"""Retrobox's components: what is installed, and whether each one has what it needs.

Where the components are and how a manifest (``component.ini``) is read is
``retrobox.paths._components``; this package adds what needs more than the
paths: the core's own version, the requirements between components
(:func:`problems`), the daemons they run with the frontend
(:mod:`.services`) and the install of a component from its tarball
(:mod:`.install`, ``retrobox --install-component``).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Final

from retrobox.paths import RETROBOX_ROOTDIR
from retrobox.paths._components import (
    MANIFEST,
    Component,
    Service,
    bin_dirs,
    component_root,
    components_dirs,
    discover,
    find_command,
    read_manifest,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = [
    "CORE",
    "MANIFEST",
    "Component",
    "Problem",
    "Service",
    "bin_dirs",
    "component_root",
    "components_dirs",
    "core_version",
    "discover",
    "find_command",
    "installed",
    "problems",
    "providers",
    "read_manifest",
    "version_key",
]

CORE: Final = "core"
"""The name the components use for retrobox-core in their ``[requires]``."""


@lru_cache(maxsize=1)
def installed() -> dict[str, Component]:
    """Every component found (cached: they don't come and go while Retrobox runs)."""
    return discover()


def providers(capability: str) -> list[Component]:
    """The installed components that provide ``capability``."""
    return [component for component in installed().values() if capability in component.capabilities]


@lru_cache(maxsize=1)
def core_version() -> str:
    """retrobox-core's version: the install's VERSION, else ``git describe``; "" unknown."""
    version_file = RETROBOX_ROOTDIR / "VERSION"
    try:
        text = version_file.read_text(encoding="utf-8").strip().splitlines()
        if text and text[0].strip():
            return text[0].strip().removeprefix("v")
    except OSError:
        pass
    try:
        result = subprocess.run(
            ["git", "-C", str(RETROBOX_ROOTDIR), "describe", "--tags", "--abbrev=0",
             "--match", "v[0-9]*", "--exclude", "*-tarball"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip().removeprefix("v") if result.returncode == 0 else ""


def version_key(version: str) -> tuple[int, ...]:
    """A version as numbers, for comparing (``0.8.2.20261126`` -> (0, 8, 2, 20261126))."""
    numbers: list[int] = []
    for part in re.split(r"[.+~-]", version.strip().removeprefix("v")):
        if not part.isdigit():
            break
        numbers.append(int(part))
    return tuple(numbers)


@dataclass(frozen=True, slots=True)
class Problem:
    """Something a component needs and does not have."""

    component: str
    message: str
    fatal: bool  # the component can't work (else: it may work worse)


def _version_of(name: str, found: dict[str, Component]) -> str | None:
    """The version of ``name`` (``core`` included); None if it is not installed."""
    if name == CORE:
        return core_version()
    component = found.get(name)
    return None if component is None else component.version


def problems(components: Iterable[Component] | None = None) -> list[Problem]:
    """What the installed components lack: missing commands, components they
    require that are not there or are older than they need."""
    found = installed()
    result: list[Problem] = []
    for component in components if components is not None else found.values():
        for command in component.commands:
            if component.command(command) is None:
                message = f"its command {command} is missing"
                result.append(Problem(component.name, message, True))
        for name, minimum in component.requires.items():
            version = _version_of(name, found)
            if version is None:
                result.append(Problem(component.name, f"it needs the {name} component", True))
            elif minimum and version_key(version) and version_key(version) < version_key(minimum):
                message = f"it needs {name} {minimum} or later (installed: {version})"
                result.append(Problem(component.name, message, True))
    return result
