# LavOS Stage 0–3 unified backlog

Updated: 2026-12-27  |  Snapshot source: `ef31b29` (synced with [STAGE0_3_BACKLOG.json](STAGE0_3_BACKLOG.json))

This ledger deduplicates overlapping requirements across the roadmap, hardware queue, progress records, hardware specifications, emulator documentation, legacy research and source limitations. It records 61 canonical work items with per-item and per-artifact evidence classifications; hardware evidence is never transferred to a different hash.

Machine-readable source: [STAGE0_3_BACKLOG.json](STAGE0_3_BACKLOG.json).

## Snapshot counts

| State | Count |
|---|---:|
| `BLOCKED` | 2 |
| `DEFERRED` | 3 |
| `EMULATOR_VALIDATED` | 19 |
| `HARDWARE_PENDING` | 5 |
| `HARDWARE_VERIFIED` | 4 |
| `HOST_VALIDATED` | 5 |
| `IN_PROGRESS` | 22 |
| `TODO` | 1 |
## Campaign items

### C01

#### S0-02 — Reconcile the MT6261 hardware specification and register provenance across stock source, legacy code, Linux drivers and emulator assumptions.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C01 §§9–10; docs/hardware/*; docs/HANDOFF.md
- **Dependencies:** S0-03, S0-06
- **Acceptance criteria:** Each register claim states address, width, reset, bit semantics, read/write behavior, provenance, physical evidence, emulator assumption and unresolved semantics without invented values.
- **Implementation:** docs/hardware/mt6261-spec.json; docs/hardware/REGISTER_MAP.md; tools/validate_hardware_spec.py
- **Test evidence:** Expanded 48-register register_detail fields and peripheral model inventory; python3 tools/validate_hardware_spec.py passes; tools.test_validate_hardware_spec plus firmware literal-xref tests pass 12/12. docs/HARDWARE_EVIDENCE.md now reconciles inherited/source, physical, and emulator evidence for CPU/clock, CIRQ/GPT, memory/cache/MPU, LCD, keypad, SD, RTC, DSP/audio, and optional peripherals. Exact active clocking, board population, calendar interpretation, and several register semantics remain open.
- **Artifact identity:** Updated docs/hardware/mt6261-spec.json; validator result at source worktree; no private firmware dump included.
- **Remaining blocker:** Exact active PLL/GPT frequencies, complete RAM reservations, panel and board revision identity, multi-key rollover, valid RTC month interpretation, DSP firmware/mailbox operation, optional component population, and several register reset/access semantics still require source or physical evidence.

#### S0-03 — Resolve memory map, SYSRAM size discrepancy, usable PSRAM boundaries and reservations.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C01 §§9,11; docs/hardware/MEMORY_MAP.md; docs/HANDOFF.md
- **Dependencies:** S0-02
- **Acceptance criteria:** Reconcile address span and reported size, identify Linux-visible RAM and reservations from source plus logs, and report measured usable memory.
- **Implementation:** docs/hardware/MEMORY_MAP.md; docs/MEMORY_FEASIBILITY.md; kernel machine memory setup
- **Test evidence:** Physical MemTotal 2400 KiB on b7479550; SYSRAM source reports 44 KiB span versus historical 52 KB ceiling.
- **Artifact identity:** Physical comparison Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** SYSRAM historical discrepancy and complete reservation attribution need source-backed resolution.

#### S0-04 — Complete ARM7EJ-S/ARMv5TEJ kernel entry, ARM/Thumb, exception, IRQ, SVC, stack and NOMMU compatibility audit.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C01 §11; docs/CPU_COMPATIBILITY.md; docs/CORE_BRINGUP.md
- **Dependencies:** S0-02, S0-03
- **Acceptance criteria:** Audit emitted instructions and entry ABI, run bounded ARM execution tests for transitions/exceptions/SVC/stack preservation, and distinguish validated behavior from Unicorn approximation.
- **Implementation:** Linux 3.18.140 ARM NOMMU port; kernel `tools/mt6261/audit.py`; native mapped-code `tools/mt6261/audit_armv5te_bflt.py`; emulator/lavemu/cpu.py
- **Test evidence:** `PYTHONPATH=emulator python3 -m unittest emulator.tests.test_cpu -v` passes 27/27 as a CPU-model check. Fresh application of all 56 patches and a deterministic clean kernel build passed the linked-image audit; see `docs/evidence/product/kernel-patch-isa-audit-e1e7570.json`. Exact native ELF/bFLT audits now pass five fixtures and report zero unsupported findings for RAM/PIC LavShell, standard/PIC BusyBox, and all 11 HWA payloads after hidden unused EHABI personality stubs were added. Actual Linux guest direct BusyBox true/false and PTY pass; Hush external-child, redirection, and pipeline tests still exit by signal 11 (139). Physical ARM7EJ-S behavior is not inferred from LavEmu.
- **Artifact identity:** GUI development Image SHA-256 `ddccf7d98e790286ee17054819136e0d1033eb961a8953202bc919c8b570f1c1`; config SHA-256 `44724596673821bc12ca0a0c727d91f5fec405032b2156e11f8d5015b673f01c`.
- **Remaining blocker:** Physical ARM7EJ-S instruction and exception cases, complete CPU-instruction path audit, and full exception fidelity remain open. PIC/GOTPIC BusyBox guest execution is not validated; Hush external-child execution is failing in the actual Linux LavEmu guest.

#### S0-05 — Validate timer progression, IRQ entry/return, status acknowledgement and wrap behavior against elapsed host time.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C01 §11; docs/CORE_BRINGUP.md; docs/KNOWN_HARDWARE_ISSUES.md
- **Dependencies:** S0-04
- **Acceptance criteria:** Demonstrate bounded physical and actual-guest timer progress, measured elapsed-time agreement, counter wrap behavior and correct IRQ state preservation.
- **Implementation:** MT6261 GPT/CIRQ drivers; emulator timer and CIRQ models
- **Test evidence:** GPT unit cases validate IRQ status acknowledgement, exact virtual cadence and 32-bit wrap in emulator/tests/test_cpu.py; all 27 CPU tests pass. `capture_timing.py` now timestamps command completion and every received lavtime sample, reports an explicitly unadjusted USB/line-batching residual, and checks for lost sample lines. Its 5 host tests pass. The owner-operated [Campaign C batch](acceptance/CAMPAIGN_C_BATCH.md) now runs 60 s and 180 s captures. Physical matched host-clock measurement and wrap results are still pending.
- **Artifact identity:** Physical Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** No retained matched elapsed-time measurement or wrap test is cited.

#### S0-06 — Extend stock firmware static analysis for initialization functions and call relationships across required peripherals.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C01 §10; docs/hardware/FIRMWARE_REVERSE_ENGINEERING.md; docs/LEGACY_INTEGRATION.md
- **Dependencies:** S0-02
- **Acceptance criteria:** Report source-referenced function boundaries, call edges and literal references for clock, RAM, LCD, USB, MSDC, RTC, keypad, battery, power, audio, NOR and metadata; label references separately from proven accesses.
- **Implementation:** tools/firmware_literal_xrefs.py; tools/test_firmware_literal_xrefs.py; references/re-mt6261 at 630d5e3652751ba615e855f7d25c2177e86890c7
- **Test evidence:** Four synthetic literal-xref tests pass; current bounded scanner cross-checks selected LCD literals and does not establish dereferences. The pinned stock RE2 FM/camera report identifies ALICE_2 FM transport and GC6133/GC6153 camera paths; the BT/audio report documents stock BT protocol/patch paths. This is firmware evidence only: it does not establish component population or successful physical operation. See the updated capability boundaries in `docs/hardware/FIRMWARE_REVERSE_ENGINEERING.md`.
- **Artifact identity:** Pinned public source revision 630d5e3652751ba615e855f7d25c2177e86890c7; private dump data must not be copied to public outputs
- **Remaining blocker:** Function recovery and systematic cross-peripheral tracing remain incomplete; source licensing must be reviewed before reuse.

#### S1-01 — Preserve and validate the established RAM-only BootROM to SYSRAM stage to Linux handoff path.

- **State / priority:** `HARDWARE_VERIFIED` / P0
- **Originating requirement:** C01/C12; P3-001; docs/BOOT_ARCHITECTURE.md
- **Dependencies:** S0-04
- **Acceptance criteria:** Artifact validation/readback succeeds and the identified Image reaches Linux userspace on the physical phone without persistent writes.
- **Implementation:** tools/mt6261/lavos_boot.py; tools/mt6261/stage.S; tools/lavflash.py
- **Test evidence:** 2026-12-26 integrated physical boot, LavBoot, lavinit/lavsh and USB console are logged in docs/HARDWARE_BRINGUP_LOG.md.
- **Artifact identity:** Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; stage SHA-256 2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3
- **Remaining blocker:** This proves RAM boot only, not cold or persistent boot.

#### S2-10 — Recover stock initialization function boundaries and call/xref findings for source-backed hardware documentation.

- **State / priority:** `IN_PROGRESS` / P2
- **Originating requirement:** C01 §10; C09; docs/hardware/FIRMWARE_REVERSE_ENGINEERING.md
- **Dependencies:** S0-06
- **Acceptance criteria:** Report only supported function/call relationships and literal references with provenance; keep private firmware data out of public artifacts.
- **Implementation:** tools/firmware_literal_xrefs.py; pinned legacy source reports
- **Test evidence:** Literal xref tooling has four synthetic host tests; systematic function recovery is open.
- **Artifact identity:** Public legacy source pin 630d5e3652751ba615e855f7d25c2177e86890c7
- **Remaining blocker:** No complete function boundary/call graph for requested init paths.

### C02

#### S1-02 — Complete and validate physical USB gadget control and endpoint behavior, including EP0 selection and acknowledgement semantics.

- **State / priority:** `HARDWARE_PENDING` / P0
- **Originating requirement:** C02 §12; USB-008/009; docs/USB_CONSOLE_ROADMAP.md
- **Dependencies:** S1-01
- **Acceptance criteria:** Physical GET_DESCRIPTOR, SET_ADDRESS, SET_CONFIGURATION, status and endpoint acknowledgement pass with exact traces and bounded timeout recovery.
- **Implementation:** drivers/usb/gadget/udc/mt6261_udc.c; emulator USB guest fixtures
- **Test evidence:** EP0 correction has actual Linux guest/emulator evidence; USB-009 physical silicon test remains pending in docs/PENDING_HARDWARE_TESTS.md.
- **Artifact identity:** Isolated USB artifact Image SHA-256 63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81; not physically verified
- **Remaining blocker:** No physical EP0 test log for the corrected isolated configuration.

#### S1-03 — Validate EP1 in-flight ownership, interrupt acknowledgement, queue handling, packet boundaries and sequential serial integrity.

- **State / priority:** `HARDWARE_VERIFIED` / P0
- **Originating requirement:** C02 §§12–13; USB-008/010; docs/USB_CONSOLE_ROADMAP.md
- **Dependencies:** S1-01
- **Acceptance criteria:** Identified artifact returns exact independent payloads without duplication, truncation or loss over repeated commands and varied response lengths.
- **Implementation:** EP1 in-flight guard patch 0021; tools/mt6261/usb_serial_regression.py; tools/mt6261/usb_trace_audit.py
- **Test evidence:** USB-007 physical run: 100/100 exact fixed responses plus varied replies; docs/PENDING_HARDWARE_TESTS.md and docs/HARDWARE_BRINGUP_LOG.md.
- **Artifact identity:** USB-007 Image SHA-256 c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2; this evidence is not transferred to other hashes
- **Remaining blocker:** Concurrent bidirectional traffic, packet edge cases and physical reconnect are not covered by the sequential run.

#### S1-04 — Run deterministic USB stress, concurrent traffic, interruptions, reconnect and bounded stability acceptance.

- **State / priority:** `HARDWARE_PENDING` / P1
- **Originating requirement:** C02 §13; USB-007/010; docs/USB_CONSOLE_ROADMAP.md
- **Dependencies:** S1-03
- **Acceptance criteria:** Reusable harness detects byte mismatch, duplicate, loss, unexpected reset, stall and memory growth over size/queue sweeps and cable reconnect.
- **Implementation:** tools/mt6261/usb_serial_regression.py; tools/mt6261/usb_trace_audit.py
- **Test evidence:** Existing sequential fixed and varied payload evidence is retained; concurrency and cable-reconnect results are explicitly open.
- **Artifact identity:** Current evidence uses USB-007 Image SHA-256 c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2
- **Remaining blocker:** Physical reconnect requires an operator session; no concurrent stress transcript exists.

#### S1-05 — Integrate the LXF1 receiver with a raw Linux USB TTY, response queue and bounded transfer lifecycle.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C02 §§14–15; USB_TRANSFER_PROTOCOL.md; userspace/lavxfer/*
- **Dependencies:** S1-03, S3-03, S3-04
- **Acceptance criteria:** Target receiver handles BEGIN/DATA/COMMIT, ACK/ERROR, retry/duplicates, timeout, interrupted cleanup, destination validation, bounded memory and integrity on raw TTY.
- **Implementation:** tools/mt6261/userspace/lavxfer_tty.c (raw termios TTY receiver); tools/mt6261/test_lavxfer_tty.py (4/4 host E2E); tools/mt6261/run_lxf1_usb_guest.py (actual Linux guest ttyGS0 USB transfer)
- **Test evidence:** ACTUAL LINUX GUEST ttyGS0 LXF1 PASS: 48,428,030 insts, 82.37 s, guest_error=None on minimal-recovery 0c9059c3 + v3 SD 6f8498fa. Sent 300 B non-repeating binary w/ embedded NULs in <=64 B USB EP1 OUT chunks (5 frames); decoded 5/5 binary ACK frames over EP1 IN; lavxfer_tty restored termios and returned exec exit=0 to lavos#; guest /bin/md5sum /tmp/xfer.bin matched independent MD5 aff9f54d543bf0c7bfe4cb9bf0b32aa9. Post-transfer meminfo: 2400/1072/1248 KiB (Unevictable 0 kB, Slab 484 kB). Evidence: docs/evidence/STAGE0_3/emulator-gateb-lxf1-usb-guest.json.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; lavxfer_tty.bflt 2f7253e630b01bd4e1ec23d3a05a462f588e43e356a21fd9cbfd9f45aa0ae23b; hardware_verified=false
- **Remaining blocker:** Physical RAM-backed USB transfer and cable reconnect test remain pending.

#### S1-06 — Demonstrate host-to-guest LXF1 transfer and exact physical RAM-backed file acceptance.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C02 §15; XFER-001; P3-006
- **Dependencies:** S1-05, S1-04
- **Acceptance criteria:** Independent oracle verifies empty/text/binary/large/chunked data, checksum rejection, retries, interruption cleanup, destination rules and throughput on emulator and physical RAM destination.
- **Implementation:** tools/mt6261/userspace/lavxfer_tty.c (raw termios TTY receiver); tools/mt6261/test_lavxfer_tty.py (4/4 host E2E); tools/mt6261/run_lxf1_usb_guest.py (actual Linux guest ttyGS0 USB transfer)
- **Test evidence:** ACTUAL LINUX GUEST ttyGS0 LXF1 PASS: 48,428,030 insts, 82.37 s, guest_error=None on minimal-recovery 0c9059c3 + v3 SD 6f8498fa. Sent 300 B non-repeating binary w/ embedded NULs in <=64 B USB EP1 OUT chunks (5 frames); decoded 5/5 binary ACK frames over EP1 IN; lavxfer_tty restored termios and returned exec exit=0 to lavos#; guest /bin/md5sum /tmp/xfer.bin matched independent MD5 aff9f54d543bf0c7bfe4cb9bf0b32aa9. Post-transfer meminfo: 2400/1072/1248 KiB (Unevictable 0 kB, Slab 484 kB). Evidence: docs/evidence/STAGE0_3/emulator-gateb-lxf1-usb-guest.json.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; lavxfer_tty.bflt 2f7253e630b01bd4e1ec23d3a05a462f588e43e356a21fd9cbfd9f45aa0ae23b; hardware_verified=false
- **Remaining blocker:** Physical RAM-backed USB transfer and cable reconnect test remain pending.

### C03

#### S1-07 — Complete LCD/framebuffer behavior, color/orientation/clipping/readback, concurrent activity and lightweight LavBoot readability.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C03 §16; P3-003/004; docs/LCD_EARLY_CONSOLE.md
- **Dependencies:** S1-01
- **Acceptance criteria:** Physical and guest tests cover RGB565 order, corners, clipping, full/partial updates, framebuffer readback, USB coexistence and bounded performance; boot text wraps and scrolls legibly.
- **Implementation:** LavBoot console and MT6261 fbdev driver; emulator/lcd_probe.py and LavEmu LCD model
- **Test evidence:** Physical integrated fb0/fbr/fbg/fbt and visible printk verified; owner reports printk lines are mixed and untidy. No full performance/readback campaign.
- **Artifact identity:** Integrated Image SHA-256 3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5 and accepted Stage 3 Image b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** Readability polish, full color/readback and measured performance remain open.

#### S1-08 — Retain all 20 verified individual keypad mappings and classify simultaneous 1+2 behavior with raw matrix evidence.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C03 §17; INPUT-001; docs/PHASE07_INPUT_AUDIT.md
- **Dependencies:** S1-01
- **Acceptance criteria:** Compare raw matrix, Linux events, legacy mapping and scan/debounce output; determine physical rollover versus driver/transport artifact without changing verified single-key map absent evidence.
- **Implementation:** MT6261 keypad driver; emulator input fixture; tools/mt6261/keypad_audit.py
- **Test evidence:** All 20 individual keys were physically verified. Repeated simultaneous 1+2 yielded 2+4 and shares KPD_MEM2 word with 3; cause unresolved.
- **Artifact identity:** Physical individual-key results and repeated rollover samples are retained in docs/HARDWARE_BRINGUP_LOG.md; exact isolated artifact hashes are listed there
- **Remaining blocker:** No conclusive raw scan-versus-event trace distinguishes rollover, scan timing and transport corruption.

#### S1-09 — Validate corrected native keypad LED sysfs path, error reporting and repeated physical toggles.

- **State / priority:** `HARDWARE_VERIFIED` / P1
- **Originating requirement:** C03 §18; LED-001; STAGE3 acceptance
- **Dependencies:** S1-01
- **Acceptance criteria:** Open /sys/class/leds/lavos:keypad/brightness, report errno on failure, toggle on/off repeatedly and confirm native LED class behavior without peripheral regression.
- **Implementation:** userspace/lavsh.c LED path uses lavos:keypad; LED class driver
- **Test evidence:** Physical repeated ledon/ledoff cycles passed with LCD/fbdev/USB coexistence in docs/HARDWARE_BRINGUP_LOG.md.
- **Artifact identity:** Image SHA-256 5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297; later Stage 3 Image b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754 contains accepted LavSH correction
- **Remaining blocker:** none

#### S1-10 — Interpret RTC fields and validate stable read-only calendar snapshots while preserving invalid hardware values.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C03 §19; RTC-001; docs/PHASE07_RTC_AUDIT.md
- **Dependencies:** S0-02
- **Acceptance criteria:** Document field widths/masks/encoding, read progression and snapshot consistency; Linux reports invalid month rather than fabricating a date; emulator calendar-setting tests are isolated.
- **Implementation:** MT6261 RTC driver; emulator RTC invalid-month fixture
- **Test evidence:** Physical seconds progression is recorded; month=0 yields -EINVAL; read masks match pinned legacy source. No physical writes performed.
- **Artifact identity:** Read-only physical session and candidate hashes in docs/HARDWARE_BRINGUP_LOG.md and docs/PHASE07_RTC_AUDIT.md
- **Remaining blocker:** Full calendar register semantics and valid date fields are not established; physical setting remains deferred.

### C04

#### S2-01 — Enforce ARM7EJ-S execution restrictions in LavEmu and test ARM/Thumb, CPSR, unsupported instructions and exception boundaries.

- **State / priority:** `HOST_VALIDATED` / P0
- **Originating requirement:** C04 §20; docs/emulation/ARCHITECTURE.md
- **Dependencies:** S0-04
- **Acceptance criteria:** Strict execution rejects unsupported CP15 and unsupported modes while tests cover supported instruction/state transitions and bounded faults; limitations are explicit.
- **Implementation:** emulator/lavemu/cpu.py; emulator/tests/test_cpu.py
- **Test evidence:** Focused actual ARM/Thumb tests and CP15/mode rejection are documented; backend is ARM926 Unicorn, not full ARM7EJ-S.
- **Artifact identity:** LavEmu source at snapshot commit 4b2b778
- **Remaining blocker:** Full ARM7 exception/abort fidelity and silicon comparison remain incomplete.

#### S2-02 — Validate strict versus accelerated equivalence, timer progression and performance using matched guest workloads.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C04 §20; docs/emulation/ARCHITECTURE.md; docs/emulation/KERNEL_BOOT.md
- **Dependencies:** S2-01, S2-03
- **Acceptance criteria:** Matched workloads produce equivalent guest results and transparent instruction/timing counters; no instruction skipping is used for speed claims.
- **Implementation:** Strict and accelerated LavEmu execution profiles
- **Test evidence:** Existing actual guest results and timing notes are available, but reports include unmatched historical workloads and synthetic timer cadence.
- **Artifact identity:** See per-run JSON in build/out and docs/emulation/KERNEL_BOOT.md
- **Remaining blocker:** No comprehensive matched equivalence and counter-wrap acceptance suite.

#### S2-03 — Complete actual Linux guest IRQ/timer/MMIO handling and bounded guest-visible progression tests.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C04 §§20,23; docs/emulation/KERNEL_BOOT.md
- **Dependencies:** S2-01
- **Acceptance criteria:** Actual guest receives modeled IRQs, advances uptime and services supported device paths; unsupported MMIO fails closed with PC/address/width/direction.
- **Implementation:** emulator/lavemu/bus.py; emulator/lavemu/cpu.py; emulator/lavemu/kernel_probe.py
- **Test evidence:** Full bounded actual Linux guest run reached trace checkpoint “init execution attempt” at 60,007,352 instructions, completed modeled USB EP0 enumeration, issued 63 virtual MSDC commands, and had no guest error. Machine-readable result: docs/evidence/STAGE0_3/emulator-basic-stage3.json. Hardware remains separate.
- **Artifact identity:** Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; 60,007,352 guest instructions; 83.271942 host seconds.
- **Remaining blocker:** Complete peripheral and exception fault coverage remains open.

#### S2-04 — Complete evidence-backed peripheral models for USB, LCD, keypad, RTC, MSDC, NOR/SFI, cache/MPU, battery/power and audio.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C04 §21; docs/emulation/*; docs/hardware/mt6261-spec.json
- **Dependencies:** S0-02, S0-06
- **Acceptance criteria:** Model only documented or explicit synthetic fixtures, preserve fail-closed unknown semantics, and distinguish host unit tests from actual guest execution.
- **Implementation:** emulator/lavemu/bus.py; sdcard.py; nor.py; storage.py; LCD and input fixtures
- **Test evidence:** Actual guest slices exist for USB, LCD, keypad, LED, RTC and MMC initialization; multiple models remain host-only or synthetic.
- **Artifact identity:** Per-subsystem artifacts in build/out; no single complete peripheral profile
- **Remaining blocker:** No evidence-backed complete register/behavior contract for cache, MPU, PMU and audio.

#### S2-05 — Complete interactive desktop frontend acceptance with an actual Linux guest and verify lifecycle and user-visible I/O.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C04 §22; docs/emulation/*; PRE_STAGE3_ACCEPTANCE
- **Dependencies:** S2-03, S2-04
- **Acceptance criteria:** Launch desktop UI and verify live LCD, keypad/keyboard, serial, LED, pause/resume/reset/shutdown, worker cleanup, error display and responsiveness.
- **Implementation:** emulator/lavemu/frontend.py (cooperative QTimer stepping, LCD frame cache, msdc_controller);; tools/lavemu_frontend_acceptance.py (KPLED register filter, help/ledon/ledoff queue, last_error reporting).
- **Test evidence:** Visible Wayland desktop acceptance 16/16 PASS (docs/evidence/STAGE0_3/emulator-gatef-wayland-frontend.json): 36,906,003 insts in 55.039 s, LCD active, KPLED [3, 0] events, USB serial LavOS shell prompt, pause/resume/reset/shutdown clean.
- **Artifact identity:** Image SHA-256 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; commit 65a49b3
- **Remaining blocker:** none

#### S2-06 — Extend unified acceptance into clearly separated quick, full guest, peripheral, frontend, writable-storage, persistent-boot and physical evidence modes.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C04 §23; C12 §§57,61
- **Dependencies:** S2-03, S2-04
- **Acceptance criteria:** Every mode is bounded, machine-readable, nonzero on mandatory failure and reports pass/fail/skip/blocked without silently promoting unavailable tests.
- **Implementation:** tools/lavos_acceptance.py
- **Test evidence:** Updated runner passes 18 quick host acceptance records, the 60M-instruction actual Linux guest profile, and all 6 SYSRAM stage self-test cases. Full specialized mode matrix remains incomplete. Machine-readable result: docs/evidence/STAGE0_3/emulator-basic-stage3.json.
- **Artifact identity:** build/out/stage3-final-acceptance-quick.json from pre-campaign baseline
- **Remaining blocker:** Full guest and specialized mode integration remains incomplete.

#### S2-07 — Preserve and extend virtual NOR/SFI fixtures with read-only base, COW integrity and explicit synthetic profiles.

- **State / priority:** `HOST_VALIDATED` / P1
- **Originating requirement:** C10/C11; docs/emulation/NOR_MODEL.md; docs/emulation/SD_MODEL_ASSUMPTIONS.md
- **Dependencies:** S0-02
- **Acceptance criteria:** Fault tests cover record integrity, append recovery, bounds, profile distinction and no base mutation; unknown physical semantics remain fail-closed.
- **Implementation:** emulator/lavemu/nor.py; emulator/lavemu/storage.py; SFI PIO fixture
- **Test evidence:** NOR helper, overlay recovery, virtual XIP instruction and explicit SFI-profile host tests are recorded in docs/MASTER_ROADMAP.md.
- **Artifact identity:** Disposable host fixtures only; no physical NOR write evidence
- **Remaining blocker:** Linux guest controller integration and proven hardware semantics are absent.

### C05

#### S3-01 — Complete BusyBox 1.36.1 applet dispatch, links, PATH and actual applet execution in NOMMU guest.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C05 §24; Stage 3 GATE 1; docs/STAGE3_PROGRESS.md
- **Dependencies:** S3-03, S3-06
- **Acceptance criteria:** Audited bFLT runs configured applets through links or equivalent dispatch with correct PATH, output and exit codes.
- **Implementation:** tools/mt6261/toolchain/build_busybox_nommu.sh; ROMFS rootfs generator
- **Test evidence:** On minimal-recovery 0c9059c3: exec_repro PASSED 7/7 external applet executions including true (exit=0), false (exit=1), echo (ARG-OK, exit=0), env (PATH=/bin:/sbin HOME=/, exit=0), and pipe-echo (PIPE-CHILD-OK, exit=0, sig=0). hush confirmed rc=1 for false and rc=0 for true.
- **Artifact identity:** Build artifact under ignored build/out; exact hash needs campaign manifest capture
- **Remaining blocker:** Full multi-applet sweep and physical BusyBox execution remain open.

#### S3-02 — Validate interactive BusyBox hush shell behavior, built-ins, redirection, pipelines, scripts, child execution and exit status.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C05 §24; Stage 3 GATE 1
- **Dependencies:** S3-01, S3-03
- **Acceptance criteria:** Actual guest maintains interactive hush across repeated commands and demonstrates supported built-ins, I/O redirection, pipelines, scripts, errors and child exit status.
- **Implementation:** BusyBox 1.36.1 hush (ENABLE_HUSH_ECHO=1, ENABLE_HUSH_TEST=1, d9c3dc1e...) running on minimal-recovery kernel 0c9059c3 (-131,072 B RAM initramfs)
- **Test evidence:** Root cause of RAM bFLT rc=139/SIGSEGV is proven: `fs/binfmt_flat.c:605` allocates an order-6 (256 KiB) contiguous block per `FLAT_FLAG_RAM` BusyBox instance; the larger HWA initramfs can exhaust contiguous PSRAM and `flush_old_exec()` converts the failed image load to SIGSEGV. The minimal-recovery run validated execve/execvp true/false/echo/env and a single-child pipe; hush built-ins, exit status and redirection passed. A new actual Linux LavEmu guest now passes two GOTPIC BusyBox Hush `echo | grep` pipelines from direct virtual NOR. The shell and four applet execs map text at `0x10191140`, each with a 32 KiB private block. Evidence: `docs/evidence/optimization/busybox-gotpic-hush-pipeline-guest.json`. The full RAM-copy HWA profile still reproduces pipeline exit 139 and concurrent-child failure because it cannot meet the simultaneous order-6 allocation demand.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9 (1,599,840 B); v3 SD 6f8498fab5b06163d1bde155d7c68812b36f5f3d617339aa3ea9d19e7f2b2f4b; exec_repro.bflt c80c21e25b3dd096dab00feaecfd850e9f29820a021ee3083a369772479981dd
- **Remaining blocker:** Shared-text GOTPIC pipeline now passes in a virtual NOR guest. Normal product-rootfs applet discovery/shell integration, broader applet/script coverage, and physical ARM7EJ-S acceptance remain open; the RAM-copy HWA profile remains constrained for concurrent BusyBox allocations.

#### S3-03 — Regression-test native bFLT ABI, uClibc startup, argument/environment layout, relocations, memory, syscalls and child process semantics.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C05 §25; docs/userspace/APPLICATION_ABI.md
- **Dependencies:** S0-04
- **Acceptance criteria:** Actual Linux guest validates argc/argv/envp, stack alignment, relocation/data/BSS, allocation, fd/error/exit, signals and vfork/exec repeatedly; physical smoke is separate.
- **Implementation:** tools/mt6261/userspace/lavos_crt0.S; tools/mt6261/audit_bflt.py; uClibc-ng target builds
- **Test evidence:** LIBC-3B actual guest passed argc/argv, envp, malloc/realloc/free, errno, procfs, file I/O, clock_gettime and vfork/waitpid.
- **Artifact identity:** Guest result build/out/stage3b-libc-smoke-report.json (hardware_verified=false); physical Image b747 did not include this dedicated test evidence
- **Remaining blocker:** Physical dedicated native libc and repeated process smoke fixture remains pending.

#### S3-04 — Complete LavInit PID 1 lifecycle/reaping/recovery and improve LavSH error reporting and existing hardware commands.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C05 §26; docs/userspace/APPLICATION_ABI.md; Stage 3 acceptance
- **Dependencies:** S3-03, S3-06
- **Acceptance criteria:** Actual guest covers PID1 child reaping, failed init/exec recovery, mount ordering, errno messages, controlled shutdown where supported and hardware command paths.
- **Implementation:** tools/mt6261/userspace/lavinit.c; tools/mt6261/userspace/lavsh.c (child STDIN/STDOUT/STDERR dup2 to tty_fd, multi-arg argv[16], PATH=/bin:/sbin:/mnt/bin)
- **Test evidence:** Physical b747 session ran lavinit/lavsh; emulator 4c3fc9f9 passed primary SD root transition + 6/6 recovery matrix + echo applet. Updated lavsh.bflt (22,244 B, 150 relocs, SHA-256 c66f247290e2f9dfe83b197db3a446044e896b9f3569e488ae18ea79e21e1baa) adds child stdin routing and multi-arg exec for interactive hush.
- **Artifact identity:** lavsh.bflt SHA-256 c66f247290e2f9dfe83b197db3a446044e896b9f3569e488ae18ea79e21e1baa; packaged in fixture db0deaef...
- **Remaining blocker:** Actual guest and physical interactive hush run with updated lavsh.bflt remains open.

#### S3-05 — Demonstrate native BusyBox, interactive shell, libc, child processes, RAM file operations and scripts on the actual phone.

- **State / priority:** `HARDWARE_PENDING` / P0
- **Originating requirement:** C05 §27; C12 §58; P3-001..009
- **Dependencies:** S3-01, S3-02, S3-03, S3-04
- **Acceptance criteria:** A hash-identified RAM-only fixture passes the native userspace sequence without physical SD writes and records memory/runtime.
- **Implementation:** Stage 3 physical lavinit/lavsh fixture exists; dedicated BusyBox/libc fixture does not have hardware evidence
- **Test evidence:** Physical b747 ran LavInit/LavSH commands; BusyBox and dedicated libc smoke are emulator-validated only.
- **Artifact identity:** Candidate physical baseline Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; dedicated userspace fixture hash not recorded
- **Remaining blocker:** No physical BusyBox/hush/libc fixture acceptance transcript.

### C06

#### S1-11 — Preserve physical read-only SDHC support and perform filesystem reads only from an existing supported card without writes.

- **State / priority:** `HARDWARE_VERIFIED` / P0
- **Originating requirement:** C06 §31; SD-001/002; P3-005
- **Dependencies:** S0-02
- **Acceptance criteria:** Read-only card identification, partitions and repeatable CMD17 data pass with independent CRC/oracle and no writes; physical filesystem mount evidence is separate.
- **Implementation:** drivers/mmc/host/mt6261-msdc.c; CONFIG_MMC_MT6261_RO; docs/SD_INVESTIGATION.md
- **Test evidence:** SD-001B/C verified CMD0 through CMD13 and 11 repeated CMD17 reads on SD32G; no filesystem mount is claimed.
- **Artifact identity:** SD-002 physical artifact 8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f; distinct from b7479550 Stage 3 Image
- **Remaining blocker:** Physical read-only ROMFS fixture/mount is not available; old CMD0 failures are superseded by later SD-002 evidence and retained historically.

#### S3-06 — Generate deterministic ROMFS system image with executables, applet dispatch, config, init, recovery, LXF1/LavVM and full manifest.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C06 §§28,30; docs/STAGE3_FILESYSTEMS.md
- **Dependencies:** S3-01, S3-04
- **Acceptance criteria:** Generated image is deterministic and includes required paths, modes, hashes, executable formats and provenance; guest validates files and execution.
- **Implementation:** tools/mt6261/build_rootfs.py; tools/mt6261/mkromfs.py; rootfs manifest
- **Test evidence:** Deterministic system-rootfs-sd.img rebuilt with updated lavsh.bflt (c66f2472...) and new lavxfer_tty.bflt (2f7253e6...), 36+1 BusyBox applet symlinks, and full provenance manifest. Prior fixture 1cdb4793... passed primary SD root and echo applet on guest 4c3fc9f9.
- **Artifact identity:** Latest system-rootfs-sd.img SHA-256 db0deaef95628f0e899c944a3863d06592eb85a1d288e185eeadad378dfa50f6; initramfs.list SHA-256 d79d21d9d6f09c356f309b9cc44507856bc5e682bdb15004744b983aed676682
- **Remaining blocker:** Full multi-applet and physical read-only fixture acceptance remain separate.

#### S3-07 — Provide an actual SD-backed primary root filesystem transition with minimal RAM recovery and actionable failure diagnostics.

- **State / priority:** `EMULATOR_VALIDATED` / P0
- **Originating requirement:** C06 §§28–29; Stage 3 root gate
- **Dependencies:** S3-06, S1-11
- **Acceptance criteria:** Actual guest proves root identity/device/type and executes native init from primary SD root; missing/invalid SD, filesystem, init or executable enters useful RAM recovery.
- **Implementation:** RAM initramfs LavInit mounts the synthetic SD ROMFS read-only, prepares /dev, /proc, /sys and capped /tmp, moves the root mount, changes process root, and execs the SD LavInit; RAM LavSH remains the fallback.
- **Test evidence:** Actual Linux guest on 4c3fc9f9 passed primary SD ROMFS root transition (root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275) AND all 6 recovery cases (no-card, invalid-partition-table, invalid-romfs, missing-init, missing-shell, bad-init-executable) stayed on RAM recovery root with zero errors. Evidence: docs/evidence/STAGE0_3/rootfs/emulator-rootfs-apps-meminfo-acceptance.json and emulator-recovery-matrix-4c3fc9f9.json.
- **Artifact identity:** Image SHA-256 4c3fc9f98337e1d9404e76ca16c107c67140d0e308e3f098c79acf8e7161ac6f; system-rootfs-sd.img SHA-256 1cdb4793a5777e6a1357fb9db071da8c3644b36cb1d0777535baa59508c3a336; hardware_verified=false.
- **Remaining blocker:** Physical SD root acceptance requires a compatible read-only card; no physical storage writes authorized.

#### S3-08 — Inspect physical SD layout read-only and validate filesystem access without exposing private card contents.

- **State / priority:** `HARDWARE_PENDING` / P1
- **Originating requirement:** C06 §31; P3-005
- **Dependencies:** S1-11
- **Acceptance criteria:** Read-only inspection identifies supported partition/filesystem and performs bounded access on a non-sensitive fixture or harmless metadata only.
- **Implementation:** Native read-only MMC driver; ROMFS host generator
- **Test evidence:** Physical SD is detected/read; no physical ROMFS mount or filesystem read acceptance is documented. Card was not modified.
- **Artifact identity:** Physical SD-002 artifact SHA-256 8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f
- **Remaining blocker:** Existing card filesystem suitability is unknown; do not write or expose user files.

### C07

#### S3-09 — Implement isolated native virtual MMC guest write path with CMD24, protection, bounds, FIFO, completion and fault handling.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C07 §32; docs/STAGE3_PHYSICAL_SD_WRITE_READINESS.md
- **Dependencies:** S1-11
- **Acceptance criteria:** Actual Linux guest write config and virtual card cover write protection, CMD24, data FIFO, busy completion, CRC/timeout/interruption/bounds and readback while normal physical config stays RO.
- **Implementation:** patches/0040-mmc-mt6261-virtual-only-cmd24.patch (default n, #ifdef CONFIG_MMC_MT6261_VIRT_RW), configs/mt6261_virt_sd_rw_defconfig, tools/mt6261/build_ext2_fixture.py, tools/mt6261/userspace/ext2_rw_probe.c, MsdcController(allow_cmd24_write=True) isolated under build/out/virt-only/
- **Test evidence:** ACTUAL LINUX GUEST ext2 RW PASS (EXT2-RW-3D: PASS): 65,008,887 insts, err=None, cmd17=46, cmd24=38 on 14ad3f81... with disposable ext2-data-4096-run.img (7f6c56d1...). Verified seed read, create, modify, rename, mkdir+nested write, unlink, sync, umount RW, remount RO, persisted readback, final umount. Independent host oracle: e2fsck -fn 0 errors (15/248 files, 92/2016 blocks), debugfs verified /hello.txt, /renamed.txt, /sub/nested.txt and absence of /keep.bin and /created.txt. Evidence: docs/evidence/STAGE0_3/emulator-gatec-ext2-rw.json.
- **Reboot persistence evidence:** A second independent LavEmu cold boot reused the same disposable 2 MiB SD image (SHA-256 `6a8c383920d73d0f7366ddeef5f1f04ac3aed9d20c0e40489826932c4e038d4d`) and verified saved/renamed/nested contents plus unlink absence; host `e2fsck -fn` returned 0. See `docs/evidence/STAGE0_3/emulator-gatec-ext2-second-boot.json`; `hardware_verified=false`.
- **Artifact identity:** Current LavStore virtual-only Image SHA-256 `618aecabce3a04eb34ac1c2e9292d88c22a5c491f007dc6bd5eebde1a49f0b35`; disposable SD SHA-256 `f6f7868ae52e0ff53d632101f4f36f7c60c80b38a39a4a2227bc1290bd4a214e`; source revision `1d5d10d`; no physical device writes.
- **Remaining blocker:** Guest block-device fault and ext2 journal-recovery acceptance remain missing. Host fault injection forces temp-file fsync and rename to return EIO; atomic write preserves old bytes and removes its temporary sibling, and copy fsync failure preserves the prior destination. A parent-directory fsync fault after rename returns EIO with the replacement visible and durability uncertain. These host syscall checks do not establish power-loss or actual guest filesystem recovery. Physical SD writes remain owner-operated and pending under S3-13; canonical physical kernel stays CONFIG_MMC_MT6261_RO without VIRT_RW.

#### S3-10 — Measure writable filesystem candidates and select user-data filesystem while retaining ROMFS for immutable system files.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C07 §§33,35; docs/STAGE3_FILESYSTEMS.md
- **Dependencies:** S3-09
- **Acceptance criteria:** Compare ext2/FAT or justified candidates by kernel/image size, mount/runtime memory, metadata, semantics, compatibility, performance and recovery using actual guest results.
- **Implementation:** ROMFS selected for read-only system; ext2 and VFAT footprint comparisons documented
- **Test evidence:** ROMFS retained for immutable system partition (+8,224 B Image). ext2 selected for virtual writable user-data partition (+40,992 B Image vs ROMFS-only baseline, full POSIX permissions/rename/mkdir/unlink, verified clean by e2fsck -fn after real Linux guest RW workload with cmd24=38). `tools/mt6261/test_lavstore.py -v` passes invalid-override fallback, volatile-label, directory creation, traversal rejection and non-directory-root error checks; it now exercises replacement content and bounded streaming copy. LavStore `write_atomic` and `copy_stream` sync the containing directory after rename. The current native guest writes Settings and Notes, performs bounded streaming copy and verifies the same disposable 2 MiB ext2 image after a second cold boot; host `e2fsck -fn` returns 0. See `docs/evidence/STAGE0_3/lavstore-virtual-persistence.json`.
- **Artifact identity:** Kernel config comparisons in docs/STAGE3_FILESYSTEMS.md
- **Additional evidence:** `docs/evidence/STAGE0_3/lavstore-host-validation.json` (host validation, hardware false) and `docs/evidence/STAGE0_3/lavstore-virtual-persistence.json` (actual Linux guest reboot persistence, hardware false).
- **Remaining blockers:** Settings and Notes call LavStore in the current GUI source, but an actual graphical guest with persistent SD-backed workflows across reboot is not yet validated. SD insertion/removal, full-media, read-only, invalid-filesystem, mount-lifecycle and interrupted-operation acceptance remain open. Physical writable media is owner-operated and pending.

#### S3-11 — Demonstrate actual guest filesystem create/edit/rename/delete/sync/unmount/remount and independent host verification on disposable virtual media.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C07 §34
- **Dependencies:** S3-09, S3-10
- **Acceptance criteria:** Actual Linux guest persists every operation, survives controlled interruption tests within stated limits, and host oracle verifies contents after remount.
- **Implementation:** patches/0040-mmc-mt6261-virtual-only-cmd24.patch (default n, #ifdef CONFIG_MMC_MT6261_VIRT_RW), configs/mt6261_virt_sd_rw_defconfig, tools/mt6261/build_ext2_fixture.py, tools/mt6261/userspace/ext2_rw_probe.c, MsdcController(allow_cmd24_write=True) isolated under build/out/virt-only/
- **Test evidence:** ACTUAL LINUX GUEST ext2 RW PASS (EXT2-RW-3D: PASS): 65,008,887 insts, err=None, cmd17=46, cmd24=38 on 14ad3f81... with disposable ext2-data-4096-run.img (7f6c56d1...). Verified seed read, create, modify, rename, mkdir+nested write, unlink, sync, umount RW, remount RO, persisted readback, final umount. Independent host oracle: e2fsck -fn 0 errors (15/248 files, 92/2016 blocks), debugfs verified /hello.txt, /renamed.txt, /sub/nested.txt and absence of /keep.bin and /created.txt. A newer current-source LavStore run at 7199dac used Image ce9a17dadca3170088832bde5dfb6f3fed3ca5a65adf04bca028f04bb18fa7d1 and disposable SD f85e54346e307d3434ff76df7aac53a47f3f7f3cfa45dc88abe675d62fabb173; two Linux boots passed in 84.973 s and 81.806 s host time, and e2fsck returned 0. Evidence: docs/evidence/STAGE0_3/lavstore-virtual-persistence.json.
- **Reboot persistence evidence:** A second independent LavEmu cold boot reused the same disposable 2 MiB SD image (SHA-256 `6a8c383920d73d0f7366ddeef5f1f04ac3aed9d20c0e40489826932c4e038d4d`) and verified saved/renamed/nested contents plus unlink absence; host `e2fsck -fn` returned 0. See `docs/evidence/STAGE0_3/emulator-gatec-ext2-second-boot.json`; `hardware_verified=false`.
- **LavStore application-data evidence:** Current LavStore source passed two separate native guest cold boots using one disposable ext2 image: persisted settings and Notes plus bounded streaming copy were verified by the guest and host `e2fsck`/content hashes. See `docs/evidence/STAGE0_3/lavstore-virtual-persistence.json`; this is distinct from GUI workflow integration and physical SD acceptance.
- **Artifact identity:** Current LavStore virtual-only Image SHA-256 `618aecabce3a04eb34ac1c2e9292d88c22a5c491f007dc6bd5eebde1a49f0b35`; disposable SD SHA-256 `f6f7868ae52e0ff53d632101f4f36f7c60c80b38a39a4a2227bc1290bd4a214e`; source revision `1d5d10d`; no physical device writes.
- **Remaining blocker:** Guest block-device fault and ext2 journal-recovery acceptance remain missing. Host fault injection forces temp-file fsync and rename to return EIO; atomic write preserves old bytes and removes its temporary sibling, and copy fsync failure preserves the prior destination. A parent-directory fsync fault after rename returns EIO with the replacement visible and durability uncertain. These host syscall checks do not establish power-loss or actual guest filesystem recovery. Physical SD writes remain owner-operated and pending under S3-13; canonical physical kernel stays CONFIG_MMC_MT6261_RO without VIRT_RW.

#### S3-12 — Define immutable system and writable data partition roles, paths, limits and recovery behavior for future use.

- **State / priority:** `HOST_VALIDATED` / P2
- **Originating requirement:** C07 §35
- **Dependencies:** S3-07, S3-10, S3-11
- **Acceptance criteria:** Document system/data partition layout, user files, settings, installed apps, media, LavVM backing, ownership and recovery without implementing Stage 4 apps.
- **Implementation:** docs/STAGE3_FILESYSTEMS.md (Gate C partition roles, paths, limits and recovery table);; tools/mt6261/userspace/lavinit.c (MS_MOVE SD ROMFS primary root + bounded 256 KiB tmpfs);; patches/0040-mmc-mt6261-virtual-only-cmd24.patch (default n, virtual-only ext2 RW).
- **Test evidence:** Recovery matrix 6/6 PASS (docs/evidence/STAGE0_3/rootfs/emulator-recovery-matrix-4c3fc9f9.json).; Gate C ext2 RW PASS (docs/evidence/STAGE0_3/emulator-gatec-ext2-rw.json, cmd24=38, e2fsck -fn 0 errors).
- **Reboot persistence evidence:** A second independent LavEmu cold boot reused the same disposable 2 MiB SD image (SHA-256 `6a8c383920d73d0f7366ddeef5f1f04ac3aed9d20c0e40489826932c4e038d4d`) and verified saved/renamed/nested contents plus unlink absence; host `e2fsck -fn` returned 0. See `docs/evidence/STAGE0_3/emulator-gatec-ext2-second-boot.json`; `hardware_verified=false`.
- **Artifact identity:** 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9 (system rootfs baseline); 14ad3f8151545518ff53b6c70a96c54a22e8b806632a0ef6570d1cbf70f68724 (virtual-only ext2 RW)
- **Remaining blocker:** Physical SD writable partition remains DEFERRED (S3-13); no physical storage modification authorized.

#### S3-13 — Maintain a physical SD write-readiness assessment with exact technical unknowns and authorization boundary.

- **State / priority:** `DEFERRED` / P2
- **Originating requirement:** C07 §36; docs/STAGE3_PHYSICAL_SD_WRITE_READINESS.md
- **Dependencies:** S3-09, S3-11
- **Acceptance criteria:** Document verified and unverified controller semantics, spare-media requirement, integrity/recovery gates and explicitly prohibit execution until separately authorized.
- **Implementation:** docs/STAGE3_PHYSICAL_SD_WRITE_READINESS.md; canonical CONFIG_MMC_MT6261_RO
- **Test evidence:** Current physical driver is read-only; physical write is unauthorized and has not been attempted.
- **Artifact identity:** No physical write artifact by policy
- **Remaining blocker:** Separate owner authorization and complete write-path readiness are required; this is not an implementation failure.

### C08

#### S3-14 — Measure comparable physical and emulator memory boundaries from boot through userspace, MMC, transfer, LavVM and framebuffer activity.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C08 §§37–38; C12 §60; docs/STAGE3_MEMORY_BUDGET.md
- **Dependencies:** S3-01, S3-04, S3-16
- **Acceptance criteria:** Record MemTotal/Free/Available, buffers/cache/slab classes/kernel stack/process memory, failures and growth at matched checkpoints without double-counting framebuffer.
- **Implementation:** meminfo shell command and emulator memory regressions
- **Test evidence:** Physical b747 baseline: 2400/1712/1508 KiB (Slab 456, KernelStack 152). Emulator v1 4c3fc9f9 post-SD-root + echo: 2400/700/1252 KiB (Buffers 256, Cached 720, Slab 504). Emulator v2 9dfa3557 post-hush: 2400/924/864 KiB (Unevictable 484, Slab 516). Emulator minimal-recovery 0c9059c3 post-LXF1 USB transfer: 2400/1072/1248 KiB (Buffers 284, Cached 340, Unevictable 0, Shmem 0, Slab 484 [64/420], KernelStack 152, MmapCopy 60).
- **Artifact identity:** Physical Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; emulator reports in docs/STAGE3_MEMORY_BUDGET.md
- **Remaining blocker:** No complete matched workload series or growth/allocation-failure capture.

#### S3-15 — Evaluate SLAB/SLOB under matched workload including PTY-enabled SLOB and retain reliable allocator choice.

- **State / priority:** `EMULATOR_VALIDATED` / P2
- **Originating requirement:** C08 §38; docs/STAGE3_MEMORY_BUDGET.md
- **Dependencies:** S3-14
- **Acceptance criteria:** Matched PTY and no-PTY workloads determine memory, boot and reliability; keep SLAB if SLOB does not show a reliable advantage.
- **Implementation:** SLAB and SLOB profiles with and without PTY; canonical configuration continues to use SLAB pending physical stability and recovery evidence.
- **Test evidence:** Actual Linux in LavEmu reached the explicit normal-idle checkpoint in all four variants. SLAB+PTY and SLOB+PTY passed native PTY master/slave byte exchange, LavSH shell interaction and repeated allocation. No-PTY variants returned expected ENOENT. SLOB+PTY MemAvailable measured 1,256 KiB before and 1,260 KiB after versus SLAB+PTY 1,136 KiB before and after (+120/+124 KiB); MemTotal was +8 KiB. A refreshed HW-A guest additionally verifies `isatty()` on PTY master and slave and that raw termios settings round-trip; bidirectional transfer, LavSH interaction and cleanup pass. Evidence: `docs/evidence/optimization/slob-fourway-guest.json` and `docs/evidence/optimization/pty-raw-mode-guest.json`. Emulator instruction counts are not performance measurements.
- **Artifact identity:** Four exact Image and config hashes are in docs/evidence/optimization/slob-fourway-guest.json and build/out/slob-fourway/build-manifest.json.
- **Remaining blocker:** Physical allocator stability, recovery compatibility and supervised comparison remain pending; SLAB remains the canonical HW-A choice.
#### S3-16 — Extend LavVM actual guest acceptance to a backing dataset larger than available RAM with bounded cache and fault-safe integrity.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C08 §39; userspace/lavvm/README.md
- **Dependencies:** S3-03, S3-09
- **Acceptance criteria:** Actual guest demonstrates offset access, hits/misses, eviction, partial reads, dirty writeback, sync, bounds, failed-I/O recovery, independent integrity and measured memory/throughput/cleanup.
- **Implementation:** userspace/lavvm/lavvm.c; tools/mt6261/userspace/lavvm_large_probe.c (8 MiB sparse backing file on virtual ext2, 8 x 512 B = 4 KiB LRU cache)
- **Test evidence:** ACTUAL LINUX GUEST 8 MiB > 2x PSRAM LavVM PASS (LAVVM-8M-3E: PASS): 65,009,474 insts, err=None, cmd17=22, cmd24=58, dataset=8388608, cache=4096, alloc=4384, evict=4, wb=10, rd=12, wr=10. OOB read rejected, reverse-order exact byte-for-byte readback across 0..8 MiB-512 verified. Independent host oracle: e2fsck -fn 0 errors, debugfs confirmed /lavvm_8m.bin Size: 8388608. Evidence: docs/evidence/STAGE0_3/emulator-gated-lavvm-8m.json.
- **Artifact identity:** VIRTUAL-ONLY Image SHA-256 9f65187d0ae6e40959e8bde39270095318bb342f41666ed08753c073568a6e5a; lavvm_large_probe.bflt 8974998c833c8d554d4338a5221ee43461f1b8cd5e74071743f144116c039ee3; hardware_verified=false
- **Remaining blocker:** Physical RAM-only bounded LavVM demo remains pending (S3-17); physical SD writes remain unauthorized.

#### S3-17 — Run a bounded physical LavVM demonstration with read-only backing or verified RAM fixture and no memory exhaustion.

- **State / priority:** `HARDWARE_PENDING` / P1
- **Originating requirement:** C08 §40; C12 §58
- **Dependencies:** S3-16, S3-05
- **Acceptance criteria:** Hash-identified native program runs safely, reports bounded cache/memory and exact read integrity without changing persistent media.
- **Implementation:** Native LavVM demo exists
- **Test evidence:** LavVM actual guest execution is emulator evidence only; no physical demo transcript exists.
- **Artifact identity:** No physical LavVM fixture artifact verified
- **Remaining blocker:** Requires native physical fixture and RAM-only backing setup.

### C09

#### S1-12 — Research read-only battery/charging status and document backlight/watchdog behavior where supported.

- **State / priority:** `HOST_VALIDATED` / P2
- **Originating requirement:** C09 §§41–42; docs/BATTERY_RAM_VALIDATION.md; docs/KNOWN_HARDWARE_ISSUES.md
- **Dependencies:** S0-02, S0-06
- **Acceptance criteria:** Use source-backed status decoding and bounded read-only interfaces; document tested behavior and unresolved semantics without power-control or undocumented register writes.
- **Implementation:** docs/hardware/PMU_READ_ONLY.md (source-backed 16-bit read-only PMU status registers from references/re-mt6261);; docs/hardware/PERIPHERAL_CLOSURE_NOTES.md (CL-05..CL-07 notes).
- **Test evidence:** Cross-checked PMU_CHR_CON0/1/5/9 and PMU_STRUP_CON0 offsets and bitfields against pinned references/re-mt6261 (630d5e3652751ba615e855f7d25c2177e86890c7).
- **Artifact identity:** docs/hardware/PMU_READ_ONLY.md; pinned submodule 630d5e3652751ba615e855f7d25c2177e86890c7
- **Remaining blocker:** Battery voltage (vbat_mv) requires AUXADC conversion; no OCV percentage curve; S3-18 Linux driver remains TODO.

#### S1-13 — Establish an evidence-backed audio and microphone architecture or isolate exact missing DSP/hardware dependencies.

- **State / priority:** `IN_PROGRESS` / P2
- **Originating requirement:** C09 §43; docs/HANDOFF.md; legacy audio research
- **Dependencies:** S0-06
- **Acceptance criteria:** Trace audio init, PCM/DMA/IRQ and microphone paths from licensed source; emulate only supported behavior; make no physical audio claim without device evidence.
- **Implementation:** `userspace/lavui/src/lavui_audio.c` provides bounded WAV parsing, software PCM conversion and a 256-sample ring interface with counted underrun zero-fill and overrun rejection. RIFF/chunk bounds and PCM layout checks reject 32-bit length overflow, inconsistent byte-rate/block-align metadata, and partial sample frames. Ring concurrency remains caller-synchronized; no hardware queue is claimed.
- **Test evidence:** Host `test_closure` passes WAV/PCM, wraparound, underrun/overrun, manifest and text-input cases; strict ARMv5TE compilation of the audio object passes. See `docs/evidence/STAGE0_3/audio-pipeline-host-validation.json`. Handoff reports DSP stuck at INIT; no physical Linux PCM playback/capture evidence.
- **Artifact identity:** ARMv5TE audio object SHA-256 `c695e87cfe753677a2ea50048d666e5d8d63eb67bf3b84d96b13cd156c58f3bf`; hardware verification false.
- **Remaining blocker:** Proprietary DSP initialization dependencies and incomplete public hardware semantics.

#### S1-14 — Classify FM, Bluetooth and camera research against Stage 0–3 scope and defer later-stage functionality explicitly.

- **State / priority:** `DEFERRED` / P3
- **Originating requirement:** C09 §44; docs/HANDOFF.md; legacy reports
- **Dependencies:** S0-06
- **Acceptance criteria:** Record source-backed Stage 0–3 relevance and known evidence without implementing Stage 6 connectivity or unsupported application functions.
- **Implementation:** Legacy reports and docs/hardware/FIRMWARE_REVERSE_ENGINEERING.md
- **Test evidence:** FM audio route, Bluetooth ACK/RX and camera sensor identity remain unresolved in historical handoff.
- **Artifact identity:** Pinned legacy source revision 630d5e3652751ba615e855f7d25c2177e86890c7
- **Remaining blocker:** Functional work is outside system-foundation scope; evidence consolidation remains limited.

#### S3-18 — Implement source-backed read-only battery and power-state reporting where supported.

- **State / priority:** `TODO` / P2
- **Originating requirement:** C09 §41
- **Dependencies:** S0-02, S0-06
- **Acceptance criteria:** Decode only supported read-only status in actual guest/emulator and perform bounded physical read-only diagnostics where an established interface exists.
- **Implementation:** Existing board PMU references; no validated user-visible status path identified
- **Test evidence:** No Linux battery status acceptance record found.
- **Artifact identity:** No acceptance artifact
- **Remaining blocker:** Need register/source semantics and supported interface evidence.

### C10

#### S3-19 — Establish external AHB cache and MPU semantics and a Linux-safe coherency contract before any enablement.

- **State / priority:** `BLOCKED` / P2
- **Originating requirement:** C10 §§45–46; docs/CACHE_FEASIBILITY.md
- **Dependencies:** S0-02, S0-06
- **Acceptance criteria:** Document configuration, region, maintenance, reset, write policy and peripheral coherency from evidence; test isolated emulator model and preserve disabled physical baseline unless contract is complete.
- **Implementation:** docs/CACHE_FEASIBILITY.md; emulator range guards
- **Test evidence:** Audit found no verified Linux-safe maintenance/completion/coherency path; physical cache remains disabled.
- **Artifact identity:** No enabled physical artifact; existing tests are host/model only
- **Remaining blocker:** Controller semantics and DMA coherency contract cannot be established from current evidence.

#### S3-20 — Investigate virtual NOR kernel XIP mapping, linker layout, data/BSS initialization and actual ARM execution feasibility.

- **State / priority:** `BLOCKED` / P2
- **Originating requirement:** C10 §47; docs/XIP_FEASIBILITY.md
- **Dependencies:** S2-07, S3-22
- **Acceptance criteria:** Demonstrate correct kernel code mapping/relocation and writable data setup with virtual NOR, or record precise linker/architecture blocker; never write physical NOR.
- **Implementation:** Virtual NOR snapshot/XIP instruction tests
- **Test evidence:** One ARM instruction executes from virtual XIP; raw kernel Image fails current MT6261 linker assertions.
- **Artifact identity:** Virtual NOR host test only; no XIP kernel artifact
- **Remaining blocker:** Linux Image linker/relocation contract is incompatible with current mapping.

#### S3-21 — Investigate bFLT userspace XIP/direct mapping and measure actual memory savings if a prototype is possible.

- **State / priority:** `EMULATOR_VALIDATED` / P2
- **Originating requirement:** C10 §48; docs/XIP_FEASIBILITY.md; docs/userspace/APPLICATION_ABI.md
- **Dependencies:** S3-03, S3-06
- **Acceptance criteria:** Validate bFLT text/data separation, mapping, relocation and read-only resources in actual guest and measure savings; no address-only claim.
- **Implementation:** Opt-in linear read-only NOR MTD ROMFS mapping, isolated PIC uClibc-ng profile, r10 GOTPIC bFLT conversion and deterministic disposable virtual NOR fixture.
- **Test evidence:** Actual Linux guest in LavEmu mounted read-only ROMFS and executed the 16,892-byte PIC libc-linked text twice directly at `0x10191140`; writable data/BSS/stack, arguments, environment, stdio, write syscall and status 0 passed, with 0 text bytes copied to RAM. The full configured PIC/GOTPIC BusyBox image (213,836-byte text) also ran its `true` applet twice at `0x10191140`, with data/BSS/stack in RAM and 0 text bytes copied. Full evidence: [application-xip-nor-guest.json](evidence/optimization/application-xip-nor-guest.json).
- **Artifact identity:** PIC libc-linked bFLT SHA-256 `54efd152c3c82f8267281afb0b1f330aed1806d0458eb66f5aab3c9e69ed6e42`; PIC BusyBox bFLT SHA-256 `95eda9ef9716a6c737bea796922bfe9b0e8db1a4031dc00bf15f15db94e0709d`; physical acceptance remains pending.
- **Remaining blocker:** Physical application-XIP execution, protected-region review, recovery acceptance and measured physical memory savings remain. Only BusyBox `true` was run under XIP; Hush/pipelines and other applets remain untested. The original freestanding BSS fault is retained as negative evidence.

### C11

#### S2-08 — Implement modeled persistent cold boot through BootROM, metadata, virtual stage, Linux, MMC rootfs and native shell.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C11 §§49–51; docs/STAGE3_PERSISTENT_BOOT_READINESS.md
- **Dependencies:** S2-07, S3-07, S3-23
- **Acceptance criteria:** Actual ARM guest execution follows the complete virtual cold-boot chain and logs every synthetic assumption without direct-image shortcut.
- **Implementation:** emulator/lavemu/persistent_boot.py (synthetic LGFH container at 0x00A000 primary / 0x200000 recovery over disposable 4 MiB VirtualNorImage COW overlay); emulator/tests/test_persistent_boot.py
- **Test evidence:** 3/3 unit tests PASS (CRC32/truncation/bad-magic/alignment/both-slots-invalid->USB BootROM recovery). All 3 real-ARM cold-boot scenarios PASSED on minimal-recovery 0c9059c3 in 1m1s: (1) install + normal cold boot -> primary -> actual ARM stage.bin (0x00000009) -> start_kernel() (19.62 s); (2) interrupted update (truncated primary) -> rejected primary -> booted recovery -> start_kernel() (20.11 s); (3) restored primary -> normal cold boot -> start_kernel() (19.99 s). Evidence: docs/evidence/STAGE0_3/emulator-gateg-persistent-boot.json.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; stage.bin 2efb47bb...; staged-image.bin ac21614d...; disposable virtual NOR overlay only; hardware_verified=false
- **Remaining blocker:** Physical NOR writes/persistent installation remain strictly unauthorized; synthetic LGFH layout and BootMemorySetup defaults are explicitly labeled.

#### S2-09 — Validate virtual installation, interrupted update, recovery and actual guest boot from disposable NOR overlays.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C11 §§52–53; docs/UPDATE_AND_RECOVERY.md
- **Dependencies:** S2-08
- **Acceptance criteria:** Reject invalid manifests/layouts, verify exact payload/readback, recover interrupted install and demonstrate restored actual guest boot.
- **Implementation:** emulator/lavemu/persistent_boot.py (synthetic LGFH container at 0x00A000 primary / 0x200000 recovery over disposable 4 MiB VirtualNorImage COW overlay); emulator/tests/test_persistent_boot.py
- **Test evidence:** 3/3 unit tests PASS (CRC32/truncation/bad-magic/alignment/both-slots-invalid->USB BootROM recovery). All 3 real-ARM cold-boot scenarios PASSED on minimal-recovery 0c9059c3 in 1m1s: (1) install + normal cold boot -> primary -> actual ARM stage.bin (0x00000009) -> start_kernel() (19.62 s); (2) interrupted update (truncated primary) -> rejected primary -> booted recovery -> start_kernel() (20.11 s); (3) restored primary -> normal cold boot -> start_kernel() (19.99 s). Evidence: docs/evidence/STAGE0_3/emulator-gateg-persistent-boot.json.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; stage.bin 2efb47bb...; staged-image.bin ac21614d...; disposable virtual NOR overlay only; hardware_verified=false
- **Remaining blocker:** Physical NOR writes/persistent installation remain strictly unauthorized; synthetic LGFH layout and BootMemorySetup defaults are explicitly labeled.

#### S3-22 — Complete read-only NOR layout and boot metadata research with uncertain/private regions explicitly protected.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C11 §49; docs/hardware/FLASH_LAYOUT.md; docs/PERSISTENT_BOOT_READINESS.md
- **Dependencies:** S0-06
- **Acceptance criteria:** Map only evidence-backed boundaries, GFH records and device metadata; preserve unknown regions and private firmware data; do not infer writable capacity.
- **Implementation:** tools/mt6261/gfh_scan.py; gfh_audit.py; flash_layout_audit.py
- **Test evidence:** Read-only auditors and historical map fixtures exist; actual full device layout is not independently verified.
- **Artifact identity:** No public dump or device-unique data included; historical candidate regions remain reported/unknown
- **Remaining blocker:** Complete target read-only region evidence and cold boot records are absent.

#### S3-23 — Design the minimum persistent boot architecture from BootROM/GFH through RAM initialization, kernel load, SD root and recovery.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C11 §50; docs/STAGE3_PERSISTENT_BOOT_READINESS.md
- **Dependencies:** S3-07, S3-22
- **Acceptance criteria:** Separate physically established BootROM behavior from synthetic assumptions; specify verified backup, staging, initialization, SD root and fallback requirements.
- **Implementation:** docs/STAGE3_PERSISTENT_BOOT_READINESS.md; SYSRAM RAM-stage loader
- **Test evidence:** RAM-stage path is physically verified; standalone cold RAM/clock initialization and persistent loader are not.
- **Artifact identity:** Physical RAM stage SHA-256 2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3
- **Remaining blocker:** No proven standalone cold-start initialization or verified physical layout.

#### S3-24 — Demonstrate actual modeled virtual persistent cold boot to native shell through disposable NOR overlay and SD rootfs.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C11 §51
- **Dependencies:** S2-08, S3-23
- **Acceptance criteria:** Actual ARM execution passes BootROM model, metadata validation, persistent stage, virtual init, kernel, MMC, SD root, init and shell with assumptions logged.
- **Implementation:** emulator/lavemu/persistent_boot.py (synthetic LGFH container at 0x00A000 primary / 0x200000 recovery over disposable 4 MiB VirtualNorImage COW overlay); emulator/tests/test_persistent_boot.py
- **Test evidence:** 3/3 unit tests PASS (CRC32/truncation/bad-magic/alignment/both-slots-invalid->USB BootROM recovery). All 3 real-ARM cold-boot scenarios PASSED on minimal-recovery 0c9059c3 in 1m1s: (1) install + normal cold boot -> primary -> actual ARM stage.bin (0x00000009) -> start_kernel() (19.62 s); (2) interrupted update (truncated primary) -> rejected primary -> booted recovery -> start_kernel() (20.11 s); (3) restored primary -> normal cold boot -> start_kernel() (19.99 s). Evidence: docs/evidence/STAGE0_3/emulator-gateg-persistent-boot.json.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; stage.bin 2efb47bb...; staged-image.bin ac21614d...; disposable virtual NOR overlay only; hardware_verified=false
- **Remaining blocker:** Physical NOR writes/persistent installation remain strictly unauthorized; synthetic LGFH layout and BootMemorySetup defaults are explicitly labeled.

#### S3-25 — Validate disposable virtual installer/update/interruption/recovery by actual guest boot after each state transition.

- **State / priority:** `EMULATOR_VALIDATED` / P1
- **Originating requirement:** C11 §§52–53; docs/UPDATE_AND_RECOVERY.md
- **Dependencies:** S3-24
- **Acceptance criteria:** Known-good boot, controlled interrupted update, guest recovery, restoration and successful subsequent boot are demonstrated with invalid payload/layout rejection.
- **Implementation:** emulator/lavemu/persistent_boot.py (synthetic LGFH container at 0x00A000 primary / 0x200000 recovery over disposable 4 MiB VirtualNorImage COW overlay); emulator/tests/test_persistent_boot.py
- **Test evidence:** 3/3 unit tests PASS (CRC32/truncation/bad-magic/alignment/both-slots-invalid->USB BootROM recovery). All 3 real-ARM cold-boot scenarios PASSED on minimal-recovery 0c9059c3 in 1m1s: (1) install + normal cold boot -> primary -> actual ARM stage.bin (0x00000009) -> start_kernel() (19.62 s); (2) interrupted update (truncated primary) -> rejected primary -> booted recovery -> start_kernel() (20.11 s); (3) restored primary -> normal cold boot -> start_kernel() (19.99 s). Evidence: docs/evidence/STAGE0_3/emulator-gateg-persistent-boot.json.
- **Artifact identity:** minimal-recovery Image 0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9; stage.bin 2efb47bb...; staged-image.bin ac21614d...; disposable virtual NOR overlay only; hardware_verified=false
- **Remaining blocker:** Physical NOR writes/persistent installation remain strictly unauthorized; synthetic LGFH layout and BootMemorySetup defaults are explicitly labeled.

### C12

#### S0-01 — Audit repository baseline, preserved worktrees, tags, remote and historical handoff.

- **State / priority:** `HOST_VALIDATED` / P0
- **Originating requirement:** Campaign rules; docs/HANDOFF.md; docs/PRE_STAGE3_ACCEPTANCE.md
- **Dependencies:** none
- **Acceptance criteria:** Record actual HEAD/remote state and confirm prior tags and worktrees remain intact.
- **Implementation:** Git main at 4b2b778; fix/msdc-sd and stage2/lavemu worktrees preserved.
- **Test evidence:** git status, branch/worktree listing, tag listing; docs/HANDOFF.md read before edits.
- **Artifact identity:** Source commit 4b2b778573012b9215d4ba728f1b26074794c211
- **Remaining blocker:** none

#### S0-07 — Record reproducible kernel/native toolchain provenance, architecture audits and licensing without bundling private firmware.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C01; C12 §§56,66; docs/toolchains/README.md
- **Dependencies:** S0-04
- **Acceptance criteria:** Provide exact tool versions, configs, source hashes, commands, artifact hashes, section sizes, ARM/NOMMU/bFLT audits and license inventory for reproducible outputs.
- **Implementation:** tools/mt6261/toolchain/*; tools/mt6261/audit.py; tools/mt6261/audit_bflt.py; tools/mt6261/manifest_stages.py
- **Test evidence:** Stage 3 records GCC 16.2.0, uClibc-ng 1.0.50 and BusyBox 1.36.1 artifacts; complete reproducibility and license inventory are not consolidated.
- **Artifact identity:** Stage 3 Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** Canonical integrated config/build directory and native source provenance require final audit.

#### S3-26 — Create final integrated Stage 0–3 physical config and artifact provenance without exposing experimental configs as normal boot choices.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C12 §§55–56
- **Dependencies:** S0-07, S1-01, S1-11, S3-04
- **Acceptance criteria:** Derive from latest verified Stage 3; audit exact source/config/toolchain, Image/stage/package/rootfs/native hashes, section/RAM sizes, ARM/NOMMU/bFLT and reproducibility.
- **Implementation:** configs/mt6261_usb_dev_stage3_defconfig and existing audit/build scripts
- **Test evidence:** Last physically verified Image identity and Stage 3 memory metrics are documented; canonical build directory/provenance set not fully regenerated in this campaign snapshot.
- **Artifact identity:** Last verified Image 1,591,648 bytes, SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** Complete source-to-artifact manifest and reproducibility comparison are needed.

#### S3-27 — Run full actual Linux guest integrated acceptance over boot, MMC/rootfs, native userspace, USB/LXF1, LavVM, peripherals, faults and recovery.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C12 §57; C04 §23
- **Dependencies:** S1-05, S2-06, S3-07, S3-11, S3-16, S3-24
- **Acceptance criteria:** All required paths use actual guest execution and bounded budgets; results and transcripts are machine-readable and failures are nonzero.
- **Implementation:** tools/lavos_acceptance.py; several actual guest probes
- **Test evidence:** Independent guest slices pass for ROMFS, libc, BusyBox, LavVM and peripherals; no single complete integrated guest run includes all requirements.
- **Artifact identity:** Existing stage3-final-acceptance-quick.json is host mode only and hardware_verified=false
- **Remaining blocker:** Integrated prerequisites remain open, especially LXF1 TTY and primary root/writable storage.

#### S3-28 — Complete applicable physical RAM-only P3 acceptance with exact hashes, dedicated native fixture and no persistent storage changes.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C12 §58; P3-001..009
- **Dependencies:** S3-05, S1-06, S3-17, S1-07, S1-08, S1-09
- **Acceptance criteria:** Hash-identified physical runs cover integrated boot, native BusyBox/libc, read-only SD/filesystem, RAM LXF1, LavVM, LCD/fb, keys, LED, RTC read, USB integrity/reconnect, memory/performance/stability.
- **Implementation:** LavFlash RAM-only flow and Stage 3 physical acceptance
- **Test evidence:** P3 physical integrated boot, LavBoot/fb/keypad, LED and base shell are verified; BusyBox, LXF1, LavVM and filesystem portions remain pending.
- **Artifact identity:** Stage 3 Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; subsystem evidence uses separately hashed images
- **Remaining blocker:** Several dedicated physical fixtures and operator-observed USB reconnect tests are not complete.

#### S3-29 — Measure physical and emulator artifact validation, transfer, handoff, shell startup, SD, USB and framebuffer performance on matched workloads.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C12 §59
- **Dependencies:** S1-04, S1-07, S1-11, S3-27, S3-28
- **Acceptance criteria:** Record exact workload, artifact, transfer bytes, durations, rates, readback and comparison scope; label unmatched measurements.
- **Implementation:** LavFlash JSONL timing instrumentation and existing hardware logs
- **Test evidence:** Physical boot durations and RAM payload throughput exist for integrated candidates; no comprehensive matched benchmark suite.
- **Artifact identity:** Integrated Image SHA-256 3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5 and other exact hashes in docs/HARDWARE_BRINGUP_LOG.md
- **Remaining blocker:** Transfer, native startup, SD and framebuffer benchmark coverage is incomplete.

#### S3-30 — Reconcile all Stages 0–3 documentation, regression evidence, gate classifications and Stage 4 memory readiness without beginning GUI work.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C12 §§60–69; docs/MASTER_ROADMAP.md; docs/AUTONOMOUS_PROGRESS.md
- **Dependencies:** S0-01, S3-26, S3-27, S3-28
- **Acceptance criteria:** Every backlog entry has final state/evidence/blocker; stale claims are reconciled but historical failures retained; reports give exact test counts and Stage 4 memory/buffer costs.
- **Implementation:** docs/STAGE0_3_BACKLOG.md; docs/STAGE0_3_BACKLOG.json; docs/STAGE0_3_CAMPAIGN_PROGRESS.md to be maintained
- **Test evidence:** Initial cross-document audit found stale hardware queues and NOMMU toolchain text alongside newer accepted Stage 3 evidence.
- **Artifact identity:** Documentation snapshot begins at 4b2b778573012b9215d4ba728f1b26074794c211
- **Remaining blocker:** Campaign is active; later campaign results and exact regression totals must be added.
