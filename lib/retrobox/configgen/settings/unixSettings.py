from __future__ import annotations

import io
import logging
import typing
from dataclasses import InitVar, dataclass, field
from pathlib import Path
from ..utils.configparser import CaseSensitiveConfigParser

if typing.TYPE_CHECKING:
    from _typeshed import StrPath

_logger = logging.getLogger(__name__)


@dataclass(slots=True)
class UnixSettings:
    filename_or_path: InitVar[StrPath]
    separator: str = field(default='', kw_only=True)

    settings_path: Path = field(init=False)
    config: CaseSensitiveConfigParser = field(init=False)

    def __post_init__(self, filename_or_path: StrPath) -> None:
        self.settings_path = Path(filename_or_path)
        _logger.debug("Creating parser for %s", self.settings_path)

        self.config = CaseSensitiveConfigParser(interpolation=None, strict=False)
        self._load_ini()

    def _load_ini(self) -> None:
        try:
            file = io.StringIO()
            file.write('[DEFAULT]\n')
            with self.settings_path.open(encoding='latin1') as f:
                file.write(f.read())
            file.seek(0)
            self.config.read_file(file)
        except OSError as e:
            _logger.error(str(e))

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def write(self) -> None:
        with self.settings_path.open('w') as fp:
            try:
                for key, value in self.config.items('DEFAULT'):
                    fp.write(f"{key}{self.separator}={self.separator}{value!s}\n")
            except Exception:
                _logger.error("Wrong value detected (after a percent sign maybe?), ignoring.")

    def save(self, name: str, value: object) -> None:
        if "password" in name.lower():
            _logger.debug("Writing %s = ******** to %s", name, self.settings_path)
        else:
            _logger.debug("Writing %s = %s to %s", name, value, self.settings_path)
        self.config.set('DEFAULT', name, str(value))

    def disable_all(self, name: str) -> None:
        _logger.debug("Disabling %s from %s", name, self.settings_path)
        for key, _ in self.config.items('DEFAULT'):
            if key[:len(name)] == name:
                self.config.remove_option('DEFAULT', key)

    def remove(self, name: str) -> None:
        self.config.remove_option('DEFAULT', name)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def names(self) -> list[str]:
        """Every setting the file has."""
        return [key for key, _ in self.config.items('DEFAULT')]
