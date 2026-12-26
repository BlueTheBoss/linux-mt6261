#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
legacy="$repo_root/references/re-mt6261/mediatek_flash"
build="$repo_root/build/out/mt6261/host-tools/mtk_dump_hold"
source_dir="$build/source"

mkdir -p "$source_dir"
cp "$legacy/mtk_dump.c" "$legacy/mtk_cmd.h" "$legacy/custom_cmd.h" "$source_dir/"
(cd "$source_dir" && patch -s -p0 < "$repo_root/tools/mt6261/mtk_dump_hold.patch")
(cd "$source_dir" && patch -s -p0 < "$repo_root/tools/mt6261/mtk_dump_diagnostics.patch")
(cd "$source_dir" && patch -s -p0 < "$repo_root/tools/mt6261/mtk_dump_progress.patch")

${CC:-cc} -O2 -Wall -Wextra -std=c99 -pedantic -DUSE_LIBUSB=1 \
	-o "$build/mtk_dump_hold" "$source_dir/mtk_dump.c" -lusb-1.0
printf '%s\n' "$build/mtk_dump_hold"
