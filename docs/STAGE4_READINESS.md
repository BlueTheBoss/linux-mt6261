# LavOS — Stage 4 Readiness & Architecture Handoff

Date: 2026-12-27  
Repository: `linux-mt6261` (`main`)  
Status: **HANDOFF DOCUMENT — Stage 4 / LVGL / GUI implementation has NOT started.**

> Every graphical interface, UX, iconography, typography and application decision in Stage 4 must follow [DESIGN_LANGUAGE.md](design/DESIGN_LANGUAGE.md) and [SVG references](design/README.md) (Modern Monochrome Brutalist identity).

---

## 1. Three Separate Readiness Distinctions

| Question | Answer | Notes |
|---|---|---|
| Is Stage 4 **technically possible**? | **Yes** | Persistent battery boot, USB serial/LXF1, LCD/fb0, keypad, LED, native uClibc-ng/bFLT all physically verified. |
| Is the **recommended Stage 4 baseline** ready? | **Almost** | Burst PIO + rectangular `ioctl` (`patches/0044`, `0046`) and Kernel XIP (`53932523…`, **`+1,408 KiB` `MemTotal`**) are implemented & emulator-validated; supervised physical acceptance of XIP & `lavfb_bench.bflt` remains pending. |
| Is the **entire optimization campaign** physically accepted? | **No** | Physical XIP, physical AHB cache, physical `lavfb_bench.bflt`, and disposable-card SD writes (`OPT-01`) remain `HARDWARE_PENDING` / `DEFERRED`. |

---

## 2. Physically Verified Hardware & Kernel Baseline

- **SoC / CPU:** MediaTek MT6261, ARM7EJ-S (ARMv5TEJ, cacheless, no CP15 MMU).
- **Kernel:** Linux `3.18.140` NOMMU (`arm-none-eabi-gcc 16.2.0` + `binutils 2.47`).
- **Persistent boot (`Gate I`):** **`HARDWARE_VERIFIED`** — `lavos-gfh-0x00a000.bin` (`48debaf` / `206fadbc…`, `RTC_BBPU=0x430C` power latch) installed in `0x00A000..0x1FC000` with verified private backup `50878839…` outside Git.
- **USB & `LXF1` (`Gate B`, `CL-02`, `CL-03`):** **`HARDWARE_VERIFIED`** — `g_serial` (`0525:a4a6`), hardened reset/reconnect (`patches/0041`), `LXF1` `300 B` (`5/5` ACKs, `2,953.6 B/s`, embedded `0x00`s, corrupt rejection).
- **Visible Qt frontend (`Gate F`, `S2-05`):** **`EMULATOR_VALIDATED`** — **16/16 checks PASS on Wayland** (`36,906,003` insts, `55.039 s`).
- **Display:** `128×160` RGB565 PIO LCD + `/dev/fb0` physically verified; burst PIO (`patches/0044`) + rectangular dirty-region `MT6261_FB_IOCTL_FLUSH_RECT` (`patches/0046`) + cross-compiled `lavfb_bench.bflt` (`18,268 B`) implemented and emulator-tested (`14/14`), awaiting physical benchmark.
- **Input / LED:** 20 individual keypad keys physically verified (`1+2` rollover open); keypad LED class physically verified.
- **SD / MMC:** Physical read-only SDHC verified (`CMD0`–`CMD13`, 11× `CMD17`). Opt-in physical-capable `CONFIG_MMC_MT6261_PHYS_RW` (`patches/0045`, `default n`) compiled cleanly; physical write test awaits approved disposable card.
- **Audio:** Independently owned by Astra (`/home/armevox/linux-mt6261-audio`, `feat/audio-dsp`). Do not modify or merge without coordination.

---

## 3. Optimization Workstream Snapshot

- **OPT-01 (`S3-13`):** `patches/0045` (`CONFIG_MMC_MT6261_PHYS_RW`, `default n`) compiled cleanly; physical test awaits disposable card.
- **OPT-02 / OPT-03 (`S3-19`):** `patches/0047` (`CONFIG_MT6261_AHB_CACHE_MPU`, `default n`) + `AhbCacheMpuModel` / `AhbMpuMmioDevice` (`Config C` RAM-copy+cache building/booting in LavEmu).
- **OPT-04 (`S3-20`):** Persistent GFH XIP (`53932523…`) emulator-validated (`MemTotal=3,808 KiB`, `MemFree=3,012 KiB`, `6/6` virtual recovery matrix). Physical XIP deployment awaits supervised test.
- **OPT-05 (`S3-21`):** `SOURCE_SUPPORTED` — `438,272 B` 4 KiB-aligned NOR headroom budgeted (`APPLICATION_XIP_NOR_BUDGET.md`); linear NOR ROMFS MTD window not yet wired.
- **OPT-06 (`S3-15`):** `BLOCKED` — `SLAB` retained as canonical baseline (XIP saves `1,408 KiB` vs SLOB's `+20 KiB` no-PTY).
- **OPT-07 (`OPT-I`):** `patches/0044` (burst PIO + dirty-row) + `patches/0046` (rectangular `MT6261_FB_IOCTL_FLUSH_RECT`) + `lavfb_bench.bflt` (`18,268 B`) ready for physical RAM-boot benchmark.
