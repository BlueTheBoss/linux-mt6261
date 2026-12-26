#!/usr/bin/env bash
# Reproducible Stage 3B ARMv5TEJ NOMMU uClibc-ng toolchain builder.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WORK="$ROOT/build/toolchain-nommu"
DL="$WORK/dl"
SYSROOT="$WORK/sysroot"
UCLIBC_VER="1.0.50"
UCLIBC_TAR="uClibc-ng-${UCLIBC_VER}.tar.xz"
UCLIBC_SHA256="aed867251f4823a74ea5e3a3993d3a7c123280abe15e38dc206770c3968f21cf"

mkdir -p "$DL" "$SYSROOT/usr"
if [[ ! -f "$DL/$UCLIBC_TAR" ]]; then
    curl -fsSL -o "$DL/$UCLIBC_TAR" "https://downloads.uclibc-ng.org/releases/${UCLIBC_VER}/${UCLIBC_TAR}"
fi
echo "${UCLIBC_SHA256}  ${DL}/${UCLIBC_TAR}" | sha256sum -c -

make -C "$ROOT/build/prepared/linux-3.18.140" ARCH=arm INSTALL_HDR_PATH="$SYSROOT/usr" headers_install
if [[ ! -d "$WORK/uClibc-ng-${UCLIBC_VER}" ]]; then
    tar -xf "$DL/$UCLIBC_TAR" -C "$WORK"
fi
cp "$ROOT/configs/uclibc_mt6261_nommu_defconfig" "$WORK/uClibc-ng-${UCLIBC_VER}/.config"
make -C "$WORK/uClibc-ng-${UCLIBC_VER}" olddefconfig
make -C "$WORK/uClibc-ng-${UCLIBC_VER}" -j"$(nproc)" PREFIX="$SYSROOT"
make -C "$WORK/uClibc-ng-${UCLIBC_VER}" HOSTCC="gcc -std=gnu11" PREFIX="$SYSROOT" install
echo "LavOS NOMMU sysroot ready at $SYSROOT"
