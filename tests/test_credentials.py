"""Scraper credentials set from the command line, while EmulationStation may be running."""

from __future__ import annotations

import stat
from pathlib import Path

from retrobox import credentials
from retrobox.utils.es_settings import read_es_settings


def _paths(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "es_settings.cfg", tmp_path / "state" / "pending.json"


def test_set_writes_at_once_when_the_frontend_is_not_running(tmp_path: Path) -> None:
    """With nothing to overwrite the file, the value goes straight into it."""
    settings, pending = _paths(tmp_path)
    assert credentials.set_credential("igdb-secret", "s3cret", False, settings, pending)
    assert read_es_settings(settings)["IGDBSecret"] == "s3cret"
    assert not pending.exists()


def test_set_waits_while_the_frontend_runs(tmp_path: Path) -> None:
    """EmulationStation rewrites the file on exit: the value waits, privately."""
    settings, pending = _paths(tmp_path)
    assert not credentials.set_credential("steamgriddb-key", "k&<1>", True, settings, pending)
    assert "SteamGridDBApiKey" not in read_es_settings(settings)
    assert stat.S_IMODE(pending.stat().st_mode) == 0o600

    # EmulationStation exits and rewrites its file without the value
    settings.write_text('<?xml version="1.0"?>\n<config>\n</config>\n', encoding="utf-8")
    assert credentials.apply_pending(settings, pending) == 1
    assert read_es_settings(settings)["SteamGridDBApiKey"] == "k&<1>"
    assert not pending.exists()


def test_several_waiting_values_are_applied_together(tmp_path: Path) -> None:
    """Each name is its own setting; a new value replaces the one waiting."""
    settings, pending = _paths(tmp_path)
    credentials.set_credential("screenscraper-user", "me", True, settings, pending)
    credentials.set_credential("screenscraper-password", "old", True, settings, pending)
    credentials.set_credential("screenscraper-password", "new", True, settings, pending)
    assert credentials.apply_pending(settings, pending) == 2
    stored = read_es_settings(settings)
    assert (stored["ScreenScraperUser"], stored["ScreenScraperPass"]) == ("me", "new")


def test_apply_pending_without_a_file_does_nothing(tmp_path: Path) -> None:
    """The common case at every start."""
    settings, pending = _paths(tmp_path)
    assert credentials.apply_pending(settings, pending) == 0
    assert not settings.exists()


def test_describe_never_shows_the_values(tmp_path: Path) -> None:
    """Whether each credential is set, and whether a new one waits, and nothing else."""
    settings, pending = _paths(tmp_path)
    credentials.set_credential("igdb-client-id", "visible?", False, settings, pending)
    credentials.set_credential("igdb-secret", "hidden", True, settings, pending)
    text = "\n".join(credentials.describe(settings, pending))
    assert "igdb-client-id: set" in text
    assert "igdb-secret: empty, new value waits" in text
    assert "visible?" not in text and "hidden" not in text


def test_main_rejects_an_unknown_name(capsys) -> None:
    """A typo is an error, not a setting nobody reads."""
    assert credentials.main(["set", "nope", "x"]) == 2
    assert "unknown credential" in capsys.readouterr().err
