"""The systems Retrobox knows, for choosing which ones to hide."""

from __future__ import annotations

from dataclasses import dataclass

from retrobox.systems import load_systems, on_desktop


@dataclass(frozen=True, slots=True)
class SystemInfo:
    """One system definition of the ``systems`` folder."""

    name: str  # what [core] ignore_systems lists
    fullname: str
    manufacturer: str


def available_systems() -> list[SystemInfo]:
    """Every system, sorted by full name."""
    found = [
        SystemInfo(
            name=name.lower(),
            fullname=str(system.get("fullname") or name),
            manufacturer=str(system.get("manufacturer") or "").lstrip("_"),
        )
        for name, system in load_systems(ignored=True).items() if on_desktop(system)
    ]
    return sorted(found, key=lambda system: system.fullname.lower())
