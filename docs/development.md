# Development

## Running it from a checkout

`bin/retrobox` works as it is, with the same folders of data and settings as an installed Retrobox:

```bash
git clone https://github.com/RetroboxProject/retrobox-core && cd retrobox-core
bin/retrobox --doctor      # what is missing
bin/retrobox
```

The easiest way to have what it needs is to install Retrobox first, with its packages: the checkout uses their
dependencies, EmulationStation and overlay. Without them, the dependencies are the ones of `tools/deps` (or
`requirements.txt`, in a virtual environment), and the other projects can be unpacked in `components/`, which
goes before the packages:

```bash
RELEASES=https://github.com/RetroboxProject
bin/retrobox --install-component \
    $RELEASES/retrostation/releases/latest/download/retrostation-x86_64.AppImage \
    $RELEASES/retrobox-overlay/releases/latest/download/retrobox-overlay-x86_64.AppImage
```

## Checks

```bash
pip install -r dev/requirements-dev.txt    # pytest and pylint
dev/check.sh                               # all that the CI checks
dev/check.sh tests                         # or pylint, or shell
```

- The tests need no emulators nor controllers, and never touch your home.
- pylint is strict, but in `lib/retrobox/configgen`, which comes from Batocera: there a file cannot have new
  messages over `dev/pylint-baseline.json`. After cleaning some, `python3 dev/pylint_baseline.py --update`.
- shellcheck, for every script.

`dev/batocera_bios.py` says which BIOS files Batocera knows and we do not. The CI runs it every two weeks and
opens an issue if there are new ones.

## Folders

| | |
|---|---|
| `bin/` | The commands |
| `lib/retrobox/` | The code ([its pieces](architecture.md#the-pieces)) |
| `libexec/` | Programs that only Retrobox runs |
| `share/` | The data: systems, options, shortcuts, fonts |
| `tools/` | The installers of the emulators, and the lists of dependencies |
| `components/` | Other projects, unpacked |
| `system/` | udev rules and polkit |
| `packaging/`, `tests/`, `dev/`, `docs/` | What is not installed |

In a terminal, everything says what it does as `[INFO]`, `[ OK ]`, `[WARN]` or `[ERR ]`.

## Packages

```bash
packaging/deb/build-deb.sh     # dist/retrobox-core_<version>_all.deb
packaging/rpm/build-rpm.sh     # dist/retrobox-core-<version>-1.noarch.rpm
```

## Releases

The workflow *Build packages* checks everything, builds the packages and tries them in clean containers:

- **Each push to `main`** publishes a pre-release, `continuous`, numbered over the last release
  (`0.12.0.<date>`) and under the next one.
- **Run by hand with a version** (`v0.13`), it publishes that release.

`release.sh`, in [RetroboxProject/apt](https://github.com/RetroboxProject/apt), makes the ones of all the
projects at once.
