"""Kodi reads the controllers itself: the Apps pad profile must not map them as well."""

from __future__ import annotations

import json
from pathlib import Path

from retrobox.launcher.pad_profile import find_profile


def test_kodi_has_a_profile_without_mappings() -> None:
    """Kodi.kodi gets its own, empty profile, not the mouse-and-click one of the other apps."""
    rom = Path("/nonexistent/apps/Kodi.kodi")
    kodi = find_profile([rom], "apps", "kodi", "kodi")
    chrome = find_profile([Path("/nonexistent/apps/Site.webapp")], "apps", "chrome", "chrome")

    assert kodi is not None
    assert kodi.name == "apps.kodi.keys"
    assert json.loads(kodi.read_text(encoding="utf-8"))["actions_player1"] == []
    assert chrome is not None
    assert chrome.name == "apps.keys"
