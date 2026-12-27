# LavOS — Optimization Campaign Acceptance & Canonical Selection

Date: 2026-12-27  
Repository: `linux-mt6261` (`main`)

## Gate Summary (`OPT-A`–`OPT-J`)

| Gate | Scope | Status | Evidence |
|---|---|---|---|
| **OPT-A** | Physical writable SD (`OPT-01` / `S3-13`) | `EMULATOR_VALIDATED` / physical `DEFERRED` | `patches/0040`, `EXT2-RW-3D: PASS`; physical requires disposable card. See [SD_WRITE_CANDIDATE_SPEC.md](SD_WRITE_CANDIDATE_SPEC.md). |
| **OPT-B** | External AHB cache (`OPT-02` / `S3-19`) | `EMULATOR_VALIDATED` / physical `HARDWARE_PENDING` | `emulator/lavemu/cache.py` + `test_cache_mpu.py` (`5/5`) + [config-c-d-cache-mpu-arm-probe.json](../evidence/optimization/config-c-d-cache-mpu-arm-probe.json). |
| **OPT-C** | Static AHB MPU (`OPT-03` / `S3-19`) | `EMULATOR_VALIDATED` / physical `HARDWARE_PENDING` | `AhbMpuMmioDevice` (`0xA0540000`), 16 static regions, overlap detection, ARM MMIO probe pass. |
| **OPT-D** | Persistent kernel XIP (`OPT-04` / `S3-20`) | `EMULATOR_VALIDATED` / physical `HARDWARE_PENDING` | `53932523…`, `MemTotal=3,808 KiB` (`+1,408 KiB`), `MemFree=3,012 KiB` (`+1,352 KiB`), `6/6` [opt04-xip-recovery-matrix.json](../evidence/optimization/opt04-xip-recovery-matrix.json). |
| **OPT-E** | Native application XIP (`OPT-05` / `S3-21`) | `SOURCE_SUPPORTED` | `fs/binfmt_flat.c:542`, [APPLICATION_XIP_NOR_BUDGET.md](APPLICATION_XIP_NOR_BUDGET.md) (`438,272` B aligned headroom). |
| **OPT-F** | PTY-enabled SLOB (`OPT-06` / `S3-15`) | `BLOCKED` | Config diff verified; saves only `+20 KiB` vs SLAB. **SLAB retained.** |
| **OPT-G** | Integrated regression | `HOST_VALIDATED` / `EMULATOR_VALIDATED` | `test_cache_mpu`, `test_lcd`, `test_persistent_boot`, `test_nor`, `test_sfi`, `test_usb`, `test_frontend`, `test_generate_readme` pass. |
| **OPT-H** | Evidence & repo integrity | `HOST_VALIDATED` | No private backups committed; protected NOR bounds untouched. |
| **OPT-I** | LCD rendering performance (`OPT-07`) | `EMULATOR_VALIDATED` / physical `HARDWARE_PENDING` | `patches/0044` (`91d7f09`), `test_lcd.py` (`14/14`), `lavfb_bench.c` ready. |
| **OPT-J** | Roadmap & README synchronization | `HOST_VALIDATED` | `tools/docs/generate_readme.py --check` + `test_generate_readme.py` (`3/3`), 3 deterministic SVGs. |

## Canonical Configuration Selection

| Decision | Selected | Rationale |
|---|---|---|
| Memory allocator | **`SLAB`** | Verified stable with UNIX98 PTYs; SLOB only saves `+20 KiB` no-PTY and stalls at `pty_init()`. |
| Kernel placement (current physical) | **RAM-copy (`48debaf` / `206fadbc…`)** | Preserved untouched until user performs supervised physical XIP test (`53932523…`). |
| Kernel placement (next candidate) | **Persistent XIP (`Config B`, `53932523…`)** | Frees `+1,408 KiB` `MemTotal` / `+1,352 KiB` `MemFree`, `6/6` virtual recovery scenarios pass. |
| Display path | **Burst PIO (`patches/0044`)** | Removes `163,840` extra MMIO ops/frame and `160` redundant windows/frame without DMA stall risk. |
| Physical SD | **Read-only default** | Physical `CMD24` awaits separately approved disposable test card. |
| App XIP | **RAM-loaded (`FLAT_FLAG_RAM`) default** | Hybrid NOR placement documented (`438 KiB` aligned headroom); requires linear NOR ROMFS window. |

## Final Tag Eligibility
- **Physical closure tags (`lavos-stage0-3-final`, `lavos-optimization-final`):** **NOT YET CREATED** because physical acceptance of XIP (`OPT-04`), burst PIO LCD benchmark (`OPT-07`), and disposable-card SD writes (`OPT-01`) remain `HARDWARE_PENDING` / `DEFERRED`.
- **Stage 4 readiness:** **Ready for design/scoping once the user reviews the optional physical XIP + LCD tests.** No Stage 4/LVGL code has been started.
