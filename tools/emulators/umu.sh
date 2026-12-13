#!/usr/bin/env bash
# umu-launcher (Windows games with Proton): https://github.com/Open-Wine-Components/umu-launcher
# The zipapp of a release: a single Python program (python3 >= 3.10). Proton
# and Steam's runtime are downloaded by umu itself when a game first needs them.
#
#   UMU_VERSION   release to install (default: the latest)
EMULATOR="umu"
LABEL="umu-launcher"
# shellcheck source=tools/lib/installer.sh
source "$(dirname "$(readlink -f "$0")")/../lib/installer.sh"

readonly REPOSITORY="Open-Wine-Components/umu-launcher"
# used when the latest release cannot be looked up
readonly FALLBACK_VERSION="1.4.4"
UMU_VERSION="${UMU_VERSION:-}"

# The redirect of releases/latest names the tag, without the API's rate limit.
function wanted_version() {
    if [[ -n "${UMU_VERSION}" ]]; then
        echo "${UMU_VERSION}"
        return 0
    fi
    local url
    url="$(curl -fsSIL -o /dev/null -w '%{url_effective}' \
        "https://github.com/${REPOSITORY}/releases/latest" 2>/dev/null)" || url=""
    if [[ "${url}" == */releases/tag/* ]]; then
        echo "${url##*/}"
    else
        echo "${FALLBACK_VERSION}"
    fi
}

function install_archive() {
    local version
    version="$(wanted_version)"
    fetch "https://github.com/${REPOSITORY}/releases/download/${version}/umu-launcher-${version}-zipapp.tar" \
        "${TMP_DIR}/umu.tar"
    # the archive holds a single umu/ folder, which extract_archive unwraps
    extract_archive "${TMP_DIR}/umu.tar" "${STAGE}"
    require_executable umu-run
    install_packages "python3 7zip|p7zip-full squashfuse fuse-overlayfs" \
        "python3 7zip squashfuse fuse-overlayfs"
}

installer_main "$@"
