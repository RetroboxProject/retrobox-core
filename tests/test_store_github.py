"""The repositories of GitHub in the store (a fake GitHub, which redirects HEAD to the commit)."""

from __future__ import annotations

import io
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING

import pytest

from retrobox.store.github import GitHubStore
from retrobox.store.store import StoreError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


class _GitHub(ThreadingHTTPServer):
    """One repository: its last commit, and the files it has."""

    commit = "a" * 40
    files: dict[str, bytes] = {}

    @property
    def address(self) -> str:
        """Its URL."""
        return f"http://127.0.0.1:{self.server_port}"

    def archive(self) -> bytes:
        """The files in one folder, as GitHub packs them."""
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as archive:
            for name, data in self.files.items():
                info = tarfile.TarInfo(f"bezels-{self.commit}/{name}")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        return out.getvalue()


class _Handler(BaseHTTPRequestHandler):
    server: _GitHub

    def do_HEAD(self) -> None:  # pylint: disable=invalid-name
        """HEAD redirects to the commit."""
        self.do_GET()

    def do_GET(self) -> None:  # pylint: disable=invalid-name
        """The archive of the commit (with no size, as GitHub's)."""
        commit = f"/me/bezels/archive/{self.server.commit}.tar.gz"
        if self.path == commit:
            self.send_response(200)
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(self.server.archive())
        elif self.path == "/me/bezels/archive/HEAD.tar.gz":
            self.send_response(302)
            self.send_header("Location", commit)
            self.end_headers()
        else:
            self.send_error(404)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # pylint: disable=redefined-builtin
        """Say nothing."""


@pytest.fixture(name="github")
def _github(monkeypatch: pytest.MonkeyPatch) -> Iterator[_GitHub]:
    with _GitHub(("127.0.0.1", 0), _Handler) as server:
        server.files = {"default.png": b"1", "old/systems/nes.png": b"2"}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setenv("RETROBOX_GITHUB", server.address)
        yield server
        server.shutdown()


@pytest.fixture(name="store")
def _store(github: _GitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHubStore:
    del github
    monkeypatch.setattr("retrobox.store.github.STORE_CACHE_DIR", tmp_path / "cache")
    store = GitHubStore("me/bezels", tmp_path / "bezels", group="decorations", description="Mine")
    monkeypatch.setattr(store.installed, "_directory", tmp_path / "installed")
    return store


def test_install_update_and_remove(github: _GitHub, store: GitHubStore, tmp_path: Path) -> None:
    """The last commit goes to its directory; another commit is an update; the user's files stay."""
    target = tmp_path / "bezels"
    target.mkdir()
    (target / "mine.png").write_bytes(b"mine")

    assert store.catalog()["bezels"].version == "aaaaaaa"
    store.install("bezels")
    assert (target / "old" / "systems" / "nes.png").read_bytes() == b"2"
    assert not store.outdated()

    github.commit = "b" * 40
    github.files = {"default.png": b"3"}
    assert not store.outdated()  # the list is the one of the last refresh
    store.refresh()
    assert store.outdated() == ["bezels"]
    store.install("bezels")
    assert (target / "default.png").read_bytes() == b"3"
    assert not (target / "old").exists()

    store.remove("bezels")
    assert [path.name for path in target.iterdir()] == ["mine.png"]
    assert not list((tmp_path / "cache").rglob("*.tar.gz"))


def test_unreachable(store: GitHubStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """With no connection it says so."""
    monkeypatch.setattr(store, "repository", "http://127.0.0.1:9/me/bezels/")
    with pytest.raises(StoreError, match="cannot reach"):
        store.catalog()
