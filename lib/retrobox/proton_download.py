"""Download Proton and Steam's runtime, showing how much is left.

umu downloads both by itself, but it does not say how it goes, and it looks for
updates while the game starts, with nothing on the screen. So Retrobox asks
``ready()`` and ``outdated()`` before a game, and runs this module on the task
screen when there is something to download::

    python3 -m retrobox.proton_download <PROTONPATH> <command>...

It installs Proton, leaves the runtime in umu's cache and runs the command (umu
with any program), which checks and installs the runtime. umu also downloads
whatever could not be downloaded here.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Final, NamedTuple

from retrobox import proton

_logger = logging.getLogger(__name__)

_GITHUB_API: Final = "https://api.github.com/repos"
_STEAM: Final = "https://repo.steampowered.com"
_ARCHES: Final = ("x86_64", "aarch64")

_TIMEOUT_S: Final = 3
"""A game waits for the answer: without one, it starts with what is installed."""

_CURL_HTTP_ERROR: Final = 22


class Release(NamedTuple):
    """The last release of a Proton."""

    name: str  # of its folder
    url: str
    checksum_url: str


class Runtime(NamedTuple):
    """A Steam runtime, as umu knows it."""

    name: str  # in its VERSIONS.txt
    folder: str
    archive: str

    @property
    def path(self) -> Path:
        """Where umu installs it."""
        return proton.data_home() / "umu" / self.folder

    @property
    def images(self) -> str:
        """Where Valve publishes it."""
        return f"{_STEAM}/{self.folder.removesuffix('-arm64')}/images"


# by the Steam app a Proton asks for in its toolmanifest.vdf
_RUNTIMES: Final[dict[str, Runtime]] = {
    "1628350": Runtime("sniper", "steamrt3", "SteamLinuxRuntime_sniper.tar.xz"),
    "4183110": Runtime("steamrt4", "steamrt4", "SteamLinuxRuntime_4.tar.xz"),
    "4185400": Runtime("steamrt4-arm64", "steamrt4-arm64", "SteamLinuxRuntime_4-arm64.tar.xz"),
}


def _cache() -> Path:
    """umu's cache: an interrupted download goes on from there."""
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "umu"


def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "retrobox"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=_TIMEOUT_S) as response:  # noqa: S310
        return response.read().decode("utf-8", errors="replace").strip()


def _latest_release(codename: str) -> Release:
    """The last release of a codename, for this machine.

    Raises:
        OSError: GitHub does not answer.
        ValueError: The release has no build for this machine.
    """
    source = proton.CODENAMES[codename]
    answer = json.loads(_get(f"{_GITHUB_API}/{source.repository}/releases/latest"))
    assets = {asset["name"]: asset["browser_download_url"] for asset in answer["assets"]}
    others = [arch for arch in _ARCHES if arch != platform.machine()]
    for name, url in assets.items():
        stem = re.sub(r"\.tar\.[gx]z$", "", name)
        checksum = assets.get(f"{stem}.sha512sum")
        if (stem != name and checksum and stem.startswith(source.prefix)
                and not any(arch in stem for arch in others)):
            return Release(stem, url, checksum)
    raise ValueError(f"no build of {codename} for {platform.machine()}")


def _runtime_of(value: str) -> Runtime | None:
    """The runtime an installed Proton asks for, if umu knows it."""
    build = proton.local_build(value)
    if build is None:
        return None
    manifest = (build / "toolmanifest.vdf").read_text(encoding="utf-8", errors="replace")
    app = re.search(r'"require_tool_appid"\s+"(\d+)"', manifest)
    return _RUNTIMES.get(app[1]) if app else None


def _runtime_installed(runtime: Runtime) -> bool:
    # umu moves the whole runtime into place once it is unpacked
    return (runtime.path / "pressure-vessel").is_dir()


def _runtime_update(runtime: Runtime) -> str | None:
    """The version to download of a runtime; None when the last one is installed.

    Raises:
        OSError: Valve's server does not answer.
        ValueError: Its answer is not a version.
    """
    latest = _get(f"{runtime.images}/latest-public-beta.txt")
    wanted = [int(number) for number in latest.split(".")]
    if _runtime_installed(runtime):
        versions = (runtime.path / "VERSIONS.txt").read_text(encoding="utf-8")
        found = re.search(rf"^{re.escape(runtime.name)}\t\s*([\d.]+)", versions, re.MULTILINE)
        # (umu does not update one of an unknown version either)
        if not found or [int(number) for number in found[1].split(".")] >= wanted:
            return None
    return latest


def ready(value: str) -> bool:
    """Whether the Proton of a ``PROTONPATH`` and its runtime are installed."""
    if proton.local_build(value) is None:
        return False
    runtime = _runtime_of(value)
    return runtime is None or _runtime_installed(runtime)


def outdated(value: str) -> bool:
    """Whether there is an update of an installed Proton or of its runtime.

    Only a codename follows the releases of Proton. Without an answer from the
    network there is no update.
    """
    try:
        if value in proton.CODENAMES and _latest_release(value).name not in proton.installed():
            return True
        runtime = _runtime_of(value)
        return runtime is not None and _runtime_update(runtime) is not None
    except (OSError, ValueError, KeyError) as err:
        _logger.info("cannot look for updates of Proton: %s", err)
        return False


def _say(message: str) -> None:
    print(message, flush=True)


def _curl(url: str, destination: Path) -> int:
    """Download a file, or the rest of it, with a progress bar."""
    _say(f"Downloading {url.rsplit('/', 1)[-1]}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = ["curl", "-fL", "--retry", "3", "-C", "-", "--progress-bar",
               "-o", str(destination), url]
    return subprocess.run(command, check=False).returncode


def _install_proton(release: Release) -> None:
    """Install a release where umu and Steam look for it.

    Raises:
        OSError, ValueError, subprocess.CalledProcessError: It was not installed.
    """
    digest = _get(release.checksum_url).split()[0]
    archive = _cache() / f"{release.url.rsplit('/', 1)[-1]}.parts"
    status = _curl(release.url, archive)
    _say("Checking the download...")
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha512").hexdigest() != digest:
            if status in (0, _CURL_HTTP_ERROR):  # complete, but wrong
                archive.unlink()
            raise ValueError(f"the download of {release.name} failed")
    target = proton.data_home() / "Steam" / "compatibilitytools.d"
    target.mkdir(parents=True, exist_ok=True)
    _say(f"Unpacking {release.name}...")
    with tempfile.TemporaryDirectory(prefix=".proton-", dir=target) as work:
        subprocess.run(["tar", "-xf", str(archive), "-C", work], check=True)
        Path(work, release.name).rename(target / release.name)
    archive.unlink()


def _fetch_runtime(runtime: Runtime, version: str) -> None:
    """Leave a runtime in umu's cache, which umu takes for a download of its own."""
    images = f"{runtime.images}/{version}"
    build = _get(f"{images}/BUILD_ID.txt")
    _curl(f"{images}/{runtime.archive}", _cache() / f"{runtime.archive}.{build}.parts")


def download(value: str) -> None:
    """Download what is missing or out of date for a ``PROTONPATH``."""
    try:
        if value in proton.CODENAMES:
            release = _latest_release(value)
            if release.name not in proton.installed():
                _install_proton(release)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as err:
        _say(f"Proton: {err}")
    try:
        runtime = _runtime_of(value)
        version = _runtime_update(runtime) if runtime else None
        if runtime and version:
            _fetch_runtime(runtime, version)
    except (OSError, ValueError) as err:
        _say(f"Steam runtime: {err}")


def main() -> None:
    """Download, then become the command."""
    if len(sys.argv) < 3:
        sys.exit("usage: python3 -m retrobox.proton_download <PROTONPATH> <command>...")
    value, *command = sys.argv[1:]
    # cancelled: leave no half unpacked Proton behind
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    download(value)
    build = proton.local_build(value)
    os.environ["PROTONPATH"] = str(build) if build else value
    _say("Preparing Windows...")
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
