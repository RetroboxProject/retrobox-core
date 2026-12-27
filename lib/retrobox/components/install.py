"""Install a component from its AppImage, or remove it.

An AppImage (``retrostation-<machine>.AppImage``) has the component's
``component.ini`` at its root: see ``components/README.md``. It is unpacked as
``<components dir>/<name>``, where retrobox-core finds it (a checkout's
``components/`` by default; ``RETROBOX_COMPONENTS_DIR`` moves it), so it needs no
FUSE. Nothing else is written: what needs root (udev rules, polkit, PAM, system
units) only comes with the components that install themselves in it.

It must have a valid manifest, for this machine's architecture, and when a
``SHA256SUMS`` sits next to it (or ``--sha256`` is given) it must match, which
is checked first: an AppImage unpacks itself, so it runs. The new folder
replaces the old one in one rename, so a failed install leaves the installed
component as it was.
"""

from __future__ import annotations

import hashlib
import platform
import shutil
import subprocess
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
    """The AppImage as a local file, and the sum its SHA256SUMS gives it (None: no SHA256SUMS)."""
    if "://" in source:
        name = PurePosixPath(urllib.parse.urlparse(source).path).name or "component.AppImage"
        appimage = workdir / name
        _download(source, appimage)
        sums_file = workdir / "SHA256SUMS"
        try:
            _download(urllib.parse.urljoin(source, "SHA256SUMS"), sums_file)
        except InstallError:
            return appimage, None
    else:
        appimage = Path(source).expanduser()
        if not appimage.is_file():
            raise InstallError(f"{source}: no such file")
        name = appimage.name
        sums_file = appimage.with_name("SHA256SUMS")
        if not sums_file.is_file():
            return appimage, None
    expected = _expected_sum(sums_file.read_text(encoding="utf-8", errors="replace"), name)
    if expected is None:
        raise InstallError(f"{name} is not in the SHA256SUMS next to it")
    return appimage, expected


def _unpack(appimage: Path, workdir: Path) -> Path:
    """Unpack into ``workdir``; the component's folder."""
    program = workdir / appimage.name  # a copy: it may not be executable where it is
    try:
        shutil.copyfile(appimage, program)
        program.chmod(0o755)
        subprocess.run(
            [program, "--appimage-extract"], cwd=workdir, check=True, capture_output=True
        )
    except (subprocess.CalledProcessError, OSError) as err:
        raise InstallError(f"{appimage.name}: cannot unpack it: {err}") from err
    folder = workdir / "squashfs-root"
    if not (folder / MANIFEST).is_file():
        raise InstallError(f"{appimage.name}: no {MANIFEST}: not a Retrobox component")
    return folder


def _remove_renamed(component: Component) -> None:
    """Remove what the same package had installed with another name."""
    for manifest in component.root.parent.glob(f"*/{MANIFEST}"):
        other = read_manifest(manifest, unpacked=True)
        if other and other.root != component.root and other.package == component.package != "":
            shutil.rmtree(other.root, ignore_errors=True)


def install(  # pylint: disable=too-many-locals  # one transaction, step by step
    source: str, *, sha256: str = "", force_arch: bool = False
) -> Installed:
    """Install (or update) the component of ``source``, a file or a URL."""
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
        appimage, expected = _fetch(source, download_dir)
        if sha256:
            expected = sha256.lower()
        if expected is not None and _sha256(appimage) != expected:
            raise InstallError(f"{appimage.name} does not match its SHA-256 sum")
        folder = _unpack(appimage, unpack_dir)
        component = read_manifest(folder / MANIFEST, unpacked=True)
        if component is None:
            raise InstallError(f"{appimage.name}: its {MANIFEST} has no valid name")
        if component.arch not in ("all", machine_arch()) and not force_arch:
            raise InstallError(
                f"{component.name} is built for {component.arch}, this machine is {machine_arch()}"
            )
        final = destination / component.name
        previous = read_manifest(final / MANIFEST, unpacked=True) if final.exists() else None
        old = workdir / "old"
        if final.exists():
            final.rename(old)
        try:
            folder.rename(final)
        except OSError as err:
            if old.exists():
                old.rename(final)
            raise InstallError(f"cannot install into {final}: {err}") from err
        installed = read_manifest(final / MANIFEST, unpacked=True)
        assert installed is not None  # it was read above
        _remove_renamed(installed)
        replaced = "" if not old.exists() else (previous.version or "?") if previous else "?"
        return Installed(installed, replaced)


def remove(name: str) -> Path:
    """Remove a component installed from its AppImage; the folder it was in."""
    for directory in components_dirs():
        folder = directory / name
        if (folder / MANIFEST).is_file():
            try:
                shutil.rmtree(folder)
            except OSError as err:
                raise InstallError(f"cannot remove {folder}: {err} (needs sudo?)") from err
            return folder
    raise InstallError(
        f"no {name} component installed from an AppImage "
        "(MangoHud and the ones of a console have their own way)"
    )
