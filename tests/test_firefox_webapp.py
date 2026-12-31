"""Tests for the profile the Firefox generator writes for a web app."""
from pathlib import Path

from retrobox.configgen.generators.firefox.firefoxGenerator import _write_prefs


def test_scale_and_agent(tmp_path: Path) -> None:
    """The size of the pages and the agent of the web app go in user.js."""
    _write_prefs(tmp_path / "new", 1.5, 'UA "quoted"')
    text = (tmp_path / "new" / "user.js").read_text(encoding="utf-8")
    assert 'user_pref("layout.css.devPixelsPerPx", "1.50");\n' in text
    assert 'user_pref("general.useragent.override", "UA \\"quoted\\"");\n' in text


def test_agent_of_the_last_web_app_is_forgotten(tmp_path: Path) -> None:
    """A web app without an agent does not keep the one Firefox saved."""
    saved = tmp_path / "prefs.js"
    agent = 'user_pref("general.useragent.override", "UA");\n'
    saved.write_text(agent + 'user_pref("a.b", 1);\n', encoding="utf-8")
    _write_prefs(tmp_path, 1.0, None)
    assert saved.read_text(encoding="utf-8") == 'user_pref("a.b", 1);\n'
    assert "useragent" not in (tmp_path / "user.js").read_text(encoding="utf-8")
