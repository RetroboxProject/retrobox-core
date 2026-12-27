# Apps

Retrobox can open more than games. *Apps* has shortcuts to streaming services, which are opened full screen in
Chrome or Firefox (one of them has to be installed), and you can add your own programs.

## With a controller

In a web page there is no need of a mouse or a keyboard:

| Controller | |
|---|---|
| Left stick / right stick | Mouse / scroll |
| D-pad | Arrow keys |
| A | Click |
| B | Back; with nothing behind, close it |
| Start / Select | Play and pause / next field |
| L1 / R1 | Page up / page down |
| Hotkey + L1 / R1 | Previous / next track |
| Hotkey + Y | On-screen keyboard |
| Hotkey + Start | Back to Retrobox |

(Names of the buttons as in a Super Nintendo controller.)

## Your own programs

The `.sh` and `.run` files of `~/.local/share/retrobox/linuxapps` appear in *Linux apps*. They have to be
executable (`chmod +x`). Retrobox waits until they end.

They have neither the menu over the games nor the shortcuts. Turn on *In-game menu (overlay)*, for all of them
or for one, to have both.

## Kodi

It is one more app, and Retrobox offers to install it the first time, or do it with
`retrobox --install-emulator kodi`. On a PC with Flatpak it is the one of Flathub; on ARM, or without it, it
is built from its source, which takes a long time. If you already have Kodi, it is used.

Your controller works in it as in the menu of Retrobox. It comes with the
[WebApp Launcher](https://github.com/manu-romero-411/plugin.program.webapplauncher) add-on, to open the
streaming services from Kodi.

If the controller does nothing in a Kodi built by an old version of Retrobox, this repairs it without building
it again:

```bash
/opt/retrobox/tools/emulators/kodi.sh --joystick-addon
```

*Kodi integration*, in the settings of the system, removes it from the apps.
