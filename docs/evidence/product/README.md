# Product engineering evidence

## PE-10 GUI acceptance runner

- Report: [`pe10-gui-acceptance.json`](pe10-gui-acceptance.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: `make gui-acceptance-build JOBS=4` rebuilt the unified GUI Image,
  RAM-copy and GOTPIC LavShells, simulator, and headless runner. The acceptance
  runner passed eight host/emulator checks; the physical GUI gate remains
  pending. The latest clean-source run is revision `862f636`, used the current 56-patch
  series, and records the current kernel Image hash in the JSON report. The
  GOTPIC shell passed its bFLT audit but was not executed in the guest by this
  report; physical application-XIP acceptance remains pending.

## Consolidated Linux guest acceptance

- Report: [`emulator-basic-acceptance-c613b41.json`](emulator-basic-acceptance-c613b41.json)
- Level: `EMULATOR_VALIDATED`; 20 host checks and the actual Linux basic guest
  profile passed. The guest reached USB control response with no MMIO error.
- Scope: the exact GUI Image, read-only synthetic RTC fixture, LavEmu units,
  host subsystem checks, and scripted USB EP0 enumeration. Hardware status is
  false; no physical peripherals were exercised.

## GUI-profile RTC and CDC serial investigation

- Report: [`gui-profile-rtc-serial-failure-c613b41.json`](gui-profile-rtc-serial-failure-c613b41.json)
- Level: `FAILED` for the current GUI profile's RTC-over-CDC workload; the
  guest and EP0 enumeration succeed but EP1 OUT is not enabled for commands.
- Scope: records the original missing-fixture failure, the explicit synthetic
  RTC reruns at 60M and 100M instructions, and the direct packet trace. The
  endpoint/TTY cause remains unresolved; this is not physical RTC evidence.

## Consolidated quick host acceptance

- Report: [`quick-host-acceptance-c613b41.json`](quick-host-acceptance-c613b41.json)
- Level: `HOST_VALIDATED`; 20 of 20 checks passed in 16.66 host seconds.
- Scope: LavEmu unit tests, LavFlash, SD protocol model, rootfs/package checks,
  hardware-spec validation, boot-progress and USB trace tools, LavVM, and
  transfer utilities. No Linux guest or physical hardware was exercised.

## PE-13 clean kernel reproducibility

- Report: [`pe13-reproducible-kernel-build.json`](pe13-reproducible-kernel-build.json)
- Level: `HOST_VALIDATED`; `hardware_verified` is `false`.
- Scope: two sequential clean Linux 3.18.140 HWA builds with the same 54-patch
  series, config, toolchain, timestamp, and diagnostic initramfs inputs. The
  cpio archive, `vmlinux`, `System.map`, and raw ARM `Image` hashes match. The
  raw Image passed the ARM/layout audit. This does not establish reproducibility
  across other profiles or toolchains, or validate guest/hardware behavior.

## PE-07 calculator arithmetic core

- Report: [`pe07-calculator-core-host.json`](pe07-calculator-core-host.json)
- Level: `HOST_VALIDATED`; `hardware_verified` is `false`.
- Scope: 23 host arithmetic cases cover precedence, parentheses, decimals,
  percentages, signed limits, overflow, syntax, and division by zero. Host
  checks also cover an eight-result history ring and checked memory store/add/
  subtract/recall/clear operations. The expanded standalone test cross-built
  as ARMv5TE bFLT and passed audit. Source now maps memory and eight history
  recall slots to a keypad tools page. The current-source LavShell now builds
  from pinned LVGL, but this GUI report does not exercise calculator screen
  interactions; app-specific guest, theme, and physical keypad acceptance
  remain open.

## PE-10 native SDK manifest parser

- Report: [`pe10-native-manifest-host.json`](pe10-native-manifest-host.json)
- Level: `HOST_VALIDATED`; `hardware_verified` is `false`.
- Scope: ten host cases cover valid metadata and rejection of duplicate or
  unknown keys, malformed limits, unsafe capability tokens, unknown types,
  overlong data, and embedded NULs. The standalone test cross-built as an
  ARMv5TE bFLT and passed audit; it was not run in a guest.

## PE-01 integrated LavEmu candidate

- Report: [`pe01-integrated-lavemu.json`](pe01-integrated-lavemu.json)
- Native LCD capture: [`pe01-integrated-lavemu-home.png`](pe01-integrated-lavemu-home.png)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: exact fresh unified GUI-profile Image, retained v6 LavShell, direct-image
  mode, synthetic progressing RTC. It does not validate persistent boot,
  physical timing, or the full recovery matrix.

## PE-02 time ABI and native diagnostic

- Report: [`pe02-time-abi-lavemu.json`](pe02-time-abi-lavemu.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: fresh 53-patch development Image, retained v6 shell, a one-sample
  `lavtime` run through virtual USB serial, synthetic RTC, and accelerated
  LavEmu timers. It confirms the corrected 32-bit libc/kernel time ABI and
  diagnostic command path. It does not establish physical timer rate or
  explain the earlier hardware calendar symptom.

## PE-02 native ARM instruction audit

- Report: [`pe02-native-bflt-isa-resolution.json`](pe02-native-bflt-isa-resolution.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: resolved the VFP/WMMX unwind helpers pulled in for uClibc signal-restorer
  metadata using the uClibc-documented unused EHABI stubs. RAM and PIC/GOTPIC
  LavShell pairs and all 11 HW-A native C payloads pass the fail-closed ARMv5TE
  audit. Native guest PTY and child cleanup pass in LavEmu. Fresh-source GUI
  shell execution and physical ARM7EJ-S validation remain open.

## PE-10 current-source GUI acceptance

- Report: [`pe10-gui-current-source-acceptance.json`](pe10-gui-current-source-acceptance.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: source revision `5b00d81` produced 8 passing host/simulator/emulator
  checks and one physical GUI case remains pending. The report preserves the
  current 128×160 PPM captures, including Obsidian and Paper Home screens.
  Other screens have one-theme captures only, so the full two-theme visual
  audit remains open.

## PE-04 startup redraw capture

- Report: [`pe04-startup-redraw-lavemu.json`](pe04-startup-redraw-lavemu.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: two five-second guest sleeps with no injected keypad input. The
  retained v6 shell sent one initial full frame and one additional full-screen
  render in 10-row chunks. Source inspection found the first time poll forced
  that redraw; the current source now initializes the poll state from the
  initial system snapshot. Rebuild and hardware validation remain open.

## PE-03 native memory and buddy snapshot

- Report: [`pe03-memory-buddy-lavemu.json`](pe03-memory-buddy-lavemu.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: exact isolated hardware-acceptance Image and freshly compiled native
  LavTest ran through actual Linux in LavEmu. The test recorded three
  `/proc/meminfo` and `/proc/buddyinfo` snapshots around a 16 KiB touched
  allocation. The highest reported free buddy order was 6 (256 KiB) in this
  virtual run; that does not establish the physical GUI failure mechanism.

## PE-03 bFLT private mapping source audit

- Report: [`pe03-bflt-mapping-audit.json`](pe03-bflt-mapping-audit.json)
- Level: `HOST_VALIDATED`; `hardware_verified` is `false`.
- Scope: Linux 3.18.140 loader and NOMMU allocator source applied to the exact
  retained v6 bFLT artifact. Its minimum full-copy request is 248,512 bytes,
  page-aligned to 249,856 bytes, which maps to buddy order 6. The exec argv/env
  stack overhead is not captured by this static report and can change the
  requested order; neither this estimate nor the separate LavEmu buddy snapshot
  proves the historical physical v1-v4 failure mechanism.

## PE-03 bounded NOMMU mmap probe

- Report: [`pe03-memory-mmap-lavemu.json`](pe03-memory-mmap-lavemu.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: fresh HWA candidate and native LavTest in an actual Linux LavEmu
  guest. The diagnostic tries anonymous private mmap orders from 7 downward
  and stops on the first success. It received `ENOMEM` at order 7 (512 KiB),
  then allocated, touched, snapshotted, and unmapped order 6 (256 KiB). It
  passed twice with the same observation.
  `MemFree`, `MmapCopy`, and buddy counts returned to pre-probe values. The
  later v5 accounting follow-up explains the `MemAvailable`/`Unevictable`
  change as ramfs pages moving off the file LRU. No physical GUI failure is
  explained by this run.

## PE-03 ramfs memory-accounting follow-up

- Report: [`pe03-memory-accounting-lavemu.json`](pe03-memory-accounting-lavemu.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: expanded native LavTest snapshots, two memory probes in one actual
  Linux guest boot, and Linux 3.18 source inspection. Cached ramfs pages move
  from active/inactive file LRU to `Unevictable` under reclaim, which explains
  the `MemAvailable` decrease without evidence of an anonymous mapping leak.
  The image uses an HWA ramfs initramfs, so it does not establish product or
  physical memory behavior.

## PE-03 LavVM large virtual backing store

- Report: [`../optimization/lavvm-large-virtual.json`](../optimization/lavvm-large-virtual.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: current LavVM sources and ARMv5TE bFLT ran natively in Linux under
  LavEmu against an 8 MiB backing file on disposable 64 MiB ext2 storage. The
  bounded 4 KiB cache evicted and wrote back data, rejected an out-of-bounds
  read, synchronized, and verified readback. Host `e2fsck` passed. Device data
  integration and physical SD acceptance remain open.

## PE-03 LavVM cache-size matrix

- Report: [`../optimization/lavvm-cache-matrix.json`](../optimization/lavvm-cache-matrix.json)
- Level: `HOST_VALIDATED`; `hardware_verified` is `false`.
- Scope: the same 64 KiB full-write, sync, and reverse-read workload passed with
  cache sizes of 1, 2, 4, 8, and 16 blocks. Requested allocation and backing
  reads are recorded for each profile; this host microbenchmark does not set a
  production cache size or establish physical throughput.

## PE-07 Terminal child cleanup

- Report: [`pe07-terminal-child-reap-host.json`](pe07-terminal-child-reap-host.json)
- Level: `HOST_VALIDATED`; `hardware_verified` is `false`.
- Scope: the reusable child cleanup helper passed TERM, forced-KILL, and reap
  cases; current headless and ARMv5TE LavShell builds passed. Existing actual
  Linux guest evidence covers PTY traffic, LavSH over PTY, and child reaping.
  Keypad-driven graphical Terminal workflows and physical behavior remain open.

## PE-02 BusyBox GOTPIC Hush pipeline

- Report: [`../optimization/busybox-gotpic-hush-pipeline-guest.json`](../optimization/busybox-gotpic-hush-pipeline-guest.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: isolated GOTPIC BusyBox XIP passed two `echo | grep` pipelines in an
  actual Linux LavEmu guest. Six BusyBox applet executions shared one NOR text
  mapping and used separate 32 KiB private mappings. This does not establish
  product rootfs integration, full applet coverage, or physical XIP behavior.
