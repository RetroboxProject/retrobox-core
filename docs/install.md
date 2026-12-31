# Installing Retrobox

```bash
curl -fsSL https://retroboxproject.github.io/install.sh | bash
```

You can [read the script](../install.sh) first. Options go after `bash -s --`:

```bash
curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- --console labwc
```

The first time, it asks [where to put it](#where-it-goes). It has a Python of its own, and nothing is taken from the
package manager: it works in any distribution as recent as Debian 13 (glibc 2.41), also in the ones that cannot be changed (Bazzite, Silverblue,
SteamOS...).

**To update it:**

```bash
retrobox --update                # to the last release
retrobox --update prerelease     # or to the version in development, if it is newer
retrobox --update check          # only say what there is
```

It runs the installer again, which only downloads what has a new version.

| Option | |
|---|---|
| `--check` | Only say what there is to install or update |
| `--prerelease` | The [version in development](#the-version-in-development) |
| `--user` | Only for you, by default in `~/.local/lib/retrobox` |
| `--system-setup` | With an installation of your own, [set up the system](#where-it-goes) too, as root |
| `--prefix DIR` | In a folder of your choice |
| `--uninstall` | [Remove it](#removing-it) |
| `--console labwc`, `--console openbox` | Only in Debian: make a computer that starts Retrobox and nothing else, with [retrobox-console-settings](https://github.com/RetroboxProject/retrobox-console-settings). `retrobox-update` updates it with the rest of the system |

## Where it goes

| Options | Folder | Commands and menu entry | udev rules, `input` group, MangoHud |
|---|---|---|---|
| none | `/opt/retrobox` | `/usr/local` | Yes |
| `--user` | `~/.local/lib/retrobox` | `~/.local` | If you say so |
| `--prefix DIR` | `DIR` | `/usr/local` | Yes |
| `--prefix DIR --user` | `DIR` | `~/.local` | If you say so |

An installation of your own asks, the first time, whether to set up the system too (no, with no terminal), and its
updates keep doing what you answered. To add it later:

```bash
bash ~/.local/lib/retrobox/install.sh --system-setup
```

If there is also an installation for all the users, the system is its business: nothing is asked, and removing yours
leaves the udev rules and MangoHud.

What needs root asks for the password once, with `pkexec` (with `sudo` if there is no `pkexec`, or with
`RETROBOX_ELEVATE=sudo`).

`DIR` has to be empty or not exist yet: each update replaces it as a whole, so your games and settings cannot be in it.
Running the installer again updates the installation of the `retrobox` command, wherever it is. `--console` is always in
`/opt/retrobox`.

## Bezels outside RetroArch

RetroArch draws the bezels itself. The other emulators need
[retrobox-mangohud](https://github.com/RetroboxProject/retrobox-mangohud), which the installer brings too when it sets up
the system.

## The version in development

Each change is built and published as a **pre-release**, numbered after the last release (`0.12.0.<date>`), so
the next release takes its place. `--prerelease` brings it. Without it, the installer waits for that release.

## What is missing

`retrobox --doctor` checks, without changing anything, all that Retrobox needs: programs, graphics,
controllers, permissions, folders, emulators and BIOS files. Each line says `[ OK ]`, `[INFO]`, `[WARN]` (it
works worse, or not in every game) or `[ERR ]` (it will not work), and how to fix it. `--json` prints the same
to attach it to a bug report: it has no passwords.

Without the system set up, your user must be able to read the controllers and to use `/dev/uinput`. Being in the `input`
group is enough; many distributions already allow it, for Steam.

## Removing it

```bash
retrobox --uninstall
```

Run it as yourself, without `sudo`: it asks for the password if it needs it. It removes the program with its
components, what it put in the system, your emulators (with their Flatpaks), and its logs and cache. It asks before:

- purging the `retrobox-*` packages, those of a console;
- deleting your settings (`~/.config/retrobox`);
- deleting your data (`~/.local/share/retrobox`, with the saves, BIOS and ROMs in it).

The answer is no unless you type `y`, and with no terminal. ROMs, saves and BIOS in folders of their own are never
deleted. The `input` group and the system packages that the emulators asked for stay. Other users keep their folders.

Without the `retrobox` command:

```bash
curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- --uninstall
```
