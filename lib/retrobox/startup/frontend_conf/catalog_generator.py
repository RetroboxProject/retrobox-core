"""Write the catalog that RetroStation reads: the systems, and the options of their emulators.

It is one XML file, made from the YAML of every layer each time that Retrobox
starts. The one that is published for where there is no Retrobox has the same
format (see ``dev/make_catalog.py``).
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Final

from retrobox.configgen.utils.logger import OK
from retrobox.paths import ES_CATALOG
from retrobox.startup.frontend_conf.features_list_generator import build_features
from retrobox.startup.frontend_conf.system_list_generator import build_systems

_logger = logging.getLogger(__name__)

# It has to change when an older RetroStation could not read the file any more
FORMAT: Final = "1"


def catalog_text(root: ET.Element) -> str:
    """The file of a catalog."""
    root.set("format", FORMAT)
    ET.indent(root, "\t")
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"


def generate_catalog(output_path: Path = ES_CATALOG) -> None:
    """Write the catalog of this Retrobox.

    Raises:
        FileNotFoundError: If there are no systems or no emulators.
    """
    root = build_systems()
    root.append(build_features())
    output_path.write_text(catalog_text(root), encoding="utf-8")
    _logger.log(OK, "Generated %s", output_path.name)
