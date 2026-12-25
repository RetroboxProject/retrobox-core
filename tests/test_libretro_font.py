"""The font of RetroArch's notifications: Retrobox's own."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from retrobox.configgen.generators.libretro import libretroConfig

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from retrobox.configgen.Emulator import Emulator


def test_notifications_use_retrobox_s_font(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """video_font_path is the Nunito of retrobox-core, and the file is there."""
    monkeypatch.setattr(libretroConfig, "SAVES", tmp_path)
    system = cast("Emulator", SimpleNamespace(name="snes"))
    font = libretroConfig._NOTIFICATION_FONT  # pylint: disable=protected-access
    assert libretroConfig.rarch_custom_paths(system)["video_font_path"] == f'"{font}"'
    assert font.name == "Nunito-Regular.ttf" and font.is_file()
