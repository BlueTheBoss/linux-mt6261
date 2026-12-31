# LavOS and LavEmu master roadmap

Updated: 2026-12-30

This roadmap integrates the existing LavOS phases with emulator-first work.
It preserves hardware evidence as a separate validation axis: emulator or host
success never upgrades a physical-hardware result. The detailed E01–E11 notes
below preserve their dated development history; the current product rollup is
maintained separately in [`product/PRODUCT_ENGINEERING_PLAN.md`](product/PRODUCT_ENGINEERING_PLAN.md).

## Inserted developer tooling milestone

LavFlash/LavBoot, boot profiling, framebuffer and the integrated development
kernel are an infrastructure milestone inserted ahead of resuming the
physical Stage 1 queue. It does not renumber or replace Phases 01–13. The
historical note that Stage 1 was paused at LED-001 predates later physical LED,
SDHC, persistent boot, and GUI evidence.

## Current repository baseline — 2026-12-30

- Canonical `main` is at `3bf037b`; the worktree is clean and the checkpoint is
  pushed to `origin/main`. Linux 3.18.140 remains pinned for the ARMv5TEJ/NOMMU
  platform, with 56 ordered project patches.
- The 2026-12-30 F-next physical record reports a cold boot and working launcher
  focus, Files CRUD/copy/move/search/sort, multi-document Notes, alarm mode,
  and PTY Terminal on an identified 1,822,720-byte candidate. The artifact
  reports 217,088 bytes headroom. This is evidence for that recorded device
  session and candidate; it does not close the separate OPT-02 cache speedup,
  DMA-coherency, or broader stability gates. See
  `docs/evidence/optimization/campaign-f-next-physical.json`.
- Persistent cold boot, native framebuffer, keypad, USB recovery serial, and
  read-only SDHC have physical evidence tied to identified historical
  artifacts. LavShell v5 was physically displayed; v6 is a candidate awaiting
  physical confirmation. The currently installed GUI revision is unknown.
- PE-01 rebuilt Linux 3.18.140 with the current 56-patch series and passed the
  ARM/layout audit. The current-source LavShell and unified initramfs build from
  pinned LVGL. The GUI suite has eight host/emulator passes; a separate basic
  guest run reaches USB EP0 enumeration. A GUI-profile RTC/CDC attempt reads one
  synthetic RTC sample but does not send EP1 OUT commands, so full USB recovery
  remains open. Physical current-source acceptance is also pending. Reports are
  indexed in `docs/evidence/product/README.md`.
- S3-09/S3-11 now include a second independent Linux guest boot with the same
  disposable virtual ext2 card. The guest verified persisted writes and
  removals; host `e2fsck -fn` returned 0. This is emulator evidence only; all
  physical SD writes remain unauthorized and pending.
- The dedicated keypad guest acceptance verifies all 20 mapped keys and 80
  ordered input events in LavEmu. Physical wiring, debounce, rollover, and input
  latency remain open in `docs/PHASE07_INPUT_AUDIT.md`.
- Physical GUI timing is abnormal and keypad response was slow on v5. A libc
  time ABI mismatch was found and corrected in the development profiles, but
  the physical GPT/RTC cause remains unverified. The suspected contiguous
  allocation cause of v1–v4 failures is also unproven.
- Ten built-in application prototypes, LavSDK, and package tools exist, but
  the full native application contracts remain open. Audio and radio features
  are not established as working hardware capabilities.
- The Modern Monochrome Brutalism design language remains canonical. Older
  roadmap statements below that say GUI work has not started or that Phases
  10/11 await authorization are superseded by the physical v5 bring-up and
  current product task.
- The legacy reference remains pinned at
  `630d5e3652751ba615e855f7d25c2177e86890c7`. Its firmware dump is private,
  includes device-unique NVRAM, and must not be copied into LavEmu artifacts
  or redistributed.

## Work sequence

| Stage | State | Exit evidence |
|---|---|---|
| Developer tooling insertion | `HARDWARE_VERIFIED` | LavFlash RAM boot, byte-progress streaming, automatic USB serial attachment, LavBoot LCD printk, `/dev/fb0` (`late_initcall`), keypad, and monotonic boot timing physically verified (2026-12-26, `12.069 s` handoff-to-gadget, `25.32 s` total). `LED-001` subsequently verified on `mt6261-usb-dev-led` (`5dbaa08b…`, `MemAvailable: 1888 kB`, `Err: 0`). |
| Repository and evidence audit | `HOST_VALIDATED` | HEAD, tags, configs, source pin, firmware artifact locations, tool availability and prior evidence recorded. |
| E01 hardware specification | `IN_PROGRESS` | Seed spec and source index exist. `tools/validate_hardware_spec.py` checks source-path existence, evidence labels, register widths/alignment, physical-region overlap, and configured-RAM containment; eight hardware-spec and four literal-xref tests pass. FM/camera/BT stock firmware paths are now distinguished from board population and successful operation, which remain unverified. Full stock function/call reconciliation and several register semantics remain open. |
| E02 CPU and memory substrate | `HOST_VALIDATED` (limited slice) | Unicorn executes focused ARM and Thumb instructions; strict RAM/SYSRAM/NOR ranges, read-only erased NOR or caller-supplied XIP snapshots, actual ARM execution from the XIP window, and CP15 rejection pass host tests. Fresh application of all 56 pinned kernel patches and a deterministic GUI profile build reproduce the existing Image byte-for-byte; linked ELF reports ARMv5TE/ARM/Thumb-1 and the configured ISA audit passes (`docs/evidence/product/kernel-patch-isa-audit-e1e7570.json`). ARM7EJ-S exception fidelity is still open. |
| E03 boot/loading | `EMULATOR_VALIDATED` (RAM-stage slice) | Actual built 556-byte SYSRAM stage validates the 977,520-byte package, completes its guest CRC/copy checks, branches to the raw Image, and reaches the start_kernel trace under LavEmu. Six artifact-dependent profiles now cover valid handoff plus bad remap, cache, header, source CRC, and post-copy destination CRC rejection. BootROM and NOR boot remain unimplemented. |
| E04 IRQ/timer/kernel | `EMULATOR_VALIDATED` (initial kernel/userspace execution) | Direct guest execution reaches `kernel_init_freeable()`, attempts `/init`, enters bFLT, and routes mount/open/write SVCs through the Linux vector. The last TTY write is pending without a virtual host; timing is accelerated and ARM926-backed. |
| E05 USB/interactive shell | `IN_PROGRESS` | Actual guest serial/EP0/EP1 slices and physical USB-007 sequential 100/100 probes are recorded for identified artifacts. Concurrent traffic, cable reconnect and the isolated physical EP0 case remain open. uClibc-ng 1.0.50, BusyBox 1.36.1 and several bFLT probes now build and run in LavEmu; raw-TTY LXF1 receive integration and end-to-end transfer remain unimplemented. |
| E06 SD/storage | `EMULATOR_VALIDATED` (diagnostic slice) | The actual Linux diagnostic guest issues CMD0/CMD8/ACMD41/CMD2 through the narrow synthetic MSDC fixture; default R2 ordering fails closed and an explicitly synthetic ordering lets the guest reach its init-process attempt. The separate SD card fixture checks selected-state 512-byte CMD16 and the SDHC requirement to set HCS before readiness. Refreshed 22M guest regression passed both expected R2 boundaries with Linux ACMD41 `0x40300000`; result `build/out/lavemu-regression-msdc-hcs.json`, SHA-256 `7ccfdd37d47260a68e707ae07d02d4bd58973845dadb3b0aba48662c1873997e`, 415.98 host seconds. Guest block/FIFO remains open. See Phase 06 for the separate physical result. |
| E07 display/input/peripherals | `IN_PROGRESS` | Actual guest fixtures cover keypad, LED, RTC and LCD paths. Physical LCD/fbdev, all twenty individual key mappings and corrected LED on/off behavior have later evidence; simultaneous 1+2, RTC invalid month, LCD readability/performance and some readback behavior remain open. |
| E08 fidelity/performance | `IN_PROGRESS` | Guest-visible RAM is capped, memory measurements exist, and inaccurate timing is labeled. LavVM's short-read cache corruption regression is fixed and host-validated. |
| E09 NOR/persistent boot | `IN_PROGRESS` | Host-only copy-on-write images and a manifest-driven virtual installer support disposable regular files, explicit geometry, erased-only placement, and verified readback. Install checks the manifest digest against the exact buffered payload before programming. Sidecar reopening recovers short final appends; caught partial record appends roll back, and failed rollback disables further writes until reopen. Injected source drift and mid-install failure are rejected; the partial virtual install is discarded and the base image stays unchanged. Complete corrupt records fail closed. Bounded `gfh_scan.py` inventories metadata-only FILE_INFO headers from the pinned dump; a separate historical 4 MiB map fixture is marked `reported`/`unknown` and the auditor rejects it in verified-evidence mode. Guest XIP can snapshot an exact-size base/overlay into a read-only window and execute actual ARM instructions. A direct SFI PIO fixture has explicit BROM/DA polling candidates; a short ARM-to-MMIO probe passes, but no Linux SFI integration or hardware uncertainty is resolved. No GFH loader, cold virtual boot, interrupted update simulation or recovery path exists. |
| E10 automated regression | `EMULATOR_VALIDATED` (initial slice) | The 108-test LavEmu suite passes, including initcall trace decoding and virtual NOR append/seek failure injection. Whole-project acceptance passed in 7.68 seconds; result `build/out/lavos-acceptance-overlay-preserve.json`, SHA-256 `f8de23ef8b64d240f55fde1173fbc679b2b5aeb1982336afa386b2b2969c679c`, `hardware_verified:false`. Virtual installer tests cover mid-install failure cleanup, source-payload digest validation, and preservation of a valid pre-existing overlay when apply is refused. Guest coverage includes keypad, LED, RTC, memory, LCD SIF, delayed EP1 IRQs, and matched no-PTY SLAB/SLOB serial profiles. The later matched SLAB/SLOB × PTY/no-PTY guest matrix completes PTY and LavSH workloads; earlier `pty_init` stall notes are superseded. Complete peripheral/fault coverage remains TODO; all results mark physical hardware false. |
| E11 stock firmware research | `IN_PROGRESS` | Existing pinned stock analyses remain primary. A new bounded Capstone tool reports ARM/Thumb PC-relative literal loads within a caller-selected mapping and has four synthetic fixture tests. It cross-checked the ST7735S init range for candidate literals `0xA0450000` and `0xA0450F80`; those are firmware literal findings, not proof of dereference or physical behavior. Function recovery, cross-peripheral xrefs, and systematic non-sensitive tracing remain open. |
| LavOS Phases 01–04 revalidation | `IN_PROGRESS` | Fresh 56-patch application and deterministic kernel build/ISA audit pass; LavEmu guest execution reaches the native init attempt. The new native ELF/bFLT audit fails closed on 46 linked VFP/coprocessor unwind instructions in each LavShell profile; no-unwind flags did not change the artifact, so native ARM7EJ-S execution acceptance remains open. GPT unit cadence/wrap passes; host timing capture records command-write duration, sample receipts and explicit USB residuals. Owner batch is prepared for 60 s and 180 s physical runs, with no new absolute-timing result yet. See `docs/evidence/product/pe02-native-bflt-isa-audit.json` and `docs/evidence/product/pe04-host-timing-capture-tool.json`. |
| LavOS Phase 05 | `IN_PROGRESS` | The ARMv5TEJ NOMMU uClibc-ng 1.0.50/BusyBox 1.36.1 bFLT path and selected actual guest checks are validated. LavTest now checks PTY `isatty()` and raw-termios round-trip; the refreshed HW-A native guest passes alongside bidirectional PTY I/O and LavSH interaction. Physical BusyBox/hush/libc/PTY acceptance and raw TTY LXF1 integration remain open. Current toolchain and evidence are in `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md` and `docs/evidence/optimization/pty-raw-mode-guest.json`. |
| LavOS Phase 05.6 transfer core | `IN_PROGRESS` (components validated separately) | LXF1 parser (7 C tests), BEGIN/COMMIT metadata codec (19 Python tests, including bounded two-pass file framing and ACK state/retry matching), bounded transaction core (11 C tests), six complete wire-dispatch/response tests, and a freestanding ARMv4T probe of BEGIN/DATA/COMMIT plus ACK/ERROR vectors pass. A POSIX temporary writer has three passing strict/sanitized tests for binary publication, no-overwrite and cleanup. The ARM probe uses LavEmu's ARM926 Unicorn backend; this does not validate target ARM7/NOMMU or USB. Response queueing, raw TTY integration, target libc build, executable validation and USB transfer remain unimplemented. |
| LavOS Phase 06 | `EMULATOR_VALIDATED` (virtual LavStore persistence) / `HARDWARE_VERIFIED` (read-only SDHC slice) | [SD-001 and SD-002](SD_INVESTIGATION.md) verified inherited-clock initialization, CID/CSD order, mmcblk0 and repeated 512-byte reads. The committed LavStore implementation identified a writable virtual ext2 mount as persistent, atomically wrote settings and Notes, and verified them after a second native Linux guest cold boot on the same disposable 2 MiB image; host `e2fsck -fn` returned 0. No physical write acceptance is claimed. Host tests and ARM bFLT build/audit pass. GUI PID 1 makes a bounded read-only ext2/VFAT mount attempt and continues when no card is present. GUI Settings/Notes integration, writable mount lifecycle, failure cases and physical write acceptance remain open. See `docs/evidence/STAGE0_3/lavstore-host-validation.json`, `docs/evidence/STAGE0_3/lavstore-virtual-persistence.json` and `docs/evidence/product/pe10-gui-acceptance.json`. |
| LavOS Phase 07 | `IN_PROGRESS` | LCD/fbdev and all 20 individual key mappings have physical evidence; corrected LED on/off was physically verified on the identified LED image. Simultaneous 1+2 still yields codes 2+4 and RTC month remains invalid. The bounded software WAV/PCM path now validates chunk/layout boundaries and has a 256-sample ring with tested underrun/overrun behavior; host and ARMv5TE checks pass. DSP playback/capture stays blocked at the historical INIT state. LCD presentation/performance follow-ups remain open. See `docs/evidence/STAGE0_3/audio-pipeline-host-validation.json`, the dated hardware log and [test queue](PENDING_HARDWARE_TESTS.md). |
| LavOS Phase 08 | `IN_PROGRESS` | Matched no-PTY physical RAM images both ran: SLAB MemFree/Available 2,596/2,340 KiB; SLOB 2,628/2,360 KiB, with advancing GPT1/USB IRQ and uptime counters. The later matched LavEmu four-way PTY/no-PTY comparison passed guest workloads, but this physical no-PTY snapshot does not establish PTY-enabled physical SLOB behavior or long-term stability. A current GOTPIC BusyBox guest also passes two Hush `echo | grep` pipelines with shell and applet text mapped from the same NOR address; physical and broader applet acceptance remain open. LavVM now rejects `O_APPEND` backing descriptors to protect block-offset writes; host regression and sanitizers pass. LavVM device integration, cache/XIP limits and budgets remain open. |
| LavOS Phase 09 | `HARDWARE_VERIFIED` (persistent-boot slice) | Persistent cold boot from the reviewed NOR window is physically verified; transactional update and rollback remain open. See `docs/PERSISTENT_GUI_DEPLOYMENT.md`. |
| Phase 10 graphical OS | `IN_PROGRESS` | LavShell v5 has physical display evidence; a retained-v6 guest screen was captured from the fresh unified Image. Current-source shell build and LavEmu GUI acceptance passed eight host/emulator checks. Headless regressions prove the same active app resumes after Lock without a second `on_enter`, exits once, duplicate app IDs are rejected, and 100 launch/lock/resume/exit cycles complete with balanced callbacks. The current-source visual matrix captures all 17 existing screens in Obsidian and Paper (34 native 128×160 renders) with nearest-neighbor contact sheets. Physical responsiveness and full recovery acceptance remain pending. See `docs/evidence/product/pe10-gui-current-source-acceptance.json`, `docs/evidence/product/gui_visual_audit/manifest.json`, and follow `docs/design/`. |
| Phase 11 apps and SDK | `IN_PROGRESS` | Ten application prototypes and SDK/package tooling exist; complete functionality and native guest lifecycle remain open. |
| Physical validation campaign | `IN_PROGRESS` | Persistent boot and GUI v5 are evidenced; timing, v6 response, app acceptance, XIP, and writable SD gates remain open. |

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
