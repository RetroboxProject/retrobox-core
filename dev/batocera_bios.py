"""Compare the BIOS declared in share/systems with batocera's list.

batocera keeps the BIOS of its systems in ``batocera-systems`` (a Python
script of batocera.linux). Retrobox declares its own, in the ``bios:`` block
of each system's YAML (see lib/retrobox/bios.py), which is the reference;
this tool only says where batocera knows more::

    python3 dev/batocera_bios.py               # files and MD5s batocera has and we lack
    python3 dev/batocera_bios.py --draft fds   # a draft bios: block for one system
    python3 dev/batocera_bios.py --source FILE # a local copy instead of downloading it

A file batocera lists is reported when no declaration of the same system
names it, and a MD5 when the declaration of that file lacks it. What batocera
lists for emulators Retrobox doesn't have is left out, here and when Retrobox
adds that list to its own (see lib/retrobox/batocera_bios.py). A draft
makes every file optional: which ones an emulator can't run without, and
which are alternatives of one another (one_of), is decided by hand.

Run it from the repository root (it reads the systems with retrobox.bios).
It exits with 1 when there are differences and 2 when batocera's list can't
be read, so CI (.github/workflows/upstream.yml) tells one from the other.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "lib"))

# pylint: disable=wrong-import-position  # they need the path above
from retrobox.batocera_bios import download, files_of, read_systems
from retrobox.bios import BiosError, parse


def read_batocera(source: str | None) -> dict[str, Any]:
    """batocera's systems, from its repository or from a local copy of batocera-systems."""
    return read_systems(Path(source).read_text(encoding="utf-8")) if source else download()


def our_systems() -> dict[str, Path]:
    """Every system YAML of share/systems, by system name."""
    return {path.stem: path for path in (REPO_ROOT / "share" / "systems").rglob("*.yaml")}


def _content(path: Path) -> dict[str, Any]:
    """The settings of the system of a YAML."""
    # pylint: disable-next=import-outside-toplevel
    import yaml

    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get(path.stem) or {}


def declared(system: str, content: dict[str, Any]) -> dict[str, set[str]]:
    """The files the bios: block of a system declares, with their MD5s."""
    files: dict[str, set[str]] = defaultdict(set)
    for requirement in parse(system, content):
        for bios_file in requirement.files:
            files[bios_file.path].update(bios_file.md5)
    return dict(files)


def report(batocera: dict[str, Any]) -> int:
    """Print what batocera has and our declarations lack; 1 if anything."""
    ours = our_systems()
    differences = 0
    for system in sorted(batocera):
        if system not in ours:
            continue
        content = _content(ours[system])
        try:
            have = declared(system, content)
        except BiosError as error:
            print(f"{system}: invalid bios block: {error}")
            differences += 1
            continue
        theirs = files_of(batocera[system], content.get("emulators") or {})
        for path, md5s in sorted(theirs.items()):
            if path not in have:
                print(f"{system}: {path} is not declared")
                differences += 1
            elif set(md5s) - have[path]:
                print(f"{system}: {path} lacks md5 {', '.join(sorted(set(md5s) - have[path]))}")
                differences += 1
    print(f"{differences} difference(s) with batocera's list")
    return 1 if differences else 0


def draft(batocera: dict[str, Any], system: str) -> str:
    """A bios: block for ``system`` with every batocera file, all optional."""
    ours = our_systems().get(system)
    emulators = _content(ours).get("emulators") or {} if ours else {}
    lines = ["  bios:"]
    for path, md5s in sorted(files_of(batocera[system], emulators).items()):
        lines.append(f"  - file: {path}")
        if len(md5s) == 1:
            lines.append(f"    md5: {next(iter(md5s))}")
        elif md5s:
            lines.append(f"    md5: [{', '.join(sorted(md5s))}]")
        lines.append("    optional: true")
    return "\n".join(lines)


def main() -> int:
    """Compare with batocera's list, or print a draft."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--source", help="a local copy of batocera-systems")
    parser.add_argument("--draft", metavar="SYSTEM", help="print a draft bios: block")
    args = parser.parse_args()
    try:
        batocera = read_batocera(args.source)
    except (OSError, ValueError, SyntaxError) as error:  # urllib's errors are OSErrors
        print(f"cannot read batocera's list: {error}", file=sys.stderr)
        return 2
    if args.draft:
        if args.draft not in batocera:
            print(f"batocera has no BIOS for {args.draft}", file=sys.stderr)
            return 1
        print(draft(batocera, args.draft))
        return 0
    return report(batocera)


if __name__ == "__main__":
    sys.exit(main())
