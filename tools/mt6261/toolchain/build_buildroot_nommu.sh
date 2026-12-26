#!/usr/bin/env bash
# Reproducible ARMv5TEJ NOMMU bFLT toolchain & minimal BusyBox builder for LavOS.
# Keeps all downloads and build trees outside tracked repository source paths.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
BUILDROOT_VER="${BUILDROOT_VER:-2025.02.21}"
WORK_DIR="${WORK_DIR:-$ROOT/build/toolchain-nommu}"
TARBALL="buildroot-${BUILDROOT_VER}.tar.xz"
URL="https://buildroot.org/downloads/${TARBALL}"
DEFCONFIG="$ROOT/configs/buildroot_mt6261_nommu_defconfig"
OUT_DIR="${WORK_DIR}/out"
SRC_DIR="${WORK_DIR}/buildroot-${BUILDROOT_VER}"
DL_DIR="${WORK_DIR}/dl"

mkdir -p "$WORK_DIR" "$DL_DIR" "$OUT_DIR"

if [[ ! -f "$DL_DIR/$TARBALL" ]]; then
    echo "Fetching $URL ..."
    curl -fsSL -o "$DL_DIR/$TARBALL" "$URL"
fi

echo "SHA-256 of $TARBALL:"
sha256sum "$DL_DIR/$TARBALL"

if [[ ! -d "$SRC_DIR" ]]; then
    echo "Extracting $TARBALL ..."
    tar -xf "$DL_DIR/$TARBALL" -C "$WORK_DIR"
fi

cp "$DEFCONFIG" "$OUT_DIR/.config"
make -C "$SRC_DIR" O="$OUT_DIR" BR2_DL_DIR="$DL_DIR" olddefconfig

echo "Configured Buildroot NOMMU toolchain in $OUT_DIR"
echo "To build (takes ~15-30 min depending on CPU cores):"
echo "  make -C \"$SRC_DIR\" O=\"$OUT_DIR\" BR2_DL_DIR=\"$DL_DIR\" -j\"\$(nproc)\""
if [[ "${RUN_BUILD:-0}" == "1" ]]; then
    make -C "$SRC_DIR" O="$OUT_DIR" BR2_DL_DIR="$DL_DIR" -j"$(nproc)"
fi
