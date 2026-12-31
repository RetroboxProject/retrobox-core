from __future__ import annotations
import json
import os
from pathlib import Path

from retrobox.paths import SAVES
from ...controller import generate_sdl_game_controller_config
from ... import Command
from ..Generator import Generator
from ..webapp import page_scale, parse_webapp, profile_dir

# what a new profile would otherwise ask or show over the page, or after being closed from outside
_KIOSK_PREFS = {
    "browser.aboutwelcome.enabled": False,
    "browser.sessionstore.resume_from_crash": False,
    "browser.shell.checkDefaultBrowser": False,
    "browser.startup.homepage_override.mstone": "ignore",
    "datareporting.policy.dataSubmissionPolicyBypassNotification": True,
    "toolkit.startup.max_resumed_crashes": -1,
}
_AGENT_PREF = "general.useragent.override"


def _write_prefs(profile: Path, scale: float, user_agent: str | None) -> None:
    """Write the ``user.js`` of the profile, which Firefox applies on every start."""
    profile.mkdir(parents=True, exist_ok=True)
    prefs = {**_KIOSK_PREFS, "layout.css.devPixelsPerPx": f"{scale:.2f}"}
    if user_agent:
        prefs[_AGENT_PREF] = user_agent
    else:
        # Firefox keeps in prefs.js what user.js set once: the agent of the last web app
        saved = profile / "prefs.js"
        if saved.is_file():
            lines = saved.read_text(encoding="utf-8").splitlines(keepends=True)
            kept = [line for line in lines if f'"{_AGENT_PREF}"' not in line]
            saved.write_text("".join(kept), encoding="utf-8")
    text = "".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in prefs.items())
    (profile / "user.js").write_text(text, encoding="utf-8")


def _find_firefox_binary() -> str:
    candidates = [
        "/usr/bin/firefox",
        "/usr/bin/firefox-esr",
        "/usr/local/bin/firefox",
        "firefox",
    ]
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return "firefox"


class FirefoxGenerator(Generator):

    def generate(self, system, rom, playersControllers, metadata, wheels, gameResolution):
        firefox_bin = _find_firefox_binary()
        url, user_agent = "about:blank", None
        if rom.name != "Firefox.firefox":
            url, user_agent = parse_webapp(rom.read_text(encoding="utf-8", errors="replace"))

        profile = profile_dir(system.config.get("saves_dir", str(SAVES)), "firefox")
        _write_prefs(Path(profile), page_scale(system.config, gameResolution), user_agent)

        command_array = [
            firefox_bin,
            "--kiosk",
            "--no-remote",
            "--profile", profile,
            url,
        ]
        env = {
            "SDL_GAMECONTROLLERCONFIG": generate_sdl_game_controller_config(playersControllers),
            "MOZ_ENABLE_WAYLAND": os.environ.get("MOZ_ENABLE_WAYLAND", "1"),
            "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-0"),
            "XDG_RUNTIME_DIR": os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"),
            "DISPLAY": os.environ.get("DISPLAY", ":0"),
            "DBUS_SESSION_BUS_ADDRESS": os.environ.get("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus"),
            "HOME": os.environ.get("HOME", str(Path.home())),
        }

        return Command.Command(array=command_array, env=env)
