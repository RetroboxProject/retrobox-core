"""Where Retrobox's components are, and what each one says about itself.

A component is a separate project that plugs into retrobox-core: the
frontend (retrobox-emulationstation), the patched MangoHud, the overlay, the
system settings and sessions, the greeter... Each one describes itself in a
``component.ini`` at its root (its *manifest*, see ``components/README.md``):
its name and version, the commands and capabilities it provides, the other
components it needs, the daemons Retrobox runs for it with the frontend and
the settings pages it adds to ``retrobox --settings``. retrobox-core reads
the manifests instead of knowing the components by name.

A component's root (the folder of its ``component.ini``) is found in, by
priority (the first one of a name wins):

1. ``$RETROBOX_COMPONENTS_DIR`` (``:``-separated), else
   ``<install dir>/components``: components installed from their tarball
   (``retrobox --install-component``), a checkout's included;
2. ``<data dir>/retrobox/components`` of each of ``$XDG_DATA_DIRS``
   (``/usr/local/share`` and ``/usr/share``): where the components'
   packages put their manifest and data. Their commands are in the PATH;
3. ``<install dir>/share/components-compat/<name>.ini``: manifests that
   retrobox-core keeps for releases of a component made before it had its
   own. One counts only when every command it lists is in the PATH, and it
   has no root of its own (no data, no settings pages). Remove one once the
   component's packages ship their manifest.

Nothing here logs, imports the rest of ``retrobox.paths`` or writes: it runs
at import time, before logging exists.
"""

from __future__ import annotations

import configparser
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from ._base import RETROBOX_ROOTDIR, SHARE_DIR

MANIFEST: Final = "component.ini"
COMPONENTS_DIR_VARIABLE: Final = "RETROBOX_COMPONENTS_DIR"
DEFAULT_COMPONENTS_DIR: Final = RETROBOX_ROOTDIR / "components"
COMPAT_DIR: Final = SHARE_DIR / "components-compat"
# A version a build has not filled in yet (a checkout): its requirements
# can't be checked against it.
_PLACEHOLDER_RE: Final = re.compile(r"^@[A-Z_]+@$")
_NAME_RE: Final = re.compile(r"^[a-z0-9][a-z0-9-]*$")


@dataclass(frozen=True, slots=True)
class Service:
    """A daemon Retrobox runs for a component as long as the frontend runs.

    ``argv`` may hold ``{parent_pid}`` (Retrobox's PID: the daemon must stop
    when that process ends). ``systemd_unit`` is a user unit that runs the
    same daemon, used instead when the component comes from a package and
    the user manager is there; it reads its environment from ``env_file``,
    a name in Retrobox's runtime directory (``%t/retrobox``).
    """

    component: str
    name: str
    argv: tuple[str, ...]
    systemd_unit: str = ""
    env_file: str = ""


@dataclass(frozen=True, slots=True)
class Component:  # pylint: disable=too-many-instance-attributes
    """One component, as its manifest describes it."""

    name: str
    root: Path
    package: str = ""
    summary: str = ""
    version: str = ""  # "" when unknown (a checkout)
    arch: str = "all"
    requires: dict[str, str] = field(default_factory=dict)  # name -> minimum version ("" any)
    commands: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    services: tuple[Service, ...] = ()
    settings_pages: tuple[Path, ...] = ()
    settings_i18n: Path | None = None
    session_steps: Path | None = None
    from_tarball: bool = False  # in a components directory (else a package's)
    compat: bool = False  # one of share/components-compat (no root of its own)

    def command(self, name: str) -> str | None:
        """One of its commands: its own ``bin/``, else the PATH."""
        own = self.root / "bin" / name
        if own.is_file() and os.access(own, os.X_OK):
            return str(own)
        return shutil.which(name)


def components_dirs() -> tuple[Path, ...]:
    """The directories that hold tarball components (``<name>/component.ini``)."""
    raw = os.environ.get(COMPONENTS_DIR_VARIABLE, "").strip()
    if not raw:
        return (DEFAULT_COMPONENTS_DIR,)
    return tuple(Path(part) for part in raw.split(":") if part.strip())


def _package_dirs() -> tuple[Path, ...]:
    raw = os.environ.get("XDG_DATA_DIRS", "").strip() or "/usr/local/share:/usr/share"
    return tuple(
        Path(part) / "retrobox" / "components"
        for part in dict.fromkeys(raw.split(":"))
        if part.strip()
    )


def _words(value: str) -> tuple[str, ...]:
    return tuple(word for word in re.split(r"[\s,]+", value.strip()) if word)


def _clean(value: str) -> str:
    """A manifest value without a trailing ``; comment`` or ``# comment``."""
    for marker in (" ;", "\t;", " #", "\t#"):
        cut = value.find(marker)
        if cut != -1:
            value = value[:cut]
    return value.strip()


def _relative(root: Path, value: str) -> Path | None:
    """A path of the manifest, inside the component (None if it leaves it)."""
    value = _clean(value)
    if not value:
        return None
    path = (root / value).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None
    return path


def read_manifest(
    path: Path, *, from_tarball: bool = False, compat: bool = False
) -> Component | None:
    """The component a ``component.ini`` describes; None if it is not one."""
    parser = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";", "#"))
    try:
        parser.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    name = parser.get("component", "name", fallback="").strip()
    if not _NAME_RE.match(name):
        return None
    root = path.parent
    version = parser.get("component", "version", fallback="").strip()
    if _PLACEHOLDER_RE.match(version):
        version = ""
    services = tuple(
        Service(
            component=name,
            name=section.split(":", 1)[1].strip(),
            argv=_words(parser.get(section, "exec", fallback="")),
            systemd_unit=_clean(parser.get(section, "systemd_unit", fallback="")),
            env_file=_clean(parser.get(section, "env_file", fallback="")),
        )
        for section in parser.sections()
        if section.startswith("service:") and parser.get(section, "exec", fallback="").strip()
    )
    pages = tuple(
        page
        for value in _words(parser.get("settings", "pages", fallback=""))
        if (page := _relative(root, value)) is not None
    )
    arch = parser.get("component", "arch", fallback="all").strip()
    return Component(
        name=name,
        root=root,
        package=parser.get("component", "package", fallback="").strip(),
        summary=parser.get("component", "summary", fallback="").strip(),
        version=version,
        arch="all" if _PLACEHOLDER_RE.match(arch) or not arch else arch,
        requires={
            key: _clean(value)
            for key, value in (parser.items("requires") if parser.has_section("requires") else [])
        },
        commands=_words(parser.get("provides", "commands", fallback="")),
        capabilities=_words(parser.get("provides", "capabilities", fallback="")),
        services=services,
        settings_pages=pages,
        settings_i18n=_relative(root, parser.get("settings", "i18n", fallback="")),
        session_steps=_relative(root, parser.get("session", "steps", fallback="")),
        from_tarball=from_tarball,
        compat=compat,
    )


def discover() -> dict[str, Component]:
    """Every component found, by name, in the order of priority above."""
    found: dict[str, Component] = {}
    for base, from_tarball in [
        *((directory, True) for directory in components_dirs()),
        *((directory, False) for directory in _package_dirs()),
    ]:
        try:
            manifests = sorted(base.glob(f"*/{MANIFEST}"))
        except OSError:
            continue
        for manifest in manifests:
            component = read_manifest(manifest, from_tarball=from_tarball)
            if component is not None and component.name not in found:
                found[component.name] = component
    try:
        compat_manifests = sorted(COMPAT_DIR.glob("*.ini"))
    except OSError:
        compat_manifests = []
    for manifest in compat_manifests:
        component = read_manifest(manifest, compat=True)
        if (
            component is not None
            and component.name not in found
            and component.commands
            and all(shutil.which(command) for command in component.commands)
        ):
            found[component.name] = component
    return found


def component_root(name: str) -> Path | None:
    """The root of the component ``name``, if it is installed."""
    component = discover().get(name)
    return component.root if component is not None and not component.compat else None


def find_command(name: str) -> str | None:
    """A command of a component: in the tarball components' ``bin/`` first
    (they may be newer than a package's, or the only ones), else the PATH."""
    for component in discover().values():
        if component.from_tarball:
            candidate = component.root / "bin" / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return shutil.which(name)


def bin_dirs() -> tuple[Path, ...]:
    """The ``bin/`` folders of the tarball components, for the PATH."""
    return tuple(
        component.root / "bin"
        for component in discover().values()
        if component.from_tarball and (component.root / "bin").is_dir()
    )
