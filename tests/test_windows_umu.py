"""Windows games: Proton builds, autorun.cmd and the umu-run command."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from retrobox import proton, proton_download
from retrobox.configgen.config import SystemConfig
from retrobox.configgen.exceptions import RetroboxException
from retrobox.configgen.generators import get_generator
from retrobox.configgen.generators.umu import umu_autorun, umu_dxvk, umu_paths, umuGenerator
from retrobox.configgen.generators.umu.umu_options import option_environment

RESOLUTION = {"width": 1920, "height": 1080}


def _file(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _vulkan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A machine with a Vulkan 1.3 GPU and no forced DXVK, whatever runs the tests."""
    monkeypatch.setattr(umu_dxvk.shutil, "which", lambda _: "/usr/bin/vulkaninfo")
    monkeypatch.setattr(umu_dxvk.vulkan, "get_version", lambda: "1.3.0")
    monkeypatch.setattr(umu_dxvk, "DXVK_DIR", tmp_path / "dxvk")
    monkeypatch.setattr(umu_dxvk, "SHADOWS", tmp_path / "shadows")


def _build(folder: Path, name: str) -> Path:
    _file(folder / name / "proton")
    _file(folder / name / "toolmanifest.vdf")
    return folder / name


@pytest.fixture(name="runners")
def fixture_runners(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder as the only place with Proton builds."""
    folder = tmp_path / "runners"
    folder.mkdir()
    monkeypatch.setattr(proton, "search_dirs", lambda: [folder])
    return folder


def test_auto_prefers_the_newest_ge_proton(runners: Path) -> None:
    """Numbers compare as numbers."""
    _build(runners, "GE-Proton9-9")
    newest = _build(runners, "GE-Proton9-27")
    _build(runners, "Proton 10.0")
    assert proton.resolve("auto") == str(newest)
    assert proton.resolve("Proton 10.0") == str(runners / "Proton 10.0")
    assert proton.resolve("GE-Proton8-1") == str(newest)
    assert proton.resolve("UMU-Latest") == "UMU-Latest"


def test_without_builds_umu_downloads_ge_proton(runners: Path) -> None:
    """A folder that is not a build is not offered."""
    (runners / "not-proton").mkdir()
    assert proton.resolve("auto") == "GE-Proton"
    assert proton.choices() == ["GE-Proton", "UMU-Latest"]


RELEASES = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases/latest"
RUNTIME = "https://repo.steampowered.com/steamrt4/images/latest-public-beta.txt"


@pytest.fixture(name="network")
def fixture_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The answers of the network, by URL; none at first. The user's data is empty."""
    answers: dict[str, str] = {}

    def get(url: str) -> str:
        if url not in answers:
            raise OSError("no network")
        return answers[url]

    monkeypatch.setattr(proton_download, "_get", get)
    monkeypatch.setattr(proton_download.platform, "machine", lambda: "x86_64")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return answers


def _ge_proton(runners: Path, name: str) -> Path:
    build = _build(runners, name)
    _file(build / "toolmanifest.vdf", '"manifest"\n{\n  "require_tool_appid" "4183110"\n}\n')
    return build


def _runtime(tmp_path: Path, version: str) -> None:
    folder = tmp_path / "data" / "umu" / "steamrt4"
    (folder / "pressure-vessel").mkdir(parents=True)
    _file(folder / "VERSIONS.txt", f"#Name\tVersion\nsteamrt4\t{version}\tsteamrt4\n")


def _release(*names: str) -> str:
    return json.dumps(
        {"assets": [{"name": name, "browser_download_url": f"https://x/{name}"} for name in names]}
    )


def test_a_game_needs_proton_and_its_runtime(
    tmp_path: Path, runners: Path, network: dict[str, str]
) -> None:
    """The runtime is the one that build asks for."""
    assert not network
    assert not proton_download.ready("GE-Proton")
    build = _ge_proton(runners, "GE-Proton11-20")
    (tmp_path / "data" / "umu" / "steamrt3" / "pressure-vessel").mkdir(parents=True)
    assert not proton_download.ready("GE-Proton")
    _runtime(tmp_path, "4.0.1")
    assert proton_download.ready("GE-Proton")
    assert proton_download.ready(str(build))


def test_updates(tmp_path: Path, runners: Path, network: dict[str, str]) -> None:
    """Of the runtime always; of Proton, only for a codename."""
    build = _ge_proton(runners, "GE-Proton11-9-x86_64")
    _runtime(tmp_path, "4.0.9")
    assert not proton_download.outdated("GE-Proton"), "no network"

    network[RUNTIME] = "4.0.9"
    network[RELEASES] = _release("GE-Proton11-9-x86_64.tar.gz", "GE-Proton11-9-x86_64.sha512sum")
    assert not proton_download.outdated("GE-Proton")

    network[RELEASES] = _release(
        "GE-Proton11-10-aarch64.sha512sum", "GE-Proton11-10-aarch64.tar.gz",
        "GE-Proton11-10-x86_64.sha512sum", "GE-Proton11-10-x86_64.tar.gz",
    )
    assert proton_download.outdated("GE-Proton")
    assert not proton_download.outdated(str(build))

    network[RUNTIME] = "4.0.10"
    assert proton_download.outdated(str(build))


@pytest.fixture(name="steps")
def fixture_steps(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The headlines of the steps run, all of which are cancelled."""
    labels: list[str] = []

    def step(label: str, *_: object) -> None:
        labels.append(label)
        raise RetroboxException("cancelled")

    monkeypatch.setattr(umuGenerator, "_run_step", step)
    return labels


def _prepare(prefix: Path, environment: dict[str, str]) -> None:
    # pylint: disable-next=protected-access
    umuGenerator.UmuGenerator._prepare_proton("umu-run", prefix, environment)


@pytest.mark.usefixtures("network")
def test_the_download_is_shown_with_a_prefix_already_made(
    tmp_path: Path, runners: Path, steps: list[str]
) -> None:
    """A .wine brought from another machine has a prefix, but no Proton to run it."""
    prefix = tmp_path / "game.wine"
    _file(prefix / "system.reg")
    with pytest.raises(RetroboxException):
        _prepare(prefix, {"PROTONPATH": "GE-Proton"})
    assert steps == ["boot.download"]

    build = _build(runners, "GE-Proton11-20")
    with pytest.raises(RetroboxException):
        _prepare(prefix, {"PROTONPATH": "GE-Proton"})
    assert steps == ["boot.download", "boot.prepare"]

    _file(prefix / "version")
    environment = {"PROTONPATH": "GE-Proton"}
    _prepare(prefix, environment)
    assert len(steps) == 2, "nothing to do"
    assert environment == {"PROTONPATH": str(build), "UMU_RUNTIME_UPDATE": "0"}


def test_a_cancelled_update_does_not_stop_the_game(
    tmp_path: Path, runners: Path, network: dict[str, str], steps: list[str]
) -> None:
    """It runs with the installed version."""
    build = _ge_proton(runners, "GE-Proton11-20")
    _runtime(tmp_path, "4.0.1")
    network[RUNTIME] = "4.0.2"
    _file(tmp_path / "game.wine" / "version")
    environment = {"PROTONPATH": str(build)}
    _prepare(tmp_path / "game.wine", environment)
    assert steps == ["boot.download"]
    assert environment["PROTONPATH"] == str(build)


def test_wow64_without_a_32bit_driver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, launch
) -> None:
    """In some systems the same folder has the 64-bit one."""
    monkeypatch.setattr(proton, "LIBRARY_DIRS", (tmp_path / "missing", tmp_path / "lib"))
    rom = _file(tmp_path / "roms" / "game.exe")
    names = ("libGLX_nvidia.so.0", "dri/crocus_dri.so")  # of any machine that runs this
    for elf_class, wow64 in (("\x02", "1"), ("\x01", "0")):
        for name in names:
            _file(tmp_path / "lib" / name, f"\x7fELF{elf_class}")
        assert launch(rom)[1].env["PROTON_USE_WOW64"] == wow64
        for option in ("0", "1"):
            assert launch(rom, wow64=option)[1].env["PROTON_USE_WOW64"] == option


def test_options_become_proton_variables() -> None:
    """AUTO leaves Proton's default; Reflex turns NVAPI on."""
    assert not option_environment(SystemConfig({"dxvk": "auto"}))
    environment = option_environment(
        SystemConfig({"dxvk": "0", "enable_nvapi": "0", "enable_vkreflex": "1"})
    )
    assert environment == {
        "PROTON_USE_WINED3D": "1", "PROTON_FORCE_NVAPI": "1", "DXVK_NVAPI_VKREFLEX": "1",
    }
    assert option_environment(SystemConfig({"fsync": "0"})) == {
        "PROTON_NO_FSYNC": "1", "PROTON_NO_ESYNC": "1",
    }


def test_autorun(tmp_path: Path) -> None:
    """Quoting, environment and Windows line ends."""
    _file(
        tmp_path / "autorun.cmd",
        'DIR="drive_c/My Game"\r\nCMD="My Game.exe" -window\r\nENV=A=1 B=2\r\n'
        "LANG=ja_JP.UTF-8\r\n",
    )
    autorun = umu_autorun.read(tmp_path)
    assert autorun.directory == "drive_c/My Game"
    assert autorun.command == ["My Game.exe", "-window"]
    assert autorun.environment == {
        "A": "1", "B": "2", "LANG": "ja_JP.UTF-8", "LC_ALL": "ja_JP.UTF-8",
    }


def test_autorun_takes_an_unquoted_file_whole(tmp_path: Path) -> None:
    """A name with spaces that is a file needs no quotes."""
    _file(tmp_path / "My Game.exe")
    _file(tmp_path / "autorun.cmd", "CMD=My Game.exe\n")
    assert umu_autorun.read(tmp_path).command == ["My Game.exe"]


def test_a_new_prefix_gets_its_autorun(tmp_path: Path) -> None:
    """Wine's programs and uninstallers are not the game."""
    for name in (
        "drive_c/Program Files/Internet Explorer/iexplore.exe",
        "drive_c/Program Files (x86)/Steam/steam.exe",
        "drive_c/Program Files/The Game/unins000.exe",
        "drive_c/Program Files/The Game/game.exe",
    ):
        _file(tmp_path / name)
    umu_autorun.create_for_prefix(tmp_path)
    autorun = umu_autorun.read(tmp_path)
    assert (autorun.directory, autorun.command) == ("drive_c/Program Files/The Game", ["game.exe"])


@pytest.fixture(name="launch")
def fixture_launch(tmp_path: Path, runners: Path, monkeypatch: pytest.MonkeyPatch):
    """Generate the command of a rom, with umu "installed" and every prefix made."""
    monkeypatch.chdir(tmp_path)
    umu = SimpleNamespace(require=lambda: Path("/opt/umu-run"))
    monkeypatch.setattr(umu_paths, "UMU", umu)
    monkeypatch.setattr(umu_paths, "PREFIXES", tmp_path / "prefixes")
    monkeypatch.setattr(umu_paths, "WINDOWS_ROMS", tmp_path / "roms" / "windows")
    monkeypatch.setattr(umuGenerator, "launcher_environment", lambda *_: {})
    monkeypatch.setattr(umuGenerator, "run_step", lambda *_: None)
    monkeypatch.setattr(umuGenerator.boot_screen, "open_screen", lambda _: None)
    monkeypatch.setattr(proton_download, "outdated", lambda _: False)
    _build(runners, "GE-Proton10-1")

    def launch(rom: Path, system: str = "windows", **options: str):
        generator = get_generator("umu")
        command = generator.generate(
            SimpleNamespace(name=system, config=SystemConfig(options)),  # type: ignore[arg-type]
            rom, [], {}, {}, RESOLUTION,
        )
        return generator, command

    return launch


def test_an_exe_has_a_prefix_of_its_own(tmp_path: Path, launch) -> None:
    """It runs from its folder; every process carries the prefix."""
    rom = _file(tmp_path / "roms" / "game.exe")
    generator, command = launch(rom)
    prefix = tmp_path / "prefixes" / "windows" / "game.exe"
    assert command.array == ["/opt/umu-run", str(rom)]
    assert command.env["WINEPREFIX"] == str(prefix)
    assert command.env["PROTONPATH"].endswith("GE-Proton10-1")
    assert Path.cwd() == rom.parent
    assert f"{prefix}/pfx/" in generator.exit_env(None, rom)["WINEPREFIX"]
    assert generator.exit_command()[1:] == [
        f"WINEPREFIX={prefix}", f"{command.env['PROTONPATH']}/files/bin/wineserver", "-k"
    ]
    assert not generator.exit_code_counts()


@pytest.mark.parametrize(("options", "shown"), [({}, True), ({"boot_screen": "0"}, False)])
def test_the_start_screen_can_be_turned_off(
    tmp_path: Path, launch, monkeypatch: pytest.MonkeyPatch, options: dict[str, str], shown: bool
) -> None:
    """It is on unless the option says otherwise."""
    opened: list[str] = []
    monkeypatch.setattr(umuGenerator.boot_screen, "open_screen", opened.append)
    launch(_file(tmp_path / "roms" / "game.exe"), **options)
    assert bool(opened) == shown


def test_a_pc_folder_runs_its_autorun(tmp_path: Path, launch) -> None:
    """With the virtual desktop around it."""
    rom = tmp_path / "game.pc"
    _file(rom / "bin" / "game.exe")
    _file(rom / "autorun.cmd", "DIR=bin\nCMD=game.exe\nGAMEID=umu-123\n")
    _, command = launch(rom, virtual_desktop="1")
    assert command.array[1:] == ["explorer", "/desktop=Wine,1920x1080", "game.exe"]
    assert command.env["GAMEID"] == "umu-123"
    assert Path.cwd() == rom / "bin"


def test_the_broken_links_of_another_wine_are_removed(tmp_path: Path, launch) -> None:
    """Only those: the DLLs, the links that work and the game's files stay."""
    rom = tmp_path / "game.wine"
    system32 = rom / "drive_c" / "windows" / "system32"
    dll = _file(system32 / "kernel32.dll")
    (system32 / "good.dll").symlink_to(dll)
    (system32 / "d3d10core.dll").symlink_to("/usr/wine/dxvk/x64/d3d10core.dll")
    save = rom / "drive_c" / "save.lnk"
    save.symlink_to("/nowhere")
    launch(rom)
    assert sorted(path.name for path in system32.iterdir()) == ["good.dll", "kernel32.dll"]
    assert save.is_symlink()


def test_a_missing_autorun_folder_is_an_error(tmp_path: Path, launch) -> None:
    """The message names the folder."""
    rom = tmp_path / "game.wine"
    _file(rom / "autorun.cmd", "DIR=nowhere\nCMD=game.exe\n")
    with pytest.raises(RetroboxException, match="nowhere"):
        launch(rom)


def test_an_installer_installs_into_the_windows_roms(tmp_path: Path, launch) -> None:
    """An .msi goes through msiexec."""
    rom = _file(tmp_path / "installers" / "Game.msi")
    _, command = launch(rom, system="windows_installers")
    assert command.array[1:] == ["msiexec", "-i", str(rom)]
    assert command.env["WINEPREFIX"] == str(tmp_path / "roms" / "windows" / "Game.wine")


def _dxvk(folder: Path, *dlls: str) -> Path:
    for arch in ("x32", "x64"):
        for dll in dlls or ("d3d9", "d3d10core", "d3d11", "dxgi"):
            _file(folder / arch / f"{dll}.dll", "forced")
    return folder


def test_without_vulkan_a_game_does_not_start(
    tmp_path: Path, launch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unless DXVK is off."""
    monkeypatch.setattr(umu_dxvk.vulkan, "get_version", lambda: "")
    rom = _file(tmp_path / "game.exe")
    with pytest.raises(RetroboxException, match="Vulkan"):
        launch(rom)
    _, command = launch(rom, dxvk="0")
    assert command.env["PROTON_USE_WINED3D"] == "1"


def test_an_old_vulkan_is_refused_without_a_forced_dxvk(
    tmp_path: Path, launch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Proton's DXVK 2 needs 1.3."""
    monkeypatch.setattr(umu_dxvk.vulkan, "get_version", lambda: "1.2.0")
    with pytest.raises(RetroboxException, match="1.3"):
        launch(_file(tmp_path / "game.exe"))


def test_the_newest_compatible_dxvk_is_forced(
    tmp_path: Path, runners: Path, launch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A shadow of Proton gets its DLLs; the real one is not touched."""
    monkeypatch.setattr(umu_dxvk.vulkan, "get_version", lambda: "1.2.0")
    _dxvk(tmp_path / "dxvk" / "1.10.3")
    _dxvk(tmp_path / "dxvk" / "2.6")
    real = _build(runners, "GE-Proton10-2")
    library = real / "files" / "lib" / "wine"
    _file(library / "dxvk" / "x86_64-windows" / "d3d9.dll", "proton")
    _file(library / "other.so")

    _, command = launch(_file(tmp_path / "game.exe"))

    shadow = Path(command.env["PROTONPATH"])
    assert shadow == tmp_path / "shadows" / "GE-Proton10-2+1.10.3"
    copied = shadow / "files" / "lib" / "wine" / "dxvk" / "x86_64-windows" / "d3d9.dll"
    assert copied.read_text(encoding="utf-8") == "forced" and not copied.is_symlink()
    assert (library / "dxvk" / "x86_64-windows" / "d3d9.dll").read_text("utf-8") == "proton"
    assert (shadow / "proton").is_symlink()
    assert (shadow / "files" / "lib" / "wine" / "other.so").is_symlink()
    assert command.env["PROTON_NO_D8VK"] == "1"
    assert command.env["PROTON_NO_D7VK"] == "1"


def test_a_half_dxvk_is_ignored(tmp_path: Path) -> None:
    """Mixing it with Proton's DLLs would not work."""
    _dxvk(tmp_path / "dxvk" / "1.10.3", "d3d9")
    assert not umu_dxvk.forced_builds()
