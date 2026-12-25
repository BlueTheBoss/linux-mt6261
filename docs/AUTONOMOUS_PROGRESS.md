# Autonomous development progress

Updated: 2026-12-25

## Current state

- **Current phase:** emulator-first campaign, LavEmu E01/E02. Physical USB-007
  remains blocked at BootROM protocol handshake; independent emulator work is
  proceeding without the phone.
- **Current task:** establish a real ARM execution substrate and strict,
  evidence-backed memory map. The initial CPU/memory slice is host-validated
  only; it is not yet a bootable system emulator.
- **Phase 6 dependency:** SD/MMC remains `BLOCKED`; legacy source declares
  RESP0–RESP3 but does not read long R2 responses, so the exact MT6261
  CID/CSD word order is unverified. Do not guess it.
- **Serial reliability side task:** USB-004 reproduced the duplicate stream.
  Reanalysis of saved USB traces found USB-005 had four exact q1 responses,
  but USB-006 had only two exact responses of three; its first response had
  the 48-byte B packet twice. Queue depth one reduces but does not eliminate
  the symptom. Arbitrary payload, prolonged traffic, and physical cable
  reconnect remain unverified. The default queue-depth-16 config remains
  unchanged pending USB-007.
- **Latest relevant commits:** `cc25abb` added automated USB-007 regression
  capture; `697757a` recorded the remote handshake boundary; `dc65034`
  corrected q1 integrity results,
  `f587169` trace auditor, `ffc2618` refreshed ledger,
  `ffc2618` refreshed ledger, `180cabd` unattended device-state evidence,
  `b94c4db` USB EP1 guard candidate and NOR layout validator,
  `7614698` legacy-timed MSDC candidate, `d28c4b0` Phase 6/7 validation ledger,
  `5ccc69e` bounded USB stream decoder, `5cbcd05` serial queue diagnostic,
  `aef9694` MSDC diagnostic, `ed224b7` keypad LED class; earlier milestones
  include `667d164` read-only RTC support,
  `fa819c2` persistent readiness reconciliation,
  `bcbedf5` cache feasibility audit, `789a6f5` isolated keypad implementation,
  `ee566a4` MMC response-ordering blocker,
  `2c7420b` bounded transfer frame codec, `ca7794c` LavVM writeback failure
  coverage, `8da628e` read-only GFH auditor. The new local commits are on
  `main` and have not been pushed; the pinned legacy submodule is unchanged.
- **Preserved hardware baseline:** Linux 3.18.140 ARMv5TEJ/NOMMU, verified
  RAM boot, first userspace, USB EP0 enumeration, EP1 bulk transport, and
  generic gadget serial remain separate from the pending diagnostic image.
- **Pinned legacy submodule:** unchanged.
- **Flash writes:** none.
- **LavEmu architecture:** interim Unicorn 2.1.4 + Capstone 5.0.7 backend
  selected. ARM926 is only a backend candidate, not ARM7EJ-S identity; a code
  hook rejects conventional CP15 MRC/MCR operations. The machine map loads
  from `docs/hardware/mt6261-spec.json` and enforces 4 MiB PSRAM, 44 KiB
  SYSRAM, and read-only erased 4 MiB NOR.
- **LavEmu validation:** `PYTHONPATH=emulator python3 -m lavemu selftest`
  passes 12 tests covering ARM/Thumb execution, CP15 rejection, mapped keypad
  LED writes, fail-closed unknown PMU reads, CIRQ mask/status/EOI behavior,
  GPT register setup, NOR write rejection, map bounds and overlap. A bounded
  100,000-instruction run of the real 977,504-byte serial Image produced trace
  checkpoint 4 at `0x3000` (`start_kernel()`), with expected project IDs/ATAG
  pointer. A 1,000,000-instruction run advanced to checkpoint 6
  (`mt6261_init_cirq()` complete) and configured GPT1/GPT4. The Image SHA is
  `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
  This is `EMULATOR_VALIDATED` direct-entry evidence, not hardware evidence;
  no IRQ/timer/scheduler/userspace or full system boot is established.
- **2026-12-25 remote attempt:** `lavos_boot.py status` saw `0e8d:0003`. The
  pinned helper's `handshake` plus `read16 0x80000000 8` command exited during
  handshake with `unexpected response`; no identification file was produced.
  It did not run `connect` (which writes the watchdog register). See the
  matching bring-up log and pending BROM-002 record.

## Implementation and validation ledger

| ID | Task | State | Evidence / next action |
|---|---|---|---|
| 5.3-a | Interactive bFLT command loop over generic gadget serial | `HARDWARE_VERIFIED` | User received greeting and repeated `help`, `uname`, `meminfo`, `interrupts`, `uptime`, `dmesg`; `/proc/uptime` advanced and IRQ counters progressed. |
| 5.4-a | Host USB IN/OUT payload tracing | `HOST_VALIDATED` | `tools/mt6261/usb_serial_terminal.c` `--trace` logs completed transfers; stdout now handles short writes and `EINTR`. Host GCC build passes `-Wall -Wextra -Werror`; this does not account for duplicate IN completions. |
| 5.4-b | Locate duplicate payload | `HARDWARE_VERIFIED` | A/B hardware runs differ with g_serial request depth: depth 16 duplicated the A portion; q1's first test had four exact responses, but a later q1 reconnect trace contained one duplicate B packet in the first of three attempts. Queue interaction is implicated, but q1 does not fully eliminate the symptom. |
| 5.4-c | Test `txprobe` on device and identify layer | `HARDWARE_VERIFIED` | Hardware trace `build/out/mt6261-usb-serial/hardware/usb-004-transfer-trace-2.txt` records the duplicated A segment in separate completed EP1 IN transfers. Integrity failure confirmed; no fix or source attribution claimed. |
| 5.4-d | Single-request-at-a-time queue isolation | `HARDWARE_VERIFIED` | q1 candidate passed the payload check as exactly 64 A + 48 B, unlike the depth-16 run. Candidate Image 977,504 bytes, SHA-256 `e6e19279aa1cbca808beba99ef1707c93b41b66e74ede555f64e8d9e77ba7f69`. Four probes and one multi-record meminfo response passed in one session. |
| 5.4-e | Repeated/multi-output q1 integrity | `HARDWARE_VERIFIED` | Four exact 64-A/48-B txprobe pairs and a multi-record meminfo response arrived without observed duplicate data in the saved q1 trace. This remains a bounded known-payload test, not arbitrary or sustained integrity. |
| 5.4-f | q1 host bridge reconnect | `HARDWARE_VERIFIED` | Without reboot, bridge reopened; trace audit found two exact 64-A/48-B replies of three attempts, with one extra 48-byte B packet in the first reply. Uptime advanced 1241.28 to 1243.76 seconds. Physical cable reconnect and prolonged traffic remain unverified. |
| 5.4-g | Default-depth EP1 in-flight guard | `HOST_VALIDATED` | Patch 0021 prevents `ep1_kick_in()` from resubmitting a request while the completion IRQ still owns its current packet. This source-level race candidate matches the queue-depth-16 duplicate and q1 isolation evidence; it is not a proven hardware root cause. Isolated default-depth Image 977,504 bytes, SHA-256 `c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`; ARM/layout audit passed. USB-007 hardware verification is pending. |
| 5.4-h | Saved USB trace response auditor | `HOST_VALIDATED` | New stdlib-only `usb_trace_audit.py` reconstructs IN data, accounts for terminal backspace editing, and checks txprobe response contents. Five synthetic tests pass. It reanalyzed saved evidence: USB-005 4/4 exact; USB-006 2/3 exact (the first had one extra B packet). No device interaction. |
| 5.4-i | Bounded USB-007 regression orchestration | `HOST_VALIDATED` | `usb_serial_regression.py` drives ten sequential `txprobe` commands and one `meminfo` over the existing libusb bridge, saves raw terminal/transfer evidence, and invokes the trace auditor. Its PTY orchestration passed a host-only fake-bridge test. It has not been run on the device; USB-007 remains `HARDWARE_PENDING`. |
| 5.5-a | Audit NOMMU userspace toolchain and bFLT path | `BLOCKED` | Rechecked locally: `arm-none-eabi-gcc` 16.2 and Clang 23 are present, but no ARM Linux/uClinux compiler, `elf2flt`, or NOMMU libc is installed. The cached BusyBox package is x86_64 `mkinitcpio-busybox`, not target userspace; no matching BusyBox/uClibc/elf2flt/Buildroot archives were found in checked local cache/source locations. Prior source-fetch attempt was blocked by DNS; no network restriction was bypassed. Preserve the assembly init and revisit when a permitted source mirror or compatible toolchain is available. |
| 5.5-b | Build minimal BusyBox bFLT shell and resolve initial console | `BLOCKED` | A real shell needs the unavailable NOMMU userspace toolchain. The console warning is explained in `docs/USB_CONSOLE_ROADMAP.md`: initramfs lacks an early console node and generic gadget TTY is not a printk console. The userspace command loop still works. |
| 5.6-a | Binary-safe host/device file transfer | `HOST_VALIDATED` | `docs/USB_TRANSFER_PROTOCOL.md` specifies bounded CRC32 frames and idempotent sequence handling. `FrameStreamDecoder` handles fragmented/concatenated input and bounded resynchronization after corruption; all 11 codec tests pass. Device receiver/file writer remains `TODO`, dependent on raw tty and userspace/toolchain work. |
| 6-a | MSDC R2 response-order diagnostic and read-only card validation | `HARDWARE_PENDING` | First image reported `CMD0 failed (-110), status=00000000`. Source review found a 100 µs reset pulse and missing 2 ms post-divider settling delay versus legacy `sd_init()`; a new isolated image now matches those documented timings and retains the SDC_CFG bit-16 toggle. Current Image is 977,504 bytes, SHA-256 `fc96d1958857f7e4684d3eb9803c5e1ff46c572b586fd609947e1edd79aa97ed`; package SHA-256 `a001be3b087cf1e03fa1536e5287e2d8189d3f72ea091b973863f659a6ebe33f`. ARM/layout audit passed. It sends identification commands only; hardware remains pending. |
| 6-b | SD rootfs and controlled write configuration | `TODO` | Depends on read-only card and block integrity evidence. |
| 7-a | LCD/framebuffer and supporting drivers | `TODO` | LCD investigation remains intentionally separate and unresolved. Stable serial config still disables LCD. |
| 7-b | Polled MT6261 keypad and Linux evdev | `HOST_VALIDATED` | Tracked patch 0016, isolated serial+keypad config, ARM audit, and `keys` evdev reader are implemented. Image is 1,002,912 bytes; physical key events remain `HARDWARE_PENDING` in `INPUT-001`. |
| 7-c | Read-only MT6261 RTC class driver | `HOST_VALIDATED` | Patch 0017 and isolated serial+RTC config build and pass ARM audit; no RTC writes and HCTOSYS/SYSTOHC disabled. Physical register validity and progression remain `HARDWARE_PENDING` in `RTC-001`. |
| 7-d | Keypad LED class driver | `HOST_VALIDATED` | Patch 0018 and isolated `mt6261_usb_serial_led_defconfig` build and pass ARM audit. One-request g_serial is enabled. Image is 985,856 bytes, SHA-256 `3faa0ab52561f59ae8937cd7aaa5d9283d14a9c2686283483773a28bb292cbe9`; SYSFS and LED class are enabled. Physical on/off remains `HARDWARE_PENDING` in `LED-001`. |
| 8-a | Memory profiling/reduced config | `HOST_VALIDATED` | `docs/MEMORY_PROFILE.md` records a matched serial-control/SLOB candidate build. Candidate Image is 8,320 B smaller and BSS 8,288 B smaller; actual runtime memory, allocator behavior and serial reliability remain `HARDWARE_PENDING` in `MEM-002`. |
| 8-b | LavVM file-backed buffer library | `HOST_VALIDATED` | `userspace/lavvm/` implements explicit offset reads/writes, fixed clean-first LRU cache, dirty writeback and explicit sync. Tests check eviction, partial blocks, sync, bounds and dirty-data retention after writeback failure; `make -C userspace/lavvm check` and ASan/UBSan pass with leak detection disabled because LeakSanitizer is unsupported here. No device integration or hardware claim. |
| 8-c | External AHB cache feasibility | `BLOCKED` | Read-only audit in `docs/CACHE_FEASIBILITY.md` found no Linux-safe maintenance path or verified controller completion/coherency contract. Keep cache disabled; do not test raw controller writes. |
| 8-d | NOR kernel/application execute-in-place | `BLOCKED` | `docs/XIP_FEASIBILITY.md` records Linux NOMMU and bFLT mapping requirements. XIP kernel probe at `0x1000A000` fails the current MT6261 raw-Image linker assertions; application XIP needs a validated direct-mapping file backend. No NOR reads/writes or hardware claim. |
| 9-a | Flash layout, persistent image and recovery tooling | `HOST_VALIDATED` | Source-based readiness/update proposal is in `docs/PERSISTENT_BOOT_READINESS.md` and `docs/UPDATE_AND_RECOVERY.md`. `gfh_audit.py` validates candidate GFH structure; new `flash_layout_audit.py` validates only an explicit manifest's geometry, region/placement bounds, overlap and hashes. Eight manifest/CLI tests pass. No handset layout manifest is checked in because device NOR was not read; tool never reports installation readiness. Current raw Image lacks GFH/cold RAM setup; no installer/write backend exists. |
| 9-b | Cold persistent boot and rollback | `BLOCKED` | No Linux boot stage, handset-specific verified backup, proven recovery test or separate persistent-write authorization. |

## Current build record

- Config: `configs/mt6261_usb_serial_defconfig`.
- Output: `build/out/mt6261-usb-serial/`.
- Toolchain: `arm-none-eabi-gcc (Arch Repository) 16.2.0`; GNU assembler
  2.47.20260726.
- `Image`: 977,504 bytes; SHA-256
  `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
- bFLT `/init`: 1,836 bytes; SHA-256
  `a75f633d9b4f4c74bf25610df830a7b7e0406639ae95f6b247c2f06dbb798da7`.
- Kernel ELF: text 901,788; data 72,492; BSS 48,336 bytes.
- Kernel linked RAM span: 1,025,840 bytes; runtime `MemTotal` measured on
  device: 3,016 KiB. These values describe separate image and runtime views.
- Host `make build` and `tools/mt6261/audit.py` passed. Build emitted old
  Linux 3.18/GCC 16 warnings, including RWX `vmlinux` LOAD segment; no new
  warning was assessed as a hardware result.
- The baseline serial image and the isolated q1 candidate are distinct
  artifacts. Host enumeration cannot identify which one was last running.
- Isolated keypad config `configs/mt6261_usb_serial_kpd_defconfig` builds a
  1,002,912-byte raw Image (SHA-256
  `407f6bc4b3f38590e27025e19604b4c8302e0e0bf6b05e2187dd79d928a8eb8f`),
  with ELF text/data/BSS 924,684/73,668/48,376 bytes. The embedded bFLT
  `/init` is 2,444 bytes (SHA-256
  `0a001fc508d2c0d47e1a74234da86d6ee6fa1439058c0fc11c87b75db80d3bc5`).
  The project ARMv5TE/CP15 audit passed. These are host results only; no
  keypad event has been seen on hardware.
- Isolated RTC config `configs/mt6261_usb_serial_rtc_defconfig` builds a
  994,112-byte raw Image (SHA-256
  `92937e7907683a385972eec7036c8e24fd136eeebf0c8c74d5f0649d201eca49`),
  with ELF text/data/BSS 913,524/73,100/48,436 bytes. The embedded bFLT
  `/init` is 2,512 bytes (SHA-256
  `ff134aa2337234c5a12cf1729410f98893e61bb9450fa766c7f392ee30c10f1f`).
  Host build and ARM audit passed. RTC behavior is unverified on hardware.
- Matched serial control `build/out/mt6261-usb-control/` embeds the same
  current `/init` as the isolated candidate. Its Image is 977,504 bytes,
  SHA-256 `1a09908418eebb70e5d0324edf1662a6a052d9b4a06633798c125543f6bb77af`;
  ELF text/data/BSS 901,788/72,836/48,336 bytes. Isolated
  `configs/mt6261_usb_serial_small_defconfig` output is 969,184 bytes,
  SHA-256 `498ff93ee294aeb181ff0be52cecddba8e9642e39e51b0eb3e60f91f19d13f64`;
  ELF text/data/BSS 890,184/72,556/40,048 bytes. Both images passed the
  project ARM audit. The candidate has SLOB and an 8 KiB printk buffer; no
  runtime or hardware result is claimed.

## Verified hardware baseline

- Device: Lava A3, MT6261, battery-installed RAM development.
- EP0 enumeration and EP1 bidirectional bulk transfer verified in prior
  sessions; generic gadget serial enumerated as `0525:a4a6`.
- Read-only host sysfs check at `2026-12-24T09:42:42Z` found Linux Gadget
  Serial `0525:a4a6` at full speed/configuration 1. Host libusb initialization
  was unavailable and no TTY node existed, so no live shell query was made.
- Interactive userspace commands returned actual Linux `/proc` and kernel log
  data. Measured `MemFree=1876 KiB`, `MemAvailable=1724 KiB`, `Slab=1020 KiB`,
  and `KernelStack=104 KiB` in one session.
- Duplicate text is confirmed in saved host output. Host traces show repeated
  payloads in separate completed bulk IN transfers; source layer remains
  unresolved.
- No shell history; arrow keys are passed as literal escape bytes.
- Live-session check at 2026-12-24 13:48:51 UTC: `lsusb` and USB sysfs had no
  MT6261 ID (`0525:a4a6` or `0e8d:0003`), and no host serial-bridge process
  was running. `journalctl -k` reported `usb 1-7: USB disconnect, device
  number 38` at 19:15:36 local time. The read-only check did not open or
  change a device interface; current phone power and last Linux image remain
  unknown. Raw host capture: ignored
  `build/out/mt6261/hardware/host-usb-state-20261224T134851Z.txt`.

## Current actionable work

The phone enumerated as BootROM `0e8d:0003`, but the read-only handshake and
the subsequent USB-007 boot command both failed before identification or RAM
transfer. Do not repeat the same transaction or assume the Linux gadget is
running. The USB-007 Image/package audit and automated ten-probe host harness
are ready; run them only after a new protocol-capable BootROM session. The
next safe work is host-side review of the existing candidates and test
tooling. Once a Linux session is actually available, collect read-only runtime
diagnostics before selecting another image. Then USB-007, the clock-corrected
SD-001 image, INPUT-001, RTC-001, MEM-002 and LED-001 remain queued; none are
verified by their host builds.

The layout validator passes 8 tests, transfer codec 11, trace auditor 5, and
the new regression harness orchestration test passes against a synthetic
bridge. Do not implement speculative R2 response parsing or sector writes.
BusyBox and the device transfer receiver remain blocked by missing NOMMU
toolchain/raw TTY support. External cache enablement remains blocked; see
`docs/CACHE_FEASIBILITY.md`.
Do not implement speculative R2 response parsing or sector writes. BusyBox
and the device transfer receiver remain blocked by missing NOMMU toolchain/raw
TTY support. External cache enablement remains blocked; see
`docs/CACHE_FEASIBILITY.md`. Continue Phase 09 read-only image/recovery review;
`flash_layout_audit.py` is host-only and cannot replace the pending handset
backup and NOR measurement.
There is no verified Linux cold-boot stage, installer, or flash-write backend.

## LavEmu campaign ledger

| ID | Task | State | Evidence / next action |
|---|---|---|---|
| E01-a | Repository/tool/evidence audit | `HOST_VALIDATED` | Local stock dump and BootROM image are confined to the pinned legacy submodule; legacy README warns dump contains device-unique NVRAM. No copies or generated derivatives were made. Ghidra/Rizin/QEMU/Renode are unavailable; Unicorn 2.1.4, Capstone 5.0.7 and ARM binutils are available. |
| E01-b | Sourced hardware specification seed | `IN_PROGRESS` | Added source-indexed SoC, memory, register, boot and flash docs plus JSON. Reconcile entries against subsystem reports and targeted disassembly; this is not a complete register contract. |
| E02-a | ARM/Thumb execution substrate | `HOST_VALIDATED` (limited) | Unicorn ARM926 backend runs short actual ARM/Thumb instruction sequences. CP15 MRC/MCR is rejected by Capstone code hook. CPU mode banking, exceptions, aborts and target fidelity remain unvalidated. |
| E02-b | Target memory/access enforcement | `HOST_VALIDATED` (limited) | 4 MiB PSRAM, 44 KiB SYSRAM and read-only 4 MiB erased NOR map from JSON. Bounds/overlap tests pass; all MMIO except the narrow LED model fails closed. |
| E02-c | PMU keypad LED, CIRQ and GPT init MMIO subset | `HOST_VALIDATED` (partial) | PMU values 0/3 only; CIRQ mask/status/EOI and GPT register init subset pass focused tests. GPT counters are static; no interrupts are generated. Virtual reset assumptions are documented in model comments. |
| E03-a | Direct raw Image entry | `EMULATOR_VALIDATED` (partial) | At 100k instructions guest trace checkpoint 4; at 1M, checkpoint 6 after CIRQ init and GPT setup. See `docs/emulation/KERNEL_BOOT.md`. This bypasses SYSRAM stage and BootROM. |
| E03-b | SYSRAM stage execution and virtual NOR boot | `TODO` | Loader code and direct-entry setup are not equivalent; stage CRC/copy/handoff and NOR startup remain untested/unimplemented. |
| E04–E11 | IRQ/timers through emulator regression and stock analysis | `TODO` | Dependency ordered in `docs/MASTER_ROADMAP.md`; no guest boot or peripheral model result claimed. |
