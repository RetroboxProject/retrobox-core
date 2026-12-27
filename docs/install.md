# Installing Retrobox

```bash
curl -fsSL https://retroboxproject.github.io/install.sh | bash
```

You can [read the script](../install.sh) first. Options go after `bash -s --`:

```bash
curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- --console labwc
```

## The two ways

**With packages** (`--packages`), in Debian 13, the two latest Ubuntu LTS and Fedora. It adds
[Retrobox's repository](https://github.com/RetroboxProject/apt) of apt or dnf and installs `retrobox-core`,
`retrostation` and `retrobox-overlay` from it. The updates come with the ones of the system. In Fedora it
also enables RPM Fusion (free), where VLC's library is.

**Without them** (`--tarball`), in any distribution, also the ones that cannot be changed (Bazzite,
Silverblue, SteamOS...). Everything goes in `/opt/retrobox`, with a Python of its own; nothing is taken from
the package manager. Run the installer again to update: it only downloads what has a new version.

The installer picks the first one where it can, else the second one.

| Option | |
|---|---|
| `--packages`, `--tarball` | One of the two ways, whatever the system |
| `--check` | Only say what there is to install or update without packages |
| `--prerelease` | The version in development: the build of the last change, if it is newer than the last release |
| `--user` | Without packages and without root, in `~/.local` |
| `--uninstall` | Remove what was installed without packages (with `--user` too, if it was with it) |
| `--console labwc`, `--console openbox` | Only in Debian: make a computer that starts Retrobox and nothing else, with [retrobox-console-settings](https://github.com/RetroboxProject/retrobox-console-settings). Retrobox is installed without packages, and `retrobox-update` updates it with the rest of the system |

A computer that had Retrobox with packages has to be without them before `--tarball` or `--console`
([how to remove them](#removing-it)). The games and the settings stay.

## Bezels outside RetroArch

RetroArch draws the bezels itself. The other emulators need
[retrobox-mangohud](https://github.com/RetroboxProject/retrobox-mangohud), which comes with the installation
without packages (not with `--user`). With them:

```bash
sudo apt install retrobox-mangohud    # or: sudo dnf install retrobox-mangohud
```

## The version in development

Each change is built and published as a **pre-release**, numbered after the last release (`0.12.0.<date>`), so
the next release takes its place. `--prerelease` brings it. With packages it adds a second repository, and to
go back to the releases it is enough to remove it: what is installed stays until the next release.

```bash
sudo rm /etc/apt/sources.list.d/retrobox-prereleases.sources    # Debian, Ubuntu
sudo rm /etc/yum.repos.d/retrobox-prereleases.repo              # Fedora
```

## What is missing

`retrobox --doctor` checks, without changing anything, all that Retrobox needs: programs, graphics,
controllers, permissions, folders, emulators and BIOS files. Each line says `[ OK ]`, `[INFO]`, `[WARN]` (it
works worse, or not in every game) or `[ERR ]` (it will not work), and how to fix it. `--json` prints the same
to attach it to a bug report: it has no passwords.

Without packages, two things may need your hand:

- **ARM:** one module (evdev) is compiled during the install, so a C compiler has to be there.
- **`--user`:** your user must be able to read the controllers and to use `/dev/uinput`. Being in the
  `input` group is enough; many distributions already allow it, for Steam.

## Removing it

```bash
sudo apt remove retrobox-core retrostation retrobox-overlay retrobox-mangohud    # or: sudo dnf remove
curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- --uninstall   # without packages
```

In a console, remove its packages too: `sudo apt remove retrobox-console-settings retrobox-greeter`.

Your games and settings stay in `~/.local/share/retrobox`, `~/.config/retrobox` and
`~/.local/state/retrobox`.
