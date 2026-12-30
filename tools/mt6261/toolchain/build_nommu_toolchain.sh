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
sed -i "s|^KERNEL_HEADERS=.*|KERNEL_HEADERS=\"$SYSROOT/usr/include\"|" "$WORK/uClibc-ng-${UCLIBC_VER}/.config"
make -C "$WORK/uClibc-ng-${UCLIBC_VER}" olddefconfig
if grep -q '^UCLIBC_USE_TIME64=y$' "$WORK/uClibc-ng-${UCLIBC_VER}/.config"; then
    echo "uClibc time64 is incompatible with the Linux 3.18 ARM syscall ABI" >&2
    exit 1
fi
make -C "$WORK/uClibc-ng-${UCLIBC_VER}" -j"$(nproc)" PREFIX="$SYSROOT"
make -C "$WORK/uClibc-ng-${UCLIBC_VER}" HOSTCC="gcc -std=gnu11" PREFIX="$SYSROOT" install
if grep -q '^#define __UCLIBC_USE_TIME64__ 1$' "$SYSROOT/usr/include/bits/uClibc_config.h"; then
    echo "installed uClibc headers still select the time64 ABI" >&2
    exit 1
fi
if ! grep -q '^#define __TIME_T_TYPE[[:space:]]*__SLONGWORD_TYPE$' \
    "$SYSROOT/usr/include/bits/typesizes.h"; then
    echo "installed ARM time_t is not the 32-bit Linux 3.18 ABI" >&2
    exit 1
fi
echo "LavOS NOMMU sysroot ready at $SYSROOT"
