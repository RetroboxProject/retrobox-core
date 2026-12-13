"""Where umu-launcher and the Wine prefixes of the Windows games are."""

from __future__ import annotations

from typing import Final

from retrobox.configgen.utils.emulator_binary import EmulatorBinary
from retrobox.paths import DATA_DIR, ROMS

UMU: Final = EmulatorBinary("umu", ("umu-run",), installer="umu", appimage=False)

# the prefixes of the games that are not a prefix themselves (.pc, .exe, .wtgz)
PREFIXES: Final = DATA_DIR / "wine-prefixes"

# where the installers put what they install, each in a <name>.wine prefix
WINDOWS_ROMS: Final = ROMS / "windows"
