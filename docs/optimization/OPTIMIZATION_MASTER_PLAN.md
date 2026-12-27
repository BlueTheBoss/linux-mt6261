# LavOS — Memory, Performance & Storage Optimization Master Plan

Date: 2026-12-27  
Baseline: `main` @ `48debaf` (persistent cold boot `Gate I`, USB/LXF1 `Gate B`, and Wayland `Gate F` all verified).

## Workstreams & Current Status

| Workstream | Canonical ID | Status | Key Finding |
|---|---|---|---|
| **OPT-01** Physical SD write (`CMD24`) | `S3-13` | `EMULATOR_VALIDATED` / phys `DEFERRED` | `sd.c` requires `250 ms` `SDCBUSY` + `100 ms` `CMD24` resp waits; awaits disposable test card. |
| **OPT-02** External AHB cache (`0xA0530000`) | `S3-19` | `SOURCE_SUPPORTED` | Verified sequence for NOR XIP + `.psram_fb` (`MPU_RSTART=0x10000180`, `CACHE_OP=3`, `CACHE_CON\|=0x0D`). |
| **OPT-03** External AHB MPU (`0xA0540000`) | `S3-19` | `SOURCE_SUPPORTED` | 16 static bus-level regions only (no CP15 MMU/MPU). |
| **OPT-04** Kernel XIP from NOR | `S3-20` | **`EMULATOR_VALIDATED`** | **Measured in LavEmu (`402061b0…`):** `MemTotal` **`2,400 → 3,808 KiB` (`+1,408 KiB`)**, `MemFree` **`1,660 → 3,012 KiB` (`+1,352 KiB`)**, kernel RAM `171 KiB`, `nor_pc_confirmed: true`, booted to `lavos# `! |
| **OPT-05** Native app XIP (`bFLT`) | `S3-21` | `SOURCE_SUPPORTED` | `fs/binfmt_flat.c:542` supports uncompressed non-`FLAT_FLAG_RAM` XIP on CPU-addressable NOR (not SD). |
| **OPT-06** PTY-enabled SLOB | `S3-15` | `BLOCKED` | Only `+20 KiB` vs SLAB; SLAB remains canonical. |

## Highest-Leverage Sequence
1. **`OPT-04` + `OPT-02` (Kernel XIP + AHB NOR cache):** single biggest win (**~1.37 MiB RAM freed**), virtually tested on `VirtualNorImage` first.
2. **`OPT-05` (App XIP for BusyBox from NOR):** eliminates `order-6` `256 KiB` duplication across concurrent processes.
3. **`OPT-01` (Physical SD `CMD24`):** test isolated candidate with `250 ms`/`100 ms` waits only on an approved disposable test card.

## Detailed Docs
- [OPTIMIZATION_BACKLOG.json](OPTIMIZATION_BACKLOG.json)
- [SD_WRITE_RESEARCH.md](SD_WRITE_RESEARCH.md)
- [AHB_CACHE_REGISTER_MAP.md](AHB_CACHE_REGISTER_MAP.md)
- [MPU_REGISTER_MAP.md](MPU_REGISTER_MAP.md)
- [KERNEL_XIP_RESEARCH.md](KERNEL_XIP_RESEARCH.md)
- [APPLICATION_XIP_RESEARCH.md](APPLICATION_XIP_RESEARCH.md)
- [SLOB_PTY_RESEARCH.md](SLOB_PTY_RESEARCH.md)
