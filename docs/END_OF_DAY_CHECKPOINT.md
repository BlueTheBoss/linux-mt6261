# LavOS End-of-Day Checkpoint (2026-12-28)

- **Canonical workspace**: `/home/armevox/linux-mt6261`
- **Active branch**: `main` (tracking `origin/main`)
- **Consolidated commits**: Codex recovery (`306dd65`), Stage 4–5 GUI (`2016c68`), hardware v5/v6 fixes (`9d683af`), `gui_run_init.c` (`d8ad63e`)
- **Preserved archival tags**: `archive/codex-takeover-306dd65`, `archive/stage4-gui-9d683af`, `archive/audio-dsp-721c35a` (unmerged audio DSP research), `lavos-first-physical-gui`

## Major Accomplishment Today

**First persistent graphical LavOS (`LavShell`, LVGL 8.3.11, 10 built-in apps) displayed on physical Lava A3 hardware (MT6261, ARM7EJ-S, NOMMU, 4 MiB PSRAM)** — booting cold from NOR without host RAM injection!

## Physical Lava A3 Bring-Up Sequence

| Build | Result | Notes |
|---|---|---|
| **GUI v1** | Booted Linux + LCD console + USB enum; `lavshell` failed | No `/bin/lavsh` USB recovery console yet |
| **GUI v2** | Same | Diagnostic lines scrolled off 160 px LCD; `grep` prefix bug skipped `/bin/lavsh` |
| **GUI v3** | **`/dev/fb0` OK, `/dev/input/event0` OK, USB `lavsh` LIVE** | `FB=1(e0) KPD=1 RC=-1`, `MEM=1220/2912K`; `exec /bin/lavshell` → `exec signal=11` |
| **GUI v4** | `exec signal=11` (32 KiB stack, no breadcrumbs printed) | **Worked in LavEmu** (`21:29 FRI 05 FEB`), pointing to physical-only difference |
| **GUI v5** | **FIRST PHYSICALLY WORKING GUI!** | `-DLAVOS_COMPACT_FONTS`, `LV_MEM_SIZE=24576`, `DRAW_BUF_ROWS=10`, `STACK_SIZE=16384` (`248,516` B est RAM, under `256 KiB`). Slow keypad input & abnormally fast clock progression (`20 MAR` → `13 NOV` in seconds). SHA-256 `edfb28471f7a6ce06b01da9f8283f37a907b46e43440c2f109e5e78bb942dea9` |
| **GUI v6** | Built & staged (`HARDWARE_PENDING`) | Added redraw throttle (`tick_loops >= 200`, redraw Home/Lock only on minute/day change), removed breadcrumbs. SHA-256 `d706022bd094cd1ebd2360ddce939a946e2ea6cf5fbb802e680060ca2b6c1613` |

## Confirmed Physical Measurements

- `MemTotal`: `2,912 kB` | `MemFree`: `1,268 kB` (`1,220 kB` post-GUI) | `MemAvailable`: `1,136 kB` | `Slab`: `1,080 kB` (`SReclaimable`: `236 kB`, `SUnreclaim`: `844 kB`) | `KernelStack`: `112 kB` | `Cached`: `376 kB`
- Physical hardware state at end of day: **unknown** (whether v5 or v6 is currently flashed was not confirmed after v6 was built).

## Honest Unresolved Findings

- **Suspected root cause of v1–v4 `SIGSEGV`**: NOMMU buddy-allocator fragmentation failing to satisfy a `512 KiB` (order-7) contiguous block for the `390 KiB` `lavshell.bflt`; shrinking to `242.7 KiB` (order-6) resolved it immediately. Direct `/proc/buddyinfo` proof remains pending.
- **Abnormal clock progression**: `20 MAR` → `13 NOV` in seconds physically observed; exact hardware `mt6261-gpt4` / RTC clocksource root cause remains unverified.
- **v6 responsiveness**: Pending physical confirmation.
- **GUI kernel**: Currently packaged v5/v6 kernel was not rebuilt yet from the complete unified `configs/mt6261_lavos_gui_dev_defconfig` (patches `0050–0052`).

## Next Session Priorities

1. Clean unified kernel rebuild from `configs/mt6261_lavos_gui_dev_defconfig` (patches `0001–0052`, decoupled framebuffer + burst PIO).
2. Investigate and calibrate physical `mt6261-gpt4` clocksource and clockevent timing against real elapsed host time.
3. Validate GUI v6 keypad responsiveness on the Lava A3.
4. Measure physical LCD full-frame and partial-update latency.
5. Integrate and validate graphical PTY Terminal.
6. Further reduce native GUI memory (clock glyph subsetting, `LavShell` XIP clearing the 11 `libgcc` unwind relocs).
7. Resume remaining Stage 0–5 closure requirements and later audio DSP (`archive/audio-dsp-721c35a`).
# Superseded baseline note — 2026-12-29

The GUI kernel build status below was current when this checkpoint was written.
PE-01 later rebuilt Linux from the pinned source and all 52 patches, audited
the unified GUI-profile Image, and ran that exact Image in LavEmu with the
retained v6 shell. See [`evidence/product/pe01-integrated-lavemu.json`](evidence/product/pe01-integrated-lavemu.json).
The source-built current LavShell and physical acceptance remain open.

## PE-03 allocation-source audit — 2026-12-29

The retained v6 bFLT (199,980 bytes) has a source-derived minimum NOMMU
full-copy request of 248,512 bytes, page-aligned to 249,856 bytes (order 6).
Linux 3.18 adds argv/env strings, pointer arrays, and alignment reserve to the
header stack size at exec time. This candidate crosses to order 7 only when
that additional stack overhead exceeds 13,632 bytes. Exact v1-v4 binaries were
not present in the current output, and no physical allocation-stage trace was
collected; the earlier fragmentation explanation remains a hypothesis. The
separately measured LavEmu buddy snapshot does not establish physical allocator
state. See `evidence/product/pe03-bflt-mapping-audit.json`.

The new LavTest v4 guest also attempted an anonymous 512 KiB mapping and got
`ENOMEM`, then mapped/touched/unmapped 256 KiB successfully in two matching
LavEmu runs. The v5 follow-up expanded meminfo capture and repeated the probe
twice in one guest boot. Linux 3.18 source explains the change: ramfs marks
rootfs inode mappings unevictable, and reclaim transfers cached ramfs pages
from the regular file LRU. `Cached` remains stable while `MemAvailable`
decreases and `Unevictable` increases. This is not evidence of a leaked
anonymous mapping. The HWA rootfs is a virtual ramfs profile, so physical
memory and the GUI v1-v4 failure stage remain unverified. Evidence:
`evidence/product/pe03-memory-accounting-lavemu.json`.
