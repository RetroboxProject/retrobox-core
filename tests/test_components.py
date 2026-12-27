"""The components: manifests, where they are found, their AppImages and their daemons."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

import pytest

from retrobox import components
from retrobox.components import install as component_install
from retrobox.components import services
from retrobox.paths import _components


def _manifest(name: str, *, extra: str = "", version: str = "1.0", arch: str = "all") -> str:
    return (
        f"[component]\nname = {name}\nversion = {version}\narch = {arch}\n"
        f"summary = the {name} component\n{extra}"
    )


def _component(base: Path, name: str, text: str, commands: tuple[str, ...] = ()) -> Path:
    root = base / name
    (root / "bin").mkdir(parents=True)
    (root / "component.ini").write_text(text, encoding="utf-8")
    for command in commands:
        program = root / "bin" / command
        program.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        program.chmod(0o755)
    return root


@pytest.fixture(name="dirs")
def fixture_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A components directory and a package data directory, both empty."""
    unpacked, packages = tmp_path / "components", tmp_path / "share"
    unpacked.mkdir()
    (packages / "retrobox" / "components").mkdir(parents=True)
    monkeypatch.setenv("RETROBOX_COMPONENTS_DIR", str(unpacked))
    monkeypatch.setenv("XDG_DATA_DIRS", str(packages))
    components.installed.cache_clear()
    yield unpacked, packages / "retrobox" / "components"
    components.installed.cache_clear()


def test_an_unpacked_component_wins_over_a_package(dirs: tuple[Path, Path]) -> None:
    """The same name in both places: the components directory's is the one."""
    unpacked, packages = dirs
    _component(packages, "overlay", _manifest("overlay", version="0.7"))
    _component(unpacked, "overlay", _manifest("overlay", version="0.8"))
    _component(packages, "greeter", _manifest("greeter", version="0.1"))
    found = _components.discover()
    assert found["overlay"].version == "0.8"
    assert found["overlay"].unpacked
    assert not found["greeter"].unpacked
    assert _components.component_root("greeter") == packages / "greeter"


def test_a_manifest_is_read_and_checked(dirs: tuple[Path, Path]) -> None:
    """Placeholders are no version; a path out of the component is dropped."""
    unpacked, _ = dirs
    text = _manifest(
        "overlay",
        version="@VERSION@",
        arch="@ARCH@",
        extra=(
            "[requires]\ncore = 0.8\nemulationstation =\n"
            "[provides]\ncommands = a-cmd b-cmd\ncapabilities = overlay, input-daemon\n"
            "[service:inputd]\nexec = b-cmd --parent {parent_pid}\n"
            "systemd_unit = b.service ; a comment\nenv_file = b.env\n"
            "[settings]\npages = share/page.yaml ../escape.yaml\ni18n = share/i18n\n"
        ),
    )
    _component(unpacked, "overlay", text)
    component = _components.discover()["overlay"]
    assert (component.version, component.arch) == ("", "all")
    assert component.requires == {"core": "0.8", "emulationstation": ""}
    assert component.commands == ("a-cmd", "b-cmd")
    assert component.capabilities == ("overlay", "input-daemon")
    (service,) = component.services
    assert service.argv == ("b-cmd", "--parent", "{parent_pid}")
    assert (service.systemd_unit, service.env_file) == ("b.service", "b.env")
    assert component.settings_pages == ((unpacked / "overlay" / "share" / "page.yaml").resolve(),)


def test_bad_names_are_not_components(dirs: tuple[Path, Path]) -> None:
    """A manifest without a valid name is ignored."""
    unpacked, _ = dirs
    _component(unpacked, "Bad", _manifest("Bad Name"))
    assert not _components.discover()


def test_unpacked_commands_come_first(dirs: tuple[Path, Path]) -> None:
    """find_command and bin_dirs see the components' bin/ folders."""
    unpacked, _ = dirs
    root = _component(unpacked, "tool", _manifest("tool"), commands=("retrobox-tool",))
    assert _components.find_command("retrobox-tool") == str(root / "bin" / "retrobox-tool")
    assert root / "bin" in _components.bin_dirs()
    assert _components.find_command("retrobox-nothing-like-this") is None


def test_a_compat_manifest_needs_its_commands(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The core's own manifest of an old overlay counts only with its commands in the PATH."""
    assert "overlay" not in _components.discover()
    unpacked, _ = dirs
    path = unpacked.parent / "path"
    path.mkdir()
    for command in ("retrobox-overlay", "retrobox-inputd"):
        program = path / command
        program.write_text("#!/bin/sh\n", encoding="utf-8")
        program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{path}{os.pathsep}{os.environ['PATH']}")
    found = _components.discover()["overlay"]
    assert found.compat
    assert _components.component_root("overlay") is None
    assert found.services[0].argv[0] == "retrobox-inputd"


def test_problems_say_what_is_missing(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing command, a missing component and one too old."""
    unpacked, _ = dirs
    monkeypatch.setattr(components, "core_version", lambda: "0.8.1")
    _component(unpacked, "old", _manifest("old", version="0.4"))
    _component(
        unpacked, "needy",
        _manifest("needy", extra=(
            "[requires]\ncore = 0.9\nold = 0.5\nabsent =\n"
            "[provides]\ncommands = retrobox-not-there\n"
        )),
    )
    messages = sorted(problem.message for problem in components.problems())
    assert messages == sorted([
        "its command retrobox-not-there is missing",
        "it needs core 0.9 or later (installed: 0.8.1)",
        "it needs old 0.5 or later (installed: 0.4)",
        "it needs the absent component",
    ])


def test_versions_compare_as_numbers() -> None:
    """0.10 is newer than 0.9; a continuous build is newer than its release."""
    assert components.version_key("0.10") > components.version_key("0.9")
    assert components.version_key("v0.8.2.20261126") > components.version_key("0.8.2")
    assert components.version_key("1.2-rc1") == (1, 2)


# --- AppImages -------------------------------------------------------------------


def _appimage(path: Path, files: dict[str, str]) -> Path:
    """A program that unpacks ``files`` as an AppImage does; not executable, as downloaded."""
    lines = ["#!/bin/sh", '[ "$1" = --appimage-extract ] || exit 1', "mkdir squashfs-root"]
    for name, text in files.items():
        lines += [f'mkdir -p "squashfs-root/$(dirname {name})"',
                  f"cat > squashfs-root/{name} <<'EOF'", text, "EOF"]
        if name.startswith("bin/"):
            lines.append(f"chmod 755 squashfs-root/{name}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_install_update_and_remove(dirs: tuple[Path, Path], tmp_path: Path) -> None:
    """Unpacked as components/<name>; a newer one replaces it whole."""
    unpacked, _ = dirs
    first = _appimage(tmp_path / "t-1.AppImage", {
        "component.ini": _manifest("tool", version="1.0"),
        "bin/retrobox-tool": "#!/bin/sh",
        "old-file": "x",
    })
    done = component_install.install(str(first))
    assert (done.component.version, done.replaced) == ("1.0", "")
    assert (unpacked / "tool" / "old-file").is_file()
    assert os.access(unpacked / "tool" / "bin" / "retrobox-tool", os.X_OK)

    second = _appimage(
        tmp_path / "t-2.AppImage", {"component.ini": _manifest("tool", version="2.0")}
    )
    digest = hashlib.sha256(second.read_bytes()).hexdigest()
    (tmp_path / "SHA256SUMS").write_text(f"{digest}  t-2.AppImage\n", encoding="utf-8")
    done = component_install.install(str(second))
    assert (done.component.version, done.replaced) == ("2.0", "1.0")
    assert not (unpacked / "tool" / "old-file").exists()
    assert sorted(p.name for p in unpacked.iterdir()) == ["tool"]

    assert component_install.remove("tool") == unpacked / "tool"
    assert not (unpacked / "tool").exists()
    with pytest.raises(component_install.InstallError):
        component_install.remove("tool")


@pytest.mark.parametrize(
    ("files", "reason"),
    [
        ({"x": ""}, "not a Retrobox component"),
        ({"component.ini": _manifest("Bad Name")}, "no valid name"),
        ({"component.ini": _manifest("tool", arch="sparc64")}, "built for sparc64"),
    ],
)
def test_a_bad_appimage_installs_nothing(
    dirs: tuple[Path, Path], tmp_path: Path, files: dict[str, str], reason: str
) -> None:
    """Refused, and nothing is left behind."""
    appimage = _appimage(tmp_path / "bad.AppImage", files)
    with pytest.raises(component_install.InstallError, match=reason):
        component_install.install(str(appimage))
    assert not list(dirs[0].iterdir())


def test_one_that_does_not_unpack_leaves_what_there_was(
    dirs: tuple[Path, Path], tmp_path: Path
) -> None:
    """A file that is no AppImage, for example."""
    root = _component(dirs[0], "tool", _manifest("tool"))
    appimage = tmp_path / "tool.AppImage"
    appimage.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    with pytest.raises(component_install.InstallError, match="cannot unpack"):
        component_install.install(str(appimage))
    assert (root / "bin").is_dir()


def test_a_wrong_checksum_is_refused(dirs: tuple[Path, Path], tmp_path: Path) -> None:
    """With a SHA256SUMS next to it, the AppImage must be in it and match."""
    appimage = _appimage(tmp_path / "t.AppImage", {"component.ini": _manifest("tool")})
    (tmp_path / "SHA256SUMS").write_text(f"{'0' * 64}  t.AppImage\n", encoding="utf-8")
    with pytest.raises(component_install.InstallError, match="SHA-256"):
        component_install.install(str(appimage))
    (tmp_path / "SHA256SUMS").write_text(f"{'0' * 64}  other.AppImage\n", encoding="utf-8")
    with pytest.raises(component_install.InstallError, match="not in the SHA256SUMS"):
        component_install.install(str(appimage))
    assert not list(dirs[0].iterdir())


# --- daemons ---------------------------------------------------------------------


def test_an_unpacked_component_daemon_runs_as_a_child(
    dirs: tuple[Path, Path], tmp_path: Path
) -> None:
    """Its program from its bin/, {parent_pid} filled in; stopped with the frontend."""
    unpacked, _ = dirs
    marker = tmp_path / "args"
    root = _component(
        unpacked, "tool",
        _manifest("tool", extra=(
            "[service:daemon]\nexec = retrobox-tool-daemon --parent {parent_pid}\n"
            "systemd_unit = retrobox-tool.service\nenv_file = tool.env\n"
        )),
    )
    program = root / "bin" / "retrobox-tool-daemon"
    program.write_text(
        f'#!/bin/sh\necho "$@ $RETROBOX_PARENT_PID" > {marker}\nexec sleep 30\n',
        encoding="utf-8",
    )
    program.chmod(0o755)
    running = services.start_services(dict(os.environ))
    try:
        assert len(running) == 1
        assert running[0].process is not None and running[0].env_file is None
        for _ in range(50):
            if marker.is_file() and marker.read_text(encoding="utf-8").strip():
                break
            time.sleep(0.05)
        pid = str(os.getpid())
        assert marker.read_text(encoding="utf-8").split() == ["--parent", pid, pid]
    finally:
        services.stop_services(running)
    assert running[0].process.poll() is not None


def test_an_unpacked_component_daemon_runs_as_a_unit(
    dirs: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With systemd, its unit is in the runtime directory while it runs, with its own binary."""
    calls = tmp_path / "calls"
    systemctl = tmp_path / "bin" / "systemctl"
    systemctl.parent.mkdir()
    systemctl.write_text(f'#!/bin/sh\necho "$2" >> {calls}\n', encoding="utf-8")
    systemctl.chmod(0o755)
    monkeypatch.setenv("PATH", f"{systemctl.parent}:{os.environ['PATH']}")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.setattr(services, "_SYSTEMD", tmp_path)
    root = _component(
        dirs[0], "tool",
        _manifest("tool", extra=(
            "[service:daemon]\nexec = retrobox-tool --parent {parent_pid}\n"
            "systemd_unit = retrobox-tool.service\nenv_file = tool.env\n"
        )),
        commands=("retrobox-tool",),
    )
    (root / "share").mkdir(exist_ok=True)
    (root / "share" / "retrobox-tool.service").write_text(
        "[Service]\nType=exec\nExecStart=/usr/bin/retrobox-tool -x\n", encoding="utf-8"
    )
    running = services.start_services({"A": "b"})
    unit = tmp_path / "run" / "systemd" / "user" / "retrobox-tool.service"
    assert running[0].process is None
    assert f'ExecStart="{root}/bin/retrobox-tool" -x\n' in unit.read_text(encoding="utf-8")
    assert 'A="b"' in (tmp_path / "run" / "retrobox" / "tool.env").read_text(encoding="utf-8")
    services.stop_services(running)
    assert not unit.exists()
    assert calls.read_text(encoding="utf-8").split() == [
        "daemon-reload", "restart", "stop", "daemon-reload"]


def test_a_missing_daemon_is_skipped(dirs: tuple[Path, Path]) -> None:
    """A service whose program is nowhere starts nothing."""
    unpacked, _ = dirs
    _component(
        unpacked, "tool", _manifest("tool", extra="[service:x]\nexec = retrobox-not-there\n")
    )
    assert not services.start_services(dict(os.environ))


def test_env_file_text_escapes_and_drops() -> None:
    """Quoted values; systemd's own variables and multi-line values left out."""
    text = services.env_file_text({"A": 'x"$y', "INVOCATION_ID": "1", "B": "two\nlines", "C": "c"})
    assert text == 'A="x\\"\\$y"\nC="c"\n'
