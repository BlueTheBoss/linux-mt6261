# LavOS — Optimization Campaign Progress Summary

Date: 2026-12-27  
Starting HEAD: `91d7f09` (`main`)

## Completed in Closure Pass
1. **`OPT-07` LCD regression & benchmark tooling:** Expanded `emulator/tests/test_lcd.py` to **14/14 PASS** (full-screen burst, partial dirty-row, arbitrary rectangular sub-window, RGB565 ordering, repeated updates). Added native `tools/mt6261/userspace/lavfb_bench.c` (clean `-O2 -Wall -Wextra` build & host smoke test).
2. **`OPT-04` Persistent GFH XIP recovery matrix:** Generated `docs/evidence/optimization/opt04-xip-recovery-matrix.json` — **6/6 PASS** (valid install, corrupt header, truncated 64 KiB, bad entry word, RAM fallback restore, blank NOR BootROM USB recovery) plus bounds/headroom audit (`442,180 B`).
3. **`OPT-02` / `OPT-03` AHB cache & static MPU integration:** Added `AhbMpuMmioDevice` (`0xA0540000`), `reg_read()`, `check_overlap()`, optional `BootMemorySetup(cache_model=...)` forwarding, and `ArmCpu(cache_model=...)`. Verified with `test_cache_mpu.py` (`5/5 PASS`) and real ARM MMIO probe `docs/evidence/optimization/config-c-d-cache-mpu-arm-probe.json` (`15` insts, `NOR` cacheable, `PSRAM` uncached, `overlaps=[]`).
4. **`OPT-05` App XIP NOR budget:** Documented exact 4 MiB NOR allocation and hybrid NOR+SD placement in `docs/optimization/APPLICATION_XIP_NOR_BUDGET.md` (`438,272 B` 4 KiB-aligned headroom).
5. **`OPT-01` SD write spec:** Documented physical `CMD24` prerequisites (`250 ms` `SDCBUSY`, `100 ms` resp timeout) and recommended Stage 4/5 storage layout in `docs/optimization/SD_WRITE_CANDIDATE_SPEC.md`.
6. **`OPT-06` SLOB PTY characterization:** Verified exact config diff (`UNIX98_PTYS`, `LEGACY_PTYS`, `MT6261_INITCALL_TRACE` only); retained `SLAB` as canonical baseline.
7. **`OPT-J` Roadmap & README automation:** Created `docs/roadmap/PROGRESS_POLICY.md`, `tools/docs/generate_readme.py`, `tools/docs/test_generate_readme.py` (`3/3 PASS`), 3 deterministic SVGs in `docs/assets/progress/`, and overhauled `README.md`.

## Current-source application-XIP follow-up

A standalone-shell BusyBox 1.36.1 GOTPIC build (217,760 B; 213,448 B text;
32 KiB private block per execution) was packaged into a disposable 4 MiB NOR
fixture. An actual Linux LavEmu guest passed two Hush `echo | grep` pipelines.
The shell and four applet processes mapped the same executable text from
`0x10191140`; every `APP-XIP` mapping passed, and writes to the NOR ROMFS were
rejected. This extends the prior `true`-only BusyBox XIP proof. Evidence:
`docs/evidence/optimization/busybox-gotpic-hush-pipeline-guest.json`.
Physical ARM7EJ-S, recovery, product-rootfs applet discovery, full BusyBox
applet coverage, and physical memory savings remain pending.
