#!/bin/sh
# Build an isolated LavEmu-only diagnostic Image with a native bFLT /init.
set -eu
cd "$(dirname "$0")/../.."
out="$PWD/build/audio"
mkdir -p "$out"
tools/mt6261/toolchain/lavos-cc -s 4096 -o "$out/lavsound-test" tools/audio/lavsound-test.c
cat > "$out/initramfs.list" <<LIST
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
file /init $out/lavsound-test 0755 0 0
LIST
make build CONFIG=configs/mt6261_emulator_audio_defconfig \
    PREPARED_SRC="$out/kernel" BUILD_DIR="$out/guest" \
    MT6261_INITRAMFS_LIST="$out/initramfs.list"
grep -qx 'CONFIG_LAVEMU_PCM=y' "$out/guest/.config"
