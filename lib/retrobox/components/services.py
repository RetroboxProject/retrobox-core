"""The components' daemons, for as long as EmulationStation runs.

A component declares them in its manifest (``[service:<name>]``, see
``components/README.md``); the overlay's input daemon (``retrobox-inputd``:
the overlay's hotkeys and the pads' key mappings) is one. retrobox-core knows
none of them by name: it starts every one it finds and stops them when
EmulationStation ends.

Where the systemd user manager runs, the component comes from a package and
its unit is installed, the daemon runs as that unit: systemd restarts it if
it crashes, logs it to the journal and, when it stops, takes the daemon's
children with it. The unit is never enabled: Retrobox starts it here and
stops it when EmulationStation ends. It cannot inherit this process's
environment, so it reads it from ``$XDG_RUNTIME_DIR/retrobox/<env_file>``,
written just before. Elsewhere (another init, no user manager, a component
installed from its tarball, whose unit would run another binary) the
daemon runs as a child process.

Either way it is told this process's PID (``RETROBOX_PARENT_PID``, and
``{parent_pid}`` in its command line) and must stop on its own when it ends,
so a Retrobox that crashed or was killed never leaves it behind.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from retrobox.paths import RUNTIME_DIR

from . import installed

if TYPE_CHECKING:
    from collections.abc import Iterable

    from . import Component, Service

_logger = logging.getLogger(__name__)

PARENT_VARIABLE: Final = "RETROBOX_PARENT_PID"

_NO_STDIO: Final = {
    "stdin": subprocess.DEVNULL,
    "stdout": subprocess.DEVNULL,
    "stderr": subprocess.DEVNULL,
}
_SYSTEMCTL_TIMEOUT_S: Final = 10.0
_STOP_TIMEOUT_S: Final = 3.0

# What systemd sets for a process of its own, and what only makes sense in
# this process: never passed on to a unit.
_NOT_PASSED: Final = frozenset({
    "INVOCATION_ID", "JOURNAL_STREAM", "LISTEN_FDNAMES", "LISTEN_FDS", "LISTEN_PID",
    "MANAGERPID", "NOTIFY_SOCKET", "SYSTEMD_EXEC_PID", "WATCHDOG_PID", "WATCHDOG_USEC",
    "OLDPWD", "PWD", "SHLVL", "_",
})


@dataclass
class RunningService:
    """A daemon started here: its systemd unit, or a child process."""

    service: Service
    process: subprocess.Popen[bytes] | None = None
    env_file: Path | None = None

    def stop(self) -> None:
        """Stop it (and what it started)."""
        if self.env_file is not None:
            _systemctl("stop", self.service.systemd_unit)
            self.env_file.unlink(missing_ok=True)
            return
        if self.process is None or self.process.poll() is not None:
            return
        self.process.terminate()
        try:
            self.process.wait(timeout=_STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


def _systemctl(*args: str) -> subprocess.CompletedProcess[str] | None:
    """Run ``systemctl --user`` with these arguments; None if it could not run."""
    systemctl = shutil.which("systemctl")
    if systemctl is None:
        return None
    try:
        return subprocess.run(
            [systemctl, "--user", *args],
            capture_output=True,
            text=True,
            timeout=_SYSTEMCTL_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        _logger.warning("systemctl --user %s: %s", " ".join(args), err)
        return None


def _unit_env_file(component: Component, service: Service) -> Path | None:
    """Where the service's unit reads its environment, if the unit can be used.

    It needs a unit and an environment file in the manifest, a component
    from a package (a tarball's binary is not the one the unit runs),
    systemd as the init (``/run/systemd/system``), a user manager this
    process can reach, the unit installed and ``$XDG_RUNTIME_DIR`` (the
    unit's ``%t``).
    """
    if not service.systemd_unit or not service.env_file or component.from_tarball:
        return None
    if "/" in service.env_file or service.env_file.startswith("."):
        _logger.warning(
            "%s: bad env_file %r: running it as a child", service.name, service.env_file
        )
        return None
    runtime = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if not runtime or not Path("/run/systemd/system").is_dir():
        return None
    result = _systemctl("show", "--property=LoadState", "--value", service.systemd_unit)
    if result is None or result.returncode != 0 or result.stdout.strip() != "loaded":
        _logger.info("%s is not available: %s runs as a child", service.systemd_unit, service.name)
        return None
    return Path(runtime) / "retrobox" / service.env_file


def _quoted(value: str) -> str:
    """A value for a systemd environment file: double quotes, \\ " ` $ escaped."""
    escaped = "".join(f"\\{char}" if char in '\\"`$' else char for char in value)
    return f'"{escaped}"'


def env_file_text(env: dict[str, str]) -> str:
    """The environment as a systemd environment file (EnvironmentFile=).

    A variable systemd sets itself, or whose name or value cannot be written
    there (a newline in it), is left out.
    """
    lines = [
        f"{name}={_quoted(value)}"
        for name, value in sorted(env.items())
        if name not in _NOT_PASSED
        and name.replace("_", "a").isalnum()
        and not name[0].isdigit()
        and "\n" not in value
    ]
    return "".join(f"{line}\n" for line in lines)


def command_line(component: Component, service: Service, parent_pid: int) -> list[str] | None:
    """The service's command line, its program resolved; None if it is missing."""
    program = component.command(service.argv[0]) if service.argv else None
    if program is None:
        return None
    return [program, *(arg.replace("{parent_pid}", str(parent_pid)) for arg in service.argv[1:])]


def _start(component: Component, service: Service, env: dict[str, str]) -> RunningService | None:
    argv = command_line(component, service, os.getpid())
    if argv is None:
        _logger.warning(
            "%s (%s component) is not installed: %s does not run",
            service.argv[0] if service.argv else "?", component.name, service.name,
        )
        return None
    env_file = _unit_env_file(component, service)
    if env_file is not None:
        started = _start_unit(service, env, env_file)
        if started is not None:
            return started
    try:
        # its own session, its output nowhere (it logs to its own file)
        # pylint: disable-next=consider-using-with  # stopped by RunningService.stop()
        process = subprocess.Popen(argv, env=env, start_new_session=True, **_NO_STDIO)
    except OSError as err:
        _logger.warning("cannot start %s: %s", argv[0], err)
        return None
    _logger.info("%s started (%s component, pid %d)", service.name, component.name, process.pid)
    return RunningService(service=service, process=process)


def _start_unit(service: Service, env: dict[str, str], env_file: Path) -> RunningService | None:
    """Start the unit with this environment; None if it did not start."""
    try:
        env_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temporary = env_file.with_suffix(".tmp")
        temporary.write_text(env_file_text(env), encoding="utf-8")
        temporary.chmod(0o600)
        temporary.replace(env_file)
    except OSError as err:
        _logger.warning("cannot write %s: %s", env_file, err)
        return None
    # restart: a unit left running (it should not be) takes this environment too
    result = _systemctl("restart", service.systemd_unit)
    if result is None or result.returncode != 0:
        _logger.warning(
            "cannot start %s: %s",
            service.systemd_unit, result.stderr.strip() if result else "systemctl failed",
        )
        env_file.unlink(missing_ok=True)
        return None
    _logger.info("%s started (%s)", service.name, service.systemd_unit)
    return RunningService(service=service, env_file=env_file)


def start_services(
    env: dict[str, str], components: Iterable[Component] | None = None
) -> list[RunningService]:
    """Start every daemon of the installed components with EmulationStation's environment."""
    env = {**env, PARENT_VARIABLE: str(os.getpid()), "RETROBOX_RUNTIME_DIR": str(RUNTIME_DIR)}
    running: list[RunningService] = []
    for component in components if components is not None else installed().values():
        for service in component.services:
            started = _start(component, service, env)
            if started is not None:
                running.append(started)
    if not running:
        _logger.info("No component daemons to start")
    return running


def stop_services(running: Iterable[RunningService]) -> None:
    """Stop the daemons :func:`start_services` started, last first."""
    for service in reversed(list(running)):
        service.stop()
