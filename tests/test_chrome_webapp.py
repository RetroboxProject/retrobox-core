"""Tests for the .webapp file parser of the Chrome generator, and the size of its pages."""
import pytest

from retrobox.configgen.config import SystemConfig
from retrobox.configgen.generators.chrome.chromeGenerator import page_scale, parse_webapp


def test_ini_format() -> None:
    """Ini format."""
    text = "[kodi_webapp]\nname=YT\nurl=https://a.b/?x=1#y\nuser_agent=Mozilla/5.0 (X11)\n"
    assert parse_webapp(text) == ("https://a.b/?x=1#y", "Mozilla/5.0 (X11)")


def test_ini_without_user_agent() -> None:
    """Ini without user agent."""
    assert parse_webapp("[kodi_webapp]\nurl=https://a.b\n") == ("https://a.b", None)


def test_legacy_format() -> None:
    """Legacy format."""
    assert parse_webapp("https://a.b\nUA\n") == ("https://a.b", "UA")
    assert parse_webapp("https://a.b\n") == ("https://a.b", None)


def test_empty() -> None:
    """Empty."""
    assert parse_webapp("") == ("about:blank", None)


@pytest.mark.parametrize(("options", "width", "height", "scale"), [
    ({}, 1280, 720, 1.0),
    ({}, 1920, 1080, 1.5),
    ({}, 1080, 1920, 1.5),
    ({}, 640, 480, 1.0),
    ({"web_scale": "0.75"}, 1920, 1080, 0.75),
])
def test_page_scale(options: dict[str, str], width: int, height: int, scale: float) -> None:
    """Pages look as on a 720p screen unless the option says otherwise."""
    assert page_scale(SystemConfig(options), {"width": width, "height": height}) == scale
