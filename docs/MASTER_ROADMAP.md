# LavOS and LavEmu master roadmap

Updated: 2026-12-26

This roadmap integrates the existing LavOS phases with emulator-first work.
It preserves hardware evidence as a separate validation axis: emulator or host
success never upgrades a physical-hardware result.

## Inserted developer tooling milestone

LavFlash/LavBoot, boot profiling, framebuffer and the integrated development
kernel are an infrastructure milestone inserted ahead of resuming the
physical Stage 1 queue. It does not renumber or replace Phases 01–13. Stage 1
is paused at LED-001 while this milestone is developed. Its implementation
and validation status is tracked in
[`DEVELOPER_TOOLING_MILESTONE.md`](DEVELOPER_TOOLING_MILESTONE.md); physical
LED validation remains queued and is not implied by the host tooling work.

## Current repository baseline

- Linux 3.18.140, ARMv5TEJ/NOMMU, tracked patch series and persistent configs.
- Hardware-verified RAM entry, `start_kernel()`, IRQ/timer progression,
  scheduler, bFLT init, syscalls, USB EP0/EP1, generic gadget serial, and live
  Linux diagnostics. These reports remain tied to their historical session
  logs. BootROM communication resumed on December 26.
- Patch 0021 passed 110 automated fixed-pattern probes and eight varied
  responses at default queue depth. Concurrent traffic and cable recovery
  remain open. Stage 1 proceeds through LCD, keypad, memory, RTC, LED,
  extended USB and read-only SD in that order.
- Phase 6 MSDC, Phase 7 peripheral candidates, Phase 8 memory work, and Phase
  9 virtual/persistent boot preparation remain in the existing pending ledger.
- LavOS design language remains Modern Monochrome Brutalism at the
  firmware-reported 128×160 display. No GUI is started before the emulator
  foundation.
- The legacy reference is pinned at `630d5e3652751ba615e855f7d25c2177e86890c7`.
  Its firmware dump is private, includes device-unique NVRAM, and must not be
  copied into LavEmu artifacts or redistributed.

## Work sequence

| Stage | State | Exit evidence |
|---|---|---|
| Developer tooling insertion | `IN_PROGRESS` | LavFlash uses the audited RAM loader and bridge, records user-owned sessions, streams confirmed payload-byte progress, and timestamps console attachment/greeting. LavBoot printk, 128×160 RGB565 read/write fbdev, keypad, initcall trace and USB serial are in the audited integrated candidate. Eight LavFlash host tests and 111 LavEmu tests pass. The current bounded guest run has not yet established userspace; physical boot remains pending. Stage 1 stays paused at LED-001. |
| Repository and evidence audit | `HOST_VALIDATED` | HEAD, tags, configs, source pin, firmware artifact locations, tool availability and prior evidence recorded. |
| E01 hardware specification | `IN_PROGRESS` | Seed spec and source index exist. `tools/validate_hardware_spec.py` checks source-path existence, evidence labels, register widths/alignment, physical-region overlap, and configured-RAM containment; five positive/negative tests are in acceptance. Peripheral reports and stock disassembly still need systematic reconciliation. |
| E02 CPU and memory substrate | `HOST_VALIDATED` (limited slice) | Unicorn executes focused ARM and Thumb instructions; strict RAM/SYSRAM/NOR ranges, read-only erased NOR or caller-supplied XIP snapshots, actual ARM execution from the XIP window, and CP15 rejection pass host tests. ARM7EJ-S exception fidelity is still open. |
| E03 boot/loading | `EMULATOR_VALIDATED` (RAM-stage slice) | Actual built 556-byte SYSRAM stage validates the 977,520-byte package, completes its guest CRC/copy checks, branches to the raw Image, and reaches the start_kernel trace under LavEmu. Six artifact-dependent profiles now cover valid handoff plus bad remap, cache, header, source CRC, and post-copy destination CRC rejection. BootROM and NOR boot remain unimplemented. |
| E04 IRQ/timer/kernel | `EMULATOR_VALIDATED` (initial kernel/userspace execution) | Direct guest execution reaches `kernel_init_freeable()`, attempts `/init`, enters bFLT, and routes mount/open/write SVCs through the Linux vector. The last TTY write is pending without a virtual host; timing is accelerated and ARM926-backed. |
| E05 USB/interactive shell | `IN_PROGRESS` | Actual Linux guest passes five EP0 requests plus a `help` and three `txprobe` serial commands; all three 112-byte responses validate. The matched LavEmu EP1 control pair fails with a duplicate in the unguarded build and passes with patch 0021 under 64, 512, 2,048, and 65,536-instruction synthetic completion delays; physical USB timing and the physical defect remain unresolved. LXF1 now has a bounded C file-transaction state machine and exact metadata helpers, but no Linux target build, filesystem adapter, or USB file receiver. |
| E06 SD/storage | `EMULATOR_VALIDATED` (diagnostic slice) | The actual Linux diagnostic guest issues CMD0/CMD8/ACMD41/CMD2 through the narrow synthetic MSDC fixture; default R2 ordering fails closed and an explicitly synthetic ordering lets the guest reach its init-process attempt. The separate SD card fixture checks selected-state 512-byte CMD16 and the SDHC requirement to set HCS before readiness. Refreshed 22M guest regression passed both expected R2 boundaries with Linux ACMD41 `0x40300000`; result `build/out/lavemu-regression-msdc-hcs.json`, SHA-256 `7ccfdd37d47260a68e707ae07d02d4bd58973845dadb3b0aba48662c1873997e`, 415.98 host seconds. No guest block/FIFO path or physical card result exists. |
| E07 display/input/peripherals | `IN_PROGRESS` | Actual Linux guest execution covers a scripted complete keypad matrix, keypad LED class path, read-only RTC procfs path, and isolated LCD black-fill path against explicit synthetic fixtures. LavEmu exports guest RGB565 surface data to a native-size P6 image. Physical input, display, RTC and LED validation remain pending. |
| E08 fidelity/performance | `IN_PROGRESS` | Guest-visible RAM is capped, memory measurements exist, and inaccurate timing is labeled. LavVM's short-read cache corruption regression is fixed and host-validated. |
| E09 NOR/persistent boot | `IN_PROGRESS` | Host-only copy-on-write images and a manifest-driven virtual installer support disposable regular files, explicit geometry, erased-only placement, and verified readback. Install checks the manifest digest against the exact buffered payload before programming. Sidecar reopening recovers short final appends; caught partial record appends roll back, and failed rollback disables further writes until reopen. Injected source drift and mid-install failure are rejected; the partial virtual install is discarded and the base image stays unchanged. Complete corrupt records fail closed. Bounded `gfh_scan.py` inventories metadata-only FILE_INFO headers from the pinned dump; a separate historical 4 MiB map fixture is marked `reported`/`unknown` and the auditor rejects it in verified-evidence mode. Guest XIP can snapshot an exact-size base/overlay into a read-only window and execute actual ARM instructions. A direct SFI PIO fixture has explicit BROM/DA polling candidates; a short ARM-to-MMIO probe passes, but no Linux SFI integration or hardware uncertainty is resolved. No GFH loader, cold virtual boot, interrupted update simulation or recovery path exists. |
| E10 automated regression | `EMULATOR_VALIDATED` (initial slice) | The 108-test LavEmu suite passes, including initcall trace decoding and virtual NOR append/seek failure injection. Whole-project acceptance passed in 7.68 seconds; result `build/out/lavos-acceptance-overlay-preserve.json`, SHA-256 `f8de23ef8b64d240f55fde1173fbc679b2b5aeb1982336afa386b2b2969c679c`, `hardware_verified:false`. Virtual installer tests cover mid-install failure cleanup, source-payload digest validation, and preservation of a valid pre-existing overlay when apply is refused. Guest coverage includes keypad, LED, RTC, memory, LCD SIF, delayed EP1 IRQs, and matched no-PTY SLAB/SLOB serial profiles. The earlier SLOB image is localized to `pty_init` in the emulator profile; the reduced no-PTY guest reaches `/init`. Complete peripheral/fault coverage remains TODO; all results mark physical hardware false. |
| E11 stock firmware research | `IN_PROGRESS` | Existing pinned stock analyses remain primary. A new bounded Capstone tool reports ARM/Thumb PC-relative literal loads within a caller-selected mapping and has four synthetic fixture tests. It cross-checked the ST7735S init range for candidate literals `0xA0450000` and `0xA0450F80`; those are firmware literal findings, not proof of dereference or physical behavior. Function recovery, cross-peripheral xrefs, and systematic non-sensitive tracing remain open. |
| LavOS Phases 01–04 revalidation | `TODO` | Preserved kernel milestones boot in LavEmu with actual guest logs and regression coverage. |
| LavOS Phase 05 | `IN_PROGRESS` | Resolve serial queue candidate, build an ARM no-MMU/FLAT userspace toolchain, and complete target transfer integration; portable LXF1 BEGIN/DATA/COMMIT dispatch and transaction are tested in C, under sanitizers, and as actual ARMv4T guest instructions in LavEmu; raw TTY integration remains open. Toolchain candidate and remaining gates are recorded in `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md`. |
| LavOS Phase 05.6 transfer core | `IN_PROGRESS` (components validated separately) | LXF1 parser (7 C tests), BEGIN/COMMIT metadata codec (19 Python tests, including bounded two-pass file framing and ACK state/retry matching), bounded transaction core (11 C tests), six complete wire-dispatch/response tests, and a freestanding ARMv4T probe of BEGIN/DATA/COMMIT plus ACK/ERROR vectors pass. A POSIX temporary writer has three passing strict/sanitized tests for binary publication, no-overwrite and cleanup. The ARM probe uses LavEmu's ARM926 Unicorn backend; this does not validate target ARM7/NOMMU or USB. Response queueing, raw TTY integration, target libc build, executable validation and USB transfer remain unimplemented. |
| LavOS Phase 06 | `BLOCKED` at CMD0 | Physical CMD0 timed out after the clock update and FIFO clear. CMD2 and sector access require an earlier command completion. |
| LavOS Phase 07 | `IN_PROGRESS` | LCD-003 patch 0029 has physical visible PIO frame evidence. All 20 individual keypad mappings have expected Linux press/release codes; simultaneous physical 1+2 yielded codes 2+4 in repeated scans and remains unresolved. RTC and LED validation remain pending. See [LCD audit](LCD_EARLY_CONSOLE.md), [input audit](PHASE07_INPUT_AUDIT.md) and [test queue](PENDING_HARDWARE_TESTS.md). |
| LavOS Phase 08 | `IN_PROGRESS` | Matched no-PTY physical RAM images both ran: SLAB MemFree/Available 2,596/2,340 KiB; SLOB 2,628/2,360 KiB, with advancing GPT1/USB IRQ and uptime counters. This modest snapshot does not resolve PTY-enabled SLOB behavior or long-term stability. LavVM now rejects `O_APPEND` backing descriptors to protect block-offset writes; host regression and sanitizers pass. LavVM device integration, cache/XIP limits and budgets remain open. |
| LavOS Phase 09 | `IN_PROGRESS` | Virtual NOR/install/recovery and audited artifacts; no physical flash writes. |
| Phase 10 graphical OS | `TODO` | Only after a usable emulated kernel/userspace and display/input model; follow `docs/design/`. |
| Phase 11 apps and SDK | `IN_PROGRESS` | `docs/applications/PACKAGE_FORMAT.md` and `tools/lavos_app_package.py` define and test a deterministic bounded host package format. `docs/applications/BACKEND_RESEARCH.md` now records a source-backed but unselected shortlist (TinyExpr, minimp3, TJpgDec, BusyBox). No target installer, app SDK, target executable verification, selected application backend or guest app is implemented yet. |
| Physical validation campaign | `IN_PROGRESS` | Stage 1 physical testing takes priority. Phases 10 and 11 await owner authorization. |

## Emulator implementation gates

1. Treat the pinned firmware reports as an evidence index, not as blanket
   hardware truth. Reconcile source, disassembly and historical hardware logs.
2. Build the emulator around the real kernel Image and boot contract. Do not
   fake Linux output or inject userspace command responses.
3. Keep CPU, bus, interrupt and device models separable. Every unmodeled MMIO
   access must stop with an address, width, direction, PC and guest state.
4. Provide strict guest RAM bounds. Host memory is never guest RAM.
5. Keep direct-kernel boot distinct from the RAM stage and from virtual NOR
   boot in logs and test results.
6. Use independent protocol fixtures and negative tests; do not derive every
   expected result from the Linux driver under test.
7. Continue physical-test preparation, but do not attempt remote BootROM,
   physical NOR, physical SD, or charging/power experiments during emulator
   work.

## First implementation slice

`docs/emulation/ARCHITECTURE.md` records the interim technology decision and
fidelity gate. `docs/hardware/mt6261-spec.json` is the initial machine-readable
memory/register seed; the memory map loader consumes the same source. LavEmu's
headless package is in `emulator/lavemu/`; run
`PYTHONPATH=emulator python3 -m lavemu selftest`. It executes the actual Linux
Image through direct entry, bFLT syscalls and a scripted EP0 enumeration
sequence, SYSRAM stage, scripted EP1 transport and isolated peripheral fixtures. BootROM and accurate ARM7EJ-S behavior remain open. Build and
session artifacts remain under ignored `build/out/` paths.

## Campaign records

- Progress and build hashes: [AUTONOMOUS_PROGRESS.md](AUTONOMOUS_PROGRESS.md)
- Physical test queue: [PENDING_HARDWARE_TESTS.md](PENDING_HARDWARE_TESTS.md)
- Physical evidence log: [HARDWARE_BRINGUP_LOG.md](HARDWARE_BRINGUP_LOG.md)
- Hardware specification index: [hardware/INDEX.md](hardware/INDEX.md)
- Emulator design: [emulation/ARCHITECTURE.md](emulation/ARCHITECTURE.md)
