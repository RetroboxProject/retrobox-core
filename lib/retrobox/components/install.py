"""Install a component from its tarball into the components directory, or remove it.

The tarball (``retrobox-<name>-<version>-<arch>.tar.gz``, see
``components/README.md``) holds one folder, ``<name>/``, with the
component's ``component.ini`` at its root. It is unpacked as
``<components dir>/<name>``, where retrobox-core finds it (a checkout's
``components/`` by default; ``RETROBOX_COMPONENTS_DIR`` moves it). Nothing
else is written: what needs root (udev rules, polkit, PAM, systemd units)
only comes with the component's package.

A tarball is not trusted: its members are unpacked with the ``data`` filter
of :mod:`tarfile` (no absolute paths, nothing outside the folder, no device
files, no links that leave it), it must hold exactly one folder and a valid
manifest of the same name, for this machine's architecture, and when a
``SHA256SUMS`` sits next to it (or ``--sha256`` is given) it must match. The
new folder replaces the old one in one rename, so a failed install leaves the
installed component as it was.
"""

from __future__ import annotations

import hashlib
import platform
import shutil
import tarfile
import tempfile
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from retrobox.paths._components import MANIFEST, Component, components_dirs, read_manifest

_DOWNLOAD_TIMEOUT_S: Final = 60
_CHUNK: Final = 1 << 20


class InstallError(Exception):
    """A component that can't be installed or removed (the message says why)."""


@dataclass(frozen=True, slots=True)
class Installed:
    """What an install left."""

    component: Component
    replaced: str  # the version it replaced ("" none, "?" unknown)


def machine_arch() -> str:
    """This machine's architecture, as the components name it (amd64, arm64, else uname -m)."""
    machine = platform.machine().lower()
    return {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(
        machine, machine
    )


def target_dir() -> Path:
    """Where components are installed: the first components directory."""
    return components_dirs()[0]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _expected_sum(sums: str, name: str) -> str | None:
    """The sum SHA256SUMS gives ``name`` (``<hex>  <name>`` or ``<hex> *<name>`` lines)."""
    for line in sums.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1].lstrip("*") == name:
            return fields[0].lower()
    return None


def _download(url: str, destination: Path) -> None:
    if urllib.parse.urlparse(url).scheme not in ("https", "http"):
        raise InstallError(f"{url}: only http(s) URLs or local files")
    try:
        with urllib.request.urlopen(url, timeout=_DOWNLOAD_TIMEOUT_S) as response:  # noqa: S310
            with destination.open("wb") as out:
                shutil.copyfileobj(response, out, _CHUNK)
    except OSError as err:
        raise InstallError(f"cannot download {url}: {err}") from err


def _fetch(source: str, workdir: Path) -> tuple[Path, str | None]:
    """The tarball as a local file, and the sum its SHA256SUMS gives it (None: no SHA256SUMS)."""
    if "://" in source:
        name = PurePosixPath(urllib.parse.urlparse(source).path).name or "component.tar.gz"
        tarball = workdir / name
        _download(source, tarball)
        sums_file = workdir / "SHA256SUMS"
        try:
            _download(urllib.parse.urljoin(source, "SHA256SUMS"), sums_file)
        except InstallError:
            return tarball, None
    else:
        tarball = Path(source).expanduser()
        if not tarball.is_file():
            raise InstallError(f"{source}: no such file")
        name = tarball.name
        sums_file = tarball.with_name("SHA256SUMS")
        if not sums_file.is_file():
            return tarball, None
    expected = _expected_sum(sums_file.read_text(encoding="utf-8", errors="replace"), name)
    if expected is None:
        raise InstallError(f"{name} is not in the SHA256SUMS next to it")
    return tarball, expected


def _top_folder(archive: tarfile.TarFile) -> str:
    names = {PurePosixPath(member.name).parts[0] for member in archive.getmembers() if member.name}
    names.discard(".")
    if len(names) != 1:
        raise InstallError("the tarball must hold exactly one folder (the component's)")
    return names.pop()


def _unpack(tarball: Path, workdir: Path) -> Path:
    """Unpack into ``workdir``; the component's folder."""
    try:
        with tarfile.open(tarball) as archive:
            top = _top_folder(archive)
            archive.extractall(workdir, filter="data")
    except (tarfile.TarError, OSError) as err:
        raise InstallError(f"{tarball.name}: not a usable tarball: {err}") from err
    folder = workdir / top
    if not (folder / MANIFEST).is_file():
        raise InstallError(f"{tarball.name}: no {top}/{MANIFEST}: not a Retrobox component")
    return folder


def install(  # pylint: disable=too-many-locals  # one transaction, step by step
    source: str, *, sha256: str = "", force_arch: bool = False
) -> Installed:
    """Install (or update) the component of the tarball ``source`` (a file or a URL)."""
    destination = target_dir()
    try:
        destination.mkdir(parents=True, exist_ok=True)
    except OSError as err:
        raise InstallError(f"cannot create {destination}: {err} (needs sudo?)") from err
    # the work goes next to the destination, so the final rename never crosses filesystems
    with tempfile.TemporaryDirectory(prefix=".install-", dir=destination) as raw:
        workdir = Path(raw)
        download_dir = workdir / "download"
        unpack_dir = workdir / "unpack"
        download_dir.mkdir()
        unpack_dir.mkdir()
        tarball, expected = _fetch(source, download_dir)
        if sha256:
            expected = sha256.lower()
        if expected is not None and _sha256(tarball) != expected:
            raise InstallError(f"{tarball.name} does not match its SHA-256 sum")
        folder = _unpack(tarball, unpack_dir)
        component = read_manifest(folder / MANIFEST, from_tarball=True)
        if component is None or component.name != folder.name:
            raise InstallError(
                f"{tarball.name}: its {MANIFEST} has no valid name matching {folder.name}/"
            )
        if component.arch not in ("all", machine_arch()) and not force_arch:
            raise InstallError(
                f"{component.name} is built for {component.arch}, this machine is {machine_arch()}"
            )
        final = destination / component.name
        previous = read_manifest(final / MANIFEST, from_tarball=True) if final.exists() else None
        old = workdir / "old"
        if final.exists():
            final.rename(old)
        try:
            folder.rename(final)
        except OSError as err:
            if old.exists():
                old.rename(final)
            raise InstallError(f"cannot install into {final}: {err}") from err
        installed = read_manifest(final / MANIFEST, from_tarball=True)
        assert installed is not None  # it was read above
        replaced = "" if not old.exists() else (previous.version or "?") if previous else "?"
        return Installed(installed, replaced)


def remove(name: str) -> Path:
    """Remove a component installed from its tarball; the folder it was in."""
    for directory in components_dirs():
        folder = directory / name
        if (folder / MANIFEST).is_file():
            try:
                shutil.rmtree(folder)
            except OSError as err:
                raise InstallError(f"cannot remove {folder}: {err} (needs sudo?)") from err
            return folder
    raise InstallError(
        f"no {name} component installed from a tarball "
        "(one from a package is removed with the package manager)"
    )
