# Development

## Running it from a checkout

`bin/retrobox` works as it is, with the same folders of data and settings as an installed Retrobox:

```bash
git clone https://github.com/RetroboxProject/retrobox-core && cd retrobox-core
bin/retrobox --doctor      # what is missing
bin/retrobox
```

The easiest way to have what it needs is to [install Retrobox](install.md) first, and to use its Python and its
components (EmulationStation and the overlay) in the checkout:

```bash
ln -s /opt/retrobox/venv venv
RETROBOX_COMPONENTS_DIR=/opt/retrobox/components bin/retrobox
```

Without it, make `venv` with `requirements.txt` and [bring the components](../components/README.md) to the checkout.
There, one of `components/` can also be newer than the installed one: `bin/retrobox --install-component` takes the
AppImage that `./build.sh` leaves in `dist/` in retrostation and the overlay.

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
| `tools/` | The installers of the emulators |
| `components/` | Other projects, unpacked |
| `system/` | udev rules and polkit |
| `packaging/` | The entry of the menu of applications, and its icons |
| `tests/`, `dev/`, `docs/` | What is only for working on it |

In a terminal, everything says what it does as `[INFO]`, `[ OK ]`, `[WARN]` or `[ERR ]`.

## Releases

There is nothing to build: [`install.sh`](../install.sh) takes the code of the tag. The workflow *Check and publish* checks
everything and publishes:

- **Each push to `main`**, a pre-release, `continuous`, numbered over the last release (`0.12.0.<date>`) and under
  the next one.
- **Run by hand with a version** (`v0.13`), that release.

Then *Try install.sh* installs the pre-releases in clean containers of several distributions.

`dev/release.sh minor` makes the release of all the projects at once, leaving out the ones with nothing
pushed since their last one. It needs [`gh`](https://cli.github.com).
