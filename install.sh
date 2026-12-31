#!/usr/bin/env bash
# Retrobox's installer. Run it again to update (retrobox --update does).
#
#   curl -fsSL https://retroboxproject.github.io/install.sh | bash
#   curl -fsSL https://retroboxproject.github.io/install.sh | bash -s -- OPTIONS
#
# (that address runs this file, from the main branch). See usage() below.
set -euo pipefail

GITHUB=https://github.com
PYTHON_VERSION=3.13

usage() {
    cat <<'EOF'
Retrobox's installer. Run it again, with the same options, to update: it only brings what
has a new version.

It takes nothing from the package manager, so it is for any distribution, immutable ones
included: the last release of retrobox-core in /opt/retrobox, with a virtual environment of
its own (its Python too), the AppImages of retrostation and the overlay, unpacked, and
retrobox-mangohud.

Options:
  --console SESSION make it the machine's only interface, with the packages of
                    retrobox-console-settings: labwc or openbox. Only for Debian. Its updates
                    come with the ones of the system: retrobox-update.
  --prerelease      the build of the last push, if it is newer than the last release
  --check           say what there is to install or update, and nothing else
  --user            only for you, by default in ~/.local/lib/retrobox
  --system-setup    with an installation of your own: the udev rules, the input group and
                    MangoHud too, as root. Without it, you are asked when installing.
  --prefix DIR      in DIR, a folder of its own: empty or not there yet. With --user too,
                    only for you. Not with --console, which is always in /opt/retrobox.
  --uninstall       remove it, with its components and emulators. It asks about your
                    settings and your data, which stay unless you say so.
  -h, --help

What needs root asks for the password once, with pkexec or else sudo (RETROBOX_ELEVATE=sudo
picks one).

Without --prefix, it updates the installation that there is (the one of the retrobox command)
and, if there is none and no --user, it asks where to put it (/opt/retrobox with no terminal).
EOF
}

CONSOLE=""
PRERELEASE=0
PREFIX=""
USER_MODE=0
UNINSTALL=0
CHECK=0
# Whether the udev rules, the input group and MangoHud are set up too: "" until it is known
SYSTEM_SETUP=""
AS_ROOT=() # changes the installation
SYS_ROOT=() # changes the system, which an installation of your own may do too
# Runs a command without its error messages, also through AS_ROOT
QUIET=(sh -c 'exec "$@" 2>/dev/null' sh)

log() { printf '==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

parse_args() {
    while (($# > 0)); do
        case "$1" in
            --console)
                [[ "${2:-}" == labwc || "${2:-}" == openbox ]] || die "--console needs a session: labwc or openbox"
                CONSOLE="$2"
                shift
                ;;
            --prerelease) PRERELEASE=1 ;;
            --user) USER_MODE=1 ;;
            --system-setup) SYSTEM_SETUP=1 ;;
            --prefix)
                [[ -n "${2:-}" ]] || die "--prefix needs a folder"
                PREFIX="$(absolute "$2")"
                shift
                ;;
            --check) CHECK=1 ;;
            --uninstall) UNINSTALL=1 ;;
            -h | --help) usage; exit 0 ;;
            *) die "unknown option: $1 (see --help)" ;;
        esac
        shift
    done
    [[ -z "${CONSOLE}" || (-z "${PREFIX}" && "${USER_MODE}" -eq 0) ]] ||
        die "--console is for all the users, in /opt/retrobox: without --prefix or --user"
}

absolute() { realpath -m -- "$1"; }

# The folder of the installation that there is: the one of this script if it is the installed
# one, else the one of the retrobox command. Nothing if there is none.
installed_prefix() {
    local dir command
    if [[ -n "${BASH_SOURCE[0]:-}" ]]; then
        dir="$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
        if [[ -f "${dir}/.install-manifest" ]]; then
            echo "${dir}"
            return
        fi
    fi
    command="$(command -v retrobox)" || return 0
    dir="$(dirname "$(dirname "$(readlink -f "${command}")")")"
    [[ ! -f "${dir}/.install-manifest" ]] || echo "${dir}"
}

# confirm QUESTION: asks on the terminal. No without one, and with any answer but y.
confirm() {
    local answer
    { exec 3<>/dev/tty; } 2>/dev/null || return 1
    printf '%s [y/N]: ' "$1" >&3
    read -r -u 3 answer
    exec 3>&-
    [[ "${answer}" == [yY]* ]]
}

# Asks on the terminal (stdin is the script, with curl | bash). Without one, nothing changes.
ask_layout() {
    local answer
    { exec 3<>/dev/tty; } 2>/dev/null || return 0
    printf '%s\n' "Where should Retrobox go?" \
        "  1) /opt/retrobox, for all the users" \
        "  2) ${HOME}/.local/lib/retrobox, only for you" \
        "  3) another folder" >&3
    printf 'Choose [1]: ' >&3
    read -r -u 3 answer
    case "${answer:-1}" in
        1) ;;
        2) USER_MODE=1 ;;
        3)
            printf 'Folder: ' >&3
            read -r -u 3 answer
            [[ -n "${answer}" ]] || die "no folder was given"
            PREFIX="$(absolute "${answer/#\~/${HOME}}")"
            if ! confirm 'Set up the system too (udev rules, input group, MangoHud), as root?'; then
                USER_MODE=1
                SYSTEM_SETUP="${SYSTEM_SETUP:-0}" # (answered: not asked again)
            fi
            ;;
        *) die "not an option: ${answer}" ;;
    esac
    exec 3>&-
}

# Where it goes: what the options say, else where it is already, else what is answered.
choose_layout() {
    local found
    [[ -z "${CONSOLE}" ]] || return 0
    if [[ -z "${PREFIX}" ]]; then
        found="$(installed_prefix)"
        # (--user does not take over an installation for all the users)
        ((USER_MODE == 0)) || [[ -O "${found}" ]] || found=""
        PREFIX="${found}"
    fi
    # an installation of your own is updated as one
    if ((EUID != 0)) && [[ -f "${PREFIX}/.install-manifest" && -O "${PREFIX}" ]]; then
        USER_MODE=1
    elif [[ -z "${PREFIX}" ]] && ((USER_MODE + CHECK + UNINSTALL == 0)); then
        ask_layout
    fi
}

# Whether there is an installation for all the users, which has set up the system already
system_wide() { [[ -f /opt/retrobox/.install-manifest || -f /var/opt/retrobox/.install-manifest ]]; }

# Always in an installation for all the users. In one of your own, if it is asked for, now or
# when it was installed: the manifest says so, and it is not asked again.
choose_system_setup() {
    if ((USER_MODE == 0)); then
        SYSTEM_SETUP=1
    elif [[ -z "${SYSTEM_SETUP}" ]]; then
        SYSTEM_SETUP=0
        if [[ -f "${MANIFEST}" ]]; then
            ! grep -q '^/etc/' "${MANIFEST}" || SYSTEM_SETUP=1
        elif ((CHECK + UNINSTALL == 0)) && ! system_wide; then
            ! confirm 'Set up the system too (udev rules, input group, MangoHud), as root?' || SYSTEM_SETUP=1
        fi
    fi
    ((SYSTEM_SETUP == 0 || EUID == 0 || CHECK)) || SYS_ROOT=(as_root)
}

# Opens the shell of root that as_root uses. pkexec asks for the password each time it is run,
# so it is run only once.
open_root_shell() {
    local elevate="${RETROBOX_ELEVATE:-}"
    [[ -n "${elevate}" ]] || elevate="$(command -v pkexec || command -v sudo)" ||
        die "run it as root, or install pkexec or sudo (or --user, without root)"
    # (bash closes these pipes in the programs it starts: they do not get the shell)
    coproc ROOT_SHELL { exec "${elevate}" bash -c 'echo ready; exec bash --norc --noprofile'; }
    ROOT_FDS=("${ROOT_SHELL[@]}")
    { read -r _ <&"${ROOT_FDS[0]}"; } 2>/dev/null || die "it needs root, and the password was not given"
}

# as_root COMMAND...: run it in that shell. Its output goes to stderr; its status is returned.
# Not from a subshell or a pipe: bash closes the pipes of the shell there.
as_root() {
    local status
    ((${#ROOT_FDS[@]})) || open_root_shell
    {
        printf '%q ' "$@"
        printf '</dev/null >&2; echo $?\n'
    } >&"${ROOT_FDS[1]}"
    read -r status <&"${ROOT_FDS[0]}" || die "the shell of root has ended"
    return "${status}"
}

get() { curl -fsSL --retry 3 "$@"; }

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
    local dir="$1"
    while [[ ! -d "${dir}" ]]; do dir="$(dirname "${dir}")"; done
    # shellcheck disable=SC2016  # expanded by that sh
    "${AS_ROOT[@]}" sh -c 'probe="$(mktemp "$1/.retrobox-XXXXXX" 2>/dev/null)" && rm -f "${probe}"' sh "${dir}"
}

set_layout() {
    BIN_DIR="${HOME}/.local/bin"
    SHARE_DIR="${HOME}/.local/share"
    if [[ -z "${PREFIX}" ]]; then
        if ((USER_MODE)); then
            PREFIX="${HOME}/.local/lib/retrobox"
        elif ((CHECK)); then # (only reading, which needs no root)
            PREFIX=/opt/retrobox
            [[ ! -d /var/opt/retrobox ]] || PREFIX=/var/opt/retrobox
        else
            PREFIX=/opt/retrobox
            can_write /opt || PREFIX=/var/opt/retrobox
        fi
    fi
    ((CHECK)) || can_write "${PREFIX}" || die "${PREFIX} cannot be written to: try --prefix or --user"
    if ((USER_MODE == 0 && CHECK == 0)); then
        ! can_write /usr/local/bin || BIN_DIR=/usr/local/bin
        ! can_write /usr/local/share || SHARE_DIR=/usr/local/share
    fi
    MANIFEST="${PREFIX}/.install-manifest"
}

# retrobox_python TREE ARGS...: the Python of the Retrobox in TREE.
retrobox_python() {
    local tree="$1"
    shift
    RETROBOX_ROOTDIR="${tree}" PYTHONPATH="${tree}/lib" "${tree}/venv/bin/python3" -P "$@"
}

# check_user_dirs TREE: none of your folders may be in ${PREFIX}, which is replaced or removed
# as a whole. TREE is the Retrobox whose Python says where they are.
check_user_dirs() {
    [[ -x "$1/venv/bin/python3" ]] || return 0
    retrobox_python "$1" - "${PREFIX}" <<'PY' || die "move it out first"
import sys
from pathlib import Path

from retrobox import paths

prefix = Path(sys.argv[1]).resolve()
for name in ("CONFIG_DIR", "DATA_DIR", "STATE_DIR", "ROMS", "SAVES", "BIOS"):
    folder = getattr(paths, name)
    if folder.resolve().is_relative_to(prefix):
        sys.exit(f"error: {folder} is in {prefix}, which is replaced or removed as a whole")
PY
}

# Lets the system see the udev rules and the menu entry (what there is of it).
refresh() {
    if ((SYSTEM_SETUP)) && command -v udevadm >/dev/null; then
        "${SYS_ROOT[@]}" "${QUIET[@]}" udevadm control --reload-rules || true
        "${SYS_ROOT[@]}" "${QUIET[@]}" udevadm trigger --action=change \
            --subsystem-match=input --subsystem-match=hidraw --subsystem-match=misc || true
    fi
    "${AS_ROOT[@]}" "${QUIET[@]}" touch "${SHARE_DIR}/icons/hicolor" || true
    "${AS_ROOT[@]}" "${QUIET[@]}" update-desktop-database -q "${SHARE_DIR}/applications" || true
}

uninstall() {
    local file status package user_side=0
    local -a packages=() emulators=() options=()
    [[ -f "${MANIFEST}" ]] || die "there is nothing of this script in ${PREFIX}"
    check_user_dirs "${PREFIX}"

    # everything is asked before anything is removed
    if ((USER_MODE == 0)) && command -v dpkg-query >/dev/null; then
        # (the ones of a console, also the removed ones that left their configuration)
        while read -r status package; do
            [[ "${status:1:1}" == n ]] || packages+=("${package}")
        done < <(dpkg-query -W -f='${db:Status-Abbrev} ${Package}\n' 'retrobox-*' 2>/dev/null)
        ((${#packages[@]} == 0)) ||
            confirm "Purge these packages too: ${packages[*]}? They do not work without Retrobox" ||
            packages=()
    fi
    # (the one installed may be an older one, without it, or broken)
    if [[ -x "${PREFIX}/venv/bin/python3" && -f "${PREFIX}/lib/retrobox/uninstall.py" ]]; then
        user_side=1
        # shellcheck source=/dev/null
        RETROBOX_PYTHON="${PREFIX}/venv/bin/python3" source "${PREFIX}/tools/lib/paths.sh"
        ! confirm "Delete your settings (${RETROBOX_CONFIGDIR})?" || options+=(--settings)
        ! confirm "Delete your data (${RETROBOX_DATADIR}, with the saves, BIOS and ROMs in it)?" ||
            options+=(--data)
    else
        warn "this Retrobox cannot remove your emulators and folders: they are left"
    fi
    "${SYS_ROOT[@]}" true # (the password, if needed, before anything is removed)

    ((${#packages[@]} == 0)) ||
        "${AS_ROOT[@]}" env DEBIAN_FRONTEND=noninteractive apt-get purge -y "${packages[@]}" ||
        warn "the packages could not be removed"
    if ((user_side)); then # (while the program is still there)
        mapfile -t emulators < <(retrobox_python "${PREFIX}" -m retrobox.uninstall emulators)
        ((${#emulators[@]} == 0)) || "${PREFIX}/bin/retrobox" --remove-emulator "${emulators[@]}" ||
            warn "not every emulator could be removed"
        retrobox_python "${PREFIX}" -m retrobox.uninstall folders "${options[@]}"
    fi
    while IFS= read -r file; do remove "${file}"; done <"${MANIFEST}"
    "${AS_ROOT[@]}" rm -rf "${PREFIX}"
    if ((SYSTEM_SETUP)) && [[ -x "${MANGOHUD}/install.sh" ]] && { ((USER_MODE == 0)) || ! system_wide; }; then
        "${SYS_ROOT[@]}" "${MANGOHUD}/install.sh" --uninstall
    fi
    if ((USER_MODE == 0)) && [[ -e "${PRERELEASES_FILE}" ]]; then
        "${AS_ROOT[@]}" rm -f "${PRERELEASES_FILE}"
        # (the rest of /etc/retrobox is the administrator's)
        "${AS_ROOT[@]}" "${QUIET[@]}" rmdir "$(dirname "${PRERELEASES_FILE}")" || true
    fi
    refresh
    log "Retrobox is removed"
}

# "VERSION URL" of the release of a project to install, and of its files: the last one or,
# with --prerelease, the build of the last push if it is newer. Nothing if there is none. A
# project is one of RetroboxProject or, of the ones of RELEASES_DIR, OWNER/REPOSITORY:PACKAGE.
find_release() {
    local url version project="RetroboxProject/$1"
    [[ "$1" != */* ]] || project="${1%:*}"
    local -a urls=("${GITHUB}/${project}/releases/latest/download")
    ((PRERELEASE == 0)) || urls+=("${GITHUB}/${project}/releases/download/continuous")
    for url in "${urls[@]}"; do
        ! version="$(get "${url}/VERSION" 2>/dev/null)" || echo "${version} ${url}"
    done | sort -V | tail -n1
}

component_version() { sed -n 's/^version = //p' "$1/component.ini"; }
package_version() { dpkg-query -W -f='${db:Status-Status} ${Version}' "$1" | sed -n 's/^installed //p'; }

# The version of a project that is installed, or nothing.
installed_version() {
    local package="${CONSOLE:+retrobox-session-${CONSOLE}}"
    case "$1" in
        retrobox-core) cat "${PREFIX}/VERSION" ;;
        retrostation) component_version "${PREFIX}/components/retrostation" ;;
        retrobox-overlay) component_version "${PREFIX}/components/overlay" ;;
        retrobox-mangohud) component_version "${MANGOHUD}" ;;
        retrobox-console-settings) package_version "${package:-$1}" ;;
        *) package_version "${1#*:}" ;;
    esac 2>/dev/null || true
}

is_empty_dir() { [[ -d "$1" && -r "$1" && -z "$(ls -A "$1")" ]]; }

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
    "${AS_ROOT[@]}" mkdir -p "$(dirname "$2")"
    "${AS_ROOT[@]}" ln -sfn "$1" "$2"
    echo "$2" >>"${WORK}/manifest"
}
put() {
    "${AS_ROOT[@]}" install -D -m 644 "$1" "$2"
    echo "$2" >>"${WORK}/manifest"
}

# remove FILE: one of the manifest. The ones in /etc are of the system.
remove() {
    if [[ "$1" != /etc/* ]]; then
        "${AS_ROOT[@]}" rm -f "$1"
    elif ((USER_MODE == 0)) || ! system_wide; then # (else they are of that installation too)
        "${SYS_ROOT[@]}" rm -f "$1"
    fi
}

# The udev rules and what goes with them, of the Retrobox in ${PREFIX}.
setup_system() {
    local file policy
    local -a AS_ROOT=("${SYS_ROOT[@]}") # (for put, in an installation of your own)
    for file in "${PREFIX}"/system/udev/*.rules; do put "${file}" "/etc/udev/rules.d/${file##*/}"; done
    put "${PREFIX}/system/modules-load.d/retrobox.conf" /etc/modules-load.d/retrobox.conf
    "${AS_ROOT[@]}" "${QUIET[@]}" modprobe uinput || true
    # what the installers of the emulators say when they ask for the password (not for a
    # script that you can write to)
    policy=/usr/share/polkit-1/actions/org.retroboxproject.core.policy
    if ((USER_MODE == 0)) && can_write "$(dirname "${policy}")"; then
        sed "s|@PREFIX@|${PREFIX}|g" "${PREFIX}/system/polkit/${policy##*/}.in" >"${WORK}/policy"
        put "${WORK}/policy" "${policy}"
    fi
    # RetroArch reads the keyboard as a member of this group
    "${AS_ROOT[@]}" "${PREFIX}/libexec/retrobox-input-group" || warn "could not add your user to the input group"
}

# install_core VERSION URL: retrobox-core, with the components that there are.
install_core() {
    local version="$1" tag="v$1" new="${PREFIX}.new" dir file
    [[ "$2" != */continuous ]] || tag=continuous

    # what there is stays in its place until the new one is complete
    "${SYS_ROOT[@]}" true # (the password, if needed, before anything changes)
    log "Downloading Retrobox ${version}"
    : >"${WORK}/manifest"
    cat "${MANIFEST}" >"${WORK}/former" 2>/dev/null || true
    "${AS_ROOT[@]}" rm -rf "${new}"
    "${AS_ROOT[@]}" install -d -o "$(id -u)" "${new}"
    get "${GITHUB}/RetroboxProject/retrobox-core/archive/refs/tags/${tag}.tar.gz" | tar -xz --strip-components=1 -C "${new}"
    echo "${version}" >"${new}/VERSION"
    log "Making its virtual environment"
    make_venv "${new}" "$2"
    check_user_dirs "${new}"
    for dir in "${PREFIX}"/components/*/; do
        [[ ! -d "${dir}" ]] || cp -a "${dir}" "${new}/components/"
    done
    chmod -R a+rX,go-w "${new}"
    ((USER_MODE)) || "${AS_ROOT[@]}" chown -R root:root "${new}"
    "${AS_ROOT[@]}" rm -rf "${PREFIX}"
    "${AS_ROOT[@]}" mv "${new}" "${PREFIX}"

    link "${PREFIX}/bin/retrobox" "${BIN_DIR}/retrobox"
    link "${PREFIX}/bin/retrobox-emukill" "${BIN_DIR}/retrobox-emukill"
    link "${PREFIX}/bin/retrobox-winetricks" "${BIN_DIR}/retrobox-winetricks"
    link "${PREFIX}/bin/retrobox-romtools" "${BIN_DIR}/retrobox-romtools"
    # (the keys of the volume of a console open it, out of Retrobox)
    link "${PREFIX}/components/overlay/bin/retrobox-overlay" "${BIN_DIR}/retrobox-overlay"
    link "${PREFIX}/share/fonts" "${SHARE_DIR}/retrobox/fonts"
    sed "s|@BIN@|${BIN_DIR}/retrobox|g" "${PREFIX}/packaging/retrobox.desktop.in" >"${WORK}/retrobox.desktop"
    put "${WORK}/retrobox.desktop" "${SHARE_DIR}/applications/retrobox.desktop"
    for file in "${PREFIX}"/packaging/icons/hicolor/*/apps/retrobox.png; do
        put "${file}" "${SHARE_DIR}/icons/${file#*/packaging/icons/}"
    done
    link "${PREFIX}/share/icons/retrobox_logo.png" "${SHARE_DIR}/icons/hicolor/512x512/apps/retrobox.png"
    ((SYSTEM_SETUP == 0)) || setup_system
    "${AS_ROOT[@]}" install -m 644 "${WORK}/manifest" "${MANIFEST}"
    # what a former version linked or copied and this one does not
    if [[ -s "${WORK}/former" ]]; then
        while IFS= read -r file; do
            remove "${file}" || warn "could not remove ${file}"
        done < <(grep -Fxv -f "${WORK}/manifest" "${WORK}/former")
    fi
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
    "${SYS_ROOT[@]}" "${WORK}/retrobox-mangohud/install.sh"
}

# install_appimages URL...: retrostation and the overlay.
install_appimages() {
    log "Downloading ${*##*/}"
    "${AS_ROOT[@]}" env PYTHONPATH="${PREFIX}/lib" "${PREFIX}/venv/bin/python3" -m retrobox.components install "$@"
    "${AS_ROOT[@]}" chmod -R a+rX,go-w "${PREFIX}/components"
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
    "${AS_ROOT[@]}" apt-get update
    # (the configuration files that were changed by hand stay)
    "${AS_ROOT[@]}" env DEBIAN_FRONTEND=noninteractive apt-get install -y \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
        "${WORK}"/files/*.deb
    [[ -z "${CONSOLE}" ]] || log "Restart the computer to start the ${CONSOLE} session"
}

# Installs what there is not, and updates what has a later version.
install_all() {
    local project package release version installed outdated=0
    local -a projects=(retrobox-core retrostation retrobox-overlay) appimages=() console=()
    [[ ! -e "${PREFIX}" || -f "${MANIFEST}" ]] || is_empty_dir "${PREFIX}" ||
        die "${PREFIX} is not empty nor of this script: use a folder of its own (--prefix), or remove its package"
    # (MangoHud goes in /opt, which some systems cannot write to)
    if ((SYSTEM_SETUP)) && [[ "${PREFIX}" != /var/opt/retrobox || /opt -ef /var/opt ]]; then
        projects+=(retrobox-mangohud)
        if ((USER_MODE == 0)); then
            [[ -z "${CONSOLE}" || "${PRERELEASE}" -eq 0 ]] || "${AS_ROOT[@]}" install -D -m 644 /dev/null "${PRERELEASES_FILE}"
            [[ ! -e "${PRERELEASES_FILE}" ]] || PRERELEASE=1
            if [[ -n "${CONSOLE}" || -n "$(installed_version retrobox-console-settings)" ]]; then
                projects+=(retrobox-console-settings retrobox-greeter)
                while read -r project package; do
                    projects+=("${project}:${package}")
                done < <(cat "${RELEASES_DIR}"/*.list 2>/dev/null)
            fi
        fi
    fi

    for project in "${projects[@]}"; do
        release="$(find_release "${project}")"
        if [[ -z "${release}" ]]; then
            [[ "${project}" == */* ]] || die "cannot find the release of ${project}: try again, or with --prerelease"
            continue
        fi
        version="${release%% *}"
        installed="$(installed_version "${project}")"
        newer "${installed}" "${version}" || continue
        outdated=1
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
    ((outdated || CHECK)) || log "There is nothing to update"
    ((${#appimages[@]} == 0)) || install_appimages "${appimages[@]}"
    ((${#console[@]} == 0)) || install_console "${console[@]}"
    # asked for after installing without it
    if ((USER_MODE && SYSTEM_SETUP && !CHECK)) && ! grep -q '^/etc/' "${MANIFEST}"; then
        : >"${WORK}/manifest"
        setup_system
        cat "${WORK}/manifest" >>"${MANIFEST}"
        refresh
    fi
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
    ((UNINSTALL == 0 || EUID != 0)) || [[ -z "${SUDO_USER:-}${PKEXEC_UID:-}" ]] ||
        die "uninstall without sudo or pkexec: it asks for the password itself, and your folders are yours"
    choose_layout
    ROOT_FDS=()
    ((EUID == 0 || USER_MODE || CHECK)) || AS_ROOT=(as_root)
    WORK="$(mktemp -d)"
    trap 'rm -rf "${WORK}"' EXIT

    set_layout
    choose_system_setup
    if ((UNINSTALL)); then uninstall; return; fi
    install_all
    ((CHECK)) || log "Retrobox is installed. Start it with: retrobox"
}

main "$@"
