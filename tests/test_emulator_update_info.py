"""What ``retrobox --update-emulator-info`` tells the frontend."""

from __future__ import annotations

from typing import TYPE_CHECKING

from retrobox.configgen.exceptions import MissingCore
from retrobox.configgen.utils.emulator_binary import EmulatorBinary
from retrobox.launcher import emulator_update

if TYPE_CHECKING:
    from pathlib import Path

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


def test_a_missing_emulator_says_how_to_install_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Three lines for the frontend: the name, the log file and the installer."""
    from retrobox.launcher import emulator_setup  # pylint: disable=import-outside-toplevel

    monkeypatch.setattr(emulator_setup, "_missing", emulator_setup.installable)
    assert emulator_setup.main(["flycast"]) == 0
    label, log, installer = capsys.readouterr().out.splitlines()
    assert (label, installer) == ("Flycast", "flycast")
    assert log.endswith("emusetup-flycast.log")


def test_an_installed_or_unknown_emulator_offers_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A status of its own (1 is a failure) and no output: the game goes on."""
    from retrobox.launcher import emulator_setup  # pylint: disable=import-outside-toplevel

    monkeypatch.setattr(emulator_setup, "_missing", lambda _emulator: None)
    assert emulator_setup.main(["flycast"]) == emulator_setup.EXIT_NOTHING_TO_OFFER
    assert emulator_setup.main(["no-such-emulator"]) == emulator_setup.EXIT_NOTHING_TO_OFFER
    assert not capsys.readouterr().out
    assert emulator_setup.main(["--x"]) == 2


def test_an_installed_emulator_says_where_it_is(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The frontend asks again only when that file is gone."""
    from retrobox.launcher import emulator_setup  # pylint: disable=import-outside-toplevel

    detector = EmulatorBinary("demo", ("demo",))
    monkeypatch.setattr(EmulatorBinary, "find", lambda _self: tmp_path / "demo")
    monkeypatch.setattr(emulator_setup, "detector_of", lambda _entry: detector)
    assert emulator_setup.main(["flycast"]) == emulator_setup.EXIT_NOTHING_TO_OFFER
    assert capsys.readouterr().out == f"{tmp_path / 'demo'}\n"


def test_a_missing_core_has_a_status_of_its_own() -> None:
    """205 is what the frontend offers to open RetroArch for; its message is the core's name."""
    error = MissingCore("Sega - Saturn (Beetle Saturn)")
    assert (error.exit_code, error.args[0]) == (205, "Sega - Saturn (Beetle Saturn)")
