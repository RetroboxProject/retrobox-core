"""Starting EmulationStation: the program of its package, or the AppImage of the tarball."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from retrobox.utils import frontend

if TYPE_CHECKING:
    from pathlib import Path

_ELF = b"\x7fELF\x02\x01\x01\x00"


@pytest.mark.parametrize(("content", "fuse", "unpacks"), [
    (_ELF + b"\x00\x00\x00rest", False, False),
    (_ELF + b"AI\x02rest", True, False),
    (_ELF + b"AI\x02rest", False, True),
])
def test_only_an_appimage_with_no_fuse_unpacks_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: bytes, fuse: bool, unpacks: bool
) -> None:
    """The ordinary program and an AppImage that can be mounted start as they are."""
    program = tmp_path / "emulationstation"
    program.write_bytes(content)
    monkeypatch.setattr(frontend, "ES_EXECUTABLE", program)
    monkeypatch.setattr(frontend, "has_fuse", lambda: fuse)
    monkeypatch.delenv("APPIMAGE_EXTRACT_AND_RUN", raising=False)
    environment = frontend.frontend_environment()
    assert ("APPIMAGE_EXTRACT_AND_RUN" in environment) == unpacks
    assert environment["SDL_JOYSTICK_HIDAPI"] == "0"


def test_no_frontend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without EmulationStation there is no AppImage."""
    monkeypatch.setattr(frontend, "ES_EXECUTABLE", tmp_path / "none")
    assert not frontend.is_appimage()
