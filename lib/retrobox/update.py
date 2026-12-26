"""Bring Retrobox's own packages up to date on a desktop (``retrobox --update``).

The packages of the GitHub releases of Retrobox that are installed here and have
a newer version for this system are downloaded as the user, checked against the
SHA256SUMS of their release and handed to the package manager: ``apt-get`` or
``dnf``, run with ``pkexec``. So it is the desktop that asks for the password,
with its own window (its polkit agent), and nothing else runs as root.

Nothing more of the system is updated: that is the desktop's. A console (the
sessions of retrobox-system-settings) is updated whole, by ``retrobox-update``,
and this says so there.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, NamedTuple, Protocol

from retrobox.components.install import InstallError, _download, _expected_sum, _sha256

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

_API: Final = os.environ.get("RETROBOX_GITHUB_API", "https://api.github.com")
_OWNER: Final = "RetroboxProject"
_PACKAGES: Final = ("retrobox-core", "retrostation", "retrobox-overlay", "retrobox-mangohud")
"""Each one is of the repository of its name. Together: some need a version of another one."""

_DISTRO: Final = re.compile(r"[0-9.](deb[a-z0-9]+|ubuntu[0-9]+\.[0-9]+|fc[0-9]+)[._]")
"""In the name of a file: the system it was built for (none: it is for all of them)."""

_NOT_AUTHORIZED: Final = (126, 127)
"""What ``pkexec`` ends with when nobody gives the password."""


class UpdateError(Exception):
    """Why there is no update, for the user."""


class Asset(NamedTuple):
    """A package in a release."""

    name: str
    version: str
    url: str
    sums: str


def _say(message: str) -> None:
    print(f"[retrobox] {message}", flush=True)


def _output(*command: str) -> str:
    """What a command says; empty when it fails."""
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else ""


class _Manager(Protocol):
    """What there is to know of a package manager."""

    @property
    def install(self) -> Sequence[str]:
        """Its command to install files, without them."""

    def installed(self, package: str) -> str:
        """Its version; empty when it is not installed."""

    def version_of(self, file: str, package: str) -> str:
        """The version of a file of the package for this system; empty for any other file."""

    def newer(self, version: str, than: str) -> bool:
        """Whether a version is above another one."""


class _Apt:
    """Debian, Ubuntu and what comes from them."""

    install = ("apt-get", "install", "-y", "-o", "Dpkg::Options::=--force-confold")

    def __init__(self) -> None:
        self._arch = _output("dpkg", "--print-architecture")
        release = platform.freedesktop_os_release()
        if release["ID"] == "ubuntu":
            self._distro = f"ubuntu{release['VERSION_ID']}"
        else:  # 13.2, or forky/sid
            debian = Path("/etc/debian_version").read_text(encoding="utf-8")
            self._distro = "deb" + re.split(r"[./\s]", debian, maxsplit=1)[0]

    def installed(self, package: str) -> str:
        """See _Manager."""
        status, _, version = _output(
            "dpkg-query", "-W", "-f", "${db:Status-Status} ${Version}", package
        ).partition(" ")
        return version if status == "installed" else ""

    def version_of(self, file: str, package: str) -> str:
        """See _Manager."""
        match = re.fullmatch(rf"{package}_([^_]+)_(?:{self._arch}|all)\.deb", file)
        return match[1] if match and _is_for(file, self._distro) else ""

    def newer(self, version: str, than: str) -> bool:
        """See _Manager."""
        command = ("dpkg", "--compare-versions", version, "gt", than)
        return subprocess.run(command, check=False).returncode == 0


class _Dnf:
    """Fedora."""

    install = ("dnf", "install", "-y")

    def __init__(self) -> None:
        self._distro = _output("rpm", "-E", "%{?dist}").lstrip(".")

    def installed(self, package: str) -> str:
        """See _Manager."""
        return _output("rpm", "-q", "--qf", "%{VERSION}-%{RELEASE}", package)

    def version_of(self, file: str, package: str) -> str:
        """See _Manager."""
        match = re.fullmatch(rf"{package}-([0-9].*)\.(?:{platform.machine()}|noarch)\.rpm", file)
        return match[1] if match and _is_for(file, self._distro) else ""

    def newer(self, version: str, than: str) -> bool:
        """See _Manager."""
        return _output("rpm", "-E", f"%{{lua:print(rpm.vercmp('{version}', '{than}'))}}") == "1"


def _is_for(file: str, distro: str) -> bool:
    match = _DISTRO.search(file)
    return match is None or match[1] == distro


def _manager() -> _Manager:
    """The one that installed Retrobox here."""
    managers: dict[str, type[_Manager]] = {"dpkg-query": _Apt, "rpm": _Dnf}
    for tool, manager in managers.items():
        if shutil.which(tool):
            found = manager()
            if any(map(found.installed, _PACKAGES)):
                return found
    raise UpdateError("Retrobox was not installed here with apt or dnf: there is nothing to update")


def _releases(package: str, workdir: Path) -> list[dict[str, Any]]:
    answer = workdir / f"{package}.json"
    _download(f"{_API}/repos/{_OWNER}/{package}/releases?per_page=30", answer)
    releases: list[dict[str, Any]] = json.loads(answer.read_text(encoding="utf-8"))
    return releases


def _assets(
    manager: _Manager, package: str, releases: list[dict[str, Any]], *, prereleases: bool
) -> Iterator[Asset]:
    """The files of the package that this system can use, of any release."""
    for release in releases:
        if release["draft"] or (release["prerelease"] and not prereleases):
            continue
        urls = {asset["name"]: asset["browser_download_url"] for asset in release["assets"]}
        for name, url in urls.items():
            version = manager.version_of(name, package)
            if version and "SHA256SUMS" in urls:
                yield Asset(name, version, url, urls["SHA256SUMS"])


def _fetch(asset: Asset, workdir: Path) -> Path:
    """The file, once it is checked."""
    file, sums = workdir / asset.name, workdir / f"{asset.name}.sums"
    _download(asset.sums, sums)
    _download(asset.url, file)
    if _sha256(file) != _expected_sum(sums.read_text(encoding="utf-8"), asset.name):
        raise UpdateError(f"{asset.name} is not the file of its release (SHA256SUMS)")
    return file


def _new_files(manager: _Manager, workdir: Path, *, prereleases: bool) -> Iterator[Path]:
    """The files of the newer versions, downloaded."""
    for package in _PACKAGES:
        installed = manager.installed(package)
        if not installed:
            continue
        found = list(
            _assets(manager, package, _releases(package, workdir), prereleases=prereleases)
        )
        if not found:
            _say(f"{package} {installed}: there is no package for this system in its releases")
            continue
        last = functools.reduce(
            lambda best, other: other if manager.newer(other.version, best.version) else best, found
        )
        if manager.newer(last.version, installed):
            _say(f"{package} {installed} -> {last.version}")
            yield _fetch(last, workdir)
        else:
            _say(f"{package} {installed} is up to date")


def _install(manager: _Manager, files: Sequence[Path]) -> None:
    command = [*manager.install, *map(str, files)]
    if os.geteuid() != 0:
        if not shutil.which("pkexec"):
            raise UpdateError("pkexec is not installed: there is no way to ask for the password")
        _say("The password is asked for by the desktop")
        command.insert(0, "pkexec")
    status = subprocess.run(command, check=False).returncode
    if command[0] == "pkexec" and status in _NOT_AUTHORIZED:
        raise UpdateError("the password was not given: nothing was changed")
    if status != 0:
        raise UpdateError(f"{manager.install[0]} failed (status {status})")


def update(*, prereleases: bool) -> None:
    """Install the newer versions of the packages of Retrobox that are here."""
    if os.environ.get("RETROBOX_SESSION") in ("labwc", "openbox"):
        raise UpdateError("a Retrobox console is updated with retrobox-update")
    manager = _manager()
    with tempfile.TemporaryDirectory(prefix="retrobox-update-") as folder:
        workdir = Path(folder)
        workdir.chmod(0o755)  # apt reads the files with a user of its own
        files = list(_new_files(manager, workdir, prereleases=prereleases))
        if files:
            _install(manager, files)
        _say("Retrobox is up to date")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; the exit status."""
    parser = argparse.ArgumentParser(prog="retrobox --update", description=__doc__)
    parser.add_argument("--allow-prereleases", action="store_true")
    options = parser.parse_args(argv)
    try:
        update(prereleases=options.allow_prereleases)
    except (UpdateError, InstallError) as err:
        print(f"[retrobox] {err}", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
