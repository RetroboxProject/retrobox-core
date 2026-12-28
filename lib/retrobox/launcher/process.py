"""Running of the emulator command and handling of its exit status."""

from __future__ import annotations

import logging
import os
import select
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING, Callable

from retrobox.configgen.exceptions import (
    BadCommandLineArguments,
    RetroboxException,
    UnexpectedEmulatorExit,
)
from retrobox.paths import RUNTIME_DIR

from . import boot_screen

if TYPE_CHECKING:
    from collections.abc import Sequence
    from types import FrameType

    from retrobox.configgen.Command import Command

_logger = logging.getLogger(__name__)

_ENV_DUMP_FILE = RUNTIME_DIR / "env-launcher.txt"

# EmulationStation names its window through these (see retrobox.startup.run); a game
# started from it must not inherit them, or its window gets EmulationStation's app_id
# and "bring EmulationStation to the front" cannot tell the two windows apart
_FRONTEND_WINDOW_VARS = ("SDL_VIDEO_X11_WMCLASS", "SDL_VIDEO_WAYLAND_WMCLASS")

_KILL_AFTER_SECONDS = 10
"""Seconds the emulator has to quit once the launcher is asked to stop."""


@dataclass
class _RunningProcess:
    """The emulator process currently running, so signals can kill it."""

    proc: subprocess.Popen[bytes] | None = None


_running = _RunningProcess()


def _build_environment(command: Command) -> dict[str, str | Path]:
    """Compute the child environment: os.environ overridden by the command's.

    A None value in command.env means "unset this variable, even if it's
    currently inherited from the parent environment" -- e.g. to defeat a
    login-session default such as RETROBOX_MANGOHUD_DISABLE=1. The window class
    EmulationStation gives its own window is never inherited (see
    ``_FRONTEND_WINDOW_VARS``), unless the command sets it. The result is
    a fresh dict rather than something stored back on `command`, since
    subprocess.Popen (and Command itself) only understand str/Path values,
    never None.
    """
    envvars: dict[str, str | Path] = dict(os.environ)
    for key in _FRONTEND_WINDOW_VARS:
        envvars.pop(key, None)
    for key, value in command.env.items():
        if value is None:
            envvars.pop(key, None)
        else:
            envvars[key] = value
    return envvars


def run_command(
    command: Command,
    on_started: Callable[[subprocess.Popen[bytes]], None] | None = None,
    on_output: Callable[[str], None] | None = None,
) -> int:
    """Run the generated command with subprocess.Popen.

    The emulator runs in a session (and process group) of its own, so that
    ``retrobox-emukill`` can signal its whole tree without reaching the
    launcher or the frontend. ``on_started`` is called with the process as
    soon as it exists; ``on_output`` with each line of its standard output
    while it runs (answers to its pipe commands, see control.py).

    Also handles error codes and exceptions to send them to the launcher.

    Returns:
        The exit code of the emulator process.

    Raises:
        BadCommandLineArguments: If the command is empty.
        UnexpectedEmulatorExit: If running the emulator failed unexpectedly.
    """
    envvars = _build_environment(command)

    _logger.info("command: %s", command.array)
    _logger.debug("env: %s", envvars)

    if not command.array:
        raise BadCommandLineArguments

    with _ENV_DUMP_FILE.open("w", encoding="utf-8") as env_file:
        for key, value in sorted(envvars.items()):
            print(f"{key}={value}", file=env_file)

    exitcode = 0
    stdin = _open_stdin_fifo(command.stdin_fifo)

    try:
        with subprocess.Popen(
            command.array,
            env=envvars,
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        ) as process:
            if stdin is not None:
                os.close(stdin)  # the emulator has its own copy
                stdin = None
            _running.proc = process
            if on_started is not None:
                on_started(process)
            out, err = _collect_output(process, on_output)
            exitcode = process.returncode

            if err is not None:
                _logger.error(err.decode(errors="backslashreplace"))

            if out is not None:
                _logger.debug(out.decode(errors="backslashreplace"))

    except BrokenPipeError:
        pass
    except BaseException as err:
        _logger.error("emulator exited: %s: %s", type(err).__name__, err)
        raise UnexpectedEmulatorExit from err
    finally:
        if stdin is not None:
            os.close(stdin)
        if command.stdin_fifo is not None:
            command.stdin_fifo.unlink(missing_ok=True)

    return exitcode


def _collect_output(
    process: subprocess.Popen[bytes], on_output: Callable[[str], None] | None
) -> tuple[bytes | None, bytes | None]:
    """Wait for the emulator and gather its output, showing it as it comes."""
    if process.stdout is None or process.stderr is None:
        return process.communicate()
    stdout = process.stdout
    lines: list[bytes] = []

    def read_stdout() -> None:
        for line in stdout:
            lines.append(line)
            if on_output is None:
                continue
            try:
                on_output(line.decode(errors="replace").rstrip("\n"))
            except Exception:  # pylint: disable=broad-exception-caught
                _logger.exception("output listener failed")

    reader = threading.Thread(target=read_stdout, name="emulator-stdout", daemon=True)
    reader.start()
    err = _read_errors(process.stderr)
    process.wait()
    reader.join(timeout=5)
    return b"".join(lines), err


def _read_errors(stream: IO[bytes]) -> bytes:
    """Read the standard error to its end; the boot screen shows it, if there is one."""
    chunks: list[bytes] = []
    while data := os.read(stream.fileno(), 65536):
        chunks.append(data)
        boot_screen.write(data)
    return b"".join(chunks)


def run_step(command: Sequence[str], log: Path) -> None:
    """Run something slow that a game needs before it starts, shown on the boot screen.

    Args:
        command: The program.
        log: Where its output is added.

    Raises:
        RetroboxException: It failed, or the user cancelled it.
        UnexpectedEmulatorExit: The launcher was asked to stop.
    """
    asked = 0.0
    try:
        with log.open("ab") as saved, subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as process:
            _running.proc = process
            assert process.stdout is not None
            output = process.stdout.fileno()
            while True:
                if select.select([output], [], [], 0.2)[0]:
                    data = os.read(output, 65536)
                    if not data:
                        break
                    saved.write(data)
                    boot_screen.write(data)
                elif process.poll() is not None:
                    break  # Wine leaves programs behind that keep the output open
                if boot_screen.cancelled() and process.poll() is None:
                    asked = asked or time.monotonic()
                    late = time.monotonic() - asked > _KILL_AFTER_SECONDS
                    os.killpg(process.pid, signal.SIGKILL if late else signal.SIGTERM)
    except OSError as err:
        raise RetroboxException(f"{command[0]}: {err}") from err
    finally:
        _running.proc = None
    if _interrupts.count:
        raise UnexpectedEmulatorExit
    if asked:
        raise RetroboxException("Cancelled")
    if process.returncode != 0:
        raise RetroboxException(f"The game could not be prepared: see {log.name}")


def _open_stdin_fifo(path: Path | None) -> int | None:
    """Create the emulator's command pipe and open it as its standard input.

    Opened for reading AND writing: the emulator then always holds a writer
    end too, so it never reads end-of-file between the commands that other
    programs write; non-blocking, so that reading an empty pipe never stops
    it. None (and a warning) when the pipe cannot be made: the emulator
    then simply gets no commands.
    """
    if path is None:
        return None
    try:
        path.unlink(missing_ok=True)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.mkfifo(path, 0o600)
        return os.open(path, os.O_RDWR | os.O_NONBLOCK)
    except OSError as err:
        _logger.warning("cannot create the command pipe %s: %s", path, err)
        return None


@dataclass
class _Interrupts:
    """How many times the launcher has been asked to stop."""

    count: int = 0


_interrupts = _Interrupts()


def _on_interrupt(sig: int, _frame: FrameType | None) -> None:
    """Stop the emulator's process group when the launcher is interrupted.

    The emulator no longer shares the launcher's process group, so a Ctrl+C
    or the end of the session does not reach it by itself. The first signal
    asks it to quit (SIGTERM); a second one, or the alarm set by the first
    one, kills it.
    """
    _logger.debug("Exiting (signal %s)", sig)
    _interrupts.count += 1
    proc = _running.proc
    if proc is None or proc.poll() is not None:
        return
    kill_signal = signal.Signals.SIGTERM if _interrupts.count == 1 else signal.Signals.SIGKILL
    if kill_signal is signal.Signals.SIGTERM:
        signal.alarm(_KILL_AFTER_SECONDS)
    _logger.debug("sending %s to the emulator's process group", kill_signal.name)
    try:
        os.killpg(proc.pid, kill_signal)
    except ProcessLookupError:
        pass


def install_interrupt_handler() -> None:
    """Forget any previous process and stop the emulator on SIGINT, SIGTERM or SIGHUP."""
    _running.proc = None
    _interrupts.count = 0
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGALRM):
        signal.signal(sig, _on_interrupt)


def normalize_exit_code(exitcode: int) -> int:
    """Map an exit code caused by a signal (negative value) to a clean exit."""
    if exitcode >= 0:
        return exitcode

    signal_number = -exitcode
    if signal_number >= signal.NSIG:
        return exitcode

    signal_description = signal.strsignal(signal_number)
    if signal_description and ":" not in signal_description:
        signal_description = f"{signal_description}: {signal_number}"

    _logger.debug("Emulator terminated by signal (%s)", signal_description)
    return 0
