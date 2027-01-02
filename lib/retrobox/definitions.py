"""The reader of ``systems`` and ``emulator_defs``: one YAML file for each system, or emulator.

Each one is known by the name of its file, wherever it is in the folder, and
says everything under that name. The file of a higher layer (``/etc/retrobox``,
then ``~/.config/retrobox``) is merged over the shipped one: it only needs the
keys that change (a list is one value: it is written whole), ``null`` takes a
key out, and ``deleted: true`` the whole entry. Without it, it is again as it came.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Final

import yaml

from retrobox.paths import layered_dirs

try:
    from yaml import CSafeLoader as _BaseLoader
except ImportError:  # PyYAML built without libyaml
    from yaml import SafeLoader as _BaseLoader  # type: ignore[assignment]

_logger = logging.getLogger(__name__)

Definition = dict[str, Any]

_BOOL_TAG: Final = "tag:yaml.org,2002:bool"


class _Loader(_BaseLoader):  # pylint: disable=too-many-ancestors
    """Only true and false are booleans, as in YAML 1.2.

    YAML 1.1 also reads yes, no, on and off as booleans, so a choice written as
    ``name: On`` or ``name: Off`` would be shown as True or False in the menu, and a
    value like ``no`` (a language) would become False.
    """


_Loader.yaml_implicit_resolvers = {
    first_char: [(tag, pattern) for tag, pattern in resolvers if tag != _BOOL_TAG]
    for first_char, resolvers in _BaseLoader.yaml_implicit_resolvers.items()
}
_Loader.add_implicit_resolver(
    _BOOL_TAG, re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF")
)


def merge(base: Definition, over: Mapping[str, Any]) -> Definition:
    """``base`` with ``over`` on it: the mappings are joined and None takes a key out."""
    merged = dict(base)
    for key, value in over.items():
        if value is None:
            merged.pop(key, None)
        elif isinstance(value, Mapping):
            inner = merged.get(key)
            merged[key] = merge(inner if isinstance(inner, dict) else {}, value)
        else:
            merged[key] = value
    return merged


def read_file(path: Path, key: str | None = None) -> Definition:
    """What a file says under ``key``, its only one (empty, with an error, if it is wrong).

    Args:
        path: The file.
        key: The name of the entry (None: the one of the file).
    """
    key = key or path.stem
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
    except (OSError, ValueError, yaml.YAMLError) as error:
        _logger.error("Could not read %s: %s", path, error)
        return {}
    if not isinstance(data, dict) or not isinstance(data.get(key), dict):
        _logger.error("Ignoring %s: it has to be a mapping under '%s'", path, key)
        return {}
    return data[key]


def load(kind: str, name: str, folders: Iterable[Path] | None = None) -> Definition:
    """One definition, empty if there is none with that name.

    Args:
        kind: The folder of the definitions.
        name: Its name.
        folders: Where to look, lowest priority first (None: ``kind`` of every layer).
    """
    found: Definition = {}
    for folder in layered_dirs(kind) if folders is None else folders:
        for path in sorted(folder.rglob(f"{name}.yaml")):
            found = merge(found, read_file(path))
    return found


def load_all(kind: str, folders: Iterable[Path] | None = None) -> dict[str, Definition]:
    """Every definition by name, in the order of the shipped folders, with the deleted ones."""
    found: dict[str, Definition] = {}
    for folder in layered_dirs(kind) if folders is None else folders:
        for path in sorted(folder.rglob("*.yaml")):
            found[path.stem] = merge(found.get(path.stem, {}), read_file(path))
    return {name: definition for name, definition in found.items() if definition}
