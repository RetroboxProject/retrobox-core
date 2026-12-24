"""RetroArch's cores, downloaded one by one from the libretro buildbot.

``retrobox-store`` lists them in a repository of their own (``libretro``).
The frontend leaves them to RetroArch's menu, which downloads to the same
folder; see ``manager`` for where they go and ``buildbot`` for where they come
from.
"""

from .buildbot import BASE_CORES, BUILT_ON_ARM
from .manager import CoreError, Cores, migrate_legacy_cores

__all__ = ["BASE_CORES", "BUILT_ON_ARM", "CoreError", "Cores", "migrate_legacy_cores"]
