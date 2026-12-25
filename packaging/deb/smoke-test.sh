#!/usr/bin/env bash
# Smoke test for the retrobox .deb. Meant for a throwaway container/VM:
# it installs the package system-wide and purges it afterwards.
#
#   sudo packaging/deb/smoke-test.sh path/to/retrobox-core_X_all.deb
#
# Checks, in order:
#   1. apt resolves every Depends from the distro's own repositories.
#   2. /usr/bin/retrobox works through its symlink.
#   3. As an UNPRIVILEGED user (so /opt/retrobox is effectively read-only),
#      `retrobox` warns that EmulationStation is missing, generates its
#      configuration under that user's XDG directories and fails only
#      because the EmulationStation binary isn't part of this package,
#      which is the expected outcome.
#   4. Nothing was written inside /opt/retrobox while doing so.
#   5. Purging removes /opt/retrobox completely.
set -euo pipefail

DEB="${1:?usage: $(basename "$0") path/to/retrobox.deb}"
[[ "${EUID}" -eq 0 ]] || { echo "smoke-test: run as root" >&2; exit 1; }

fail() { echo "SMOKE TEST FAILED: $*" >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq "$(readlink -f "${DEB}")"

echo "--- /usr/bin/retrobox --help / --version"
retrobox --help | head -3
retrobox --version
[[ -f /etc/retrobox/retrobox.ini ]] || fail "/etc/retrobox/retrobox.ini was not installed"
grep -q '^/etc/retrobox/retrobox.ini$' /var/lib/dpkg/info/retrobox-core.conffiles \
    || fail "/etc/retrobox/retrobox.ini is not a conffile"

echo "--- application menu entry and icon"
[[ -f /usr/share/applications/retrobox.desktop ]] || fail "no /usr/share/applications/retrobox.desktop"
grep -qx 'Exec=/usr/bin/retrobox' /usr/share/applications/retrobox.desktop \
    || fail "the menu entry does not run /usr/bin/retrobox"
for size in 16 22 24 32 48 64 96 128 256 512; do
    [[ -s "/usr/share/icons/hicolor/${size}x${size}/apps/retrobox.png" ]] \
        || fail "no ${size}x${size} icon"
done

echo "--- startup as an unprivileged user"
user_home="$(mktemp -d)"
chown nobody "${user_home}"
set +e
output="$(runuser -u nobody -- env -i HOME="${user_home}" PATH="${PATH}" \
    retrobox 2>&1)"
status=$?
set -e
echo "${output}" | tail -5

[[ "${status}" -eq 1 ]] || fail "expected exit code 1 (no EmulationStation binary), got ${status}"
grep -q "EmulationStation binary not found" <<<"${output}" \
    || fail "startup did not reach the 'binary not found' check"
grep -q "EmulationStation not found" <<<"${output}" \
    || fail "no up-front warning about the missing EmulationStation"
grep -qiE "first-time setup|Running platform setup" <<<"${output}" \
    && fail "retrobox ran a setup on launch"
[[ -d "${user_home}/.config/retrobox/frontend/.emulationstation" ]] \
    || fail "EmulationStation user dir was not created under ~/.config/retrobox"
[[ -f "${user_home}/.config/retrobox/frontend/.emulationstation/collections/now-playing.xcc" ]] \
    || fail "default EmulationStation collections were not seeded"
[[ -d "${user_home}/.local/share/retrobox/roms" ]] \
    || fail "default ROMs directory was not created under ~/.local/share/retrobox"
# (emulationstation.ini itself is removed again when retrobox exits, so check
# what generates it and that the theme it points at is really installed.)
grep -q 'system.themes={FRONTEND_DIR}/themes' /opt/retrobox/lib/retrobox/startup/frontend_conf/es_ini_generator.py \
    || fail "the generated emulationstation.ini does not set system.themes"
[[ ! -e /opt/retrobox/frontend/themes ]] \
    || fail "retrobox-core must not ship themes (they are separate packages)"
[[ ! -e "${user_home}/.config/retrobox/retrobox.ini" ]] \
    || fail "retrobox.ini must not be written by retrobox itself"
for font in Nunito-Light Nunito-Regular Nunito-Medium Nunito-Bold RetroboxCondensed-Regular; do
    [[ -s "/usr/share/retrobox/fonts/${font}.ttf" ]] \
        || fail "${font}.ttf is not reachable at /usr/share/retrobox/fonts"
done

echo "--- installer helpers work from the read-only install"
as_user() { runuser -u nobody -- env -i HOME="${user_home}" PATH="${PATH}" "$@"; }
listing="$(as_user retrobox --install-emulator 2>&1)"
grep -q retroarch <<<"${listing}" \
    || fail "retrobox --install-emulator did not list the installers"

echo "--- the package ships nothing but what runs"
for gone in LICENSE README.md requirements.txt install.sh .gitmodules system dev packaging \
            tools/deps tools/lib/deps.sh; do
    [[ ! -e "/opt/retrobox/${gone}" ]] || fail "/opt/retrobox/${gone} must not be shipped"
done
# leftovers of a build or of a component install (installer.sh is the
# emulator installers' shared library, which runs, and tools/emulators/patches
# holds the patches the installers apply to what they build)
stray="$(find /opt/retrobox \( -name README -o -name 'README.md' -o -name 'install*.sh' -o -name 'uninstall*' \
    -o -name requirements.txt -o -name '*.orig' -o -name '*.rej' -o -name '*.bak' -o -name '.directory' \
    -o -name '.git*' -o -name '*.patch' -o -name '*.deb' -o -name '*.rpm' -o -name 'desktop.ini' \) \
    -not -path '*/__pycache__/*' \
    -not -path /opt/retrobox/tools/lib/installer.sh \
    -not -path '/opt/retrobox/tools/emulators/patches/*')"
hidden="$(find /opt/retrobox -name '.*' ! -name . ! -name .emulationstation)"
[[ -z "${hidden}" ]] || fail "hidden files in /opt/retrobox: ${hidden}"
[[ -z "${stray}" ]] || fail "stray files in /opt/retrobox: ${stray}"
[[ -f /opt/retrobox/tools/emulators/patches/mupen64plus/video_glide64mk2/0001-render-height.patch ]] \
    || fail "the emulator installers' patches were not shipped"

echo "--- layered configuration: /etc and ~/.config overrides"
as_user mkdir -p "${user_home}/.config/retrobox/retrobox.ini.d"
echo -e "[core]\nignore_systems = gba" > /etc/retrobox/retrobox.ini
got="$(runuser -u nobody -- env -i HOME="${user_home}" PATH="${PATH}" PYTHONPATH=/opt/retrobox/lib \
    python3 -m retrobox.paths --get core.ignore_systems)"
[[ "${got}" == "gba" ]] || fail "/etc/retrobox/retrobox.ini was not honoured (got '${got}')"
echo -e "[core]\nignore_systems = snes" > "${user_home}/.config/retrobox/retrobox.ini.d/50-test.ini"
got="$(runuser -u nobody -- env -i HOME="${user_home}" PATH="${PATH}" PYTHONPATH=/opt/retrobox/lib \
    python3 -m retrobox.paths --get core.ignore_systems)"
[[ "${got}" == "snes" ]] || fail "the user's retrobox.ini.d drop-in did not override /etc (got '${got}')"
rm -f "${user_home}/.config/retrobox/retrobox.ini.d/50-test.ini"

echo "--- /opt/retrobox must not have been written to"
written="$(find /opt/retrobox -type f ! -name '*.pyc' -newer /opt/retrobox/VERSION)"
[[ -z "${written}" ]] || fail "files modified inside /opt/retrobox: ${written}"

echo "--- purge"
apt-get purge -y -qq retrobox-core
[[ ! -e /opt/retrobox ]] || fail "/opt/retrobox still exists after purge: $(ls -A /opt/retrobox)"
[[ ! -e /usr/bin/retrobox ]] || fail "/usr/bin/retrobox still exists after purge"

echo "SMOKE TEST OK"
