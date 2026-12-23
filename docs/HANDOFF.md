# Technical handoff — 2026-12-23

The Phase 1 audit is in [Hardware evidence](HARDWARE_EVIDENCE.md),
[Legacy integration](LEGACY_INTEGRATION.md), [CPU compatibility](CPU_COMPATIBILITY.md)
and [Memory feasibility](MEMORY_FEASIBILITY.md). The notes below capture
the original handoff and its historical assumptions.

## Scope and provenance

Reference: https://github.com/BlueTheBoss/re-mt6261 (master). Reviewed public README and MPU_RESEARCH.md on 2026-12-23; full checkout failed because the execution environment could not resolve GitHub. No source build or hardware test was performed. Commit hash not captured. All hardware results below are inherited reports, not independent verification. The owner has chosen a separate Linux project; the previous conversation proposed 2.6.33, with 2.6.12 as fallback, not a binding decision.

**Project update:** The owner initially selected Linux 2.6.33, then changed the
project baseline to Linux 3.18.140. The feasibility checks below remain
required; this selection does not establish that the kernel can boot on the
MT6261.

Evidence labels: HW = reported on-device result; RE = static reverse engineering; CODE = reported implementation, not necessarily functional; PLAN = proposal; OPEN = unresolved. Reconcile with pinned source and logs before use.

## Hardware baseline

| Item | Reported value | Evidence |
|---|---|---|
| SoC | MT6261; HW 6261:8000, SW CB01:0001, BROM 05 | README |
| CPU | ARM7EJ-S, ARMv5TEJ; existing compiler target armv5te | README; verify CPU details |
| Clock | 26 MHz crystal; PLL up to approximately 260 MHz | README; actual operating frequency open |
| PSRAM | 4 MiB mapped at zero with EMI_REMAP=3 | README |
| SYSRAM | 0x70000000–0x7000B000, 44 KiB address span; README also says 52 KB ceiling, reconcile discrepancy | OPEN |
| NOR | 4 MiB, JEDEC EF7016, XIP base 0x10000000 | HW |
| Display | 128×160 RGB565; ST7735S / GC9106 variants | README |
| USB boot ID | 0E8D:0003 | README |
| Board tag | LAVA61M_2432_11C_HW | README |

Do not assume all 4 MiB PSRAM is usable by Linux. Reserve boot data, vectors, stacks, DMA and any modem/DSP regions after auditing the map. No conventional MMU or FPU is assumed. Verify architecture-specific operations instead of importing ARM9/ARMv7 code blindly.

## Boot and storage constraints

Existing RAM test image is around 10 KiB at 0x70008800. It is not a Linux-sized loader. Investigate whether a small first stage can initialize PSRAM and transfer a larger image without NOR writes. Existing XIP firmware uses a GFH container; custom slot reported as flash offsets 0x00A000–0x1FC000. Settings pool 0x1FC000–0x200000. Preserve stock boot area below 0x00A000, all upper locked flash and calibration/FTL/NVRAM (reported 0x2B5000–0x300000). README also mentions older larger linker limits; do not treat those as safe writable capacity. Preserve verified backups privately. Do not bundle dumps or extracted proprietary firmware in the new repo.

Existing startup handles ARM exception modes, separate stacks, power hold and watchdog. Audit boot/start.S, ram.ld, flash.ld and GFH tooling. Establish actual entry mode, register state, vector mapping, interrupt masking, alignment and relocation requirements. USB debug is proven in old firmware; physical UART availability is NOT established by this review. Early diagnostics may need a different transport or a RAM log buffer.

## Cache and protection

Source: https://github.com/BlueTheBoss/re-mt6261/blob/master/MPU_RESEARCH.md

Static analysis identifies SoC-level AHB cache and MPU controllers at 0xA0530000 and 0xA0540000. Stock initialization configures a 4 MiB bank-zero cache window. Existing custom startup reportedly disables these controllers. The report finds no stock CP15 MPU setup; this does not establish every CPU instruction's behavior. Region attribute encoding and runtime region use remain unresolved. Do not assume a standard ARM CP15 cache implementation or virtual memory. Keep the proven initial cache policy until reviewed; verify DMA coherency and instruction visibility before enabling cache. Avoid live writes to these controller ranges during generic probes.

## Peripheral inventory

| Subsystem | Inherited status | Linux implications |
|---|---|---|
| IRQ / timer | Existing IRQ handling and GPT4 timebase; scheduler works in old firmware | Audit controller acknowledgement, timer frequency and wraparound |
| USB | CDC/bulk debug working; endpoint edge cases fixed | Reference controller driver; Linux gadget integration later |
| LCD / keypad | Existing UI and panel support | Framebuffer/input after shell |
| SD | PIO and aligned DMA reads reported working; owner confirms writes | Start read-only; later MMC host integration |
| NOR | Settings persistence reported working below lock boundary | Defer MTD writes; XIP fetch conflicts during programming |
| RTC / PMU | Cold battery boot and power hold reported working | Preserve initialization and watchdog behavior |
| Audio | Beeps work; PCM DSP remains stuck at INIT | Do not claim music playback |
| FM | Tuning/RSSI hardware verified Dec 23; audio route unresolved | Later tuner driver |
| Bluetooth | Patch loading attempted; no ACK/RX | Unresolved |
| Camera | I2C transfer completion observed; sensor identification unresolved | Unresolved |
| GSM/SIM | No working SIM, radio transport, calls or SMS | Out of initial scope |
| GPRS | Stock task census suggests packet data stack not instantiated | Do not assume cellular internet |
| Vibrator | Reported physically absent | No driver priority |

## Source audit queue

Clone https://github.com/BlueTheBoss/re-mt6261 and record `git rev-parse HEAD`. Keep it outside the new kernel tree or as a pinned reference. Read these reported paths; verify names against checkout:

- README.md, CHANGELOG.md, MPU_RESEARCH.md
- docs/HARDWARE_NOTES.md, docs/STOCK_RE.md, docs/HW_PROBES.md, docs/BUILD_AND_FLASH.md, docs/SCHEDULER.md, docs/DESIGN.md, docs/reports/INDEX.md and linked reports
- firmware/boot/{start.S,ram.ld,flash.ld,mk_gfh.py}
- firmware/hal/mt6261.h and IRQ, timer, SD, LCD, USB, PMU implementations
- firmware/kernel/{port.c,port_arm.S,mem.S} and firmware/main.c
- firmware/Makefile, firmware/tools/, lava_dbg.py, lava_flasher.py, serial_mon.py, mediatek_flash/

Build an evidence ledger: claim, status, commit, file:line, log/probe, dependencies, unresolved questions. Extract register widths, clock gates, reset order, timeouts, IRQ numbers and memory reservations directly from source. Compare documentation against current implementation and flag contradictions. Do not treat the old UI or FreeRTOS scheduler as Linux kernel code.

## Kernel selection (PLAN)

Use upstream stable v3.18.140 as the selected baseline: https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tag/?h=v3.18.140 . Compare v2.6.33, v2.6.24, v2.6.12 and later legacy NOMMU options where that helps assess ARM7EJ-S compatibility. AT91X40 is a useful ARM7TDMI reference, not a compatible MT6261 board. Inspect arch/arm/mm, arch/arm/kernel, arch/arm/mach-at91, mm/nommu.c and fs/binfmt_flat.c. Verify Kconfig CPU selection and assembly instruction compatibility. A CPU port may be needed even if NOMMU is supported. Do not assume XIP support combines with this CPU/configuration without testing. Old kernels are unsupported and unsuitable for exposed network services without security work.

Use a pinned toolchain appropriate for the chosen kernel; the old firmware's arm-none-eabi GCC is a reference, not necessarily the correct Linux userspace compiler. Investigate uClibc and BFLT/elf2flt for NOMMU userspace. Start with a tiny static init before BusyBox. Record compiler versions, configuration, ELF sections, relocations, image size and reproducible build commands.

## Milestones and gates (PLAN)

1. Pin old source and upstream kernel; complete hardware evidence ledger and memory map.
2. Build a minimal ARM NOMMU configuration on host; inspect disassembly and section sizes. Reject unsupported instructions and overlapping regions.
3. Establish a reversible RAM loader and diagnostic channel. No persistent flash changes. Verify image placement and entry contract before execution.
4. Demonstrate entry, exception handling and early kernel diagnostics; retain raw logs.
5. Bring up memory allocator, IRQ and timer; demonstrate scheduler progress and stable watchdog/power behavior.
6. Execute a minimal init and then a BusyBox shell if memory permits.
7. Add read-only SD, then framebuffer and keypad. Add other drivers individually after regression tests.
8. Only after stable userspace, consider installable apps and a lightweight graphical shell.

## Memory and performance budget

4 MiB PSRAM is the reported physical capacity, not a measured Linux budget. At 128×160 RGB565, a full framebuffer is 40 KiB; two are 80 KiB. Measure kernel text/data/BSS, decompression peak, allocator metadata, reserved regions, stacks, DMA buffers and userspace separately. Compare RAM-resident versus XIP configurations if supported. Conventional swap cannot solve NOMMU memory constraints. Avoid assuming earlier illustrative 1–2 MiB kernel budgets are achieved. Use map files, size output and runtime memory reports. A successful boot without enough memory for init is not a usable system.

## Definition of success

Initial deliverable: a reproducible Linux build, a documented boot method and real hardware diagnostic evidence. Full initial port: stable timer/IRQ, allocator and first userspace process, with measured memory headroom. GUI, cellular, multimedia and package management are future goals, not prerequisites or promises. Preserve the existing BareOS project unchanged.
