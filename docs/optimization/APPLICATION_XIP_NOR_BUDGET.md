# OPT-05 — Native Application XIP NOR Budget & Hybrid Placement Strategy

Date: 2026-12-27  
Canonical ID: `S3-21`  
Status: **`SOURCE_SUPPORTED`** (NOR budget & placement plan complete; non-`FLAT_FLAG_RAM` runtime requires linear NOR ROMFS MTD window).

## Exact 4 MiB SPI NOR Budget (`0x000000..0x400000`)

Verified against physical handset backup `50878839…` (Winbond `0xef7016`, `4,194,304` B, `4 KiB` erase sectors):

| Offset Range | Size (B) | Owner | Mutable by LavOS? |
|---|---:|---|---|
| `0x000000..0x00A000` | 40,960 | Signed BL1 + EXT_BL | **No (Protected)** |
| `0x00A000..0x00A5B0` | 1,456 | MTK GFH `FILE_INFO` header | Re-wrapped by build tool |
| `0x00A5B0..0x00A7B0` | 512 | `xip_boot_stub.bin` (WDT/BBPU/EMI_REMAP) | Yes |
| `0x00A7B0..0x1900E0` | 1,595,660 | Configuration B `xipImage` (kernel `.text` + `.rodata` + initramfs + `.data` LMA) | Yes |
| `0x1900E0..0x1FC000` | **442,144** (~431 KiB) | **Available XIP App NOR Headroom** | Yes (`4 KiB` erase-aligned) |
| `0x1FC000..0x200000` | 16,384 | Settings pool | **No (Protected)** |
| `0x200000..0x400000` | 2,097,152 | PSL-locked (`sr1=0x94`) FTL / NVRAM / calibration | **No (Protected)** |

## Hybrid Placement Strategy

1. **Essential XIP apps in NOR headroom (`0x191000..0x1FC000`, `438,272` B aligned):**
   - Fits `BusyBox` (`212,564` B, `51%` of headroom) OR `lavsh` + `lavinit` + `lavxfer_tty` (`~58 KiB`) with `~225–380 KiB` margin left for alignment & future Stage 4 core UI assets.
   - Eliminates `order-6` (`256 KiB`) RAM duplication per concurrent BusyBox instance under `fs/binfmt_flat.c:542` (`(flags & (FLAT_FLAG_RAM | FLAT_FLAG_GZIP)) == 0`).
2. **Conventional apps on SD (`ROMFS` read-only / `ext2` writable once disposable card approved):**
   - Loaded as standard `FLAT_FLAG_RAM` bFLT executables on demand.
   - Ordinary SD behind MSDC PIO (`0xA0130000`) is **not** CPU-addressable and cannot execute in place directly.
3. **Writable app data:** `256 KiB`-capped `/tmp` `tmpfs` (volatile) or future `ext2` partition on SD.
4. **Fallback:** Keep `FLAT_FLAG_RAM` path intact for all executables.
