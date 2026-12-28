# LavOS — Stage 3E: System Memory Budget, Optimization & Hardware Status

Date: 2026-12-26
Branch: `main`

## 1. System-Wide Memory Budget (4 MiB PSRAM = `4,096 KiB`)

| Region / Component | Measured Size | Source / Evidence Level |
|---|---:|---|
| Physical PSRAM | `4,096 KiB` | `docs/HANDOFF.md` (`DRAM_SIZE=0x003fb000` = `4,076 KiB`) |
| `mt6261-usb-dev-led` `Image` | `1,342,816 B` (`1,311 KiB`) | `HARDWARE_VERIFIED` (`5dbaa08b…`) |
| `mt6261-usb-dev-sd-native` `Image` | `1,575,232 B` (`1,538 KiB`) | `HARDWARE_VERIFIED` (`8bb9e8ed…`) / `HARDWARE_PENDING` (`07dce19c…`) |
| `mt6261-usb-dev-sd-romfs` `Image` | `1,583,456 B` (`1,546 KiB`) | `EMULATOR_VALIDATED` (`+8.0 KiB` vs SD-native) |
| `mt6261-usb-dev-sd-romfs` linked `text`/`data`/`bss` | `1,491,620` / `81,540` / `90,904` B | `1,664,064 B` (`1,625 KiB`) |
| Kernel `Slab` (SD-native, LavEmu) | `540 KiB` | `EMULATOR_VALIDATED` (`+76 KiB` vs LED) |
| Kernel `KernelStack` (SD-native, LavEmu) | `144 KiB` | `EMULATOR_VALIDATED` (`+24 KiB` vs LED) |
| `MemTotal` (ROMFS probe, LavEmu) | `2,400 KiB` | `EMULATOR_VALIDATED` |
| `MemFree` before ROMFS mount | `1,708 KiB` | `EMULATOR_VALIDATED` |
| `MemAvailable` before ROMFS mount | `1,492 KiB` | `EMULATOR_VALIDATED` |
| ROMFS mount delta (`MemFree` / `MemAvailable`) | `-8 KiB` / `-8 KiB` (`+4 KiB` reclaimed on umount) | `EMULATOR_VALIDATED` |
| `lavinit.bflt` (PID 1) | `10,528 B` file (`~18.7 KiB` est. RAM w/ 8 KiB stack) | `HOST_VALIDATED` (`audit_bflt.py`) |
| `lavsh.bflt` (native shell) | `14,500 B` file (`~22.7 KiB` est. RAM w/ 8 KiB stack) | `HOST_VALIDATED` (`audit_bflt.py`) |
| `lavvm_demo.bflt` (target LavVM) | `13,888 B` file (`21,948 B` est. RAM w/ 8 KiB stack) | `HOST_VALIDATED` (`audit_bflt.py`) |
| `test_lavxfer_target.bflt` (LXF1) | `26,612 B` file (`~34.8 KiB` est. RAM w/ 8 KiB stack) | `HOST_VALIDATED` (`audit_bflt.py`) |
| RGB565 128×160 framebuffer (1× / 2×) | `40 KiB` / `80 KiB` | `docs/HANDOFF.md` |
| Historical GUI headroom estimate / GUI v5 observed | Estimate: `~1.35–1.40 MiB`; v5 reported `1,136 KiB MemAvailable` | One physical v5 checkpoint; not a general profile |

> **Important:** `Image` size is not equal to runtime memory consumption. Always evaluate `MemAvailable`, `Slab`, `KernelStack`, and contiguous allocation headroom under `NOMMU`.

## 2. Kernel Optimization & Allocator Comparison

- **SLAB vs SLOB (matched no-PTY physical baseline, preserved)**:
  - SLAB no-PTY: `MemFree 2,596 KiB`, `MemAvailable 2,340 KiB`.
  - SLOB no-PTY: `MemFree 2,628 KiB`, `MemAvailable 2,360 KiB` (`+20 KiB` available).
  - Later guest evidence: the matched four-way SLAB/SLOB × PTY/no-PTY LavEmu campaign completed, including PTY-enabled SLOB. This does not establish physical stability.
  - **Decision**: Retain **`CONFIG_SLAB=y`** as the canonical allocator until supervised physical SLOB stability and recovery checks pass. The no-PTY physical snapshot showed a modest `+20 KiB` `MemAvailable` gain; guest PTY memory differences are not physical product evidence.
- **Filesystem optimization (Stage 3A)**:
  - Selected **ROMFS** (`+8.0 KiB` Image) over SquashFS (`+16.0 KiB` + zlib RAM), ext2 (`+40.0 KiB`), and VFAT (`+56.3 KiB`).
- **Diagnostic pulse loops**: Remain disabled (`# CONFIG_MT6261_DIAG_PULSES is not set`) in all routine development configs.
- **Legacy BSD PTYs**: Remain disabled (`# CONFIG_LEGACY_PTYS is not set`); UNIX98 PTYs retained where configured.

## 3. LavVM Target Integration

- `userspace/lavvm/lavvm.c` cross-compiles cleanly with `lavos-cc` (non-PIC `uClibc-ng 1.0.50`, ARMv5TEJ soft-float NOMMU) with **zero source changes**.
- Target binary `build/out/lavvm_demo.bflt`: `13,888 B`, `68` relocations, `8,192 B` stack, `21,948 B` est. RAM, `audit_bflt.py` PASS.
- Exercises a `16 KiB` backing file over a `1 KiB` RAM cache (`4 × 256 B` blocks) with forced eviction, writeback, `lavvm_sync()`, and exact readback.
- LavVM is **explicit storage-backed buffering**, not transparent swap (`CONFIG_SWAP` remains unsupported on NOMMU).

## 4. Hardware Research Conclusions (No Speculative Physical Writes)

| Subsystem | Status | Conclusion |
|---|---|---|
| **External AHB cache (`0xA0530000`) & MPU (`0xA0540000`)** | `BLOCKED` (disabled) | Maintenance/coherency contract with DMA/peripherals unresolved (`docs/CACHE_FEASIBILITY.md`). Keep disabled. |
| **Execute-in-place (XIP)** | `DEFERRED` | `docs/XIP_FEASIBILITY.md` + host/virtual NOR XIP window tested. Raw RAM-linked `Image` cannot run directly from NOR; kernel XIP requires separate linker/relocation work. |
| **RTC calendar** | `BLOCKED` (read-only) | Seconds advance physically; month field reads `0` (`rtc-001-invalid-month`). Read masks match pinned legacy source. Keep `HCTOSYS`/`SYSTOHC` disabled until calendar-write semantics are authorized. |
| **Keypad `1+2` rollover** | `BLOCKED` (documented) | All 20 individual keys verified physically; simultaneous `1+2` reports codes `2+4`. Matrix/scan limitation preserved; no speculative keymap change. |
| **LCD / LavBoot** | `HARDWARE_VERIFIED` | Works physically and in LavEmu; cosmetic line-wrapping polish remains non-blocking backlog for Stage 4. |
| **Battery / charging / audio** | `DEFERRED` | No voltage/charging/thermal writes authorized. Audio PCM DSP remains unresolved per `docs/HANDOFF.md`; no audio support claimed. |
