#!/bin/bash
set -euo pipefail
export LC_ALL=C

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
src=${KERNEL_SRC:-"$root/build/linux-3.18.140"}
cross=${CROSS_COMPILE:-arm-none-eabi-}
expected_commit=$(sed -n 's/^commit=//p' "$root/sources/kernel.lock")
expected_sha=$(sed -n 's/^archive_sha256=//p' "$root/sources/kernel.lock")

for tool in git make python3 perl patch bc gzip tar sha256sum awk gcc ld sed grep cmp nm; do
	command -v "$tool" >/dev/null 2>&1 || { echo "Missing host tool: $tool" >&2; exit 2; }
done

actual_commit=$(git -C "$src" rev-parse HEAD)
[ "$actual_commit" = "$expected_commit" ] || { echo "Wrong kernel commit: $actual_commit" >&2; exit 2; }
dirty=$(git -C "$src" status --porcelain)
[ -z "$dirty" ] || { echo "Upstream kernel checkout must be clean; use patches/ for changes" >&2; exit 2; }
actual_sha=$(git -C "$src" archive --format=tar "$expected_commit" | sha256sum | awk '{print $1}')
[ "$actual_sha" = "$expected_sha" ] || { echo "Kernel source archive checksum mismatch" >&2; exit 2; }
[ "$(make -s -C "$src" kernelversion)" = "3.18.140" ] || { echo "Kernel version is not 3.18.140" >&2; exit 2; }

pin() { sed -n "s/^$1=//p" "$root/toolchains/arm-none-eabi.lock"; }
target=$(pin target)
gcc_version=$(pin gcc_version)
binutils=$(pin binutils_reported_version)
multilib=$(pin required_multilib)
gcc="${cross}gcc"
as="${cross}as"
for tool in gcc as ld objcopy size readelf objdump nm ar; do
	command -v "${cross}${tool}" >/dev/null 2>&1 || { echo "Missing cross tool: ${cross}${tool}" >&2; exit 2; }
done
[ "$("$gcc" -dumpmachine)" = "$target" ] || { echo "Expected arm-none-eabi target" >&2; exit 2; }
[ "$("$gcc" -dumpfullversion -dumpversion)" = "$gcc_version" ] || { echo "Expected GCC 16.2.0" >&2; exit 2; }
as_version=$("$as" --version | sed -n '1p')
case "$as_version" in *" $binutils") ;; *) echo "Expected Binutils 2.47 assembler; found $as_version" >&2; exit 2 ;; esac
for tool in ld objcopy size readelf objdump nm ar; do
    version=$("${cross}${tool}" --version | sed -n '1p')
    case "$version" in *" $binutils") ;; *) echo "Unexpected cross tool version: $version" >&2; exit 2 ;; esac
done
case "$("$gcc" -print-multi-lib)" in *"$multilib"*) ;; *) echo "ARMv5TE soft-float multilib is unavailable" >&2; exit 2 ;; esac

while IFS= read -r patch; do
	case "$patch" in ''|'#'*) continue ;; esac
	[ -f "$root/patches/$patch" ] || { echo "Missing patch listed in patches/series: $patch" >&2; exit 2; }
done < "$root/patches/series"
[ -f "$root/configs/at91x40_reference_defconfig" ] || { echo "Missing reference defconfig" >&2; exit 2; }

echo "Kernel: v3.18.140 $actual_commit (archive SHA-256 $actual_sha)"
echo "Cross compiler: $("$gcc" --version | sed -n '1p')"
echo "Assembler: $as_version"
echo "Host dependencies and tracked patch/config inputs are present"
