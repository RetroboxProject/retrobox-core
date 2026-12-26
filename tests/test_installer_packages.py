"""The packages of the installers of the emulators: one password for all of them."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_HELPER = _ROOT / "libexec" / "retrobox-packages"

# (the real one asks for the password and runs the program: this one says what it was asked for)
_PKEXEC = """#!/bin/bash
echo "password for ${1##*/}" >>"$LOG"
[ -z "$DENY" ] || exit 126
while read -r line; do
    echo "$line" >>"$LOG"
    [ "$line" = "install nothing" ]
    echo $((!$?))
done
"""
_INSTALLER = f"""
EMULATOR=test
source "{_ROOT}/tools/lib/installer.sh"
_packages update
_packages install one two=1.0
if _packages install nothing; then echo "it failed"; fi
echo "built"
"""


def _install(
    tmp_path: Path, **variables: str
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """What the installer says, and what was asked for as root."""
    pkexec = tmp_path / "pkexec"
    pkexec.write_text(_PKEXEC, encoding="utf-8")
    pkexec.chmod(0o755)
    log = tmp_path / "log"
    log.touch()
    path = f"{tmp_path}:{os.environ['PATH']}"
    done = subprocess.run(
        ["bash", "-c", _INSTALLER],
        env=os.environ | {"PATH": path, "LOG": str(log), "HOME": str(tmp_path)} | variables,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done, log.read_text(encoding="utf-8").splitlines()


@pytest.mark.skipif(os.geteuid() == 0, reason="root is not asked for a password")
def test_one_password_for_all(tmp_path: Path) -> None:
    """The program that needs it stays until the end of the installer."""
    done, log = _install(tmp_path)
    assert done.returncode == 0, done.stderr
    assert log[0] == "password for retrobox-packages"
    assert log[1:] == ["update", "install one two=1.0", "install nothing"]
    assert done.stdout.splitlines()[-1] == "built"


@pytest.mark.skipif(os.geteuid() == 0, reason="root is not asked for a password")
def test_no_password(tmp_path: Path) -> None:
    """Nobody gives it: the installer ends there, and says why."""
    done, log = _install(tmp_path, DENY="1")
    assert done.returncode == 1
    assert log == ["password for retrobox-packages"]
    assert "the password was not given" in done.stderr + done.stdout


_REFUSED = (
    "remove bash",
    "install",
    "install -oDebug::x=1",
    "install ./x.deb",
    "install a/b",
    "install $(id)",
    "; id",
)


@pytest.mark.parametrize("line", _REFUSED)
def test_only_packages(line: str) -> None:
    """What is not the name of a package does not reach the program of the system."""
    done = subprocess.run(
        [_HELPER], input=f"{line}\n", check=False, capture_output=True, text=True, timeout=60
    )
    assert (done.stdout, done.stderr) == ("2\n", "")
