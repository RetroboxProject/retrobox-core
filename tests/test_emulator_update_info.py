"""What ``retrobox --update-emulator-info`` tells the frontend."""

from __future__ import annotations

from typing import TYPE_CHECKING

from retrobox.launcher import emulator_update

if TYPE_CHECKING:
    import pytest


def test_an_emulator_with_an_installer_prints_its_name_and_log(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Two lines: the name the screen shows, then where its output is saved."""
    assert emulator_update.main(["--info", "flycast"]) == 0
    label, log = capsys.readouterr().out.splitlines()
    assert label == "Flycast"
    assert log.endswith("emusetup-flycast.log")


def test_an_emulator_without_an_installer_fails(capsys: pytest.CaptureFixture[str]) -> None:
    """The frontend then says so, instead of starting anything."""
    assert emulator_update.main(["--info", "no-such-emulator"]) == emulator_update.EXIT_NO_INSTALLER
    assert not capsys.readouterr().out


def test_the_usage_is_checked() -> None:
    """No emulator, or too many arguments, is a usage error."""
    assert emulator_update.main([]) == 2
    assert emulator_update.main(["--info"]) == 2
