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

## `games.ini`

The options of the games: the ones that the menu has for all of them, for a system and for a game. The menu
writes `~/.config/retrobox/games.ini`, with only what is different from the default:

```ini
[global]
smooth = 1

[psx]
emulator = libretro
core = swanstation

# a game, by the name of its file, and a folder of games, by its whole path
[psx/Game (Spain).m3u]
ratio = 4/3

[psx//media/games/roms/psx/Demos]
bezel = none
```

The one of a game goes before the one of its folder, then the one of its system, and `[global]` is the last.

These are read, and each one goes before the ones above it:

1. `/etc/retrobox/games.ini`
2. `/etc/retrobox/games.ini.d/*.ini`
3. `~/.config/retrobox/games.ini.d/*.ini`
4. `~/.config/retrobox/games.ini`

So a distribution or an administrator can set other defaults, and what is chosen in the menu is always over them.
`auto` cancels the option of another file. The menu does not keep the comments of its file: what you write by
hand is better in `games.ini.d`.

The settings of the menu itself (its language, its theme...) are apart, in
`~/.config/retrobox/frontend/.emulationstation/es_settings.cfg`. In the sessions of
[retrobox-console-settings](https://github.com/RetroboxProject/retrobox-console-settings), a machine can have
its own defaults for them in `/etc/retrobox/retrostation.cfg` and `/etc/retrobox/retrostation.cfg.d/*.cfg`.

## Changing systems and options

What Retrobox knows is in files of `/opt/retrobox/share`. Do not change them there: a file with the same name
in `~/.config/retrobox` (or `/etc/retrobox`) replaces it, and one with a new name adds to them. The ones of the
systems and of the emulators are not replaced, but joined: yours only needs what changes.

**A system** is `systems/<maker>/<system>.yaml`: its name, the extensions of its games, its emulators and its
BIOS files. The name of the file has to be the one of the system. Copy
[one that exists](../share/systems/nintendo/snes.yaml) to make a new one. To change one, write only the keys
that are different, and `null` to take one out:

```yaml
snes:
  default: libretro/snes9x    # emulator/core
  emulators:
    ares: null                # do not offer it
    libretro:
      bsnes:
        options:              # for the games that this core runs
          bezel: none
```

`deleted: true` takes the system out of the lists. Without your file, it is again as it came.

`android` is who plays it on Android, the default first (or the one of `android_default`): Retrobox does not use it. There
your files go in `systems`, in the data folder of RetroStation, and they are the same ones.

`path` puts its games in another folder. It can start with `~`, `{roms}` or `{data}`:

```yaml
snes:
  path: "{data}/super-nintendo"
```

The `bios` of a system are explained at the beginning of [`bios.py`](../lib/retrobox/bios.py).

**An emulator** is `emulator_defs/<emulator>.yaml`, and `<emulator>_<core>.yaml` a core with options of its own. They follow
the rules of the systems. They say which options the menu has for its games (what you choose there is in
[`games.ini`](#gamesini), not here), and under `android` how RetroStation starts it on Android:

```yaml
pcsx2:
  features: [cheevos]
  sharedFeatures: [power_profile, hud]
  android:
    label: NetherSX2
    command: android-am start -n xyz.aethersx2.android/.EmulationActivity -e bootPath %ROMURI%
```

`deleted: true` takes an emulator, or a core, out of all the systems. What a command can use is at the beginning of
[`emulators.py`](../lib/retrobox/emulators.py). `~/.config/retrobox/emulators` is another thing: the settings of the
emulators themselves.

**Shortcuts** are in `pad2key/hotkeys.yaml` ([the list](games.md#shortcuts)).

**A controller as a keyboard**, for the games that need one: `pad2key/profiles/<name>.keys`, in the format of
[evmapy](https://github.com/kempniu/evmapy). The first one of these is used: the one next to the game
(`Game.zip.keys`; in a game that is a folder, `padto.keys` inside it), `<system>.<emulator>.<core>.keys`,
`<system>.<emulator>.keys`, `<system>.keys`, `<emulator>.keys`, `any.keys`. The menu can also make the one of a game
or a system.
`apps.keys` is also the one of the controller as a mouse ([where](apps.md#with-a-controller)): copy it to
`~/.config/retrobox/pad2key/profiles` to change it. In it, `${CONFIRM}` and `${BACK}` are those buttons of the menus.

**Scripts** that run with a game are executables in
`hooks/retrohook.d/<system>/<game>/on-start-game/` or `on-close-game/`, with the name of the game without its
extension. `_platform` as the game is for all the ones of the system, and `_global/_platform` for every game.

## The command

```
retrobox                              start it
retrobox --update [prerelease]        update it (check: only say what there is)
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
