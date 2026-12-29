#!/usr/bin/env bash
# ScummVM (the "scummvm" system): always built from source, on any
# architecture. Upstream's Linux downloads are per-distribution x86_64 .deb
# packages, whose copy of the data files is compiled in at /usr/share/scummvm:
# taken out of place, the program cannot find them. A source build with
# Retrobox's own prefix puts the program and its data where the launcher
# looks for them, the same on x86_64 and aarch64. The virtual keyboard packs
# come with the build, as they do in Batocera's.
#
#   SCUMMVM_CFLAGS   optimization flags of a source build (default:
#                     -O3 -march=native -pipe, for the machine it is built on)
EMULATOR="scummvm"
LABEL="ScummVM"
# shellcheck source=tools/lib/installer.sh
source "$(dirname "$(readlink -f "$0")")/../lib/installer.sh"

SCUMMVM_VERSION="2026.4.0"
SCUMMVM_SHA256="cd660b34104da7f85ed0a11b7c6c2320c629bb87ee297935711ebc1e09731f12"

function install_source() {
    install_packages \
        "build-essential pkg-config libsdl2-dev libsdl2-net-dev zlib1g-dev libpng-dev
         libjpeg-dev libfreetype-dev libgl1-mesa-dev libglew-dev libfluidsynth-dev
         libflac-dev libmad0-dev libmpeg2-4-dev libtheora-dev libogg-dev libvorbis-dev
         libfaad-dev libgif-dev libvpx-dev libmpcdec-dev liba52-0.7.4-dev
         libcurl4-openssl-dev libsndio-dev" \
        "gcc-c++ pkgconf-pkg-config SDL2-devel SDL2_net-devel zlib-devel libpng-devel
         libjpeg-turbo-devel freetype-devel mesa-libGL-devel glew-devel fluidsynth-devel
         flac-devel libmad-devel mpeg2-devel libtheora-devel libogg-devel libvorbis-devel
         faad2-devel giflib-devel libvpx-devel libmpcdec-devel liba52-devel libcurl-devel
         sndio-devel"
    local flags="${SCUMMVM_CFLAGS:--O3 -march=native -pipe}" root="${TMP_DIR}/root"
    local tarball="${TMP_DIR}/scummvm-${SCUMMVM_VERSION}.tar.xz"
    fetch "https://downloads.scummvm.org/frs/scummvm/${SCUMMVM_VERSION}/${tarball##*/}" "${tarball}"
    # upstream publishes the tarball's checksum next to it; refuse a different file
    echo "${SCUMMVM_SHA256}  ${tarball}" | sha256sum -c - >/dev/null \
        || die "The ${LABEL} download does not match its checksum"
    extract_archive "${tarball}" "${SRC_DIR}"
    log_info "Building ${LABEL} with ${JOBS} jobs..."
    (
        cd "${SRC_DIR}"
        CFLAGS="${flags}" CXXFLAGS="${flags}" ./configure --prefix="${FINAL_APP_DIR}" \
            --opengl-mode=auto --disable-debug --enable-optimizations --enable-release \
            --enable-all-engines --enable-fluidsynth --disable-taskbar --disable-timidity \
            --disable-alsa --enable-vkeybd --disable-eventrecorder
        make -j "${JOBS}"
        make install DESTDIR="${root}"
    ) || die "The ${LABEL} build failed: check the messages above"
    cp -a "${root}${FINAL_APP_DIR}/." "${STAGE}/"
    require_executable bin/scummvm
    remove_sources
}

installer_main "$@"
