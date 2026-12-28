"""The task screen that stays until the game shows."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from retrobox.utils import task_screen

_FRONTEND = """#!/bin/sh
case "$*" in
    *--help*) echo "--task {options}"; exit ;;
    *--hold*) echo starting; echo ready; exec sleep 60 ;;
    *) exit {status} ;;
esac
"""


def _frontend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, options: str, status: int) -> None:
    path = tmp_path / "frontend"
    path.write_text(_FRONTEND.format(options=options, status=status), encoding="utf-8")
    path.chmod(0o755)
    monkeypatch.setattr(task_screen, "ES_EXECUTABLE", path)


def _run(tmp_path: Path) -> int:
    return task_screen.run_task("Proton", tmp_path / "log", ["true"], download=True, hold=True)


def test_a_held_screen_stays_until_it_is_released(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The launch goes on as soon as the command has worked."""
    _frontend(tmp_path, monkeypatch, "--hold", 0)
    start = time.monotonic()
    assert _run(tmp_path) == task_screen.EXIT_INSTALLED
    process = task_screen._held[-1]  # pylint: disable=protected-access
    assert process.poll() is None
    task_screen.release()
    assert process.returncode is not None
    assert time.monotonic() - start < 30


@pytest.mark.parametrize("status", [task_screen.EXIT_INSTALLED, task_screen.EXIT_DECLINED])
def test_an_older_frontend_is_not_asked_to_hold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    """Its screen closes, with its status."""
    _frontend(tmp_path, monkeypatch, "", status)
    assert _run(tmp_path) == status
    assert not task_screen._held  # pylint: disable=protected-access
