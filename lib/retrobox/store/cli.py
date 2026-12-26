"""Command line of the store, compatible with ``batocera-store``.

EmulationStation runs these, reading the output: ``list`` prints XML (a table on
a terminal), and the operations print progress lines ``<text> >>><percent>``;
when one fails, its last line says why (EmulationStation shows the last line).

Several repositories are behind it: the RetroBat bezels and Retrobox's shaders
(.github), batocera's store, and RetroArch's cores from the libretro buildbot
(retrobox.cores), whose packages are named after the core's file
(``snes9x_libretro``). A repository that can't be reached doesn't hide the
others: ``list`` adds an ``<error>`` for it.
"""

from __future__ import annotations

import argparse
import logging
import sys
from typing import TYPE_CHECKING

from retrobox.configgen.utils.logger import setup_logging
from retrobox.cores import CoreError, Cores, migrate_legacy_cores
from retrobox.paths import LOGS

from .github import github_stores
from .store import Store, StoreError
from .xmlout import (
    CORE_PACKAGE_SUFFIX,
    CORES_REPOSITORY,
    add_cores,
    add_error,
    add_packages,
    new_listing,
    render_repositories,
    to_text,
)

if TYPE_CHECKING:
    from collections.abc import Callable


_logger = logging.getLogger(__name__)


def _make_reporter() -> Callable[[str, int], None]:
    """A progress report that prints the way EmulationStation expects it."""
    last: tuple[str, int] | None = None

    def report(text: str, percent: int) -> None:
        nonlocal last
        if (text, percent) == last:
            return
        last = (text, percent)
        print(f"{text} >>>{percent}" if percent >= 0 else text, flush=True)

    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="retrobox-store",
        description="Install and remove content (music, bezels, shaders, homebrew...).",
    )
    parser.add_argument(
        "--repository",
        metavar="URL",
        help="batocera's repository (default: its store, or $RETROBOX_STORE_REPO)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the packages (XML unless on a terminal)")
    commands.add_parser("list-repositories", help="list the repositories (XML)")
    commands.add_parser("refresh", help="download the list of packages again")
    commands.add_parser("update", help="update the installed packages")
    commands.add_parser("clean", help="delete the leftover downloads")
    commands.add_parser("clean-all", help="delete every download and the cached list")
    for name, text in (("install", "install packages"), ("remove", "remove packages")):
        command = commands.add_parser(name, help=f"{text} (a core: <core>{CORE_PACKAGE_SUFFIX})")
        command.add_argument("package", nargs="+")
    commands.add_parser(
        "install-base-cores",
        help="install RetroArch's base cores, unless a core is installed (its installer runs this)",
    )
    return parser


class _Repositories:
    """The stores (the last one, batocera's) and RetroArch's cores."""

    def __init__(self, stores: list[Store], cores: Cores) -> None:
        self.stores = stores
        self.cores = cores
        # cores still inside RetroArch's app/ (older installs) are listed as installed too
        migrate_legacy_cores(cores=cores.cores)

    def _store_of(self, name: str) -> Store:
        """The store of a package (batocera's takes any name)."""
        return next(store for store in self.stores if store.offers(name))

    def install(self, name: str) -> None:
        """Install (or update) a package or a core."""
        if name.endswith(CORE_PACKAGE_SUFFIX):
            self.cores.install(name.removesuffix(CORE_PACKAGE_SUFFIX))
        else:
            self._store_of(name).install(name)

    def remove(self, name: str) -> None:
        """Remove a package or a core."""
        if name.endswith(CORE_PACKAGE_SUFFIX):
            self.cores.remove(name.removesuffix(CORE_PACKAGE_SUFFIX))
        else:
            self._store_of(name).remove(name)

    def listing(self) -> str:
        """``<packages>`` with every repository, and an ``<error>`` for each one that failed."""
        root = new_listing()
        for store in self.stores:
            try:
                add_packages(root, store)
            except StoreError as error:
                add_error(root, store.name, str(error))
        installed = self.cores.installed()
        try:
            catalog = self.cores.catalog()
        except CoreError as error:
            catalog = {}
            add_error(root, CORES_REPOSITORY, str(error))
        else:
            if last_error := self.cores.last_error():
                add_error(root, CORES_REPOSITORY, f"the list of cores may be old: {last_error}")
        add_cores(root, catalog, installed, self.cores.describe, self._size_kb)
        return to_text(root)

    def _size_kb(self, core: str) -> int:
        try:
            return (self.cores.cores / f"{core}_libretro.so").stat().st_size // 1024
        except OSError:
            return 0

    def table(self) -> None:
        """Every repository as plain text, for a person."""
        for store in self.stores:
            installed = store.installed.all()
            try:
                catalog = store.catalog()
            except StoreError as error:
                _fail(error)
                continue
            for name, package in sorted(catalog.items()):
                mark = "*" if name in installed else " "
                print(f"{mark} {name} {package.version}\n      {package.description}")
        cores = self.cores.installed()
        for core, build in sorted(self.cores.catalog().items()):
            mark = "*" if core in cores else " "
            description = self.cores.describe(core).get("display_name", core)
            print(f"{mark} {core}{CORE_PACKAGE_SUFFIX} {build.date}\n      {description}")

    def refresh(self) -> int:
        """Download the lists again; 1 if one of them failed."""
        status = 0
        for repository in (*self.stores, self.cores):
            try:
                repository.refresh()
            except (StoreError, CoreError) as error:
                _fail(error)
                status = 1
        return status

    def update(self) -> int:
        """Update every installed package and core that has a newer version."""
        status = self.refresh()
        updates: list[tuple[Callable[[str], None], str]] = []
        for repository in (*self.stores, self.cores):
            try:
                updates += [(repository.install, name) for name in repository.outdated()]
            except (StoreError, CoreError) as error:
                _fail(error)
                status = 1
        for install, name in updates:
            try:
                install(name)
            except (StoreError, CoreError) as error:
                _fail(f"{name}: {error}")
                status = 1
        return status


def _fail(error: Exception | str) -> None:
    """Report a failure: in the log, and on stdout, where EmulationStation reads it."""
    _logger.error("%s", error)
    print(f"Error: {error}", flush=True)


def _install_base_cores(cores: Cores) -> int:
    """The base cores, for RetroArch's installer (nothing if a core is installed)."""
    cores.refresh()
    failed = cores.install_base()
    if failed:
        _fail(f"could not install the cores {', '.join(failed)}")
        return 1
    return 0


def _run(args: argparse.Namespace, repositories: _Repositories) -> int:
    """Run the command; StoreError and CoreError are for the caller to report."""
    match args.command:
        case "list":
            if sys.stdout.isatty():
                repositories.table()
            else:
                print(repositories.listing())
        case "list-repositories":
            print(render_repositories(repositories.stores))
        case "refresh":
            return repositories.refresh()
        case "update":
            return repositories.update()
        case "install" | "remove":
            change = repositories.install if args.command == "install" else repositories.remove
            for name in args.package:
                change(name)
        case "install-base-cores":
            return _install_base_cores(repositories.cores)
        case "clean" | "clean-all":
            for store in repositories.stores:
                store.clean(everything=args.command == "clean-all")
    return 0


def _keep_logs_off_stdout() -> None:
    """Send no log line to stdout (they stay in the log file), as a listing is XML only."""
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and handler.stream is sys.stdout:
            handler.setLevel(logging.CRITICAL + 1)


def main(argv: list[str] | None = None) -> int:
    """Run ``retrobox-store``; returns the exit status."""
    args = _build_parser().parse_args(argv)
    with setup_logging(LOGS / "retrobox-store.log"):
        # a listing is read by a program: nothing but the XML on stdout
        quiet = args.command in ("list", "list-repositories")
        if quiet:
            _keep_logs_off_stdout()
        report = None if quiet else _make_reporter()
        stores = [*github_stores(report), Store(args.repository, report=report)]
        repositories = _Repositories(stores, Cores(report=report))
        try:
            return _run(args, repositories)
        except (StoreError, CoreError) as error:
            _fail(error)
            return 1
