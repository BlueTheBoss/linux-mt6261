# OPT-02 — External AHB Cache Register Map (`S3-19` cache)

Date: 2026-12-27  
Status: **`SOURCE_SUPPORTED`** (zero CP15 cache on ARM7EJ-S).

Provenance: pinned `references/re-mt6261/MPU_RESEARCH.md` and `references/re-mt6261/firmware/main.c:3637–3655`.

| Register | Address | Width | Role |
|---|---|---|---|
| `CACHE_CON` | `0xA0530000` | 16/32-bit | Master enable (`\|= 0x0D` enables cache + MPU, matching BROM `0xFFF00402`; clear bits `[1:0]` to disable) |
| `CACHE_OP` | `0xA0530004` | 32-bit | Cache maintenance (`3` = invalidate all lines) |
| `CACHE_EN` | `0xA053002C` | 32-bit | Bitmask enabling region entries `0..15` |
| Region entries | `0xA0531000 + n*8` | 2×32-bit | Stock boot entry 0: `ctrl=0xF000001B`, `start=0x00000000` (4 MiB bank 0) |

## Verified NOR + Framebuffer Cache Sequence (from `main.c:3637–3655`)
1. NOR XIP (`0x10000000..0x10200000`, read-only except during SFI write which invalidates cache):
   - `MPU_RSTART(1) = 0x10000000 | 0x180`
   - `MPU_REND(1)   = 0x10200000`
   - `CACHE_EN     |= (1 << 1)`
2. Optional CPU-only framebuffer shadow (`.psram_fb`, 4 KiB-aligned, **never DMA**):
   - `MPU_RSTART(2) = start | 0x180`, `MPU_REND(2) = end`, `CACHE_EN |= (1 << 2)`
3. `CACHE_OP = 3` (invalidate all lines)
4. `CACHE_CON |= 0x0D` (enable cache + MPU)

## Critical Coherency Unknowns
- Cache capacity, line size, associativity, and write-back vs write-through policy for PSRAM writes are **not** yet proven for Linux DMA buffers.
- Keep USB/MSDC/DMA buffers strictly **outside** cached regions until writeback/clean semantics are proven.
