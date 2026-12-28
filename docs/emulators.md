# Emulators

![Retrobox offers to install an emulator](screenshots/setup-screen.webp)

Retrobox comes with no emulator. When you start a game whose emulator is missing it offers to install it, and
then starts the game. From a terminal:

```bash
retrobox --install-emulator                 # the list
retrobox --install-emulator dolphin-emu     # install it, or update it
retrobox --remove-emulator dolphin-emu      # its settings and saves stay
```

To **update** the one of a game, start it and hold **L1 and R1** (Ctrl and Shift on a keyboard) while the screen
is black. If the new version cannot be installed, the old one stays. A game waits 0.75 seconds for them:
`UpdateChordTime`, in milliseconds, in `es_settings.cfg` changes it.

They are taken from their own authors, in the best way that each one has for your computer: a published
program if there is one, else it is built from its source, which takes a while.

| | How |
|---|---|
| Cemu, Dolphin, Eden, PCSX2, PPSSPP, RetroArch, RPCS3, Ryujinx, Vita3K | Published by its project |
| Keisho, Redream, Supermodel | Published by its project |
| ares, Flycast, Mupen64Plus | Built |
| Kodi | From Flathub on PCs with Flatpak, else built |
| umu (Windows games) | Published by its project |

They go in `~/.local/share/retrobox/emulators`. If a build needs packages of the system, the desktop asks for
your password in a window.

## Using your own

Retrobox uses the first one that it finds:

1. The one that it installed.
2. An AppImage of yours in `~/Applications`, `~/AppImages` or `~/.local/bin`.
3. The one of your distribution.

This is how Azahar, DOSBox, MAME, melonDS, ScummVM and shadPS4 work, which have no installer here. RetroArch,
Redream, Supermodel and Keisho have to be Retrobox's. The ones of Flatpak are not used (but Kodi), as they do
not see the settings that Retrobox writes.

`retrobox --doctor` says which one is used for each.

## Their settings

Retrobox keeps the settings of each emulator in `~/.config/retrobox/emulators/<emulator>`, apart from the ones
that you may already have, and writes there the options of the menu every time that a game starts. Change them
in the menu: what is changed in the emulator may be written again.

## RetroArch's cores

The installer brings the usual ones: arcade (MAME 2003-Plus, FBNeo), NES, SNES, Nintendo 64, Game Boy, Game
Boy Advance, Mega Drive, Dreamcast, PC Engine, PlayStation, and the consoles of Atari, among others. When a
game needs another one, Retrobox says which, and offers to open RetroArch to download it (*Online Updater >
Core Downloader*).

## Notes about some of them

**Keisho** plays Sega's Model 1, 2 and 3 arcade games, and it is the default for the first two. It recognizes
a game by its contents, not by its name. With F10 it opens its own menu, and what is set there stays.

**PlayStation controllers.** In ares and in RetroArch's PlayStation cores, *Controls* chooses what is plugged in
each port: a standard pad, a DualShock... With the standard one, which has no sticks, the left stick moves as
the D-pad.
