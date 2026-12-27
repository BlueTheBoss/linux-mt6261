# OPT-01 — Physical SD Write (`CMD24`) Candidate Specification & Storage Architecture

Date: 2026-12-27  
Canonical ID: `S3-13`  
Status: **`EMULATOR_VALIDATED`** (`patches/0040`, `EXT2-RW-3D: PASS`, `cmd24=38`, `e2fsck -fn` clean); physical write **`HARDWARE_PENDING`** (requires approved disposable test card).

## Hardware-Safe Physical `CMD24` Prerequisites (`references/re-mt6261/firmware/hal/sd.c:67–115`)

1. **Kconfig gate:** Separate opt-in symbol (`default n`); keep `drivers/mmc/host` physical read-only by default.
2. **Entry `SDCBUSY` wait:** `>= 250 ms` GPT4-timeboxed poll before issuing `CMD24` (card stays busy up to `~200 ms` after prior write).
3. **`CMD24` command word:** `0x2898` (`opcode=24 | resp=1<<7 | DTYP=1<<11 | RW=1<<13`).
4. **`CMD24` response timeout:** `>= 100 ms`.
5. **TX FIFO loop:** Poll `MSDC_STA & BIT(0)` per 32-bit word, write `MSDC_DAT`; call `msdc_clear_fifo()` on any error.
6. **Completion & error propagation:** Poll `SDC_DATSTA` (`BIT(0)` done, `BIT(1)` timeout, `0x3fc` CRC error) and `!(SDC_STA & 1)` within `500 ms`; propagate `-ETIMEDOUT`, `-EILSEQ`, `-EROFS`, and `-ENODEV` cleanly to block layer.

## Recommended Storage Architecture (Stage 4 / Stage 5)

| Layer | Filesystem | Placement | Rationale |
|---|---|---|---|
| Immutable OS root | `ROMFS` | SD partition 1 (RO) or NOR | Zero journal overhead, fast boot, crash-proof |
| Writable user data | `ext2` | SD partition 2 (RW, after disposable card pass) | Native Linux permissions/inodes, `EXT2-RW-3D` verified |
| Host interchange | `FAT32` (optional) | SD partition 3 | Only if desktop file exchange needed |
| Runtime scratch | `tmpfs` (`256 KiB` cap) | PSRAM | `0 KiB` when empty, no flash wear |
| LavVM backing | Raw file | SD | `8 MiB` backing over `4 KiB` LRU cache verified in LavEmu |
