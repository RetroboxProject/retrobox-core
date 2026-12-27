# Configuration

Almost everything is set in the menus. This is what is behind them.

## Folders

| Folder | What is in it |
|---|---|
| `~/.local/share/retrobox` | Your data: `roms/`, `bios/`, `saves/`, `themes/`, `music/`, `decorations/` (bezels), `shaders/`, `screenshots/`, `recordings/`, `cheats/`, `emulators/` |
| `~/.config/retrobox` | The settings: `retrobox.ini`, `emulators/` (the ones of each emulator), `frontend/` (the ones of the menu) and what you change of Retrobox |
| `~/.local/state/retrobox/logs` | What happened: `retrobox-startup.log`, and `retrobox-launch.log` for the last games |
| `/etc/retrobox` | The settings for all the users of the computer (optional) |
| `/opt/retrobox` | The program. Nothing is written there |

`$XDG_DATA_HOME`, `$XDG_CONFIG_HOME` and `$XDG_STATE_HOME` move the first three.

## `retrobox.ini`

It is edited with `retrobox --settings`, which is also in the menu of applications, or by hand. The file has
only what is different from the default. It can be in `/etc/retrobox` for everybody, and the one of
`~/.config/retrobox` goes before. Both folders can also have a `retrobox.ini.d` with more files, read in the
order of their names.

![The window of retrobox --settings](screenshots/settings-window.webp)

### Moving the games

```ini
[paths]
roms_dir = /media/games/roms
bios_dir = /media/games/bios
saves_dir = /media/games/saves
```

If the folder is not there when Retrobox starts (a drive that is not plugged in), it warns and uses the
default one. `data_dir` and `state_dir` move everything else.

### The games of Steam, Heroic and Lutris

```ini
[core]
steam_sync = on-base-dir
heroic_sync = on-base-dir
lutris_sync = on-base-dir
```

Retrobox adds the installed ones to their system every time it starts. `on-base-dir` puts them in
`~/.local/share/retrobox/roms`, `follow-roms-dir` in your `roms_dir`, and `none`, the default, does nothing.

### Others

```ini
[core]
# systems that are not shown
ignore_systems = gba,psp
# do not make a folder for each system
create_rom_folders = false
```

## Changing systems and options

What Retrobox knows is in files of `/opt/retrobox/share`. Do not change them there: a file with the same name
in `~/.config/retrobox` (or `/etc/retrobox`) replaces it, and one with a new name adds to them.

**A system** is `systems/<maker>/<system>.yaml`: its name, the extensions of its games, its emulators and its
BIOS files. The name of the file has to be the one of the system. Copy
[one that exists](../share/systems/nintendo/snes.yaml) to begin with.

`path` puts its games in another folder. It can start with `~`, `{roms}` or `{data}`:

```yaml
snes:
  path: "{data}/super-nintendo"
```

The `bios` of a system are explained at the beginning of [`bios.py`](../lib/retrobox/bios.py).

**The options of an emulator**, the ones that the menu shows, are
`emulator_options/<emulator>.yaml`, or `<emulator>_<core>.yaml` for the ones of a core.

**Shortcuts** are in `pad2key/hotkeys.yaml` ([the list](games.md#shortcuts)).

**A controller as a keyboard**, for the games that need one: `pad2key/profiles/<name>.keys`, in the format of
[evmapy](https://github.com/kempniu/evmapy). The first one of these is used: the one next to the game
(`Game.zip.keys`), `<system>.<emulator>.<core>.keys`, `<system>.<emulator>.keys`, `<system>.keys`,
`<emulator>.keys`, `any.keys`. The menu can also make the one of a game or a system.

**Scripts** that run with a game are executables in
`hooks/retrohook.d/<system>/<game>/on-start-game/` or `on-close-game/`, with the name of the game without its
extension. `_platform` as the game is for all the ones of the system, and `_global/_platform` for every game.

## The command

```
retrobox                              start it
retrobox --settings                   edit retrobox.ini
retrobox --doctor [--json]            check the computer
retrobox --install-emulator [NAME]    install or update an emulator (no name: the list)
retrobox --remove-emulator NAME       remove it
retrobox --install-bezels [NAME]      other packs of bezels (no name: the list)
retrobox --credentials set NAME       the accounts to download covers and descriptions with
retrobox --components                 the other projects that are installed, and what they lack
retrobox --help                       all of it
```

What comes after `--` goes to EmulationStation: `retrobox -- --windowed --resolution 1280 720`.

`RETROBOX_DEBUG=1` shows more in the terminal. The logs always have everything.
