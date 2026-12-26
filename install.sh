#!/usr/bin/env bash
# Retrobox installer for any distribution, immutable ones included (Bazzite,
# Silverblue...): it needs nothing of the system's package manager. Debian,
# Ubuntu and Fedora have packages instead, with their updates:
# https://github.com/RetroboxProject/apt
#
#   curl -fsSL https://github.com/RetroboxProject/retrobox-core/releases/latest/download/install.sh | bash
#   curl -fsSL .../install.sh | bash -s -- --user
#
# It unpacks the tarballs of retrobox-core (which has its own Python),
# retrostation (an AppImage) and retrobox-overlay, and puts in the system what
# they need there: a launcher, the menu entry, the udev rules and the template
# of /etc/retrobox. Run it again to update. The user's data is never touched:
# it is in ~/.config/retrobox and ~/.local/share/retrobox.
#
# Options:
#   --prefix DIR      install in DIR (default: /opt/retrobox, or
#                     /var/opt/retrobox if /opt is not writable)
#   --user            no root: install under ~/.local (opt/retrobox, bin/,
#                     share/), with no udev rules and no /etc
#   --version X.Y.Z   that release of retrobox-core instead of the latest
#   --continuous      the continuous builds (the pre-releases that every push
#                     makes) instead of the latest releases
#   --tarball FILE    that tarball of retrobox-core instead of downloading it
#                     (checked if there is a SHA256SUMS next to it)
#   --core-only       without retrostation and retrobox-overlay (then:
#                     retrobox --install-component FILE|URL)
#   --uninstall       remove what this script installed (the user's data and
#                     /etc/retrobox are kept)
#   -h, --help
set -euo pipefail

GITHUB="${RETROBOX_GITHUB:-https://github.com}/RetroboxProject"
COMPONENTS=(retrostation retrobox-overlay)

PREFIX=""
USER_MODE=0
VERSION=""
CONTINUOUS=0
TARBALL=""
UNINSTALL=0

if [[ -t 1 && -z "${NO_COLOR:-}" ]]; then B=$'\033[1m'; R=$'\033[0m'; else B=""; R=""; fi
info() { echo "${B}[INFO]${R} $*"; }
ok()   { echo "${B}[ OK ]${R} $*"; }
warn() { echo "${B}[WARN]${R} $*" >&2; }
die()  { echo "${B}[ERR ]${R} $*" >&2; exit 1; }

usage() { sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]:-$0}" 2>/dev/null | sed '$d; s/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
    case "$1" in
        --prefix)     PREFIX="${2:?--prefix needs a directory}"; shift 2 ;;
        --user)       USER_MODE=1; shift ;;
        --version)    VERSION="${2:?--version needs a value}"; shift 2 ;;
        --continuous) CONTINUOUS=1; shift ;;
        --tarball)    TARBALL="${2:?--tarball needs a file}"; shift 2 ;;
        --core-only)  COMPONENTS=(); shift ;;
        --uninstall)  UNINSTALL=1; shift ;;
        -h|--help)    usage; exit 0 ;;
        *) die "unknown option: $1 (see --help)" ;;
    esac
done

[[ "$(uname -s)" == "Linux" ]] || die "Retrobox only runs on Linux."

case "$(uname -m)" in
    x86_64|amd64)  ARCH="amd64" ;;
    aarch64|arm64) ARCH="arm64" ;;
    *) die "There are no builds for $(uname -m)." ;;
esac
ASSET="retrobox-core-${ARCH}.tar.gz"

# --- privileges --------------------------------------------------------------
# priv CMD...: run as root (directly, or through sudo).
if [[ "${EUID}" -eq 0 ]]; then
    priv() { "$@"; }
    HAVE_ROOT=1
elif [[ "${USER_MODE}" -eq 0 ]] && command -v sudo >/dev/null 2>&1; then
    priv() { sudo "$@"; }
    HAVE_ROOT=1
else
    HAVE_ROOT=0
fi
if [[ "${HAVE_ROOT}" -eq 0 && "${USER_MODE}" -eq 0 ]]; then
    warn "Not root and no sudo available: falling back to a per-user install (--user)."
    USER_MODE=1
fi
if [[ "${USER_MODE}" -eq 1 ]]; then
    HAVE_ROOT=0
    priv() { "$@"; }  # nothing is installed outside $HOME
fi

# can_write DIR: can we really create files in DIR (or its nearest existing
# parent)? Probed with an actual write, since read-only mounts, ostree and
# SELinux make permission bits unreliable.
can_write() {
    local dir="$1" probe
    while [[ ! -d "${dir}" ]]; do dir="$(dirname "${dir}")"; done
    probe="$(priv mktemp "${dir}/.retrobox-probe.XXXXXX" 2>/dev/null)" || return 1
    priv rm -f "${probe}"
}

# --- layout -------------------------------------------------------------------
if [[ "${USER_MODE}" -eq 1 ]]; then
    PREFIX="${PREFIX:-${HOME}/.local/opt/retrobox}"
    BIN_DIR="${HOME}/.local/bin"
    SHARE_DIR="${HOME}/.local/share"
    UDEV_DIR=""
    SYSCONF_DIR=""
else
    if [[ -z "${PREFIX}" ]]; then
        if can_write /opt; then
            PREFIX="/opt/retrobox"
        elif can_write /var/opt; then
            PREFIX="/var/opt/retrobox"
            info "/opt is not writable here; using /var/opt/retrobox."
        else
            die "Neither /opt nor /var/opt is writable. Use --prefix DIR or --user."
        fi
    fi
    BIN_DIR="/usr/local/bin"
    can_write "${BIN_DIR}" || BIN_DIR="${HOME}/.local/bin"
    SHARE_DIR="/usr/local/share"
    can_write "${SHARE_DIR}" || SHARE_DIR="${HOME}/.local/share"
    UDEV_DIR=/etc/udev/rules.d
    SYSCONF_DIR="/etc/retrobox"
fi
PREFIX="$(realpath -m "${PREFIX}")"
case "${PREFIX}" in
    /|/usr|/usr/*|/etc|/etc/*|/home|"${HOME}") die "Refusing to install into ${PREFIX}." ;;
esac
can_write "${PREFIX}" || die "${PREFIX} is not writable. Choose another --prefix, or --user."
MANIFEST="${PREFIX}/.install-manifest"

# Let the menus notice the entry and the icon now rather than at next login
# (best effort: each tool is only there on some desktops).
refresh_desktop_caches() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        priv update-desktop-database -q "${SHARE_DIR}/applications" 2>/dev/null || true
    fi
    # touching the theme directory makes icon caches look again
    [[ -d "${SHARE_DIR}/icons/hicolor" ]] && priv touch "${SHARE_DIR}/icons/hicolor"
    if [[ -f "${SHARE_DIR}/icons/hicolor/icon-theme.cache" ]] && command -v gtk-update-icon-cache >/dev/null 2>&1; then
        priv gtk-update-icon-cache -q -f -t "${SHARE_DIR}/icons/hicolor" 2>/dev/null || true
    fi
    if [[ "${EUID}" -ne 0 ]]; then
        local kbuild
        for kbuild in kbuildsycoca6 kbuildsycoca5; do
            if command -v "${kbuild}" >/dev/null 2>&1; then
                "${kbuild}" --noincremental >/dev/null 2>&1 || true
                break
            fi
        done
    fi
    return 0
}

# --- uninstall ----------------------------------------------------------------
if [[ "${UNINSTALL}" -eq 1 ]]; then
    [[ -f "${MANIFEST}" ]] || die "No install found in ${PREFIX} (missing .install-manifest)."
    info "Removing Retrobox from ${PREFIX}..."
    while IFS= read -r f; do
        [[ -n "${f}" ]] && priv rm -f "${f}"
    done < "${MANIFEST}"
    priv rm -rf "${PREFIX}"
    refresh_desktop_caches
    command -v udevadm >/dev/null 2>&1 && priv udevadm control --reload-rules >/dev/null 2>&1 || true
    ok "Removed. Your data in ~/.config/retrobox and ~/.local/share/retrobox, and ${SYSCONF_DIR:-/etc/retrobox}, were kept."
    exit 0
fi

# --- fetch --------------------------------------------------------------------
WORK="$(mktemp -d)"
trap 'priv rm -rf "${WORK}"' EXIT

fetch() {  # fetch URL DEST
    if command -v curl >/dev/null 2>&1; then curl -fsSL --retry 3 -o "$2" "$1"
    elif command -v wget >/dev/null 2>&1; then wget -q -O "$2" "$1"
    else die "Neither curl nor wget is installed."; fi
}

# release_url REPOSITORY [VERSION]: where the files of its release are.
release_url() {
    if [[ "${CONTINUOUS}" -eq 1 ]]; then echo "${GITHUB}/$1/releases/download/continuous"
    elif [[ -n "${2:-}" ]]; then echo "${GITHUB}/$1/releases/download/v${2#v}"
    else echo "${GITHUB}/$1/releases/latest/download"; fi
}

if [[ -n "${TARBALL}" ]]; then
    [[ -f "${TARBALL}" ]] || die "${TARBALL}: no such file"
    ASSET="$(basename "${TARBALL}")"
    cp "${TARBALL}" "${WORK}/"
    [[ -f "$(dirname "${TARBALL}")/SHA256SUMS" ]] && cp "$(dirname "${TARBALL}")/SHA256SUMS" "${WORK}/SHA256SUMS"
else
    URL="$(release_url retrobox-core "${VERSION}")"
    info "Downloading ${URL}/${ASSET}..."
    fetch "${URL}/${ASSET}" "${WORK}/${ASSET}" || die "Download failed."
    fetch "${URL}/SHA256SUMS" "${WORK}/SHA256SUMS" || die "Could not download SHA256SUMS."
fi
if [[ -f "${WORK}/SHA256SUMS" ]]; then
    (cd "${WORK}" && grep " ${ASSET}\$" SHA256SUMS | sha256sum -c --quiet -) \
        || die "Checksum mismatch for ${ASSET}."
    ok "Checksum verified."
else
    warn "No SHA256SUMS next to the tarball: not verifying it."
fi

tar -xzf "${WORK}/${ASSET}" -C "${WORK}"
TREE="${WORK}/retrobox"
[[ -x "${TREE}/bin/retrobox" && -x "${TREE}/venv/bin/python3" ]] || die "The tarball doesn't look like a Retrobox release."
NEW_VERSION="$(head -n1 "${TREE}/VERSION")"
info "Installing Retrobox ${NEW_VERSION} into ${PREFIX}..."

# --- install the tree (the old one stays in place until the new one is complete) --
priv mkdir -p "$(dirname "${PREFIX}")"
STAGING="${PREFIX}.new.$$"
priv rm -rf "${STAGING}"
priv cp -a "${TREE}" "${STAGING}"
if [[ "${HAVE_ROOT}" -eq 1 ]]; then priv chown -R root:root "${STAGING}"; fi
# the components installed before come along, whatever they are
if [[ -d "${PREFIX}/components" ]]; then priv cp -a "${PREFIX}/components/." "${STAGING}/components/"; fi
priv chmod -R a+rX,go-w "${STAGING}"
if [[ -e "${PREFIX}" ]]; then priv mv "${PREFIX}" "${PREFIX}.old.$$"; fi
priv mv "${STAGING}" "${PREFIX}"
priv rm -rf "${PREFIX}.old.$$"

# --- the components ---------------------------------------------------------------
FAILED=()
for repository in "${COMPONENTS[@]}"; do
    URL="$(release_url "${repository}")"
    info "Installing ${repository}..."
    # the name of its tarball has its version: it is in the list of its release
    name="$(fetch "${URL}/SHA256SUMS" /dev/stdout | awk '{ print $2 }' | grep -- "-${ARCH}\.tar\.gz\$" || true)"
    # a home of its own: root must not leave directories in the user's
    if [[ -z "${name}" ]] || ! priv env -i PATH="${PATH}" HOME="${WORK}/home" \
            "${PREFIX}/bin/retrobox" --install-component "${URL}/${name}"; then
        FAILED+=("${repository}")
    fi
done
priv chmod -R a+rX,go-w "${PREFIX}"

# --- the rest of the system -------------------------------------------------------
: > "${WORK}/manifest"
record() { echo "$1" >> "${WORK}/manifest"; }

priv mkdir -p "${BIN_DIR}"
priv ln -sfn "${PREFIX}/bin/retrobox" "${BIN_DIR}/retrobox"
record "${BIN_DIR}/retrobox"

# Application menu entry: /usr/local/share (~/.local/share with --user).
# The icon is a set of PNGs, not the SVG: Qt (KDE) doesn't draw the logo's
# glow filter. The 512 px one is the logo inside the tree, linked.
priv mkdir -p "${SHARE_DIR}/applications"
sed "s|@BIN@|${BIN_DIR}/retrobox|g" "${TREE}/extras/retrobox.desktop.in" > "${WORK}/retrobox.desktop"
priv install -m 644 "${WORK}/retrobox.desktop" "${SHARE_DIR}/applications/retrobox.desktop"
record "${SHARE_DIR}/applications/retrobox.desktop"
ICON_DIR="${SHARE_DIR}/icons/hicolor"
for icon in "${TREE}"/extras/icons/hicolor/*/apps/retrobox.png; do
    dest="${ICON_DIR}/$(basename "$(dirname "$(dirname "${icon}")")")/apps/retrobox.png"
    priv install -D -m 644 "${icon}" "${dest}"
    record "${dest}"
done
priv mkdir -p "${ICON_DIR}/512x512/apps"
priv ln -sfn "${PREFIX}/share/icons/retrobox_logo.png" "${ICON_DIR}/512x512/apps/retrobox.png"
record "${ICON_DIR}/512x512/apps/retrobox.png"
# The fonts of Retrobox's screens at a fixed path (as the packages do), for
# the components that run outside a Retrobox session.
priv mkdir -p "${SHARE_DIR}/retrobox"
priv ln -sfn "${PREFIX}/share/fonts" "${SHARE_DIR}/retrobox/fonts"
record "${SHARE_DIR}/retrobox/fonts"
# the SVG icon of older versions would win over the PNGs in some desktops
priv rm -f "${ICON_DIR}/scalable/apps/retrobox.svg"
refresh_desktop_caches

if [[ -n "${UDEV_DIR}" ]]; then
    for rules in "${TREE}"/extras/udev/*.rules; do
        priv install -D -m 644 "${rules}" "${UDEV_DIR}/$(basename "${rules}")"
        record "${UDEV_DIR}/$(basename "${rules}")"
    done
    priv install -D -m 644 "${TREE}/extras/modules-load.d/retrobox.conf" /etc/modules-load.d/retrobox.conf
    record /etc/modules-load.d/retrobox.conf
    if command -v udevadm >/dev/null 2>&1; then
        priv modprobe uinput 2>/dev/null || true
        priv udevadm control --reload-rules >/dev/null 2>&1 || true
        priv udevadm trigger --subsystem-match=input --subsystem-match=hidraw --subsystem-match=misc --action=change >/dev/null 2>&1 || true
    fi
fi

# What the installers of the emulators say when they ask for the password
if [[ "${USER_MODE}" -eq 0 ]] && can_write /usr/share/polkit-1/actions; then
    policy=/usr/share/polkit-1/actions/org.retroboxproject.core.policy
    sed "s|@PREFIX@|${PREFIX}|g" "${TREE}/extras/$(basename "${policy}").in" >"${WORK}/policy"
    priv install -D -m 644 "${WORK}/policy" "${policy}"
    record "${policy}"
fi

# Keyboards and mice are not covered by the seat ACLs: without the "input"
# group RetroArch's udev driver cannot read the keyboard. With sudo the helper
# picks the invoking user from SUDO_USER.
if [[ "${USER_MODE}" -eq 0 ]]; then
    priv "${PREFIX}/libexec/retrobox-input-group" \
        || warn "Could not add your user to the 'input' group; run: sudo usermod -aG input ${SUDO_USER:-${USER}}"
elif ! id -nG | tr ' ' '\n' | grep -qx input; then
    warn "Per-user install: add yourself to the 'input' group so RetroArch can read the keyboard:"
    warn "  sudo usermod -aG input ${USER}   (then log out and back in)"
fi

if [[ -n "${SYSCONF_DIR}" && ! -e "${SYSCONF_DIR}/retrobox.ini" ]]; then
    priv mkdir -p "${SYSCONF_DIR}"
    priv cp -a "${TREE}/extras/etc/." "${SYSCONF_DIR}/"
fi

priv cp "${WORK}/manifest" "${MANIFEST}"
priv chmod 644 "${MANIFEST}"

ok "Retrobox ${NEW_VERSION} installed in ${PREFIX}."
[[ ":${PATH}:" == *":${BIN_DIR}:"* ]] || warn "${BIN_DIR} is not in your PATH; run ${BIN_DIR}/retrobox."
if [[ "${#FAILED[@]}" -gt 0 ]]; then
    die "These could not be installed: ${FAILED[*]}. Run this again, or: retrobox --install-component FILE|URL"
fi
