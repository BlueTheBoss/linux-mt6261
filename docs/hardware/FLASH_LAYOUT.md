# NOR and stock flash layout evidence

The pinned legacy stock analysis reports a 4 MiB NOR mapped at XIP base
`0x10000000`, with candidate JEDEC ID `EF7016` and erase unit `0x1000` in the
decoded MAUI GFH. Winbond's [W25Q32JV datasheet, Rev. I](https://media.digikey.com/pdf/Data%20Sheets/Winbond%20PDFs/W25Q32JV_RevI_5-4-21.pdf)
lists `EFh/7016h` for W25Q32JV-IM/JM variants and describes 32 Mbit capacity,
256-byte pages and 4 KiB sectors. This is a strong match to the legacy
firmware's device table and size, not a direct read of the currently fitted
part or a silicon-revision determination. Preserve that distinction in the
emulator. The datasheet documents JEDEC-ID and SFDP read commands, but no
MT6261 controller sequence has been established here.

The stock `dump.bin` is inside the legacy submodule and contains device-unique
NVRAM; do not copy it to LavEmu artifacts or overwrite the reference.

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

LavEmu's guest map remains read-only pending a controller contract. The host
NOR helper can use an erased disposable 4 MiB fixture with explicitly supplied
4 KiB erase and 256-byte page geometry as a W25Q32JV candidate profile. Its
sidecar is a regular host file and never targets a USB device. Virtual
install/recovery results will not be described as physical boot/recovery
evidence.
