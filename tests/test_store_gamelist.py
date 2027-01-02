"""The games that a store package adds to the gamelist.xml of a system."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

from retrobox.store import gamelist

if TYPE_CHECKING:
    from pathlib import Path

_PACKAGE = """gamelist = snes
<gameList>
  <game><path>./new.sfc</path><name>New</name></game>
  <game><path>./old.sfc</path><name>Of the package</name></game>
</gameList>
"""


def _names(roms: Path) -> dict[str | None, str | None]:
    root = ET.parse(roms / "snes" / "gamelist.xml").getroot()
    return {game.findtext("path"): game.findtext("name") for game in root.iter("game")}


def _old_list(roms: Path) -> None:
    (roms / "snes").mkdir(parents=True)
    (roms / "snes" / "gamelist.xml").write_text(
        "<gameList><game><path>./old.sfc</path><name>Mine</name></game></gameList>",
        encoding="utf-8",
    )


def test_install_adds_the_games_that_are_not_there(tmp_path: Path) -> None:
    """What the person has of a game stays as it is."""
    _old_list(tmp_path)
    assert gamelist.apply(_PACKAGE, "install", tmp_path)
    assert _names(tmp_path) == {"./old.sfc": "Mine", "./new.sfc": "New"}
    assert [path.name for path in (tmp_path / "snes").iterdir()] == ["gamelist.xml"]


def test_install_makes_the_list_when_there_is_none(tmp_path: Path) -> None:
    """A system can have no list yet."""
    assert gamelist.apply(_PACKAGE, "install", tmp_path)
    assert set(_names(tmp_path)) == {"./new.sfc", "./old.sfc"}


def test_uninstall_takes_out_the_games_of_the_package(tmp_path: Path) -> None:
    """The ones that it brought, by their path."""
    _old_list(tmp_path)
    gamelist.apply(_PACKAGE, "install", tmp_path)
    assert gamelist.apply(_PACKAGE, "uninstall", tmp_path)
    assert not _names(tmp_path)
