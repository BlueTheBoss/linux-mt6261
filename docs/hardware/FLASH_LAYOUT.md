# NOR and stock flash layout evidence

The pinned legacy stock analysis reports a 4 MiB Winbond NOR, mapped at XIP
base `0x10000000`, with JEDEC ID `EF7016` and erase unit `0x1000` in the
decoded MAUI GFH. The stock `dump.bin` is inside the legacy submodule and
contains device-unique NVRAM; do not copy it to LavEmu artifacts or overwrite
the reference.

The stock report decodes boot/header and firmware regions. It explicitly
marks bootloader and FTL/NVRAM/calibration areas as protected. See the full
source-oriented table in pinned `references/re-mt6261/docs/STOCK_RE.md`,
section 2, at commit `630d5e3652751ba615e855f7d25c2177e86890c7`. Those stock
offsets are forensic findings, not an approved Linux layout and not
authorization to write physical flash.

LavOS's current raw kernel Image has no proved cold-boot GFH package, early
PSRAM initialization stage, or physical recovery slot. Existing GFH and
manifest auditors validate supplied bytes and manifests; they do not
establish an actual handset layout. See
[persistent readiness](../PERSISTENT_BOOT_READINESS.md) and
[flash layout auditor](../../tools/mt6261/flash_layout_audit.py).

LavEmu E08 will use an erased disposable 4 MiB NOR image by default, an
explicitly selected virtual image otherwise, boundary-checked program/erase
commands, and copy-on-write test overlays. Its target will never be a host
USB device. Virtual install/recovery results will not be described as physical
boot/recovery evidence.
