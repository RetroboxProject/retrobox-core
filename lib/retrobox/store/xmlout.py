"""The listings of the store, in the XML EmulationStation reads.

``<packages>`` lists the packages of every store and RetroArch's cores, each one
with its repository (a tab of the Content Downloader, but the cores', which
retrostation leaves out), and an ``<error>`` for each repository that could not
be read, which it shows.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from retrobox.cores.buildbot import Build

    from .store import Store

CORES_REPOSITORY = "libretro"
"""The repository (Content Downloader tab) of RetroArch's cores."""
CORE_PACKAGE_SUFFIX = "_libretro"
"""A core's package name is its file's: ``snes9x_libretro``."""


def _text(parent: ET.Element, tag: str, value: object) -> None:
    ET.SubElement(parent, tag).text = str(value)


def new_listing() -> ET.Element:
    """An empty ``<packages>``."""
    return ET.Element("packages")


def add_packages(root: ET.Element, store: Store) -> None:
    """Add the packages of a store to ``<packages>``."""
    all_installed = store.installed.all()
    for name, package in sorted(store.catalog().items()):
        element = ET.SubElement(root, "package")
        _text(element, "name", package.name)
        _text(element, "repository", store.name)
        _text(element, "available_version", package.version)
        _text(element, "description", package.description)
        _text(element, "url", package.url)
        _text(element, "packager", package.packager)
        _text(element, "download_size", package.download_size_kb)
        _text(element, "installed_size", package.installed_size_kb)
        _text(element, "arch", package.arch)
        _text(element, "preview_url", store.preview_url(package))
        status = ET.SubElement(element, "status")
        if (installed := all_installed.get(name)) is None:
            status.text = "none"
        else:
            status.text = "installed"
            status.set("version", installed.version)
            newer = store.is_newer(package.version, installed.version)
            status.set("need_update", "true" if newer else "false")
        for group in package.groups:
            _text(element, "group", group)
        for licence in package.licenses:
            _text(element, "license", licence)


def add_cores(
    root: ET.Element,
    catalog: Mapping[str, Build],
    installed: Mapping[str, str],
    describe: Callable[[str], Mapping[str, str]],
    size_kb: Callable[[str], int],
) -> None:
    """Add RetroArch's cores (the buildbot's and the installed ones) to ``<packages>``.

    Args:
        root: The ``<packages>`` element.
        catalog: The cores the buildbot offers, by name.
        installed: The installed cores and their build (``""``: not known).
        describe: The .info of a core.
        size_kb: The size of an installed core, in KiB.
    """
    for core in sorted(set(catalog) | set(installed)):
        info = describe(core)
        build = catalog.get(core)
        element = ET.SubElement(root, "package")
        _text(element, "name", core + CORE_PACKAGE_SUFFIX)
        _text(element, "repository", CORES_REPOSITORY)
        _text(element, "available_version", build.date if build else "")
        _text(element, "description", info.get("display_name") or core)
        _text(element, "url", "https://docs.libretro.com/")
        _text(element, "packager", "libretro buildbot" if build else "local")
        _text(element, "download_size", 0)
        _text(element, "installed_size", size_kb(core) if core in installed else 0)
        _text(element, "arch", "any")
        status = ET.SubElement(element, "status")
        if core in installed:
            version = installed[core]
            status.text = "installed"
            status.set("version", version.split(" ")[0] if version else "unknown")
            newer = bool(build and version and build.version != version)
            status.set("need_update", "true" if newer else "false")
        else:
            status.text = "none"
        _text(element, "group", info.get("manufacturer") or "other")
        if info.get("license"):
            _text(element, "license", info["license"])


def add_error(root: ET.Element, repository: str, message: str) -> None:
    """Say that a repository could not be read (or only from an old list)."""
    ET.SubElement(root, "error", repository=repository).text = message


def to_text(root: ET.Element) -> str:
    """The listing as a document."""
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=False)


def render_repositories(stores: Iterable[Store]) -> str:
    """The repositories as ``<repositories>``."""
    root = ET.Element("repositories")
    for store in stores:
        ET.SubElement(root, "repository", name=store.name, server=store.repository)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode")
