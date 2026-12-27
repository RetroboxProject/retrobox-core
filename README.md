# Retrobox

Retrobox turns a Linux computer into a retro gaming console: a full-screen menu that you drive with a
controller, where every game starts already configured. It brings the experience of
[Batocera](https://batocera.org) and [RetroBat](https://www.retrobat.org) to Debian, Ubuntu, Fedora and
the rest, as one more program of your desktop.

![The menu of systems](docs/screenshots/system-view.webp)

## Install

```bash
curl -fsSL https://retroboxproject.github.io/install.sh | bash
```

In Debian 13, the two latest Ubuntu LTS and Fedora it adds Retrobox's repository, so it is updated with
the rest of the system. In any other distribution (Arch, openSUSE, Bazzite, Silverblue...) it installs
everything in a folder of its own, and running it again updates it. For 64-bit PCs and ARM. For a Nintendo Switch there are
[images with everything](https://github.com/manu-romero-411/nx-debian).

Then:

1. Open **Retrobox** from the menu of applications.
2. Put your games in `~/.local/share/retrobox/roms`, where there is a folder for each system.
3. Pick a game. If its emulator is not installed yet, Retrobox offers to do it.

`retrobox --doctor` checks the computer and says how to fix what is missing. The other ways to install it,
how to try the version in development and how to remove it are in [docs/install.md](docs/install.md).

Retrobox has no games nor BIOS files: use only the ones that you own.

## What it does

| | |
|---|---|
| ![A list of games](docs/screenshots/game-list.webp) | ![A game inside its bezel](docs/screenshots/bezel-megadrive.webp) |
| **More than 150 systems**, with covers, videos and descriptions downloaded from the internet. | **Bezels and shaders**, to play old games as they were seen, without black bars. |
| ![The options of a game](docs/screenshots/game-options.webp) | ![The menu over a game](docs/screenshots/overlay-menu.webp) |
| **Options for each system and each game**: emulator, resolution, shaders, power profile... | **A menu over any game**: save and load, change discs, volume, or leave. |

- **Controllers that just work.** You tell Retrobox once where your buttons are, and it sets up every
  emulator with it. The same shortcuts work in all of them ([the list](docs/games.md#shortcuts)).
- **Emulators installed from the menu**, always their official version: RetroArch, Dolphin, PCSX2, RPCS3,
  Cemu, Vita3K and [many more](docs/emulators.md).
- **RetroAchievements and netplay**, set up in one place.
- **More than old consoles:** [Windows games](docs/windows-games.md) with Proton, the ones of Steam, Heroic
  and Lutris, and [apps](docs/apps.md) such as Kodi or streaming services.

## How it is made

This repository, `retrobox-core`, has the systems, the emulators' configuration and what starts the games.
It works together with other projects, which the installer brings:

| Project | What it is |
|---|---|
| [retrostation](https://github.com/RetroboxProject/retrostation) | The menu that you see: a version of EmulationStation, for Linux and Android |
| [retrobox-overlay](https://github.com/RetroboxProject/retrobox-overlay) | The menu over the games, and what reads the shortcuts of the controllers |
| [retrobox-mangohud](https://github.com/RetroboxProject/retrobox-mangohud) | Bezels for the emulators that have none (optional) |
| [retrobox-console-settings](https://github.com/RetroboxProject/retrobox-console-settings) and [retrobox-greeter](https://github.com/RetroboxProject/retrobox-greeter) | To make a computer that only runs Retrobox, as a console does (optional) |

## Documentation

- [Installing, updating and removing it](docs/install.md)
- [Playing](docs/games.md): games, BIOS, shortcuts, bezels, achievements, netplay, downloads
- [Emulators](docs/emulators.md)
- [Windows games](docs/windows-games.md)
- [Apps and Kodi](docs/apps.md)
- [Configuration](docs/configuration.md): files, folders and adding systems

To work on Retrobox:

- [How it works](docs/architecture.md)
- [Development](docs/development.md): running it from a checkout, tests and packages
- [Components](components/README.md): how the other projects plug into this one

## License and credits

GPL-2.0, see [LICENSE](LICENSE). The configuration of the emulators comes from
[batocera-configgen](https://github.com/batocera-linux/batocera.linux/tree/master/package/batocera/core/batocera-configgen),
of the Batocera project.

The screenshots use pictures of the
[libretro thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails), the
[es-theme-iconic](https://github.com/manu-creative-411/es-theme-iconic) theme and the
[RetroBat bezels](https://github.com/RetroBat-Official/retrobat-bezels). The games and their artwork belong
to their owners.
