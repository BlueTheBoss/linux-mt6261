#!/usr/bin/env bash
# Reproducible, non-interactive BusyBox 1.36.1 ARMv5TEJ NOMMU bFLT builder.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
WORK="$ROOT/build/toolchain-nommu"
BB_VER="1.36.1"
BB_TAR="busybox-${BB_VER}.tar.bz2"
BB_SHA256="b8cc24c9574d809e7279c3be349795c5d5ceb6fdf19ca709f80cde50e47de314"
BB_SRC="$WORK/busybox-${BB_VER}"
SYSROOT="$WORK/sysroot"
OUT_BFLT="${1:-$ROOT/build/out/busybox.bflt}"
STACK_SIZE="${LAVOS_BUSYBOX_STACK_SIZE:-16384}"

mkdir -p "$WORK/dl" "$(dirname "$OUT_BFLT")"
if [[ ! -f "$WORK/dl/$BB_TAR" ]]; then
    curl -fsSL -o "$WORK/dl/$BB_TAR" "https://busybox.net/downloads/${BB_TAR}"
fi
echo "${BB_SHA256}  ${WORK}/dl/${BB_TAR}" | sha256sum -c -

if [[ ! -d "$BB_SRC" ]]; then
    tar -xf "$WORK/dl/$BB_TAR" -C "$WORK"
fi

# Write an explicit allconfig fragment so Kconfig honours every NOMMU/hush choice
# cleanly (first occurrence wins in .config; KCONFIG_ALLCONFIG is deterministic).
FRAG="$WORK/busybox.allconfig"
cat > "$FRAG" <<'EOF'
CONFIG_STATIC=y
CONFIG_NOMMU=y
CONFIG_BUSYBOX=y
# CONFIG_DESKTOP is not set
# CONFIG_SHOW_USAGE is not set
# CONFIG_FEATURE_VERBOSE_USAGE is not set
# CONFIG_FEATURE_COMPRESS_USAGE is not set
# CONFIG_PAM is not set
# CONFIG_SELINUX is not set
# CONFIG_LFS is not set
# CONFIG_UNICODE_SUPPORT is not set
# CONFIG_FEATURE_PREFER_APPLETS is not set
CONFIG_BUSYBOX_EXEC_PATH="/bin/busybox"
CONFIG_NO_DEBUG_LIB=y
CONFIG_FEATURE_BUFFERS_USE_MALLOC=y
# CONFIG_ASH is not set
# CONFIG_SH_IS_ASH is not set
# CONFIG_BASH_IS_ASH is not set
CONFIG_SH_IS_HUSH=y
CONFIG_BASH_IS_NONE=y
CONFIG_HUSH=y
CONFIG_HUSH_INTERACTIVE=y
CONFIG_HUSH_TICK=y
CONFIG_HUSH_IF=y
CONFIG_HUSH_LOOPS=y
CONFIG_HUSH_CASE=y
CONFIG_HUSH_FUNCTIONS=y
CONFIG_HUSH_LOCAL=y
CONFIG_HUSH_EXPORT=y
CONFIG_HUSH_ECHO=y
CONFIG_HUSH_TEST=y
# CONFIG_HUSH_JOB is not set
# CONFIG_HUSH_SAVEHISTORY is not set
CONFIG_FEATURE_EDITING=y
CONFIG_FEATURE_EDITING_MAX_LEN=256
CONFIG_FEATURE_EDITING_HISTORY=16
CONFIG_ECHO=y
CONFIG_CAT=y
CONFIG_LS=y
CONFIG_PWD=y
CONFIG_MKDIR=y
CONFIG_RMDIR=y
CONFIG_CP=y
CONFIG_MV=y
CONFIG_RM=y
CONFIG_TOUCH=y
CONFIG_HEAD=y
CONFIG_TAIL=y
CONFIG_WC=y
CONFIG_GREP=y
CONFIG_FIND=y
CONFIG_MOUNT=y
CONFIG_UMOUNT=y
CONFIG_DF=y
CONFIG_FREE=y
CONFIG_PS=y
CONFIG_UNAME=y
CONFIG_DMESG=y
CONFIG_SLEEP=y
CONFIG_DATE=y
CONFIG_HEXDUMP=y
CONFIG_MD5SUM=y
CONFIG_MDEV=y
CONFIG_TRUE=y
CONFIG_FALSE=y
CONFIG_TEST=y
CONFIG_SYNC=y
CONFIG_STAT=y
CONFIG_ID=y
CONFIG_ENV=y
CONFIG_CLEAR=y
CONFIG_INIT=y
# CONFIG_FEATURE_INIT_SCTTY is not set
# CONFIG_FEATURE_INIT_SYSLOG is not set
# CONFIG_FEATURE_INIT_COREDUMPS is not set
CONFIG_FEATURE_USE_INITTAB=y
EOF

KCONFIG_ALLCONFIG="$FRAG" make -C "$BB_SRC" HOSTCC="gcc -std=gnu11" allnoconfig >/dev/null
# BusyBox's conf may leave disabled lines in .config; flip our requested
# applets in-place so first occurrence wins, then run oldconfig non-interactively.
for sym in \
    CONFIG_STATIC CONFIG_NOMMU CONFIG_BUSYBOX CONFIG_BUSYBOX_EXEC_PATH \
    CONFIG_SH_IS_HUSH CONFIG_HUSH CONFIG_HUSH_INTERACTIVE \
    CONFIG_HUSH_TICK CONFIG_HUSH_IF CONFIG_HUSH_LOOPS CONFIG_HUSH_CASE \
    CONFIG_HUSH_FUNCTIONS CONFIG_HUSH_LOCAL CONFIG_HUSH_EXPORT \
    CONFIG_HUSH_ECHO CONFIG_HUSH_TEST \
    CONFIG_FEATURE_EDITING CONFIG_NO_DEBUG_LIB CONFIG_FEATURE_BUFFERS_USE_MALLOC \
    CONFIG_ECHO CONFIG_CAT CONFIG_LS CONFIG_PWD CONFIG_MKDIR CONFIG_RMDIR \
    CONFIG_CP CONFIG_MV CONFIG_RM CONFIG_TOUCH CONFIG_HEAD CONFIG_TAIL \
    CONFIG_WC CONFIG_GREP CONFIG_FIND CONFIG_MOUNT CONFIG_UMOUNT CONFIG_DF \
    CONFIG_PS CONFIG_UNAME CONFIG_DMESG CONFIG_SLEEP CONFIG_DATE \
    CONFIG_HEXDUMP CONFIG_MD5SUM CONFIG_MDEV CONFIG_TRUE CONFIG_FALSE \
    CONFIG_TEST CONFIG_SYNC CONFIG_STAT CONFIG_ID CONFIG_ENV CONFIG_CLEAR \
    CONFIG_INIT CONFIG_FEATURE_USE_INITTAB; do
    if [ "$sym" = "CONFIG_BUSYBOX_EXEC_PATH" ]; then
        sed -i 's|^# CONFIG_BUSYBOX_EXEC_PATH is not set|CONFIG_BUSYBOX_EXEC_PATH="/bin/busybox"|' "$BB_SRC/.config"
    else
        sed -i "s|^# ${sym} is not set|${sym}=y|" "$BB_SRC/.config"
    fi
done
{ yes "" || true; } | make -C "$BB_SRC" HOSTCC="gcc -std=gnu11" oldconfig >/dev/null
for sym in CONFIG_STATIC CONFIG_NOMMU CONFIG_BUSYBOX CONFIG_SH_IS_HUSH \
    CONFIG_HUSH CONFIG_HUSH_INTERACTIVE CONFIG_ECHO CONFIG_CAT CONFIG_TRUE \
    CONFIG_FALSE CONFIG_GREP CONFIG_ENV; do
    if ! grep -qx "${sym}=y" "$BB_SRC/.config"; then
        echo "Required BusyBox option was not resolved by Kconfig: ${sym}" >&2
        exit 1
    fi
done
if ! grep -qx 'CONFIG_BUSYBOX_EXEC_PATH="/bin/busybox"' "$BB_SRC/.config"; then
    echo "BusyBox NOMMU re-exec path was not resolved by Kconfig" >&2
    exit 1
fi
grep -E '^(CONFIG_NOMMU|CONFIG_STATIC|CONFIG_BUSYBOX|CONFIG_SH_IS_HUSH|CONFIG_HUSH=|CONFIG_ECHO=|CONFIG_CAT=|CONFIG_TRUE=|CONFIG_FALSE=|CONFIG_GREP=|CONFIG_ENV=)' "$BB_SRC/.config"

# Override cross CFLAGS/LDFLAGS cleanly for non-PIC uClibc-ng + elf2bflt.
LIBGCC="$(arm-none-eabi-gcc -march=armv5te -marm -msoft-float -print-libgcc-file-name)"
CRT0="$WORK/lavos_crt0.o"
EHABI_STUB="$WORK/lavos_ehabi_stubs.o"
arm-none-eabi-as -march=armv5te -o "$CRT0" "$ROOT/tools/mt6261/userspace/lavos_crt0.S"
arm-none-eabi-as -march=armv5te -o "$EHABI_STUB" "$ROOT/tools/mt6261/userspace/lavos_ehabi_stubs.S"

# Build busybox_unstripped via BusyBox's kbuild, stopping before strip if needed.
# Build all BusyBox .o / .a archives cleanly (trylink prepends -l to LDLIBS,
# so we link busybox_unstripped directly with arm-none-eabi-ld right after).
make -C "$BB_SRC" HOSTCC="gcc -std=gnu11" \
    CROSS_COMPILE="arm-none-eabi-" \
    ARCH="arm" \
    SKIP_STRIP=y \
    EXTRA_CFLAGS="-march=armv5te -marm -msoft-float -Os -nostdinc -isystem $(arm-none-eabi-gcc -print-file-name=include) -isystem $SYSROOT/usr/include -fno-stack-protector -fno-pic -fno-pie -mno-thumb-interwork" \
    EXTRA_LDFLAGS="-nostdlib -Wl,-q,--gc-sections,-T,$ROOT/tools/mt6261/bflt.ld" \
    LDLIBS="" \
    busybox_unstripped -j4 || true

(
    cd "$BB_SRC"
    arm-none-eabi-ld -q --sort-common --sort-section=alignment --gc-sections \
        -T "$ROOT/tools/mt6261/bflt.ld" \
        -o busybox_unstripped \
        "$CRT0" \
        "$EHABI_STUB" \
        --start-group \
        applets/built-in.o \
        archival/lib.a archival/libarchive/lib.a console-tools/lib.a \
        coreutils/lib.a coreutils/libcoreutils/lib.a debianutils/lib.a \
        klibc-utils/lib.a e2fsprogs/lib.a editors/lib.a findutils/lib.a \
        init/lib.a libbb/lib.a libpwdgrp/lib.a loginutils/lib.a \
        mailutils/lib.a miscutils/lib.a modutils/lib.a networking/lib.a \
        networking/libiproute/lib.a networking/udhcp/lib.a printutils/lib.a \
        procps/lib.a runit/lib.a selinux/lib.a shell/lib.a sysklogd/lib.a \
        util-linux/lib.a util-linux/volume_id/lib.a \
        "$SYSROOT/usr/lib/libc.a" "$LIBGCC" \
        --end-group
)

python3 "$ROOT/tools/mt6261/elf2bflt.py" "$BB_SRC/busybox_unstripped" "$OUT_BFLT" --stack-size "$STACK_SIZE"
python3 "$ROOT/tools/mt6261/audit_bflt.py" "$OUT_BFLT" --min-stack-bytes "$STACK_SIZE"
python3 "$ROOT/tools/mt6261/audit_armv5te_bflt.py" "$BB_SRC/busybox_unstripped" --bflt "$OUT_BFLT"
