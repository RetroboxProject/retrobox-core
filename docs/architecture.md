# How it works

Retrobox is a port of the part of [Batocera](https://github.com/batocera-linux/batocera.linux) that configures
and starts the emulators, which there is part of a whole operating system, to an ordinary Linux desktop.

```
bin/retrobox                          reads the settings, writes the list of systems
 ├── retrobox-inputd                  (overlay) reads the controllers while Retrobox runs
 └── EmulationStation                 (retrostation) the menu
      └── bin/retrobox-launch         when a game is chosen
           ├── configgen              writes the settings of the emulator, builds its command
           └── the emulator
```

## The pieces

| In `lib/retrobox` | |
|---|---|
| `startup` | Starts Retrobox. It turns `share/systems` and `share/emulator_options` into the `es_systems.cfg` and `es_features.cfg` of EmulationStation |
| `launcher` | Starts a game: its BIOS, configgen, the shortcuts, the bezel, the power profile, and leaves everything as it was at the end |
| `configgen` | batocera-configgen: a generator for each emulator, which writes its files from the options and the controllers |
| `paths` | Where everything is. It is the only place that decides it; the scripts ask it too (`python3 -m retrobox.paths`) |
| `components` | The other projects: what is installed, and their daemons |
| `store` | The downloads of the menu |
| `doctor`, `settings`, `settingsui` | `retrobox --doctor` and `retrobox --settings` |

Outside of it, `tools/emulators` has the installer of each emulator, and `share` all the data.

## Components

EmulationStation, MangoHud, the overlay and the sessions of a console are separate projects. Each one says
what it is in a file, `component.ini`: its commands, what it needs, the daemons to run while Retrobox is open
and its page in the settings. retrobox-core reads them and knows none by name. See
[components/README.md](../components/README.md).

## What a game shares with the others

While a game runs, the launcher leaves two files in `$XDG_RUNTIME_DIR/retrobox`:

- `session.json`: the game, its emulator, its controllers, and a channel through which the overlay asks for
  things (save, change the disc...). The launcher does them as each emulator allows: a command, or keys that a
  virtual keyboard presses.
- `launch.json`: whether it is starting, running or ending.

The shortcuts of the controllers are composed for each game: its own profile, if it has one, and the common
ones (`share/pad2key/hotkeys.yaml`). Each generator says how its emulator does each action
(`hotkey_bindings()`).

Leaving a game (`retrobox-emukill`) first closes its window, so that it can save, and only ends the process if
it does not go in a few seconds.

## What it changes in the computer

Nothing: the desktop is yours. While a game runs, Retrobox keeps the screen on (with logind and
`org.freedesktop.ScreenSaver`) and can change the resolution and the power profile, and gives them back at the
end. It installs packages only when building an emulator needs them, asking for the password.

A computer that only runs Retrobox is the work of
[retrobox-console-settings](https://github.com/RetroboxProject/retrobox-console-settings), which starts it
with `--console`: EmulationStation then cannot be closed, offers to turn the computer off, and has the
settings of the system (time, keyboard, language, screen), which that project changes.

## Coming from Batocera

| Batocera | Here |
|---|---|
| `/userdata` | `~/.local/share/retrobox` |
| `/userdata/roms`, `bios`, `saves` | the same, inside; [they can be moved](configuration.md#moving-the-games) |
| `/userdata/system/configs/<emulator>` | `~/.config/retrobox/emulators/<emulator>` |
| `/userdata/system/configs/evmapy` | `~/.config/retrobox/pad2key/profiles` |
| `/usr/share/batocera` | `/opt/retrobox/share` |
| `batocera.conf` | the menu, and [`retrobox.ini`](configuration.md#retroboxini) |

The formats are the same ones: games, saves, bezels, `.keys` profiles and Windows games can be copied.
