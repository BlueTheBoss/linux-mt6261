# OPT-03 — External AHB MPU Register Map (`S3-19` MPU)

Date: 2026-12-27  
Status: **`SOURCE_SUPPORTED`** (zero CP15 MPU on ARM7EJ-S).

Provenance: pinned `references/re-mt6261/MPU_RESEARCH.md`.

| Register | Address | Width | Role |
|---|---|---|---|
| `MPU_RSTART(n)` | `0xA0540000 + n*4` (`n=0..15`) | 32-bit | Region start + attribute low bits (`0x180` = cacheable NOR/FB attr per `main.c:3637`) |
| `MPU_REND(n)` | `0xA0540040 + n*4` (`n=0..15`) | 32-bit | Region end address (unrounded sum in runtime descriptor API) |

## Architectural Reality
- MT6261 provides **16 static bus-level regions** — **not** an MMU-equivalent per-process virtual memory unit.
- `RSTART(0)=0x00000102`, `REND(0)=0x10001000` is the only region written by stock boot code (exact field split between `0x102` boot encoding and descriptor API `start | attr` remains **`UNKNOWN`**).
- **Recommended Linux NOMMU protection model:** static region protection only (cacheable NOR XIP + optional uncached DMA/MMIO separation), **not** per-process context-switched isolation.
