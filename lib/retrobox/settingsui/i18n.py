"""Texts of the settings window, from i18n/<language>.yaml.

en.yaml is the reference and the fallback, key by key: a language file may
lack some keys. The language is chosen as for the rest of Retrobox's screens
(EmulationStation's, else the system locale, see retrobox.utils.language).

The components that add settings pages bring their texts in the same
format, in the folder their manifest names (``[settings] i18n``); a key of
retrobox-core's own files always wins over a component's.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Final

import yaml

from retrobox.utils.language import DEFAULT_LANGUAGE, pick_language

if TYPE_CHECKING:
    from collections.abc import Sequence

_DIR: Final = Path(__file__).with_name("i18n")


def _component_dirs() -> list[Path]:
    """The i18n folders of the installed components that have one."""
    # pylint: disable-next=import-outside-toplevel  # only the window needs them
    from retrobox.components import installed

    return [
        component.settings_i18n
        for _, component in sorted(installed().items())
        if component.settings_i18n is not None and component.settings_i18n.is_dir()
    ]


def available_languages() -> list[str]:
    """The languages retrobox-core has a file for."""
    return sorted(path.stem for path in _DIR.glob("*.yaml"))


def _load(language: str, directory: Path = _DIR) -> dict[str, str]:
    try:
        data = yaml.safe_load((directory / f"{language}.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def _texts(language: str, extra_dirs: Sequence[Path]) -> dict[str, str]:
    """One language's texts: the components' first, the core's over them."""
    texts: dict[str, str] = {}
    for directory in extra_dirs:
        texts.update(_load(language, directory))
    texts.update(_load(language))
    return texts


class Translator:
    """Look texts up by id, in one language with English as the fallback."""

    def __init__(
        self,
        es_language: str = "",
        language: str | None = None,
        extra_dirs: Sequence[Path] | None = None,
    ) -> None:
        """``extra_dirs``: the components' i18n folders (else the installed ones')."""
        self.language = language or pick_language(es_language, available_languages())
        dirs = _component_dirs() if extra_dirs is None else extra_dirs
        self._texts = _texts(DEFAULT_LANGUAGE, dirs)
        if self.language != DEFAULT_LANGUAGE:
            self._texts.update(_texts(self.language, dirs))

    def __call__(self, key: str, **fields: object) -> str:
        """The text ``key``, with its ``{fields}`` filled; the key itself if unknown."""
        text = self._texts.get(key, key)
        return text.format(**fields) if fields else text

    def optional(self, key: str) -> str:
        """The text ``key``, or "" when there is none (e.g. a help line)."""
        return self(key) if key in self._texts else ""
