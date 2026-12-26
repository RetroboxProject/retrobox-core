#!/usr/bin/env bash
# Build the tarball of all of Retrobox for the architecture of this machine:
# retrobox-<amd64|arm64>.tar.gz.
#
#   packaging/tarball/build-tarball.sh [--version VERSION] [--outdir DIR]
#
# It is for the distributions without packages. It holds one folder, retrobox/,
# which runs from wherever it is unpacked (retrobox/bin/retrobox) and which
# install.sh installs:
#
#   the project tree     the same files as the .deb (packaging/stage.sh)
#   venv/                a Python of its own (python-build-standalone) with the
#                        packages of requirements.txt: nothing of the system's
#                        Python is used
#   components/          retrostation (an AppImage) and retrobox-overlay
#   extras/              what install.sh puts in the system: udev rules, kernel
#                        modules, polkit action, menu entry and icons, and the
#                        template of /etc/retrobox
#
# The components are built from their checkouts, next to this one:
# ../retrostation and ../retrobox-overlay. It needs what they need to build
# (retrostation's packaging/install-build-deps.sh; cargo and the files of
# libxkbcommon), uv, and a C compiler for python-evdev. Build it on an old
# distribution: its glibc is the oldest that the tarball runs with.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
SRC="$(cd "${HERE}/../.." >/dev/null 2>&1 && pwd -P)"
PYTHON_VERSION=3.13

VERSION=""
OUTDIR="${SRC}/dist"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --version) VERSION="${2:?--version needs a value}"; shift 2 ;;
        --outdir)  OUTDIR="${2:?--outdir needs a value}"; shift 2 ;;
        -h|--help) sed -n '2,8p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
done
for tool in uv cargo; do
    command -v "${tool}" >/dev/null || { echo "build-tarball.sh: ${tool} is not installed" >&2; exit 1; }
done

# shellcheck source=packaging/version.sh
. "${SRC}/packaging/version.sh"
[[ -n "${VERSION}" ]] || VERSION="$(derive_version "${SRC}")"

case "$(uname -m)" in
    x86_64)  ARCH=amd64 ;;
    aarch64) ARCH=arm64 ;;
    *) echo "build-tarball.sh: unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
STAGE="${WORK}/stage"
TOP="${WORK}/retrobox"

PKG_VERSION="${VERSION}" "${SRC}/packaging/stage.sh" "${STAGE}" >/dev/null
mv "${STAGE}/opt/retrobox" "${TOP}"
cp "${SRC}/LICENSE" "${TOP}/"

EXTRAS="${TOP}/extras"
mkdir "${EXTRAS}"
mv "${STAGE}/usr/lib/udev/rules.d" "${EXTRAS}/udev"
mv "${STAGE}/usr/lib/modules-load.d" "${EXTRAS}/modules-load.d"
mv "${STAGE}/etc/retrobox" "${EXTRAS}/etc"
cp "${SRC}/packaging/retrobox.desktop.in" "${SRC}/system/polkit/org.retroboxproject.core.policy.in" "${EXTRAS}/"
cp -r "${SRC}/packaging/icons" "${EXTRAS}/icons"

# --- the components -----------------------------------------------------------
# component_version CHECKOUT: its release, or the last one and the time of the
# build when there are commits over it.
component_version() {
    local tag
    if tag="$(git -C "$1" describe --tags --exact-match --match 'v[0-9]*' 2>/dev/null)"; then
        echo "${tag#v}"
    else
        "$1/.github/scripts/continuous-version.sh" "$1"
    fi
}

RETROSTATION="${SRC}/../retrostation"
OVERLAY="${SRC}/../retrobox-overlay"
PKG_VERSION="$(component_version "${RETROSTATION}")"
export PKG_VERSION
"${RETROSTATION}/packaging/build.sh"
"${RETROSTATION}/packaging/build-component.sh" "${RETROSTATION}" "${TOP}/components"
"${OVERLAY}/scripts/package.sh" --version "$(component_version "${OVERLAY}")" --outdir "${TOP}/components" component

# --- its Python ---------------------------------------------------------------
uv python install --quiet --install-dir "${WORK}/python" "${PYTHON_VERSION}"
mv "$(find "${WORK}/python" -mindepth 1 -maxdepth 1 -type d -name 'cpython-*')" "${TOP}/venv"
PYTHON="${TOP}/venv/bin/python3"
# pysdl2-dll: SDL2 itself, which is not in every distribution
uv pip install --quiet --python "${PYTHON}" --break-system-packages --link-mode copy \
    -r "${SRC}/requirements.txt" pysdl2-dll
# What it brings that nothing here uses: more than half of the size
(
    cd "${TOP}/venv"
    rm -rf include share lib/*tcl* lib/*tk* lib/thread* lib/itcl* lib/python3*/{ensurepip,idlelib,tkinter,turtledemo}
    cd lib/python3*/site-packages
    rm -rf pip pip-*
    cd PySide6
    rm -rf Qt/qml Qt/translations Qt/libexec Qt/metatypes Qt/plugins/{designer,qmltooling,sqldrivers} typesystems include glue
    find . -type f \( -iname '*qml*' -o -name '*Quick*' -o -name '*Designer*' -o -name '*.pyi' \) -delete
    find . -maxdepth 1 -type f -perm /111 ! -name '*.so*' -delete
)
# unchecked: tar changes the dates of the sources, which the usual ones look at
"${PYTHON}" -m compileall -q -f --invalidation-mode unchecked-hash "${TOP}/venv/lib" "${TOP}/lib" >/dev/null || true

# --- the tarball --------------------------------------------------------------
mkdir -p "${OUTDIR}"
OUT="${OUTDIR}/retrobox-${ARCH}.tar.gz"
tar --sort=name --owner=0 --group=0 --numeric-owner \
    --mtime="@$(git -C "${SRC}" log -1 --format=%ct)" -C "${WORK}" -cf - retrobox | gzip -n -9 > "${OUT}"
echo "build-tarball.sh: built ${OUT} (version ${VERSION}, $(du -h "${OUT}" | cut -f1))"
