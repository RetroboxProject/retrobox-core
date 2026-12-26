"""``retrobox --update``: the packages of Retrobox on a desktop."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest

from conftest import run_retrobox_module
from retrobox.update import _Apt

if TYPE_CHECKING:
    import subprocess
    from collections.abc import Iterator
    from pathlib import Path

_TOOLS = {
    "dpkg": """
case "$1" in
--print-architecture) echo amd64 ;;
--compare-versions) [ "$2" != "$4" ] && [ "$(printf '%s\\n' "$2" "$4" | sort -V | tail -n 1)" = "$2" ] ;;
esac""",
    "dpkg-query": """
case "$4" in
retrobox-core) echo "installed 0.1.0" ;;
retrostation) echo "installed 0.2.0-1DISTRO" ;;
*) exit 1 ;;
esac""",
    "pkexec": 'echo "pkexec $*" >>"$LOG"; [ -z "$DENY" ] || exit 126; exec "$@"',
    "apt-get": 'echo "apt-get $*" >>"$LOG"; for file; do :; done; [ -r "$file" ]',
}


class _Site:  # pylint: disable=too-few-public-methods  # what the fixture gives
    """The releases of GitHub, served from a folder."""

    def __init__(self, root: Path, url: str) -> None:
        self._root = root
        self.url = url

    def release(self, package: str, names: list[str], *, spoiled: str = "") -> None:
        """One release of a package, with those files."""
        files = self._root / "files" / package
        files.mkdir(parents=True)
        sums = ""
        for name in names:
            content = name.encode()
            (files / name).write_bytes(content)
            digest = hashlib.sha256(b"other" if name == spoiled else content).hexdigest()
            sums += f"{digest}  {name}\n"
        (files / "SHA256SUMS").write_text(sums, encoding="utf-8")
        answer = self._root / "repos" / "RetroboxProject" / package / "releases"
        answer.parent.mkdir(parents=True)
        answer.write_text(json.dumps([{
            "draft": False, "prerelease": False,
            "assets": [
                {"name": name, "browser_download_url": f"{self.url}/files/{package}/{name}"}
                for name in (*names, "SHA256SUMS")
            ],
        }]), encoding="utf-8")


@pytest.fixture(name="site")
def _site(tmp_path: Path) -> Iterator[_Site]:
    root = tmp_path / "site"
    root.mkdir()
    handler = partial(SimpleHTTPRequestHandler, directory=root)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield _Site(root, f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()


def _distro() -> str:
    """The one of this machine, as the names of the files say it."""
    if not shutil.which("dpkg"):
        pytest.skip("not a Debian")
    return str(vars(_Apt())["_distro"])


def _update(
    site: _Site, root: Path, **variables: str
) -> tuple[subprocess.CompletedProcess[str], str]:
    tools = root / "tools"
    tools.mkdir()
    for name, script in _TOOLS.items():
        script = script.replace("DISTRO", _distro())
        (tools / name).write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        (tools / name).chmod(0o755)
    log = root / "log"
    log.touch()
    result = run_retrobox_module(root, "retrobox.update", check=False, env={
        "PATH": f"{tools}:/usr/bin:/bin", "LOG": str(log),
        "RETROBOX_GITHUB_API": site.url, **variables,
    })
    return result, log.read_text(encoding="utf-8")


def test_the_newer_packages_are_installed(site: _Site, tmp_path: Path) -> None:
    """The last version for this architecture and this distribution, of what is installed."""
    distro = _distro()
    site.release("retrobox-core", ["retrobox-core_0.1.0_all.deb"])
    site.release("retrostation", [
        f"retrostation_0.3.0-1{distro}_amd64.deb", f"retrostation_0.10.0-1{distro}_amd64.deb",
        f"retrostation_0.11.0-1{distro}_arm64.deb", "retrostation_0.12.0-1deb9_amd64.deb",
        "retrostation-0.13.0-1.fc43.x86_64.rpm",
    ])
    result, log = _update(site, tmp_path)
    assert result.returncode == 0, result.stderr
    assert f"retrostation 0.2.0-1{distro} -> 0.10.0-1{distro}" in result.stdout
    assert "retrobox-core 0.1.0 is up to date" in result.stdout
    assert log.splitlines()[-1].startswith("apt-get install -y")
    assert log.splitlines()[-1].endswith(f"/retrostation_0.10.0-1{distro}_amd64.deb")
    assert "retrobox-core_" not in log


def test_a_spoiled_file_is_not_installed(site: _Site, tmp_path: Path) -> None:
    """Its checksum is another one."""
    name = f"retrostation_0.3.0-1{_distro()}_amd64.deb"
    site.release("retrobox-core", [])
    site.release("retrostation", [name], spoiled=name)
    result, log = _update(site, tmp_path)
    assert result.returncode == 1
    assert "is not the file of its release" in result.stderr
    assert not log


@pytest.mark.skipif(os.geteuid() == 0, reason="root is not asked for a password")
def test_without_the_password_nothing_changes(site: _Site, tmp_path: Path) -> None:
    """pkexec says that nobody gave it."""
    site.release("retrobox-core", [])
    site.release("retrostation", [f"retrostation_0.3.0-1{_distro()}_amd64.deb"])
    result, log = _update(site, tmp_path, DENY="1")
    assert result.returncode == 1
    assert "the password was not given" in result.stderr
    assert "apt-get install" in log
    assert not log.startswith("apt-get")


def test_a_console_is_not_updated_here(site: _Site, tmp_path: Path) -> None:
    """It has retrobox-update, that updates all of it."""
    result, log = _update(site, tmp_path, RETROBOX_SESSION="labwc")
    assert result.returncode == 1
    assert "retrobox-update" in result.stderr
    assert not log
