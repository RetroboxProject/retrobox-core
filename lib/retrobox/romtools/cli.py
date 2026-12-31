"""The command line of ``retrobox-romtools``."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import TYPE_CHECKING, Final

from . import chd, favorites, m3u

if TYPE_CHECKING:
    from collections.abc import Sequence

_COMMANDS: Final = {
    "m3u": (m3u, "write the playlists of the games of several discs"),
    "chd": (chd, "convert disc images to CHD and back"),
    "export-favorites": (favorites, "copy the favorite games to another folder"),
}


def main(argv: Sequence[str] | None = None) -> int:
    """``retrobox-romtools COMMAND ...``."""
    parser = argparse.ArgumentParser(
        prog="retrobox-romtools", description="Tools for folders of ROMs."
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, (module, summary) in _COMMANDS.items():
        command = commands.add_parser(name, help=summary, description=module.__doc__,
                                      formatter_class=argparse.RawDescriptionHelpFormatter)
        module.add_arguments(command)
        command.set_defaults(run=module.run)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="retrobox-romtools: %(message)s")
    try:
        return args.run(args)
    except (OSError, ValueError) as err:
        sys.stderr.write(f"retrobox-romtools: {err}\n")
        return 1
    except KeyboardInterrupt:
        return 130
