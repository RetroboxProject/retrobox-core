# Retrobox components

retrobox-core is the host: the paths and `retrobox.ini`, the systems, configgen, the launcher and the
startup that loads the environment and runs EmulationStation. Everything else is a **component**, a
project of its own that plugs into it and says what it is in a manifest, `component.ini`:

| Component | Repository | What it is responsible for |
|---|---|---|
| `emulationstation` | retrobox-emulationstation | the frontend: its binary, resources and themes |
| `mangohud` | retrobox-mangohud | bezels, HUD and tattoos outside RetroArch |
| `overlay` | retrobox-overlay | the in-game overlay, the on-screen keyboard, the task screen, and the input daemon (hotkeys, pad-to-keyboard) |
| `system-settings` | retrobox-system-settings | turning a machine into a console: its sessions (labwc, Openbox), the machine's settings, `retrobox-update` |
| `greeter` | retrobox-greeter | the LightDM greeter, the lock screen and the power manager |

retrobox-core does not know a component by name: what it needs from one, it reads from its manifest
(the daemons to run with EmulationStation, its settings pages) or finds by command name (the
components' commands are their interface). A machine image (nx-debian) is not a component: it
configures them through `/etc/retrobox`.

This folder is where components are installed **from their tarball**, so a checkout of retrobox-core
runs with them (`bin/retrobox`), and so does an install made with `install.sh`. Its content is not part
of the repository.

## Installing a component from its tarball

```bash
bin/retrobox --install-component ~/Descargas/retrobox-overlay-0.8.0-amd64.tar.gz
bin/retrobox --install-component https://github.com/RetroboxProject/retrobox-overlay/releases/download/v0.8/retrobox-overlay-0.8.0-amd64.tar.gz
bin/retrobox --components                 # what is installed, from where, and what it lacks
bin/retrobox --remove-component overlay
```

A component installed here wins over the same component installed from its package, so a checkout can
run a newer build than the system's. `RETROBOX_COMPONENTS_DIR` (`:`-separated) moves this folder.
Installing into an `/opt/retrobox` tree needs `sudo`.

A tarball only brings what can run from a folder: what needs root and a fixed place on the system
(udev rules, polkit, PAM, sudoers, LightDM, logind, systemd units) only comes with the component's
`.deb`/`.rpm`. `retrobox --doctor` says what each component lacks.

## The tarball

`retrobox-<package-suffix>-<version>-<arch>.tar.gz` (`<arch>`: `amd64`, `arm64`, or `all` for
scripts), with a `SHA256SUMS` next to it in the release. It holds **one folder**, named after the
component, which becomes `components/<name>/`:

```
<name>/
├── component.ini      # the manifest (required)
├── VERSION            # optional
├── bin/               # its commands: added to the PATH of everything Retrobox starts
├── libexec/           # its helpers
├── share/             # its data (settings pages, i18n, ...)
├── session.d/         # steps for the console sessions (see [session])
└── LICENSE ...
```

It is unpacked with tar's `data` filter (no absolute paths, nothing outside its folder, no device
files, no links leaving it), checked against `SHA256SUMS` when there is one, and the new folder
replaces the old one in one rename.

## The manifest

```ini
[component]
name = overlay                  ; a-z, 0-9 and -; the folder's name too
package = retrobox-overlay      ; its .deb/.rpm
summary = In-game overlay and input daemon
version = @VERSION@             ; filled in by its build (a checkout leaves it: "unknown")
arch = @ARCH@                   ; filled in by its build: amd64, arm64 or all

[requires]                      ; the components it needs, with their minimum version (empty: any)
core = 0.8
emulationstation =

[provides]
commands = retrobox-overlay retrobox-inputd   ; looked up in its bin/, else the PATH
capabilities = overlay task-screen input-daemon on-screen-keyboard

[service:inputd]                ; a daemon Retrobox runs while EmulationStation runs (any number)
exec = retrobox-inputd --parent {parent_pid}  ; must stop when that process ends
systemd_unit = retrobox-inputd.service        ; optional: run as this user unit when it comes from a package
env_file = inputd.env           ; the environment for the unit, in $XDG_RUNTIME_DIR/retrobox

[settings]                      ; pages for retrobox --settings, for a file of its own
pages = share/settings/overlay.yaml   ; format: lib/retrobox/settings/component_pages.py
i18n = share/settings/i18n            ; <language>.yaml, en.yaml the reference

[session]                       ; for the console sessions of system-settings
steps = session.d               ; executables run at every start (retrobox-session-steps)
```

The session steps of every component are run by system-settings' sessions together with
`/etc/retrobox/session.d` and `~/.config/retrobox/session.d`, in the order of their names: a step of
the same name there replaces the component's, and a link to `/dev/null` turns it off.

Paths are relative to the component's folder and may not leave it. Unknown sections and keys are
ignored, so a manifest can be newer than the core reading it.

### What a component's package installs besides

* `/usr/share/retrobox/components/<name>/`: the manifest and what it names (settings pages,
  session steps), never configuration: the machine's goes in `/etc/retrobox`;
* `/usr/share/retrobox/releases.d/<NN>-<package>.list`: the GitHub repository its releases come
  from, so that system-settings' `retrobox-update` updates it without a central list.

### Where retrobox-core looks

1. `$RETROBOX_COMPONENTS_DIR`, else this folder: `<name>/component.ini` (tarballs);
2. `<dir>/retrobox/components/<name>/component.ini` for each of `$XDG_DATA_DIRS` (`/usr/local/share`,
   `/usr/share`): a component's package installs its manifest and data there, its commands in
   `/usr/bin`;
3. `share/components-compat/<name>.ini` of the core: manifests kept for releases of a component made
   before it had its own, used only when all of its commands are in the PATH.

The first one found of each name is the one. `emulationstation` and `mangohud` installed here are
also where the frontend (`RETROBOX_FRONTEND_DIR`) and the MangoHud prefix are taken from (the same
layout as `<install dir>/frontend` and `<install dir>/libexec/mangohud` of their packages).
