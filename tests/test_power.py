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
_SYSTEMCTL = """#!/bin/sh
[ "$1" != is-active ] || exec test -e "$POWER/boost"
echo "$2 $3" >>"$POWER/log"
[ "$2" = stop ] && rm "$POWER/boost" || touch "$POWER/boost"
"""


@pytest.fixture(name="computer")
def _computer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A laptop with an NVIDIA card, its desktop in power-saver."""
    commands = {
        "powerprofilesctl": _POWERPROFILESCTL,
        "systemctl": _SYSTEMCTL,
        "nvidia-powerd": "#!/bin/sh\n",
    }
    for name, script in commands.items():
        (tmp_path / name).write_text(script, encoding="utf-8")
        (tmp_path / name).chmod(0o755)
    (tmp_path / "profile").write_text("power-saver\n", encoding="utf-8")
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("POWER", str(tmp_path))
    return tmp_path


def _changes(computer: Path) -> list[str]:
    log = computer / "log"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


@pytest.mark.parametrize("wanted", ["", "auto", "power-saver"])
def test_nothing_is_changed_without_need(computer: Path, wanted: str) -> None:
    """No profile chosen, or the one there is: nvidia-powerd is not stopped either."""
    (computer / "boost").touch()
    with power_profile(wanted):
        assert not _changes(computer)
    assert not _changes(computer)


def test_performance_and_back(computer: Path) -> None:
    """Both are given back as they were, also when the game ends with an error."""
    with pytest.raises(RuntimeError), power_profile("performance"):
        assert _changes(computer) == ["profile performance", "start nvidia-powerd"]
        raise RuntimeError
    assert _changes(computer)[2:] == ["stop nvidia-powerd", "profile power-saver"]


def test_a_boost_that_was_on_stays_on(computer: Path) -> None:
    """It was not started by Retrobox: it is not stopped."""
    (computer / "boost").touch()
    with power_profile("performance"):
        pass
    assert _changes(computer) == ["profile performance", "profile power-saver"]
