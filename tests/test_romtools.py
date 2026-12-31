"""retrobox-romtools: playlists, CHD conversion and export of the favorites."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from retrobox.romtools import discs, m3u
from retrobox.romtools.cli import main


def _write(folder: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")


def test_playlists_group_by_name_and_order_by_disc(tmp_path: Path) -> None:
    """Discs are sorted by number; single discs and other files get no playlist."""
    _write(tmp_path, {name: "" for name in (
        "Game (Europe) (Disc 10).chd", "Game (Europe) (Disc 2).chd",
        "Game (Europe) (Disk 1) (Rev 1).chd", "Solo (Disc 1).chd", "Notes (Disc 2).txt",
    )})
    assert m3u.find_playlists(tmp_path) == {"Game (Europe).m3u": [
        "Game (Europe) (Disk 1) (Rev 1).chd",
        "Game (Europe) (Disc 2).chd",
        "Game (Europe) (Disc 10).chd",
    ]}


def test_playlists_take_one_format_and_skip_doubts(tmp_path: Path) -> None:
    """A disc in two formats is listed once; two files for a disc skip the game."""
    _write(tmp_path, {name: "" for name in (
        "A (Disc 1).cue", "A (Disc 1).chd", "A (Disc 2).chd",
        "B (Disc 1) (USA).chd", "B (Disc 1) (Japan).chd", "B (Disc 2) (USA).chd",
    )})
    assert m3u.find_playlists(tmp_path) == {"A.m3u": ["A (Disc 1).chd", "A (Disc 2).chd"]}


def test_playlists_are_not_overwritten_unless_forced(tmp_path: Path) -> None:
    """An existing playlist is kept."""
    _write(tmp_path, {"A (Disc 1).chd": "", "A (Disc 2).chd": "", "A.m3u": "mine\n"})
    assert main(["m3u", str(tmp_path)]) == 0
    assert (tmp_path / "A.m3u").read_text(encoding="utf-8") == "mine\n"
    assert main(["m3u", "--force", str(tmp_path)]) == 0
    assert (tmp_path / "A.m3u").read_text(encoding="utf-8") == "A (Disc 1).chd\nA (Disc 2).chd\n"


def test_referenced_files_follow_playlists(tmp_path: Path) -> None:
    """A playlist needs its images and their tracks."""
    _write(tmp_path, {
        "g.m3u": "# comment\n\nd1.cue\nd2.gdi\n",
        "d1.cue": 'FILE "d1 (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n',
        "d2.gdi": '2\n1 0 4 2352 track01.bin 0\n2 600 0 2352 "track 02.raw" 0\n',
    })
    assert [file.name for file in discs.referenced_files(tmp_path / "g.m3u")] == [
        "d1.cue", "d1 (Track 1).bin", "d2.gdi", "track01.bin", "track 02.raw",
    ]


def _gamelist(*games: tuple[str, bool]) -> str:
    entries = "".join(
        f"<game><path>{path}</path><favorite>{str(favorite).lower()}</favorite></game>"
        for path, favorite in games
    )
    return f"<gameList>{entries}</gameList>"


@pytest.fixture(name="roms")
def _roms(tmp_path: Path) -> Path:
    roms = tmp_path / "roms"
    _write(roms, {
        "psx/gamelist.xml": _gamelist(("./Sub/Game.m3u", True), ("./other.chd", False),
                                      ("../escape.chd", True), ("./gone.chd", True)),
        "psx/Sub/Game.m3u": "d1.chd\n",
        "psx/Sub/d1.chd": "disc",
        "psx/other.chd": "no",
        "dreamcast/gamelist.xml": _gamelist(("./Two & Co.dcx", True)),
        "dreamcast/Two & Co.dcx/d1.chd": "disc",
        "snes/game.sfc": "no gamelist",
    })
    xml = roms / "dreamcast" / "gamelist.xml"
    xml.write_text(xml.read_text(encoding="utf-8").replace("&", "&amp;"), encoding="utf-8")
    return roms


def _tree(folder: Path) -> list[str]:
    return sorted(str(file.relative_to(folder)) for file in folder.rglob("*") if file.is_file())


def test_export_copies_the_favorites_with_their_files(roms: Path, tmp_path: Path) -> None:
    """Subfolders, playlists and folder games keep their layout; the rest stays."""
    out = tmp_path / "out"
    assert main(["export-favorites", "--from", str(roms), str(out)]) == 0
    assert _tree(out) == ["dreamcast/Two & Co.dcx/d1.chd",
                          "psx/Sub/Game.m3u", "psx/Sub/d1.chd"]


def test_export_of_one_system_and_dry_run(roms: Path, tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    """A system folder is copied straight into the destination; -n copies nothing."""
    out = tmp_path / "out"
    assert main(["export-favorites", "--from", str(roms / "psx"), "-n", str(out)]) == 0
    assert not out.exists()
    assert str(out / "Sub" / "d1.chd") in capsys.readouterr().out
    assert main(["export-favorites", "--from", str(roms / "psx"), "--list"]) == 0
    assert capsys.readouterr().out.splitlines() == ["Sub/Game.m3u", "gone.chd"]


def test_export_refuses_a_destination_inside_the_source(roms: Path) -> None:
    """Copying into the source would copy the copy."""
    assert main(["export-favorites", "--from", str(roms), str(roms / "mini")]) == 1


@pytest.mark.skipif(shutil.which("chdman") is None, reason="needs chdman")
def test_chd_round_trip_of_cd_and_dvd(tmp_path: Path) -> None:
    """A CD goes back to .cue and a DVD to .iso."""
    cd, dvd = tmp_path / "cd", tmp_path / "dvd"
    cd.mkdir()
    dvd.mkdir()
    (cd / "g.bin").write_bytes(bytes(2352 * 300))
    (cd / "g.cue").write_text('FILE "g.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n',
                              encoding="utf-8")
    (dvd / "g.iso").write_bytes(bytes(2048 * 1000))
    assert main(["chd", str(cd / "g.cue")]) == 0
    assert main(["chd", "--dvd", str(dvd / "g.iso")]) == 0
    (cd / "g.cue").unlink()
    (cd / "g.bin").unlink()
    (dvd / "g.iso").unlink()
    assert main(["chd", str(cd / "g.chd"), str(dvd / "g.chd")]) == 0
    assert (cd / "g.cue").is_file()
    assert (dvd / "g.iso").stat().st_size == 2048 * 1000


def test_chd_refuses_a_dvd_sized_cd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Over the CD limit, --dvd is needed."""
    monkeypatch.setenv("CHDMAN", "true")
    (tmp_path / "g.iso").write_bytes(bytes(2 * 1024 * 1024))
    assert main(["chd", "--cd-limit", "1", str(tmp_path / "g.iso")]) == 1
    assert main(["chd", "--dvd", "--cd-limit", "1", str(tmp_path / "g.iso")]) == 0
