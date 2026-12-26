"""The power profile of a game: only when it has one, and given back after it."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from retrobox.launcher.power import power_profile

if TYPE_CHECKING:
    from pathlib import Path

_POWERPROFILESCTL = """#!/bin/sh
[ "$1" != get ] || exec cat "$POWER/profile"
echo "$2" >"$POWER/profile"
echo "profile $2" >>"$POWER/log"
"""


@pytest.fixture(name="computer")
def _computer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A computer whose desktop is in power-saver."""
    command = tmp_path / "powerprofilesctl"
    command.write_text(_POWERPROFILESCTL, encoding="utf-8")
    command.chmod(0o755)
    (tmp_path / "profile").write_text("power-saver\n", encoding="utf-8")
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("POWER", str(tmp_path))
    return tmp_path


def _changes(computer: Path) -> list[str]:
    log = computer / "log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@pytest.mark.parametrize("wanted", ["", "auto", "power-saver"])
def test_nothing_is_changed_without_need(computer: Path, wanted: str) -> None:
    """No profile chosen, or the one there is."""
    with power_profile(wanted):
        assert not _changes(computer)
    assert not _changes(computer)


def test_performance_and_back(computer: Path) -> None:
    """It is given back as it was, also when the game ends with an error."""
    with pytest.raises(RuntimeError), power_profile("performance"):
        assert _changes(computer) == ["profile performance"]
        raise RuntimeError
    assert _changes(computer)[1:] == ["profile power-saver"]
