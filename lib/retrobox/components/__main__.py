"""retrobox's component actions (``bin/retrobox`` runs them).

    python3 -m retrobox.components list               the components found, and what they lack
    python3 -m retrobox.components install SRC...     install or update components from their
                                                      tarballs (files or URLs)
    python3 -m retrobox.components remove NAME...     remove components installed from a tarball
"""

from __future__ import annotations

import argparse
import sys

from retrobox.paths._components import discover

from . import core_version, problems
from .install import InstallError, install, machine_arch, remove, target_dir


def _list() -> int:
    found = discover()
    version = core_version() or "(version unknown)"
    print(f"core {version}; components from tarballs go in {target_dir()}")
    if not found:
        print("No components found.")
        return 0
    issues = problems(found.values())
    width = max(len(name) for name in found)
    for name, component in sorted(found.items()):
        if component.compat:
            where = "package (no manifest of its own)"
        elif component.from_tarball:
            where = f"tarball: {component.root}"
        else:
            where = f"package: {component.root}"
        print(f"{name.ljust(width)}  {component.version or '?':<14} {where}")
        if component.capabilities:
            print(f"{' ' * width}  provides: {', '.join(component.capabilities)}")
        for problem in issues:
            if problem.component == name:
                print(f"{' ' * width}  [WARN] {problem.message}")
    return 1 if issues else 0


def _install(sources: list[str], sha256: str, any_arch: bool) -> int:
    status = 0
    for source in sources:
        try:
            done = install(source, sha256=sha256, force_arch=any_arch)
        except InstallError as err:
            print(f"[ERR ] {source}: {err}", file=sys.stderr)
            status = 1
            continue
        component = done.component
        before = f" (was {done.replaced})" if done.replaced else ""
        print(f"[ OK ] {component.name} {component.version or '?'}{before} in {component.root}")
        for problem in problems([component]):
            print(f"[WARN] {component.name}: {problem.message}", file=sys.stderr)
    return status


def _remove(names: list[str]) -> int:
    status = 0
    for name in names:
        try:
            folder = remove(name)
        except InstallError as err:
            print(f"[ERR ] {name}: {err}", file=sys.stderr)
            status = 1
            continue
        print(f"[ OK ] {name} removed ({folder})")
    return status


def main(argv: list[str] | None = None) -> int:
    """Entry point; the exit status."""
    parser = argparse.ArgumentParser(prog="retrobox", description="Retrobox's components")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="list the components and what they lack")
    to_install = actions.add_parser("install", help="install or update components from tarballs")
    to_install.add_argument("sources", nargs="+", metavar="FILE|URL")
    to_install.add_argument("--sha256", default="", help="the tarball's SHA-256 (one tarball)")
    to_install.add_argument(
        "--any-arch", action="store_true",
        help=f"install a tarball built for another architecture than {machine_arch()}",
    )
    to_remove = actions.add_parser("remove", help="remove components installed from a tarball")
    to_remove.add_argument("names", nargs="+", metavar="NAME")
    args = parser.parse_args(argv)

    if args.action == "list":
        return _list()
    if args.action == "install":
        if args.sha256 and len(args.sources) > 1:
            parser.error("--sha256 takes one tarball")
        return _install(args.sources, args.sha256, args.any_arch)
    return _remove(args.names)


if __name__ == "__main__":
    sys.exit(main())
