# NOR and stock flash layout evidence

The pinned legacy stock analysis reports a 4 MiB NOR mapped at XIP base
`0x10000000`; the MAUI GFH gives a 4 MiB size and `0x1000` erase unit. The
stock EXT image contains a six-entry SFI device table. Its entry 2 is
`C2 20 16` (Macronix), while entry 3 is `EF 70 16` (Winbond); the stock EXT
selection path is documented as matching entry 3 for this Lava image. The
same selected `EF7016` configuration is corroborated by the legacy SFI
initialization analysis and the `nor.c` comments about the bootloader-loaded
EF7016 table. Therefore the `C2 20 16` bytes are an alternate table candidate,
not evidence that the Lava unit selected or contains that part.

Evidence trail: pinned
`references/re-mt6261/docs/reports/re2-artifacts/bromsfi/REPORT.md` §B.1
records the table ordering and selected entry; `sfi_init_sites.csv` records
the EXT match at `0x10005392` and selected table index 3; `STOCK_RE.md` §2
records the MAUI `CMEM_ID_INFO` and `CMEM_NOR_INFO`; and
`references/re-mt6261/firmware/hal/nor.c` describes the already configured
EF7016 SFI table. These are stock-firmware/source findings, not a new live
JEDEC read from the device. A current physical identification remains
`HARDWARE_PENDING`.

Winbond's [W25Q32JV datasheet, Rev. I](https://media.digikey.com/pdf/Data%20Sheets/Winbond%20PDFs/W25Q32JV_RevI_5-4-21.pdf)
lists `EFh/7016h` for W25Q32JV-IM/JM variants and describes 32 Mbit capacity,
256-byte pages and 4 KiB sectors. This is consistent with the stock selected
ID and reported capacity, but does not establish the exact currently fitted
part or silicon revision. Preserve that distinction in the emulator. The
datasheet documents JEDEC-ID and SFDP read commands, but no complete MT6261
guest NOR-controller behavior has been validated here.

The stock `dump.bin` is inside the legacy submodule and contains device-unique
NVRAM; do not copy it to LavEmu artifacts or overwrite the reference.

The stock report decodes boot/header and firmware regions. It explicitly
marks bootloader and FTL/NVRAM/calibration areas as protected. See the full
source-oriented table in pinned `references/re-mt6261/docs/STOCK_RE.md`,
section 2, at commit `630d5e3652751ba615e855f7d25c2177e86890c7`. Those stock
offsets are forensic findings, not an approved Linux layout and not
authorization to write physical flash.

[`fixtures/legacy-reported-nor-map.json`](fixtures/legacy-reported-nor-map.json)
encodes only that historical table for arithmetic regression checks. Its
device capacity and all named regions are `reported` or `unknown`; zero
unmapped bytes means only that the legacy table spans the declared 4 MiB
capacity. It does not mean the current handset has been read or that any
region is safe. `flash_layout_audit.py --require-verified-evidence` rejects
the fixture, and the auditor never reports installation readiness.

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
