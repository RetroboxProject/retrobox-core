from __future__ import annotations

from typing import ClassVar

class BaseRetroboxException(Exception):
    EXIT_CODE: ClassVar = 1

    @property
    def exit_code(self) -> int:
        return self.EXIT_CODE

class RetroboxException(BaseRetroboxException):
    @property
    def exit_code(self) -> int:
        if self.args and isinstance(self.args[0], str):
            return 250

        return self.EXIT_CODE

class MissingCore(RetroboxException):
    """The RetroArch core of the game is not installed.

    Its only argument is the name RetroArch's Core Downloader lists the core
    by: EmulationStation puts it in its own message and offers to open RetroArch.
    """

    @property
    def exit_code(self) -> int:
        return 205

class UnexpectedEmulatorExit(BaseRetroboxException):
    EXIT_CODE = 200

class BadCommandLineArguments(BaseRetroboxException):
    EXIT_CODE = 201


class MissingEmulator(BaseRetroboxException):
    EXIT_CODE = 204
