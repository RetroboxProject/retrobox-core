#!/usr/bin/env bash
# Retrobox's installer. Run it again to update.
#
#   curl -fsSL https://retroboxproject.github.io/install.sh | bash
#   curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- OPTIONS
#
# (that address runs this file, from the main branch). See usage() below.
set -euo pipefail

GITHUB=https://github.com/RetroboxProject
REPOSITORY=https://retroboxproject.github.io/apt
PYTHON_VERSION=3.13

usage() {
    cat <<'EOF'
Retrobox's installer. Run it again, with the same options, to update.

How it is installed (by default --packages, or --tarball in the systems without them):
  --packages        with Retrobox's repository of apt or dnf: Debian, Ubuntu LTS and
                    Fedora. The updates come with the ones of the system.
  --console SESSION the packages, and Retrobox as the machine's only interface with
                    retrobox-console-settings: labwc or openbox. Only for Debian.
  --tarball         with nothing of the package manager, for any distribution, immutable
                    ones included: the last release of retrobox-core in /opt/retrobox,
                    with a virtual environment of its own (its Python too), and the
                    AppImages of retrostation and the overlay, unpacked.

Options:
  --prerelease      the build of the last push, if it is newer than the last release. With
                    packages, it adds the repository of the pre-releases.
  --user            --tarball under ~/.local, without root: no udev rules
  --uninstall       remove what --tarball installed (with --user, if it was with it). Your
                    data stays: ~/.config/retrobox and ~/.local/share/retrobox.
  -h, --help
EOF
}

MODE="" # packages or tarball; empty: whatever there is for this system
CONSOLE=""
PRERELEASE=0
USER_MODE=0
UNINSTALL=0
SUDO=()

log() { printf '==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

set_mode() {
    [[ -z "${MODE}" || "${MODE}" == "$1" ]] || die "the options for packages and for the tarball do not go together"
    MODE="$1"
}

parse_args() {
    while (($# > 0)); do
        case "$1" in
            --packages) set_mode packages ;;
            --console)
                [[ "${2:-}" == labwc || "${2:-}" == openbox ]] || die "--console needs a session: labwc or openbox"
                set_mode packages
                CONSOLE="$2"
                shift
                ;;
            --tarball) set_mode tarball ;;
            --prerelease) PRERELEASE=1 ;;
            --user) set_mode tarball; USER_MODE=1 ;;
            --uninstall) set_mode tarball; UNINSTALL=1 ;;
            -h | --help) usage; exit 0 ;;
            *) die "unknown option: $1 (see --help)" ;;
        esac
        shift
    done
}

get() { curl -fsSL --retry 3 "$@"; }

# --- packages -----------------------------------------------------------------
KIND=""  # apt or dnf
SUITE="" # of apt

# Whether Retrobox's repositories have packages for this system.
find_packages() {
    local index
    [[ ! -e /run/ostree-booted ]] || return 1 # (an immutable one takes no plain packages)
    if command -v apt-get >/dev/null; then
        KIND=apt
        # (the one it is based on, in a derivative)
        SUITE="${UBUNTU_CODENAME:-${DEBIAN_CODENAME:-${VERSION_CODENAME:-none}}}"
        index="dists/${SUITE}/InRelease"
    elif command -v dnf >/dev/null; then
        KIND=dnf
        index="fedora/$(rpm --eval '%{?fedora}')/repodata/repomd.xml"
    else
        return 1
    fi
    case "$(curl -sL --retry 3 -o /dev/null -w '%{http_code}' "${REPOSITORY}/releases/${index}")" in
        200) ;;
        404) return 1 ;;
        *) die "cannot reach ${REPOSITORY}" ;;
    esac
}

# add_file FILE: writes a file of the system with what comes in.
add_file() { "${SUDO[@]}" install -D -m 644 /dev/stdin "$1"; }

install_packages() {
    local channel suffix
    local -a channels=(releases) packages=(retrobox-core retrostation retrobox-overlay)
    ((PRERELEASE == 0)) || channels+=(prereleases)
    # it brings the other ones of the console
    [[ -z "${CONSOLE}" ]] || packages+=("retrobox-session-${CONSOLE}")

    [[ ! -e /opt/retrobox/.install-manifest ]] ||
        die "Retrobox is in /opt/retrobox without packages: remove it first, with --uninstall"
    [[ "${KIND}" != apt ]] || get "${REPOSITORY}/releases/retrobox.asc" | add_file /etc/apt/keyrings/retrobox.asc
    for channel in "${channels[@]}"; do
        log "Adding ${REPOSITORY}/${channel}"
        suffix="${channel#releases}"
        suffix="retrobox${suffix:+-${suffix}}"
        if [[ "${KIND}" == dnf ]]; then
            get "${REPOSITORY}/${suffix}.repo" | add_file "/etc/yum.repos.d/${suffix}.repo"
        else
            add_file "/etc/apt/sources.list.d/${suffix}.sources" <<EOF
Types: deb
URIs: ${REPOSITORY}/${channel}
Suites: ${SUITE}
Architectures: $(dpkg --print-architecture)
Components: main
Signed-By: /etc/apt/keyrings/retrobox.asc
EOF
        fi
    done

    log "Installing ${packages[*]}"
    if [[ "${KIND}" == dnf ]]; then
        # libvlc, for retrostation, is in RPM Fusion
        rpm --quiet -q rpmfusion-free-release || "${SUDO[@]}" dnf install -y \
            "https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm --eval '%{fedora}').noarch.rpm"
        "${SUDO[@]}" dnf install -y --refresh "${packages[@]}"
    else
        "${SUDO[@]}" apt-get update
        "${SUDO[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y "${packages[@]}"
    fi
    [[ -z "${CONSOLE}" ]] || log "Restart the computer to start the ${CONSOLE} session"
}

# --- tarball ------------------------------------------------------------------
# Whether files can be made in a folder (in its nearest parent that exists). Tried, as the
# permissions say nothing in a read-only mount.
can_write() {
    local dir="$1" probe
    while [[ ! -d "${dir}" ]]; do dir="$(dirname "${dir}")"; done
    probe="$("${SUDO[@]}" mktemp "${dir}/.retrobox-XXXXXX" 2>/dev/null)" && "${SUDO[@]}" rm -f "${probe}"
}

set_layout() {
    BIN_DIR="${HOME}/.local/bin"
    SHARE_DIR="${HOME}/.local/share"
    if ((USER_MODE)); then
        PREFIX="${HOME}/.local/opt/retrobox"
    else
        PREFIX=/opt/retrobox
        can_write /opt || PREFIX=/var/opt/retrobox
        can_write "${PREFIX}" || die "neither /opt nor /var/opt can be written to: try --user"
        ! can_write /usr/local/bin || BIN_DIR=/usr/local/bin
        ! can_write /usr/local/share || SHARE_DIR=/usr/local/share
    fi
    MANIFEST="${PREFIX}/.install-manifest"
}

# Lets the system see the udev rules and the menu entry (what there is of it).
refresh() {
    if ((USER_MODE == 0)) && command -v udevadm >/dev/null; then
        "${SUDO[@]}" udevadm control --reload-rules 2>/dev/null || true
        "${SUDO[@]}" udevadm trigger --action=change \
            --subsystem-match=input --subsystem-match=hidraw --subsystem-match=misc 2>/dev/null || true
    fi
    "${SUDO[@]}" touch "${SHARE_DIR}/icons/hicolor" 2>/dev/null || true
    "${SUDO[@]}" update-desktop-database -q "${SHARE_DIR}/applications" 2>/dev/null || true
}

uninstall() {
    local file
    [[ -f "${MANIFEST}" ]] || die "there is nothing of this script in ${PREFIX}"
    while IFS= read -r file; do "${SUDO[@]}" rm -f "${file}"; done <"${MANIFEST}"
    "${SUDO[@]}" rm -rf "${PREFIX}"
    refresh
    log "Removed. Your data is still in ~/.config/retrobox and ~/.local/share/retrobox"
}

# "VERSION URL" of the release of a project to install, and of its files: the last one or,
# with --prerelease, the build of the last push if it is newer. The names of its packages
# have its version.
find_release() {
    local url found
    local -a urls=("${GITHUB}/$1/releases/latest/download")
    ((PRERELEASE == 0)) || urls+=("${GITHUB}/$1/releases/download/continuous")
    found="$(for url in "${urls[@]}"; do
        get "${url}/SHA256SUMS" 2>/dev/null | sed -nE "s|^[^_]*_([0-9.]+)[-_].*\.deb$|\1 ${url}|p" || true
    done | sort -V | tail -n1)"
    [[ -n "${found}" ]] || die "cannot find the release of $1"
    echo "${found}"
}

# make_venv DIR: its virtual environment, DIR/venv, with a Python that is in it too: it does
# not see the one of the system nor its modules.
make_venv() {
    local uv="${WORK}/uv" venv="$1/venv"
    export UV_CACHE_DIR="$1/.uv" # (in the same disk: the files are linked, not copied)
    get "https://github.com/astral-sh/uv/releases/latest/download/uv-$(uname -m)-unknown-linux-musl.tar.gz" |
        tar -xz --strip-components=1 -C "${WORK}"
    "${uv}" python install --quiet --no-bin --install-dir "$1/.python" "${PYTHON_VERSION}"
    mv "$1/.python/cpython-${PYTHON_VERSION}."* "${venv}"
    echo "include-system-site-packages = false" >"${venv}/pyvenv.cfg"
    "${uv}" pip install --quiet --python "${venv}/bin/python3" --break-system-packages --compile-bytecode \
        -r "$1/requirements.txt"
    "${venv}/bin/python3" -m compileall -q "$1/lib" || true
    rm -rf "$1/.uv" "$1/.python"
}

# link TARGET FILE, put SOURCE FILE: something out of the folder, which --uninstall removes.
link() {
    "${SUDO[@]}" mkdir -p "$(dirname "$2")"
    "${SUDO[@]}" ln -sfn "$1" "$2"
    echo "$2" >>"${WORK}/manifest"
}
put() {
    "${SUDO[@]}" install -D -m 644 "$1" "$2"
    echo "$2" >>"${WORK}/manifest"
}

install_tarball() {
    local release version tag new dir name file policy
    local -a appimages=()
    [[ ! -e "${PREFIX}" || -f "${MANIFEST}" ]] ||
        die "${PREFIX} is not of this script: remove it first (if it is of a package, with the package manager)"

    release="$(find_release retrobox-core)"
    version="${release%% *}"
    tag="v${version}"
    [[ "${release}" != */continuous ]] || tag=continuous
    for name in retrostation retrobox-overlay; do
        release="$(find_release "${name}")"
        appimages+=("${release#* }/${name}-$(uname -m).AppImage")
    done

    # what there is stays in its place until the new one is complete
    log "Downloading Retrobox ${version}"
    new="${PREFIX}.new"
    "${SUDO[@]}" rm -rf "${new}"
    "${SUDO[@]}" install -d -o "$(id -u)" "${new}"
    get "${GITHUB}/retrobox-core/archive/refs/tags/${tag}.tar.gz" | tar -xz --strip-components=1 -C "${new}"
    echo "${version}" >"${new}/VERSION"
    log "Making its virtual environment"
    make_venv "${new}"
    log "Downloading retrostation and the overlay"
    PYTHONPATH="${new}/lib" "${new}/venv/bin/python3" -m retrobox.components install "${appimages[@]}"
    # (the ones that were installed by hand)
    for dir in "${PREFIX}"/components/*/; do
        [[ ! -d "${dir}" || -e "${new}/components/$(basename "${dir}")" ]] || cp -a "${dir}" "${new}/components/"
    done
    chmod -R a+rX,go-w "${new}"
    ((USER_MODE)) || "${SUDO[@]}" chown -R root:root "${new}"
    "${SUDO[@]}" rm -rf "${PREFIX}"
    "${SUDO[@]}" mv "${new}" "${PREFIX}"

    link "${PREFIX}/bin/retrobox" "${BIN_DIR}/retrobox"
    link "${PREFIX}/share/fonts" "${SHARE_DIR}/retrobox/fonts"
    sed "s|@BIN@|${BIN_DIR}/retrobox|g" "${PREFIX}/packaging/retrobox.desktop.in" >"${WORK}/retrobox.desktop"
    put "${WORK}/retrobox.desktop" "${SHARE_DIR}/applications/retrobox.desktop"
    for file in "${PREFIX}"/packaging/icons/hicolor/*/apps/retrobox.png; do
        put "${file}" "${SHARE_DIR}/icons/${file#*/packaging/icons/}"
    done
    link "${PREFIX}/share/icons/retrobox_logo.png" "${SHARE_DIR}/icons/hicolor/512x512/apps/retrobox.png"
    if ((USER_MODE == 0)); then
        for file in "${PREFIX}"/system/udev/*.rules; do put "${file}" "/etc/udev/rules.d/${file##*/}"; done
        put "${PREFIX}/system/modules-load.d/retrobox.conf" /etc/modules-load.d/retrobox.conf
        "${SUDO[@]}" modprobe uinput 2>/dev/null || true
        # what the installers of the emulators say when they ask for the password
        policy=/usr/share/polkit-1/actions/org.retroboxproject.core.policy
        if can_write "$(dirname "${policy}")"; then
            sed "s|@PREFIX@|${PREFIX}|g" "${PREFIX}/system/polkit/${policy##*/}.in" >"${WORK}/policy"
            put "${WORK}/policy" "${policy}"
        fi
        # RetroArch reads the keyboard as a member of this group
        "${SUDO[@]}" "${PREFIX}/libexec/retrobox-input-group" || warn "could not add your user to the input group"
    fi
    "${SUDO[@]}" install -m 644 "${WORK}/manifest" "${MANIFEST}"
    refresh
    [[ ":${PATH}:" == *":${BIN_DIR}:"* ]] || warn "${BIN_DIR} is not in your PATH"
}

main() {
    local family
    parse_args "$@"
    [[ "$(uname -s)" == Linux ]] || die "Retrobox is only for Linux"
    [[ "$(uname -m)" == x86_64 || "$(uname -m)" == aarch64 ]] || die "there is nothing for $(uname -m)"
    # shellcheck disable=SC1091
    [[ ! -r /etc/os-release ]] || . /etc/os-release
    family=" ${ID:-} ${ID_LIKE:-} "
    [[ -z "${CONSOLE}" || ("${family}" == *" debian "* && "${family}" != *" ubuntu "*) ]] ||
        die "--console is only for Debian"
    if ((EUID != 0 && USER_MODE == 0)); then
        command -v sudo >/dev/null || die "run it as root, or install sudo (or --user, without root)"
        SUDO=(sudo)
    fi
    WORK="$(mktemp -d)"
    trap 'rm -rf "${WORK}"' EXIT

    if [[ "${MODE}" != tarball ]] && find_packages; then
        install_packages
    elif [[ "${MODE}" == packages ]]; then
        die "there are no packages for ${PRETTY_NAME:-this system}"
    else
        set_layout
        if ((UNINSTALL)); then uninstall; return; fi
        [[ -n "${MODE}" ]] || log "There are no packages for ${PRETTY_NAME:-this system}: installing it without them"
        install_tarball
    fi
    log "Retrobox is installed. Start it with: retrobox"
}

main "$@"
