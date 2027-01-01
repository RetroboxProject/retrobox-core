# Playing

## Your games

They go in `~/.local/share/retrobox/roms`, in the folder of their system (`snes`, `psx`, `dreamcast`...).
Retrobox makes all the folders when it starts, each one with an `_info.txt` that says which files it takes,
with which emulators, and a few tips. After adding games, use *Game
settings > Update gamelists* in the menu, or restart Retrobox.

To have them in another place, such as an external drive, see
[the folders](configuration.md#moving-the-games).

### Tools for your ROMs

`retrobox-romtools` helps with folders of games, also the ones of RetroBat and Batocera. Every command
explains its options with `--help`.

```bash
# .m3u playlists for the games of several discs: "Game (Disc 1).chd", "Game (Disc 2).chd"...
retrobox-romtools m3u ~/.local/share/retrobox/roms/psx

# .cue, .gdi or .iso to CHD and back (needs chdman, from the mame-tools package)
retrobox-romtools chd *.cue
retrobox-romtools chd --dvd game.iso
retrobox-romtools chd game.chd

# a smaller ROM set with only your favorite games, for another device
retrobox-romtools export-favorites /media/sdcard/roms
retrobox-romtools export-favorites --from /path/to/roms --list
```

The favorites are read from the gamelist of each system: the one that Retrostation keeps with its media
(`~/.local/share/retrobox/frontend/media/<system>/gamelist.xml`) for the ROMs of Retrobox, unless its library is the one
compatible with Batocera, and the `gamelist.xml` inside any other folder.

## BIOS files

Some systems (PlayStation, Dreamcast, Neo Geo...) need files of the original machine. They go in
`~/.local/share/retrobox/bios`. *Game settings > Missing BIOS check* lists the ones that your systems lack,
with their exact name, and `retrobox --doctor` too.

When a game cannot start without one, Retrobox says which file to put where. If the file only improves
something, it asks and starts the game anyway.

That list is Retrobox's own, with the files and the versions that Batocera has added to its own since: it is brought
each time Retrobox starts, if there is network.

## Options

![The options of a game](screenshots/game-options.webp)

Every option can be set for all the games, for a system or for one game; the closest one to the game wins.
Among them: the emulator and its core, the resolution, bezels, shaders, the power profile and what each
emulator has of its own.

## Shortcuts

They are the same in every emulator. *Hotkey* is the Home or Guide button, or Select if the controller has
none.

| Controller | |
|---|---|
| Hotkey, held for a moment | [The menu over the game](https://github.com/RetroboxProject/retrobox-overlay): save, load, discs, volume... |
| Hotkey + Start | Leave the game |
| Hotkey + Y | On-screen keyboard, in the web apps, and in any game once the controller is [changed to a mouse](apps.md#with-a-controller) |
| Hotkey + Left / Right | Rewind / fast forward |
| Hotkey + R1 | Translate the screen |
| Hotkey + L2 / R2 | Swap the two screens / next layout (Nintendo DS, 3DS, Wii U) |
| Hotkey + L3 | Next disc |
| Hotkey + R3 | Show or hide the bezel |

| Keyboard | |
|---|---|
| Ctrl + Shift + O | The menu over the game |
| Shift + Esc | Leave the game |

An emulator that cannot do one of these ignores it. They are read by retrobox-overlay: without it there are
none. To change them, copy [`hotkeys.yaml`](../share/pad2key/hotkeys.yaml) to
`~/.config/retrobox/pad2key/hotkeys.yaml` and edit it.

In a computer that only runs Retrobox ([retrobox-console-settings](https://github.com/RetroboxProject/retrobox-console-settings))
the menu can stay open behind the game. There, Hotkey + A goes to its Home screen and Hotkey + B to the one of
the game that is running, to go back to it or close it.

## Bezels

![Super Metroid inside its bezel](screenshots/bezel-snes.webp)

They are in *Downloads > Content downloader*, as `retrobat-bezels`, and are chosen in the *Decorations* of all
the games, a system or a game. To use your own, put them in
`~/.local/share/retrobox/decorations/<name>/`, as Batocera has them:

- `systems/<system>.png` for a system, `games/<system>/<game>.png` for a game, `default.png` for the rest,
  each one with its `.info` file.
- Ending in the shape of the screen (`megadrive_16_10.png`), one is only for the screens like that, and goes
  before the others. The shapes are `4_3`, `16_10`, `16_9`, `21_9`...

With a set chosen, the bezel that the scraper downloads for a game (*Bezel (16:9)*, from ScreenScraper) goes before
all of these. *Bezel priority*, next to the decorations, puts the ones of the set first instead: for all the games, a
system or a game.

Shaders are downloaded from the same place (`retrobox-shaders`).

## Achievements

Put your [RetroAchievements](https://retroachievements.org) account in *Accounts > RetroAchievements settings*
and it is set in every emulator that has them: RetroArch, PCSX2, Dolphin and Flycast. Change it only there: what is changed in the
emulator is written again in the next game.

Hardcore mode turns off rewind and saved states, as its rules say.

## Playing online

*Accounts > Netplay settings* has your name and the server to connect through. Then the games that can be
played online offer to host a room, and the lobby shows the ones that others have open. It works with
RetroArch's cores, and both players need the same game and the same core.

## Downloads

*Downloads*, in the main menu, has themes, music, bezels, shaders and free games. They come from Batocera's store and from
Retrobox's own packages, and can be updated or removed from there. In a terminal it is `retrobox-store`:

```bash
retrobox-store list
retrobox-store install retrobat-bezels
retrobox-store update
```

It also has the cores of RetroArch (`retrobox-store install snes9x_libretro`), as its own *Online Updater*
does.

## Playing without interruptions

While a game runs, the screen does not turn off and the computer does not sleep by itself, although a
controller does not count as activity for most desktops. Closing the lid or asking for it still does.
