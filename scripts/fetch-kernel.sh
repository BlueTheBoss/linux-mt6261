#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
src=${KERNEL_SRC:-"$root/build/linux-3.18.140"}
url=$(sed -n 's/^url=//p' "$root/sources/kernel.lock")
tag=$(sed -n 's/^tag=//p' "$root/sources/kernel.lock")
commit=$(sed -n 's/^commit=//p' "$root/sources/kernel.lock")

if [ ! -d "$src/.git" ]; then
	mkdir -p "$(dirname -- "$src")"
	git clone --depth 1 --branch "$tag" "$url" "$src"
fi

actual=$(git -C "$src" rev-parse HEAD)
if [ "$actual" != "$commit" ]; then
	echo "Kernel source mismatch: expected $tag at $commit, found $actual in $src" >&2
	exit 2
fi
origin=$(git -C "$src" remote get-url origin)
if [ "$origin" != "$url" ]; then
	echo "Kernel source remote mismatch: expected $url, found $origin" >&2
	exit 2
fi
