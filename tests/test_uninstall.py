"""What the uninstaller removes of the user's folders, and what it leaves."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from conftest import sandbox_environment


def _uninstall(environment: dict[str, str], *args: str) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "retrobox.uninstall", *args],
        env=environment, capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _folders(root: Path) -> tuple[dict[str, str], dict[str, Path]]:
    """A user with one file in each of Retrobox's folders."""
    environment = sandbox_environment(root)
    home = root / "home"
    folders = {
        "config": home / ".config" / "retrobox",
        "data": home / ".local" / "share" / "retrobox",
        "state": home / ".local" / "state" / "retrobox",
        "cache": home / ".cache" / "retrobox",
    }
    for folder in folders.values():
        folder.mkdir(parents=True)
        (folder / "file").touch()
    return environment, folders


def test_only_state_and_cache_by_default(tmp_path: Path) -> None:
    """Settings and data are only removed when asked for."""
    environment, folders = _folders(tmp_path)
    _uninstall(environment, "folders")
    assert folders["config"].is_dir() and folders["data"].is_dir()
    assert not folders["state"].exists() and not folders["cache"].exists()


def test_everything(tmp_path: Path) -> None:
    """With --settings and --data nothing of Retrobox is left."""
    environment, folders = _folders(tmp_path)
    _uninstall(environment, "folders", "--settings", "--data")
    assert not any(folder.exists() for folder in folders.values())
    assert (tmp_path / "home").is_dir()


def test_games_elsewhere_stay(tmp_path: Path) -> None:
    """ROMs outside the data folder are never removed, nor a folder that holds them."""
    environment, folders = _folders(tmp_path)
    roms = folders["state"] / "roms"
    roms.mkdir()
    environment["RETROBOX_ROMS_DIR"] = str(roms)
    (folders["config"] / "retrobox.ini").write_text(f"[paths]\nroms_dir = {roms}\n",
                                                    encoding="utf-8")
    output = _uninstall(environment, "folders", "--data")
    assert roms.is_dir() and not folders["data"].exists()
    assert f"left {folders['state']}" in output


def test_data_folder_that_is_the_home(tmp_path: Path) -> None:
    """A data folder set to the home folder is left alone."""
    environment, _ = _folders(tmp_path)
    environment["RETROBOX_DATADIR"] = environment["HOME"]
    output = _uninstall(environment, "folders", "--data")
    assert f"left {environment['HOME']}" in output
    assert (tmp_path / "home" / ".config" / "retrobox" / "file").is_file()


def test_installed_emulators(tmp_path: Path) -> None:
    """An installer is listed by its name when the folder of its emulator is there."""
    environment, folders = _folders(tmp_path)
    for name in ("eden-emu", "retroarch", "not-an-emulator"):
        (folders["data"] / "emulators" / name).mkdir(parents=True)
    assert _uninstall(environment, "emulators").split() == ["eden", "retroarch"]
