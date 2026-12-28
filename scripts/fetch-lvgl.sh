#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
url=$(sed -n 's/^repository=//p' "$root/sources/lvgl.lock")
commit=$(sed -n 's/^commit=//p' "$root/sources/lvgl.lock")
dest=${LVGL_DIR:-"$root/build/deps/lvgl-8.3.11"}

if [ -d "$dest/.git" ]; then
	actual=$(git -C "$dest" rev-parse HEAD)
	[ "$actual" = "$commit" ] || {
		echo "LVGL checkout mismatch: expected $commit, found $actual in $dest" >&2
		exit 2
	}
	echo "Pinned LVGL source is ready: $dest"
	exit 0
fi
[ ! -e "$dest" ] || {
	echo "LVGL destination exists without Git metadata: $dest" >&2
	exit 2
}

mkdir -p "$(dirname -- "$dest")"
tmp="$dest.fetching.$$"
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
git init -q "$tmp"
git -C "$tmp" remote add origin "$url"
git -C "$tmp" fetch --depth=1 origin "$commit"
git -C "$tmp" checkout -q --detach FETCH_HEAD
actual=$(git -C "$tmp" rev-parse HEAD)
[ "$actual" = "$commit" ] || {
	echo "Fetched LVGL commit mismatch: expected $commit, found $actual" >&2
	exit 2
}
mv "$tmp" "$dest"
trap - EXIT HUP INT TERM
echo "Fetched pinned LVGL $commit to $dest"
