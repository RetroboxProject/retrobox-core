# Retrobox components

retrobox-core is the host: the paths and `retrobox.ini`, the systems, configgen, the launcher and the
startup that loads the environment and runs EmulationStation. Everything else is a **component**, a
project of its own that plugs into it and says what it is in a manifest, `component.ini`:

| Component | Repository | What it is responsible for |
|---|---|---|
| `emulationstation` | retrostation | the frontend: its binary, resources and themes |
| `mangohud` | retrobox-mangohud | bezels, HUD and tattoos outside RetroArch |
| `overlay` | retrobox-overlay | the in-game overlay, the on-screen keyboard, and the input daemon (hotkeys, pad-to-keyboard) |
| `console-settings` | retrobox-console-settings | turning a machine into a console: its sessions (labwc, Openbox), the machine's settings, `retrobox-update` |
| `greeter` | retrobox-greeter | the LightDM greeter, the lock screen and the power manager |

retrobox-core does not know a component by name: what it needs from one, it reads from its manifest
(the daemons to run with EmulationStation, its settings pages) or finds by command name (the
components' commands are their interface). A machine image (nx-debian) is not a component: it
configures them through `/etc/retrobox`.

This folder is for the components that run **without their package**: retrostation and the overlay
when `install.sh` installs Retrobox without packages, and whatever a checkout of retrobox-core is tried
with (`bin/retrobox`). Its content is not part of the repository.

## Putting a component here

```bash
bin/retrobox --install-component retrostation-x86_64.AppImage                    # a file or a URL
bin/retrobox --install-component retrobox-console-settings-0.5-all.tar.gz
bin/retrobox --components                 # what is installed, from where, and what it lacks
bin/retrobox --remove-component overlay
```

A component installed here wins over the same component installed from its package, so a checkout can
run a newer build than the system's. `RETROBOX_COMPONENTS_DIR` (`:`-separated) moves this folder.
Installing into an `/opt/retrobox` tree needs `sudo`.

This only brings what can run from a folder: what needs root and a fixed place on the system
(udev rules, polkit, PAM, sudoers, LightDM, logind, system units) only comes with the component's
`.deb`/`.rpm`. `retrobox --doctor` says what each component lacks.

## The AppImage and the tarball

Both are unpacked here, checked against the `SHA256SUMS` next to them in the release when there is one,
and the new folder replaces the old one in one rename.

A component with programs has an AppImage, `<package>-<x86_64|aarch64>.AppImage`: the folder below is its
root (`component.ini` next to `AppRun`). It brings the libraries that a distribution may lack, and once
unpacked it needs no FUSE. The user units of its daemons are in its `share/`: Retrobox installs them
while it runs.

One that is only scripts has a tarball, `retrobox-<package-suffix>-<version>-<arch>.tar.gz` (`<arch>`:
`amd64`, `arm64` or `all`). It holds **one folder**, which becomes `components/<name>/`:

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
files, no links leaving it).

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
systemd_unit = retrobox-inputd.service        ; optional: its user unit, which an AppImage has in share/
env_file = inputd.env           ; the environment for the unit, in $XDG_RUNTIME_DIR/retrobox

[settings]                      ; pages for retrobox --settings, for a file of its own
pages = share/settings/overlay.yaml   ; format: lib/retrobox/settings/component_pages.py
i18n = share/settings/i18n            ; <language>.yaml, en.yaml the reference

[session]                       ; for the console sessions of console-settings
steps = session.d               ; executables run at every start (retrobox-session-steps)
```

The session steps of every component are run by console-settings' sessions together with
`/etc/retrobox/session.d` and `~/.config/retrobox/session.d`, in the order of their names: a step of
the same name there replaces the component's, and a link to `/dev/null` turns it off.

Paths are relative to the component's folder and may not leave it. Unknown sections and keys are
ignored, so a manifest can be newer than the core reading it.

### What a component's package installs besides

* `/usr/share/retrobox/components/<name>/`: the manifest and what it names (settings pages,
  session steps), never configuration: the machine's goes in `/etc/retrobox`.

### Where retrobox-core looks

1. `$RETROBOX_COMPONENTS_DIR`, else this folder: `<name>/component.ini`;
2. `<dir>/retrobox/components/<name>/component.ini` for each of `$XDG_DATA_DIRS` (`/usr/local/share`,
   `/usr/share`): a component's package installs its manifest and data there, its commands in
   `/usr/bin`;
3. `share/components-compat/<name>.ini` of the core: manifests kept for releases of a component made
   before it had its own, used only when all of its commands are in the PATH.

The first one found of each name is the one. `emulationstation` and `mangohud` installed here are
also where the frontend (`RETROBOX_FRONTEND_DIR`) and the MangoHud prefix are taken from (the same
layout as `<install dir>/frontend` and `<install dir>/libexec/mangohud` of their packages).
