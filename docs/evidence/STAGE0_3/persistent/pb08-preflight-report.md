# LavOS Persistent Installation Preflight Report (`PB-08`)

Date: 2026-12-27  
Status: **ALL PREREQUISITES `PB-01`–`PB-07` PASSED — READY FOR SUPERVISED `PB-09` INSTALLATION**

## 1. Device Identity & NOR Inventory (`PB-01`)
- **BootROM:** `0x05` (`0e8d:0003`)
- **HW / SW:** `HW = 6261:8000`, `SW = CB01:0001`
- **Flash JEDEC ID:** `0xef7016` (Winbond W25Q32JV, **`4,194,304` B** / 4 MiB / 32 Mbit)
- **Status registers:** `sr1 = 0x94`, `sr2 = 0x03`, `sr3 = 0x60` (no SFDP)

## 2. Verified Backup (`PB-02`)
- **Pass 1:** `4,194,304` B — SHA-256 `508788397d712b79440673d9df0f7dd58077cab96b1aeedd6333b2b015db74c2`
- **Pass 2:** `4,194,304` B — SHA-256 `508788397d712b79440673d9df0f7dd58077cab96b1aeedd6333b2b015db74c2`
- **Repeat-read match:** **EXACT (100% byte-for-byte)**
- **Privacy:** Stored privately outside Git under `~/.local/state/lavflash/backups/`.

## 3. Verified Live Flash Layout (`PB-03`)
| Range | Size | Type / Status | Policy |
|---|---:|---|---|
| `0x000000–0x00A000` | `40,960` B | Signed BL1 (`0x800`) + EXT_BL (`0x2800`) | **PROTECTED — NEVER TOUCH** |
| **`0x00A000–0x1FC000`** | **`2,039,808` B** | Unsigned `PRIMARY_MAUI` slot (`entry=0x1000A5B0`) | **INSTALL TARGET** |
| `0x1FC000–0x200000` | `16,384` B | Settings A/B pool | **PROTECTED — NEVER TOUCH** |
| `0x200000–0x400000` | `2,097,152` B | PSL-locked (`sr1=0x94`) + FTL/NVRAM/calibration | **PROTECTED — NEVER TOUCH** |

## 4. Persistent Artifact Identity (`PB-05`)
- **File:** `build/out/lavos-persistent/lavos-gfh-0x00a000.bin`
- **Total size:** `1,601,632` B (`0x187060`) — **`438,176` B headroom** below `0x1FC000`
- **Erase span (4 KiB aligned):** `0x00A000` + `0x188000` = **`0x192000`** (`0x6A000` = `434,176` B below `0x1FC000`)
- **GFH artifact SHA-256:** `dd63bdc48f9bc6878a69cc58eef29dd125b02014df9fe5f206e655d6d3aefa5a`
- **Cold-boot stub (`nor_boot_stub.bin`):** `336` B, SHA-256 `773778a72cd4d44ba71ef1418a43fccf194ca3b1c37b002d64ad1c00be017b09`
- **Embedded Linux `Image` (`minimal-recovery`):** `1,599,840` B, SHA-256 `0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9`
- **GFH entry:** `load_addr=0x1000a000`, `entry_addr=0x1000a5b0`, `entry_word=0xea000006`

## 5. Virtual Cold-Boot Acceptance (`PB-06`)
- Evidence: [pb06-nor-gfh-virtual-boot.json](pb06-nor-gfh-virtual-boot.json)
- Result: **`passed: true`**
  - Real ARM `nor_boot_stub.bin` executed from `0x1000A5B0`
  - WDT disabled (`0x2200`), AHB cache invalidated (`CACHE_OP=3`), `EMI_REMAP=3`
  - Copied `1,599,840` B to `0x00008000` with **exact SHA-256 match (`0c9059c3…`)**
  - `ATAGS` verified at `0x00002000`, `r0=0`, `r1=0x4c415631`, `r2=0x2000`
  - Booted real Linux `3.18.140` to **`LavOS shell ready. Type help.\r\nlavos# `** (`43,605,425` instructions)

## 6. Recovery Readiness & Rollback (`PB-07`)
- BootROM (`0e8d:0003`) is mask-ROM and unaffected.
- Signed BL1 + EXT_BL (`0x000000–0x00A000`) are **not** erased or modified.
- Settings pool (`0x1FC000–0x200000`) and FTL/NVRAM (`0x200000–0x400000`) are **not** erased or modified.
- Full verified 4 MiB backup (`50878839…`) can restore `0x00A000..0x192000` via BootROM `mtk_dump` at any time.
- RAM recovery boot (`python3 tools/lavflash.py`, `mt6261-stage0-3-minimal-recovery`) remains untouched.

## 7. Known Limitations
- First physical cold boot from `0x1000A5B0` relies on EXT_BL transferring control to the unsigned `PRIMARY_MAUI` GFH header (same verified contract as `references/re-mt6261`).
- Physical SD card remains strictly read-only.
- If the device does not enumerate `0525:a4a6` or display LavBoot on LCD after cold boot, hold `0` or `*` while plugging USB to re-enter BootROM and restore the backup slice `0x00A000..0x192000`.
