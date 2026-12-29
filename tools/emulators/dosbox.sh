#!/usr/bin/env bash
# DOSBox (the "dos" system), the classic DOS emulator: always built from
# source, on any architecture. Upstream (duganchen's fork, the one Batocera
# calls "dosbox" and pins at e6b88ad) ships no binaries, and Retrobox's
# patches (patches/dosbox) are needed: the SDL2 version check would refuse
# every SDL newer than 2.0.x, and the configuration folder is taken from
# XDG_CONFIG_HOME (the launcher points it at Retrobox's emulator config
# folder), instead of ~/.dosbox.
#
#   DOSBOX_CFLAGS   optimization flags of a source build (default:
#                    -O3 -march=native -pipe, for the machine it is built on)
EMULATOR="dosbox"
LABEL="DOSBox"
# shellcheck source=tools/lib/installer.sh
source "$(dirname "$(readlink -f "$0")")/../lib/installer.sh"

function install_source() {
    install_packages \
        "build-essential git autoconf automake pkg-config libsdl2-dev libsdl2-net-dev
         libfluidsynth-dev libglew-dev libgl1-mesa-dev libglu1-mesa-dev libogg-dev
         libpng-dev libvorbis-dev zlib1g-dev" \
        "gcc-c++ git autoconf automake pkgconf-pkg-config SDL2-devel SDL2_net-devel
         fluidsynth-devel glew-devel mesa-libGL-devel mesa-libGLU-devel libogg-devel
         libpng-devel libvorbis-devel zlib-devel"
    local flags="${DOSBOX_CFLAGS:--O3 -march=native -pipe}" root="${TMP_DIR}/root"
    git_clone https://github.com/duganchen/dosbox.git
    apply_patches dosbox "${SRC_DIR}"
    log_info "Building ${LABEL} with ${JOBS} jobs..."
    (
        cd "${SRC_DIR}"
        ./autogen.sh
        CFLAGS="${flags}" CXXFLAGS="${flags}" ./configure --prefix="${FINAL_APP_DIR}"
        make -j "${JOBS}"
        make install DESTDIR="${root}"
    ) || die "The ${LABEL} build failed: check the messages above"
    cp -a "${root}${FINAL_APP_DIR}/." "${STAGE}/"
    require_executable bin/dosbox
    remove_sources
}

installer_main "$@"
