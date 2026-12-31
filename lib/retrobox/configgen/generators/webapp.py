"""What the browsers of the web apps share: the launcher file, page size and profile."""
from __future__ import annotations

import configparser
import os
from typing import TYPE_CHECKING

from retrobox.paths import EMULATORS_CONFIG

if TYPE_CHECKING:
    from ..config import SystemConfig
    from ..typedefs import Resolution

# the height, in the pixels of a page, that is shown whatever the screen: readable from the sofa
_PAGE_HEIGHT = 720


def parse_webapp(text: str) -> tuple[str, str | None]:
    """Return ``(url, user_agent)`` from the text of a ``.webapp`` file.

    The format is an INI file::

        [kodi_webapp]
        name=YouTube Music
        url=https://music.youtube.com
        user_agent=Mozilla/5.0 ...

    ``user_agent`` is optional. The older format (URL on the first line,
    optional user agent on the second) is still understood.
    """
    parser = configparser.RawConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error:
        parser = None
    if parser is not None and parser.has_section("kodi_webapp"):
        section = parser["kodi_webapp"]
        url = section.get("url", "").strip()
        user_agent = section.get("user_agent", "").strip()
        return url or "about:blank", user_agent or None
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        return "about:blank", None
    user_agent = lines[1].strip() if len(lines) >= 2 else ""
    return lines[0].strip(), user_agent or None


def page_scale(config: SystemConfig, resolution: Resolution) -> float:
    """Return how much larger the pages are drawn: the option, or what a 720p screen would show."""
    auto = max(1.0, min(resolution["width"], resolution["height"]) / _PAGE_HEIGHT)
    return float(config.get("web_scale", auto))


def _supports_symlinks(folder: str) -> bool:
    """Tell whether ``folder`` can hold symbolic links (browsers lock their profile with one)."""
    try:
        os.makedirs(folder, exist_ok=True)
        link = os.path.join(folder, f".symlink-test-{os.getpid()}")
        os.symlink("test", link)
        os.remove(link)
        return True
    except OSError:
        return False


def profile_dir(saves_dir: str, browser: str) -> str:
    """Return the profile folder of ``browser``: in the saves, or in the config without symlinks.

    The saves can be on a FAT or exFAT card, where Chrome cannot create its
    SingletonLock and stops at once.
    """
    in_saves = os.path.join(saves_dir, browser)
    if _supports_symlinks(in_saves):
        return in_saves
    return str(EMULATORS_CONFIG / browser)
