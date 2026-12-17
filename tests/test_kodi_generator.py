"""Kodi as an app: the generator that retrobox-launch runs for ``Kodi.kodi``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.generators.importer import get_generator
from retrobox.configgen.generators.kodi import kodiConfig
from retrobox.configgen.generators.kodi import kodiGenerator as module


def _generate(rom: Path) -> Any:
    generator = module.KodiGenerator()
    return generator.generate(None, rom, [], {}, [], {}, None)  # type: ignore[arg-type]


def test_importer_finds_the_generator() -> None:
    """The emulator "kodi" of the apps system resolves to the Kodi generator."""
    assert isinstance(get_generator("kodi", "kodi"), module.KodiGenerator)


def test_generate_writes_the_config_and_runs_the_launcher(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The command is retrobox-kodi, after the controllers and add-ons were set up."""
    calls: list[str] = []
    monkeypatch.setattr(kodiConfig, "kodi_userdata", lambda: tmp_path)
    monkeypatch.setattr(
        kodiConfig, "write_kodi_config", lambda controllers, userdata: calls.append("config")
    )
    monkeypatch.setattr(
        module.kodi_addons, "enable_addons", lambda userdata: calls.append("addons")
    )

    command = _generate(tmp_path / "Kodi.kodi")

    assert calls == ["config", "addons"]
    assert command.array == [str(kodiConfig.KODI_LAUNCHER)]


def test_generate_fails_when_kodi_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No Kodi installed: the launch fails before anything is written."""

    def missing() -> Path:
        raise RetroboxException("Kodi is not installed")

    monkeypatch.setattr(kodiConfig, "kodi_userdata", missing)
    with pytest.raises(RetroboxException):
        _generate(tmp_path / "Kodi.kodi")
