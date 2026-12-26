#!/usr/bin/env bash
# Install the tarball in a CLEAN container with install.sh, run what it has, and
# uninstall it.
#
#   packaging/tarball/smoke-test.sh TARBALL
#
# Only the libraries that any desktop has are installed first (OpenGL, X11,
# Wayland, fonts, ALSA): the rest, Python included, has to be in the tarball.
#
# EXPECT_SCREENSCRAPER=1 makes a retrostation without ScreenScraper a failure.
set -euo pipefail

TARBALL="$(realpath "${1:?usage: smoke-test.sh TARBALL}")"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." >/dev/null 2>&1 && pwd -P)"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

fail() { echo "smoke-test.sh: FAIL: $*" >&2; exit 1; }

if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    asound=libasound2
    [[ -z "$(apt-cache search --names-only '^libasound2t64$')" ]] || asound=libasound2t64
    apt-get install -y -qq --no-install-recommends "${asound}" libgl1 libgbm1 libdrm2 libx11-6 libx11-xcb1 \
        libxcb-dri3-0 libwayland-client0 libfontconfig1 libfreetype6 libharfbuzz0b libfribidi0 libxkbcommon0
elif command -v dnf >/dev/null; then
    dnf install -y -q --setopt=install_weak_deps=False tar gzip gawk findutils alsa-lib libglvnd-glx mesa-libgbm libdrm \
        libX11 libX11-xcb libxcb libwayland-client fontconfig freetype harfbuzz fribidi libxkbcommon
elif command -v pacman >/dev/null; then
    pacman -Syu --noconfirm --needed alsa-lib libglvnd mesa libdrm libx11 libxcb wayland fontconfig freetype2 \
        harfbuzz fribidi libxkbcommon
elif command -v zypper >/dev/null; then
    zypper --non-interactive install --no-recommends tar gzip gawk findutils libasound2 libGL1 libgbm1 libdrm2 \
        libX11-6 libX11-xcb1 libxcb-dri3-0 libwayland-client0 fontconfig libfreetype6 libharfbuzz0 libfribidi0 libxkbcommon0
fi

bash "${HERE}/install.sh" --tarball "${TARBALL}"

export PATH="/usr/local/bin:${PATH}"
[[ -n "$(retrobox --version)" ]] || fail "it has no version"
retrobox --components || fail "a component lacks something"
[[ "$(retrobox --components | grep -c 'tarball: ')" == 2 ]] || fail "it does not have its two components"
/opt/retrobox/bin/retrobox-store list-repositories >/dev/null || fail "retrobox-store does not run"
for file in /etc/udev/rules.d/64-retrobox.rules /etc/retrobox/retrobox.ini \
            /usr/local/share/icons/hicolor/48x48/apps/retrobox.png \
            /usr/local/share/icons/hicolor/512x512/apps/retrobox.png; do
    [[ -s "${file}" ]] || fail "${file} is missing"
done
grep -qx 'Exec=/usr/local/bin/retrobox' /usr/local/share/applications/retrobox.desktop || fail "wrong menu entry"

overlay=/opt/retrobox/components/overlay
for program in retrobox-overlay retrobox-inputd; do
    ! ldd "${overlay}/bin/${program}" | grep 'not found' || fail "${program} lacks libraries"
done
"${overlay}/bin/retrobox-overlay" --version || fail "the overlay does not run"

# (a container has no FUSE)
frontend=/opt/retrobox/components/emulationstation
APPIMAGE_EXTRACT_AND_RUN=1 "${frontend}/bin/retrostation" --help >/dev/null || fail "retrostation does not run"
(cd "${WORK}" && "${frontend}/emulationstation" --appimage-extract >/dev/null)
unresolved="$(find "${WORK}/squashfs-root" -type f \( -name '*.so*' -o -name emulationstation \) -exec ldd {} + | grep 'not found' || true)"
[[ -z "${unresolved}" ]] || { sort -u <<<"${unresolved}" >&2; fail "retrostation lacks libraries"; }
for plugin in video_output/libvmem codec/libavcodec demux/libmp4 access/libfilesystem; do
    [[ -s "${WORK}/squashfs-root/usr/lib/vlc/plugins/${plugin}_plugin.so" ]] || fail "VLC lacks ${plugin}"
done
if [[ "${EXPECT_SCREENSCRAPER:-0}" == 1 ]] \
        && ! grep -aq 'jeuInfos.php' "${WORK}/squashfs-root/usr/bin/emulationstation"; then
    fail "retrostation has no ScreenScraper"
fi

bash "${HERE}/install.sh" --uninstall
for path in /opt/retrobox /usr/local/bin/retrobox /etc/udev/rules.d/64-retrobox.rules \
            /usr/local/share/applications/retrobox.desktop; do
    [[ ! -e "${path}" ]] || fail "${path} is still there"
done
echo "smoke-test.sh: OK"
