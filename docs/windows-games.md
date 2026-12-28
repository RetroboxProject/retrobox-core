# Windows games

The `windows` system runs Windows games with [Proton](https://github.com/ValveSoftware/Proton), through
[umu](https://github.com/Open-Wine-Components/umu-launcher). Retrobox offers to install umu with the first
game, or do it with `retrobox --install-emulator umu`. When Proton or Steam's runtime is missing, the launch
downloads it first: it needs the network and takes a while.

From the launch to the game's first window, a blue screen shows what is going on: downloads, the changes in the
prefix and the messages of Proton. It is a fake: nothing has failed. What comes before the game is saved in
`windows-setup.log`. The windows of the game, and that screen, have the class `steam_app_retrobox` (with a
`GAMEID` in `autorun.cmd`, the game's have `steam_app_` and that id, without `umu-`).

The option *Start screen* turns it off, for all the games or for one. Then nothing shows the downloads, nor can
they be cancelled.

Each launch also looks for updates of the runtime, and of Proton when the option *Proton version* follows its
releases. An update can be cancelled: the game starts with what is installed, and the next launch goes on with
the download.

32-bit games use the 32-bit graphics driver of the system (`libgl1-mesa-dri:i386` in Debian). Without it they run
on the 64-bit one, with Wine's WoW64 mode, which can be slower. The option *WoW64 mode* decides it, for all the
games or for one. Do not turn it off without that driver: 32-bit games do not start, or show nothing.

## The files

In `roms/windows`, with the same formats as Batocera:

| File | What it is |
| --- | --- |
| `.exe` | A program |
| `.pc` | A folder with a game and an `autorun.cmd` |
| `.wine` | A folder with a Windows of its own (a Wine prefix) where the game is installed |
| `.wtgz` | A `.wine` in a `tar.gz`: it is unpacked the first time |
| `.wsquashfs` | A `.wine` in a squashfs: it is not unpacked, and what changes goes to `saves/windows/<name>` |

What the games of `.exe`, `.pc` and `.wtgz` save is in `~/.local/share/retrobox/wine-prefixes/<system>/`.

## Installing a game

1. Put its installer (`.exe`, `.msi` or `.iso`) in `roms/windows_installers` and start it from Retrobox.
2. Update the list of games. It is in *Windows*, as `<name of the installer>.wine`.
3. The first launch writes its `autorun.cmd`. If it found several programs, open that file and uncomment the
   right one.

## `autorun.cmd`

It says what to run:

```
DIR=drive_c/Games/Example
CMD="Example Game.exe" -windowed
```

`LANG` and `ENV` set the language and variables. `GAMEID` and `STORE` apply the fixes that the
[umu database](https://umu.openwinecomponents.org/) has for a game. Batocera's `SAVEDIR` and `SAVEFILES` are
ignored.

## Proton

The option *Proton version*, for all the games or for one:

- `AUTO`: the newest GE-Proton installed, else the newest Proton, else it downloads GE-Proton.
- `GE-Proton`, `UMU-Latest`: always the last one of each.
- The others are the ones found in `~/.local/share/retrobox/wine-runners`, Steam, Heroic and umu.

Plain Wine cannot be used. Going back to an older Proton may break a game that a newer one has already opened.

## winetricks

`retrobox-winetricks` installs what a game misses in its prefix, with the Proton of that game. After the game
goes anything winetricks takes:

```
retrobox-winetricks duck.wine -q dotnet40
retrobox-winetricks duck.wine list-installed
retrobox-winetricks duck.wine
```

The game is a path, or a name in `roms/windows`. `-q` answers the installers by itself. Without anything else
the menu of winetricks opens, which installs that way too (`--gui` instead shows the installers). The windows
go to the screen of the machine, also from SSH. Close the game first, and start it once before if it is not a
`.wine`: that is when its prefix is made.

## Graphics

Proton turns Direct3D into Vulkan with DXVK, which needs a graphics card with Vulkan 1.3. Retrobox checks it
and says so, instead of starting a game that will not work. With an older card, turn the *DXVK* option off, or
put an older DXVK in [`share/dxvk`](../share/dxvk/README.md).

## Coming from Batocera

A `.wine` made by Batocera has its saves in `drive_c/users/root`, and Proton looks for them in
`drive_c/users/steamuser`: move them after copying it.
