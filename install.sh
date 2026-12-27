#!/usr/bin/env bash
# Retrobox's installer. Run it again to update.
#
#   curl -fsSL https://retroboxproject.github.io/install.sh | bash
#   curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- OPTIONS
#
# (that address runs this file, from the main branch). See usage() below.
set -euo pipefail

GITHUB=https://github.com
REPOSITORY=https://retroboxproject.github.io/apt
PYTHON_VERSION=3.13

usage() {
    cat <<'EOF'
Retrobox's installer. Run it again, with the same options, to update.

How it is installed (by default --packages, or --tarball in the systems without them):
  --packages        with Retrobox's repository of apt or dnf: Debian, Ubuntu LTS and
                    Fedora. The updates come with the ones of the system.
  --tarball         with nothing of the package manager, for any distribution, immutable
                    ones included: the last release of retrobox-core in /opt/retrobox,
                    with a virtual environment of its own (its Python too), the AppImages
                    of retrostation and the overlay, unpacked, and retrobox-mangohud.
  --console SESSION --tarball, and Retrobox as the machine's only interface with
                    retrobox-console-settings: labwc or openbox. Only for Debian. Its
                    updates come with the ones of the system: retrobox-update.

Options:
  --prerelease      the build of the last push, if it is newer than the last release. With
                    packages, it adds the repository of the pre-releases.
  --check           say what --tarball would install or update, and nothing else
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
CHECK=0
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
                set_mode tarball
                CONSOLE="$2"
                shift
                ;;
            --tarball) set_mode tarball ;;
            --prerelease) PRERELEASE=1 ;;
            --user) set_mode tarball; USER_MODE=1 ;;
            --check) set_mode tarball; CHECK=1 ;;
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
}

# --- tarball ------------------------------------------------------------------
# Of retrobox-mangohud, which has its own installer
MANGOHUD=/opt/retrobox-mangohud
# While it exists, the pre-releases are brought too (retrobox-console-settings prereleases)
PRERELEASES_FILE=/etc/retrobox/prereleases
# Whose .list files have the other packages of a console that are updated, as the ones of
# nx-debian: "OWNER/REPOSITORY PACKAGE" in each line, with one of its packages
RELEASES_DIR=/etc/retrobox/releases.d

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
    if ((USER_MODE == 0)) && [[ -x "${MANGOHUD}/install.sh" ]]; then
        "${SUDO[@]}" "${MANGOHUD}/install.sh" --uninstall
    fi
    refresh
    log "Removed. Your data is still in ~/.config/retrobox and ~/.local/share/retrobox"
}

# "VERSION URL" of the release of a project to install, and of its files: the last one or,
# with --prerelease, the build of the last push if it is newer. Nothing if there is none. The
# version is in its file VERSION or, if it has none, in the names of its packages. A project is
# one of RetroboxProject or, of the ones of RELEASES_DIR, OWNER/REPOSITORY:PACKAGE.
find_release() {
    local url version project="RetroboxProject/$1"
    [[ "$1" != */* ]] || project="${1%:*}"
    local -a urls=("${GITHUB}/${project}/releases/latest/download")
    ((PRERELEASE == 0)) || urls+=("${GITHUB}/${project}/releases/download/continuous")
    for url in "${urls[@]}"; do
        version="$(get "${url}/VERSION" 2>/dev/null ||
            get "${url}/SHA256SUMS" 2>/dev/null | sed -nE "0,/\.deb$/s|^[^_]*_([0-9.]+)[-_].*\.deb$|\1|p")" || true
        [[ -z "${version}" ]] || echo "${version} ${url}"
    done | sort -V | tail -n1
}

component_version() { sed -n 's/^version = //p' "$1/component.ini"; }
package_version() { dpkg-query -W -f='${db:Status-Status} ${Version}' "$1" | sed -n 's/^installed //p'; }

# The version of a project that is installed, or nothing.
installed_version() {
    local package="${CONSOLE:+retrobox-session-${CONSOLE}}"
    case "$1" in
        retrobox-core) cat "${PREFIX}/VERSION" ;;
        retrostation) component_version "${PREFIX}/components/emulationstation" ;;
        retrobox-overlay) component_version "${PREFIX}/components/overlay" ;;
        retrobox-mangohud) component_version "${MANGOHUD}" ;;
        retrobox-console-settings) package_version "${package:-$1}" ;;
        *) package_version "${1#*:}" ;;
    esac 2>/dev/null || true
}

# newer INSTALLED VERSION: whether VERSION is a later one.
newer() { [[ "$1" != "$2" && "$(printf '%s\n' "$@" | sort -V | tail -n1)" == "$2" ]]; }

# download URL FILE...: files of a release, checked, into ${WORK}/files.
download() {
    local url="$1" file
    shift
    mkdir -p "${WORK}/files"
    get -o "${WORK}/SHA256SUMS" "${url}/SHA256SUMS"
    for file in "$@"; do
        get -o "${WORK}/files/${file}" "${url}/${file}"
        (cd "${WORK}/files" && grep -F "  ${file}" "${WORK}/SHA256SUMS" | sha256sum --check --quiet --strict) ||
            die "${file} is not the one of the release: try again"
    done
}

# make_venv DIR URL: its virtual environment, DIR/venv, with a Python that is in it too: it does
# not see the one of the system nor its modules. evdev has no wheel for arm64 but the one of
# the release, in URL (without it, it is built here, with a C compiler).
make_venv() {
    local uv="${WORK}/uv" venv="$1/venv" wheel
    local -a wheels=()
    wheel="$(get "$2/SHA256SUMS" | sed -nE "s|^.*  (evdev-.*_$(uname -m)\.whl)$|\1|p")"
    if [[ -n "${wheel}" ]]; then
        download "$2" "${wheel}"
        wheels=(--find-links "${WORK}/files" --only-binary evdev)
    fi
    export UV_CACHE_DIR="$1/.uv" # (in the same disk: the files are linked, not copied)
    get "https://github.com/astral-sh/uv/releases/latest/download/uv-$(uname -m)-unknown-linux-musl.tar.gz" |
        tar -xz --strip-components=1 -C "${WORK}"
    "${uv}" python install --quiet --no-bin --install-dir "$1/.python" "${PYTHON_VERSION}"
    mv "$1/.python/cpython-${PYTHON_VERSION}."* "${venv}"
    echo "include-system-site-packages = false" >"${venv}/pyvenv.cfg"
    "${uv}" pip install --quiet --python "${venv}/bin/python3" --break-system-packages --compile-bytecode \
        "${wheels[@]}" -r "$1/requirements.txt"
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

# install_core VERSION URL: retrobox-core, with the components that there are.
install_core() {
    local version="$1" tag="v$1" new="${PREFIX}.new" dir file policy
    [[ "$2" != */continuous ]] || tag=continuous

    # what there is stays in its place until the new one is complete
    log "Downloading Retrobox ${version}"
    : >"${WORK}/manifest"
    "${SUDO[@]}" rm -rf "${new}"
    "${SUDO[@]}" install -d -o "$(id -u)" "${new}"
    get "${GITHUB}/RetroboxProject/retrobox-core/archive/refs/tags/${tag}.tar.gz" | tar -xz --strip-components=1 -C "${new}"
    echo "${version}" >"${new}/VERSION"
    log "Making its virtual environment"
    make_venv "${new}" "$2"
    for dir in "${PREFIX}"/components/*/; do
        [[ ! -d "${dir}" ]] || cp -a "${dir}" "${new}/components/"
    done
    chmod -R a+rX,go-w "${new}"
    ((USER_MODE)) || "${SUDO[@]}" chown -R root:root "${new}"
    "${SUDO[@]}" rm -rf "${PREFIX}"
    "${SUDO[@]}" mv "${new}" "${PREFIX}"

    link "${PREFIX}/bin/retrobox" "${BIN_DIR}/retrobox"
    # (the keys of the volume of a console open it, out of Retrobox)
    link "${PREFIX}/components/overlay/bin/retrobox-overlay" "${BIN_DIR}/retrobox-overlay"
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

# install_mangohud URL
install_mangohud() {
    local file
    file="retrobox-mangohud-$(uname -m).tar.gz"
    log "Downloading MangoHud, for the bezels"
    download "$1" "${file}"
    tar -xzf "${WORK}/files/${file}" -C "${WORK}"
    "${SUDO[@]}" "${WORK}/retrobox-mangohud/install.sh"
}

# install_appimages URL...: retrostation and the overlay.
install_appimages() {
    log "Downloading ${*##*/}"
    "${SUDO[@]}" env PYTHONPATH="${PREFIX}/lib" "${PREFIX}/venv/bin/python3" -m retrobox.components install "$@"
    "${SUDO[@]}" chmod -R a+rX,go-w "${PREFIX}/components"
}

# install_console URL...: the packages of these releases that there are in the console, and the
# ones of the session asked for. They bring what Retrobox needs in a system with no desktop.
install_console() {
    local url file package arch wanted=""
    local -a files
    arch="$(dpkg --print-architecture)"
    [[ -z "${CONSOLE}" ]] || wanted=" retrobox-console-settings retrobox-greeter retrobox-session-${CONSOLE} "
    log "Downloading the packages of the console"
    rm -rf "${WORK}/files"
    for url in "$@"; do
        files=()
        while read -r _ file; do
            package="${file%%_*}"
            [[ "${file}" == *_all.deb || "${file}" == *"_${arch}.deb" ]] || continue
            if [[ "${wanted}" == *" ${package} "* || -n "$(package_version "${package}" 2>/dev/null)" ]]; then
                files+=("${file}")
            fi
        done < <(get "${url}/SHA256SUMS")
        download "${url}" "${files[@]}"
    done
    "${SUDO[@]}" apt-get update
    # (the configuration files that were changed by hand stay)
    "${SUDO[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
        "${WORK}"/files/*.deb
    [[ -z "${CONSOLE}" ]] || log "Restart the computer to start the ${CONSOLE} session"
}

# Installs what there is not, and updates what has a later version.
install_tarball() {
    local project package release version installed
    local -a projects=(retrobox-core retrostation retrobox-overlay) appimages=() console=()
    [[ ! -e "${PREFIX}" || -f "${MANIFEST}" ]] ||
        die "${PREFIX} is not of this script: remove it first (if it is of a package, with the package manager)"
    if [[ "${PREFIX}" == /opt/retrobox ]]; then
        projects+=(retrobox-mangohud)
        [[ -z "${CONSOLE}" || "${PRERELEASE}" -eq 0 ]] || "${SUDO[@]}" install -D -m 644 /dev/null "${PRERELEASES_FILE}"
        [[ ! -e "${PRERELEASES_FILE}" ]] || PRERELEASE=1
        if [[ -n "${CONSOLE}" || -n "$(installed_version retrobox-console-settings)" ]]; then
            projects+=(retrobox-console-settings retrobox-greeter)
            while read -r project package; do
                projects+=("${project}:${package}")
            done < <(cat "${RELEASES_DIR}"/*.list 2>/dev/null)
        fi
        # (the ones of --packages: they would mix with these)
        ((CHECK)) || "${SUDO[@]}" rm -f /etc/apt/sources.list.d/retrobox{,-prereleases}.sources \
            /etc/yum.repos.d/retrobox{,-prereleases}.repo
    fi

    for project in "${projects[@]}"; do
        release="$(find_release "${project}")"
        if [[ -z "${release}" ]]; then
            [[ "${project}" == */* ]] || die "cannot find the release of ${project}"
            continue
        fi
        version="${release%% *}"
        installed="$(installed_version "${project}")"
        newer "${installed}" "${version}" || continue
        if ((CHECK)); then
            echo "${project#*:} ${installed:-none} > ${version}"
            continue
        fi
        case "${project}" in
            retrobox-core) install_core "${version}" "${release#* }" ;;
            retrobox-mangohud) install_mangohud "${release#* }" ;;
            retrobox-console-settings | retrobox-greeter | */*) console+=("${release#* }") ;;
            *) appimages+=("${release#* }/${project}-$(uname -m).AppImage") ;;
        esac
    done
    ((${#appimages[@]} == 0)) || install_appimages "${appimages[@]}"
    ((${#console[@]} == 0)) || install_console "${console[@]}"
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
        ((CHECK == 0)) || return 0
    fi
    log "Retrobox is installed. Start it with: retrobox"
}

main "$@"
