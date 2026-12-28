"""The fake blue screen of a Windows game that is starting."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from retrobox.bsod import CANCELLED, Output
from retrobox.configgen.exceptions import RetroboxException
from retrobox.launcher import boot_screen
from retrobox.launcher.process import run_step


def test_the_output_is_a_terminals() -> None:
    """Progress bars stay in their line; colors are left out, also cut in two reads."""
    output = Output()
    output.feed(b"one\r\n#   10%\r##  20%\r")
    assert output.rows(80, 9) == ["one", "##  20%"]
    output.feed(b"### 30%\n\x1b[3")
    output.feed(b"4mblue\x1b[0m \xc3")
    output.feed(b"\xb1\n")
    assert output.rows(80, 9) == ["one", "### 30%", "blue ñ"]
    assert output.rows(3, 2) == ["blu", "e ñ"]


def test_the_headline_is_apart_from_the_text() -> None:
    """Without the way to cancel, the game is starting."""
    output = Output()
    output.feed(b"a\x1b]0;Downloading\x07\x1b]1;Esc\x07b")
    assert (output.title, output.cancel) == ("Downloading", "Esc")
    output.feed(b"\x1b]1;\x07")
    assert (output.cancel, output.rows(80, 9)) == ("", ["ab"])


@pytest.fixture(name="screen")
def fixture_screen(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Open, instead of a window, a program given its code; it is closed at the end."""
    def show(code: str) -> None:
        program = tmp_path / "python"
        program.write_text(f"#!{sys.executable}\nimport sys, pathlib\n{code}\n", encoding="utf-8")
        program.chmod(0o755)
        monkeypatch.setattr(boot_screen.sys, "executable", str(program))
        boot_screen.open_screen("steam_app_retrobox")

    yield show
    boot_screen.close()


def test_a_step_is_shown_and_saved(tmp_path: Path, screen) -> None:
    """A step that fails is an error."""
    seen = tmp_path / "seen"
    screen(f"pathlib.Path({str(seen)!r}).write_bytes(sys.stdin.buffer.read())")
    log = tmp_path / "log"
    run_step(["sh", "-c", "echo out; echo err >&2"], log)
    with pytest.raises(RetroboxException):
        run_step(["false"], log)
    boot_screen.close()
    assert log.read_bytes() == seen.read_bytes() == b"out\nerr\n"


def test_cancelling_stops_the_step(tmp_path: Path, screen) -> None:
    """With everything it started."""
    screen(f"sys.exit({CANCELLED})")
    start = time.monotonic()
    with pytest.raises(RetroboxException, match="Cancelled"):
        run_step(["sh", "-c", "sleep 60 & sleep 60"], tmp_path / "log")
    assert time.monotonic() - start < 20
    assert boot_screen.cancelled()
    # it was an update: the game starts, and needs its screen
    screen_code = tmp_path / "python"
    screen_code.write_text(f"#!{sys.executable}\nimport sys\nsys.stdin.read()\n", encoding="utf-8")
    boot_screen.game_starts()
    assert not boot_screen.cancelled()


def test_a_step_does_not_wait_for_what_it_leaves_behind(tmp_path: Path) -> None:
    """The wineserver keeps the output open; there may also be no screen."""
    start = time.monotonic()
    run_step(["sh", "-c", "sleep 15 & echo done"], tmp_path / "log")
    assert time.monotonic() - start < 10
    assert (tmp_path / "log").read_text(encoding="utf-8") == "done\n"
