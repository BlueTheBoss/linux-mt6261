# LavOS Stage 0–3 unified backlog

Updated: 2026-12-26  |  Snapshot source: `4b2b778573012b9215d4ba728f1b26074794c211`

This ledger deduplicates overlapping requirements across the roadmap, hardware queue, progress records, hardware specifications, emulator documentation, legacy research and source limitations. The campaign request estimated about 200 original entries; the source documents have incompatible numbering and overlap, so this ledger records 61 canonical work items rather than asserting an exact historical count.

Machine-readable source: [STAGE0_3_BACKLOG.json](STAGE0_3_BACKLOG.json). Evidence classification is per item and per artifact; hardware evidence is never transferred to a different hash.

## Snapshot counts

| State | Count |
|---|---:|
| `TODO` | 8 |
| `IN_PROGRESS` | 30 |
| `IMPLEMENTED` | 1 |
| `HOST_VALIDATED` | 3 |
| `EMULATOR_VALIDATED` | 2 |
| `HARDWARE_VERIFIED` | 4 |
| `HARDWARE_PENDING` | 5 |
| `BLOCKED` | 5 |
| `DEFERRED` | 3 |
| `SUPERSEDED` | 0 |
| `NOT_APPLICABLE` | 0 |

Total canonical items: **61**.

## Campaign items

### C01

#### S0-02 — Reconcile the MT6261 hardware specification and register provenance across stock source, legacy code, Linux drivers and emulator assumptions.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C01 §§9–10; docs/hardware/*; docs/HANDOFF.md
- **Dependencies:** S0-03, S0-06
- **Acceptance criteria:** Each register claim states address, width, reset, bit semantics, read/write behavior, provenance, physical evidence, emulator assumption and unresolved semantics without invented values.
- **Implementation:** docs/hardware/mt6261-spec.json; docs/hardware/REGISTER_MAP.md; tools/validate_hardware_spec.py
- **Test evidence:** Expanded 48-register register_detail fields and peripheral model inventory; python3 tools/validate_hardware_spec.py passes; tools.test_validate_hardware_spec plus firmware literal-xref tests pass 12/12. Cross-source semantic reconciliation is still open.
- **Artifact identity:** Updated docs/hardware/mt6261-spec.json; validator result at source worktree; no private firmware dump included.
- **Remaining blocker:** Several reset values and access semantics remain unknown or come from non-MT6261 cross-references.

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
- **Implementation:** Linux 3.18.140 ARM NOMMU port; tools/mt6261/audit.py; emulator/lavemu/cpu.py
- **Test evidence:** PYTHONPATH=emulator python3 -m unittest emulator.tests.test_cpu -v passes 26/26, covering ARM and Thumb snippets, SVC/IRQ, banked registers, strict/accelerated loop equivalence and unsupported CP15/modes. Actual Stage 3 Linux guest also reaches the init execution attempt in LavEmu; this does not prove full ARM7 exception fidelity.
- **Artifact identity:** Actual guest Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; host CPU test suite at current source changes.
- **Remaining blocker:** Complete instruction/exception fidelity and physical edge-case tests have not been demonstrated.

#### S0-05 — Validate timer progression, IRQ entry/return, status acknowledgement and wrap behavior against elapsed host time.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C01 §11; docs/CORE_BRINGUP.md; docs/KNOWN_HARDWARE_ISSUES.md
- **Dependencies:** S0-04
- **Acceptance criteria:** Demonstrate bounded physical and actual-guest timer progress, measured elapsed-time agreement, counter wrap behavior and correct IRQ state preservation.
- **Implementation:** MT6261 GPT/CIRQ drivers; emulator timer and CIRQ models
- **Test evidence:** GPT unit cases validate IRQ status acknowledgement, exact virtual cadence and 32-bit wrap in emulator/tests/test_cpu.py; all 26 CPU tests pass. Physical uptime/IRQ counts exist, but no matched host-clock measurement or physical wrap test.
- **Artifact identity:** Physical Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** No retained matched elapsed-time measurement or wrap test is cited.

#### S0-06 — Extend stock firmware static analysis for initialization functions and call relationships across required peripherals.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C01 §10; docs/hardware/FIRMWARE_REVERSE_ENGINEERING.md; docs/LEGACY_INTEGRATION.md
- **Dependencies:** S0-02
- **Acceptance criteria:** Report source-referenced function boundaries, call edges and literal references for clock, RAM, LCD, USB, MSDC, RTC, keypad, battery, power, audio, NOR and metadata; label references separately from proven accesses.
- **Implementation:** tools/firmware_literal_xrefs.py; tools/test_firmware_literal_xrefs.py; references/re-mt6261 at 630d5e3652751ba615e855f7d25c2177e86890c7
- **Test evidence:** Four synthetic literal-xref tests pass; current evidence only cross-checks selected LCD literals and does not establish dereferences.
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

- **State / priority:** `TODO` / P0
- **Originating requirement:** C02 §§14–15; USB_TRANSFER_PROTOCOL.md; userspace/lavxfer/*
- **Dependencies:** S1-03, S3-03, S3-04
- **Acceptance criteria:** Target receiver handles BEGIN/DATA/COMMIT, ACK/ERROR, retry/duplicates, timeout, interrupted cleanup, destination validation, bounded memory and integrity on raw TTY.
- **Implementation:** userspace/lavxfer parser, transaction core, POSIX writer and host sender; tools/mt6261/lavos_xfer_protocol.py
- **Test evidence:** Component C tests, Python codec tests and ARM instruction probe are separately validated; raw TTY target integration is absent per docs/MASTER_ROADMAP.md.
- **Artifact identity:** No integrated target receiver artifact
- **Remaining blocker:** Response queue and running Linux guest integration are not implemented.

#### S1-06 — Demonstrate host-to-guest LXF1 transfer and exact physical RAM-backed file acceptance.

- **State / priority:** `TODO` / P0
- **Originating requirement:** C02 §15; XFER-001; P3-006
- **Dependencies:** S1-05, S1-04
- **Acceptance criteria:** Independent oracle verifies empty/text/binary/large/chunked data, checksum rejection, retries, interruption cleanup, destination rules and throughput on emulator and physical RAM destination.
- **Implementation:** LXF1 components exist; LavFlash currently exposes RAM boot and console workflow
- **Test evidence:** No end-to-end USB-to-Linux file transfer evidence found in the current source ledger.
- **Artifact identity:** No end-to-end transfer artifact
- **Remaining blocker:** Requires integrated target receiver and actual host transport test.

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

- **State / priority:** `BLOCKED` / P1
- **Originating requirement:** C04 §22; docs/emulation/*; PRE_STAGE3_ACCEPTANCE
- **Dependencies:** S2-03, S2-04
- **Acceptance criteria:** Launch desktop UI and verify live LCD, keypad/keyboard, serial, LED, pause/resume/reset/shutdown, worker cleanup, error display and responsiveness.
- **Implementation:** emulator/lavemu/frontend.py; emulator/lavemu_gui.py; emulator/tests/test_frontend.py
- **Test evidence:** Offscreen Qt smoke and unit tests exercise live guest worker/lifecycle. Visible xcb and Wayland QApplication probes both terminated with SIGABRT before the acceptance harness could create a window; this is not counted as desktop acceptance.
- **Artifact identity:** Frontend source and Linux Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; Qt visible-platform probe returned SIGABRT for xcb and Wayland in this environment.
- **Remaining blocker:** The current execution environment cannot initialize its visible Qt desktop backend. Re-run the visible guest UI acceptance when a functioning desktop backend is available; offscreen mode does not satisfy the requirement.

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

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C05 §24; Stage 3 GATE 1; docs/STAGE3_PROGRESS.md
- **Dependencies:** S3-03, S3-06
- **Acceptance criteria:** Audited bFLT runs configured applets through links or equivalent dispatch with correct PATH, output and exit codes.
- **Implementation:** tools/mt6261/toolchain/build_busybox_nommu.sh; ROMFS rootfs generator
- **Test evidence:** BusyBox 1.36.1 bFLT (212,236 bytes, 36 configured applets, 1,431 relocations) passed actual guest echo, uname, ls, hush -c and missing-applet checks. The generated rootfs contains the BusyBox binary but no applet links; interactive hush is tracked separately.
- **Artifact identity:** Build artifact under ignored build/out; exact hash needs campaign manifest capture
- **Remaining blocker:** Generate and validate applet links or an equivalent PATH dispatch setup, then cover configured applets and exit behavior in an actual guest.

#### S3-02 — Validate interactive BusyBox hush shell behavior, built-ins, redirection, pipelines, scripts, child execution and exit status.

- **State / priority:** `IMPLEMENTED` / P0
- **Originating requirement:** C05 §24; Stage 3 GATE 1
- **Dependencies:** S3-01, S3-03
- **Acceptance criteria:** Actual guest maintains interactive hush across repeated commands and demonstrates supported built-ins, I/O redirection, pipelines, scripts, errors and child exit status.
- **Implementation:** BusyBox 1.36.1 hush configured in target bFLT
- **Test evidence:** Only hush -c is documented as actual guest evidence; interactive hush requirements are not yet demonstrated.
- **Artifact identity:** BusyBox target artifact under build/out; hash not consolidated
- **Remaining blocker:** Interactive PTY/TTY behavior and full shell semantics have not passed actual guest acceptance.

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
- **Implementation:** tools/mt6261/userspace/lavinit.c; tools/mt6261/userspace/lavsh.c
- **Test evidence:** Physical b747 session ran lavinit/lavsh and shell commands; detailed child-reaping/recovery/shutdown coverage is not recorded.
- **Artifact identity:** Physical Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754
- **Remaining blocker:** Failure injection and full lifecycle acceptance are missing.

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

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C06 §§28,30; docs/STAGE3_FILESYSTEMS.md
- **Dependencies:** S3-01, S3-04
- **Acceptance criteria:** Generated image is deterministic and includes required paths, modes, hashes, executable formats and provenance; guest validates files and execution.
- **Implementation:** tools/mt6261/build_rootfs.py; tools/mt6261/mkromfs.py; native RAM fixture builder
- **Test evidence:** Rootfs/ROMFS host tests pass 4/4. The generated image includes directories, BusyBox, 36 applet symlinks, native probes and complete per-entry provenance. A C06 actual Linux guest mounts it as `/`, reports the SD device and executes SD LavInit. Earlier separate guest evidence covers ROMFS file access; applet-link execution against this exact generated image remains open.
- **Artifact identity:** `system-rootfs-sd.img` SHA-256 `32dbadb223efaa18a3a2f632c10fe61ebf251a8c62fda213263afcd76b9aed8d`; `system-rootfs.manifest.json` SHA-256 `3ba3287005848b9cc7d68eda6198652513cc52ecf07050d013ca3d9a741bf0f0`; candidate Image SHA-256 `b5d770ac44356f4a2cbd18b302322962b3c3cb0ce43cfebf74f245248adde0e0`.
- **Remaining blocker:** Run actual guest applet-link and packaged-file checks against this exact image; root-transition recovery fault coverage is S3-07.

#### S3-07 — Provide an actual SD-backed primary root filesystem transition with minimal RAM recovery and actionable failure diagnostics.

- **State / priority:** `IN_PROGRESS` / P0
- **Originating requirement:** C06 §§28–29; Stage 3 root gate
- **Dependencies:** S3-06, S1-11
- **Acceptance criteria:** Actual guest proves root identity/device/type and executes native init from primary SD root; missing/invalid SD, filesystem, init or executable enters useful RAM recovery.
- **Implementation:** RAM LavInit mounts read-only SD ROMFS, prepares runtime mounts, moves the root mount, changes process root, executes the SD LavInit, and retains RAM LavSH fallback.
- **Test evidence:** Historical Stage 3 guest mounted ROMFS at `/mnt` only. C06 actual guest acceptance now reports `root=/ source=/dev/mmcblk0p1 type=romfs ro=1 f_type=0x7275`, with no guest or serial-integrity error. The separate no-card recovery guest also passed: one modeled CMD0 timeout was followed by the RAM LavSH prompt and an unconfirmed root identity. Invalid filesystem and missing-init/shell cases remain open. Results: [primary-root guest](evidence/STAGE0_3/rootfs/emulator-primary-root-guest.json) and [no-card recovery guest](evidence/STAGE0_3/rootfs/emulator-no-card-recovery.json).
- **Artifact identity:** C06 Image SHA-256 `b5d770ac44356f4a2cbd18b302322962b3c3cb0ce43cfebf74f245248adde0e0`; synthetic SD SHA-256 `32dbadb223efaa18a3a2f632c10fe61ebf251a8c62fda213263afcd76b9aed8d`; `hardware_verified=false`.
- **Remaining blocker:** Complete missing-card, invalid-filesystem, missing-init/shell and failed-executable recovery tests. Physical root acceptance requires an already compatible card; no physical storage changes are authorized.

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

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C07 §32; docs/STAGE3_PHYSICAL_SD_WRITE_READINESS.md
- **Dependencies:** S1-11
- **Acceptance criteria:** Actual Linux guest write config and virtual card cover write protection, CMD24, data FIFO, busy completion, CRC/timeout/interruption/bounds and readback while normal physical config stays RO.
- **Implementation:** Virtual SD storage/CMD24 host fixture and experimental configuration work
- **Test evidence:** test_virtual_ext2_rw.py is host-validated for the virtual CMD24 model; no actual Linux guest write path or filesystem execution is cited.
- **Artifact identity:** Disposable virtual SD fixture only
- **Remaining blocker:** Guest-level CMD24 path and actual filesystem write execution are not demonstrated.

#### S3-10 — Measure writable filesystem candidates and select user-data filesystem while retaining ROMFS for immutable system files.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C07 §§33,35; docs/STAGE3_FILESYSTEMS.md
- **Dependencies:** S3-09
- **Acceptance criteria:** Compare ext2/FAT or justified candidates by kernel/image size, mount/runtime memory, metadata, semantics, compatibility, performance and recovery using actual guest results.
- **Implementation:** ROMFS selected for read-only system; ext2 and VFAT footprint comparisons documented
- **Test evidence:** Existing footprint comparisons are documented; workload and persistent guest write results are absent.
- **Artifact identity:** Kernel config comparisons in docs/STAGE3_FILESYSTEMS.md
- **Remaining blocker:** No measured actual guest write workload across candidates.

#### S3-11 — Demonstrate actual guest filesystem create/edit/rename/delete/sync/unmount/remount and independent host verification on disposable virtual media.

- **State / priority:** `TODO` / P1
- **Originating requirement:** C07 §34
- **Dependencies:** S3-09, S3-10
- **Acceptance criteria:** Actual Linux guest persists every operation, survives controlled interruption tests within stated limits, and host oracle verifies contents after remount.
- **Implementation:** Host virtual ext2 storage tests
- **Test evidence:** Current virtual ext2 tests validate host model only; no actual guest persistent filesystem transcript.
- **Artifact identity:** No guest writable-storage acceptance artifact
- **Remaining blocker:** Guest writable block path and bounded interruption validation are missing.

#### S3-12 — Define immutable system and writable data partition roles, paths, limits and recovery behavior for future use.

- **State / priority:** `TODO` / P2
- **Originating requirement:** C07 §35
- **Dependencies:** S3-07, S3-10, S3-11
- **Acceptance criteria:** Document system/data partition layout, user files, settings, installed apps, media, LavVM backing, ownership and recovery without implementing Stage 4 apps.
- **Implementation:** ROMFS immutable system selection exists
- **Test evidence:** No completed system/data architecture decision is cited.
- **Artifact identity:** No selected writable format/layout artifact
- **Remaining blocker:** Depends on guest writable filesystem measurements.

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
- **Test evidence:** Physical b747 baseline 2400/1712/1508 KiB and integrated earlier 2636/2136/1904 KiB; emulator post-userspace 2400/1272/1296 KiB. Boundaries differ and need matched refresh.
- **Artifact identity:** Physical Image SHA-256 b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754; emulator reports in docs/STAGE3_MEMORY_BUDGET.md
- **Remaining blocker:** No complete matched workload series or growth/allocation-failure capture.

#### S3-15 — Evaluate SLAB/SLOB under matched workload including PTY-enabled SLOB and retain reliable allocator choice.

- **State / priority:** `BLOCKED` / P2
- **Originating requirement:** C08 §38; docs/STAGE3_MEMORY_BUDGET.md
- **Dependencies:** S3-14
- **Acceptance criteria:** Matched PTY and no-PTY workloads determine memory, boot and reliability; keep SLAB if SLOB does not show a reliable advantage.
- **Implementation:** SLAB and no-PTY SLOB configs; canonical config retains SLAB
- **Test evidence:** No-PTY physical SLOB gains ~20 KiB MemAvailable; PTY-enabled SLOB stalls at pty_init in emulator profile.
- **Artifact identity:** Matched no-PTY artifacts and reports in docs/MEMORY_PROFILE.md
- **Remaining blocker:** PTY-enabled SLOB initialization has not been resolved after targeted investigation; SLAB remains the justified default.

#### S3-16 — Extend LavVM actual guest acceptance to a backing dataset larger than available RAM with bounded cache and fault-safe integrity.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C08 §39; userspace/lavvm/README.md
- **Dependencies:** S3-03, S3-09
- **Acceptance criteria:** Actual guest demonstrates offset access, hits/misses, eviction, partial reads, dirty writeback, sync, bounds, failed-I/O recovery, independent integrity and measured memory/throughput/cleanup.
- **Implementation:** userspace/lavvm/lavvm.c and lavvm_demo.c
- **Test evidence:** Actual guest demo uses 16 KiB backing over 1 KiB cache with eviction/writeback; this is not larger than available guest RAM and does not satisfy the large-dataset gate.
- **Artifact identity:** Guest LavVM demo bFLT and result are in docs/STAGE3_MEMORY_BUDGET.md; exact hash needs consolidated manifest
- **Remaining blocker:** Need larger-than-RAM workload and complete metrics on disposable virtual writable storage.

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

- **State / priority:** `TODO` / P2
- **Originating requirement:** C09 §§41–42; docs/BATTERY_RAM_VALIDATION.md; docs/KNOWN_HARDWARE_ISSUES.md
- **Dependencies:** S0-02, S0-06
- **Acceptance criteria:** Use source-backed status decoding and bounded read-only interfaces; document tested behavior and unresolved semantics without power-control or undocumented register writes.
- **Implementation:** Existing board PMU and backlight/watchdog source references
- **Test evidence:** No current Linux read-only battery status acceptance identified; charging/voltage changes are outside authorization.
- **Artifact identity:** No acceptance artifact
- **Remaining blocker:** Supported status interfaces and register provenance need evidence-backed review.

#### S1-13 — Establish an evidence-backed audio and microphone architecture or isolate exact missing DSP/hardware dependencies.

- **State / priority:** `DEFERRED` / P2
- **Originating requirement:** C09 §43; docs/HANDOFF.md; legacy audio research
- **Dependencies:** S0-06
- **Acceptance criteria:** Trace audio init, PCM/DMA/IRQ and microphone paths from licensed source; emulate only supported behavior; make no physical audio claim without device evidence.
- **Implementation:** Legacy audio research references; no validated Linux audio path
- **Test evidence:** Handoff reports DSP stuck at INIT; no physical Linux PCM playback/capture evidence.
- **Artifact identity:** No Linux audio artifact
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

- **State / priority:** `BLOCKED` / P2
- **Originating requirement:** C10 §48; docs/XIP_FEASIBILITY.md; docs/userspace/APPLICATION_ABI.md
- **Dependencies:** S3-03, S3-06
- **Acceptance criteria:** Validate bFLT text/data separation, mapping, relocation and read-only resources in actual guest and measure savings; no address-only claim.
- **Implementation:** bFLT runtime and ROMFS direct mapping research
- **Test evidence:** Current SD block/filesystem direct mappings are not implemented or validated; XIP feasibility audit exists.
- **Artifact identity:** No userspace XIP prototype
- **Remaining blocker:** NOMMU direct-map file backend and relocation constraints are unverified.

### C11

#### S2-08 — Implement modeled persistent cold boot through BootROM, metadata, virtual stage, Linux, MMC rootfs and native shell.

- **State / priority:** `TODO` / P1
- **Originating requirement:** C11 §§49–51; docs/STAGE3_PERSISTENT_BOOT_READINESS.md
- **Dependencies:** S2-07, S3-07, S3-23
- **Acceptance criteria:** Actual ARM guest execution follows the complete virtual cold-boot chain and logs every synthetic assumption without direct-image shortcut.
- **Implementation:** SYSRAM stage and direct-image LavEmu path exist; no BootROM/GFH loader chain
- **Test evidence:** Current actual guest boot is direct Image or RAM-stage handoff; virtual NOR installer tests are host-side.
- **Artifact identity:** No virtual cold-boot artifact
- **Remaining blocker:** BootROM model, GFH loading and cold RAM/clock initialization are unimplemented.

#### S2-09 — Validate virtual installation, interrupted update, recovery and actual guest boot from disposable NOR overlays.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C11 §§52–53; docs/UPDATE_AND_RECOVERY.md
- **Dependencies:** S2-08
- **Acceptance criteria:** Reject invalid manifests/layouts, verify exact payload/readback, recover interrupted install and demonstrate restored actual guest boot.
- **Implementation:** tools/mt6261/virtual_nor_install.py; emulator/lavemu/nor.py
- **Test evidence:** Host installer covers digest, bounds, interruption and overlay preservation; actual guest boot after install/recovery is not implemented.
- **Artifact identity:** Disposable regular-file fixtures; no physical target
- **Remaining blocker:** Depends on actual virtual cold-boot path for guest recovery proof.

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

- **State / priority:** `TODO` / P1
- **Originating requirement:** C11 §51
- **Dependencies:** S2-08, S3-23
- **Acceptance criteria:** Actual ARM execution passes BootROM model, metadata validation, persistent stage, virtual init, kernel, MMC, SD root, init and shell with assumptions logged.
- **Implementation:** Direct Image and RAM-stage execution only
- **Test evidence:** No complete virtual persistent cold-boot result exists.
- **Artifact identity:** No virtual cold-boot artifact
- **Remaining blocker:** Depends on modeled BootROM/GFH boot chain.

#### S3-25 — Validate disposable virtual installer/update/interruption/recovery by actual guest boot after each state transition.

- **State / priority:** `IN_PROGRESS` / P1
- **Originating requirement:** C11 §§52–53; docs/UPDATE_AND_RECOVERY.md
- **Dependencies:** S3-24
- **Acceptance criteria:** Known-good boot, controlled interrupted update, guest recovery, restoration and successful subsequent boot are demonstrated with invalid payload/layout rejection.
- **Implementation:** Manifest-driven virtual installer and NOR overlay recovery tests
- **Test evidence:** Host installer tests pass integrity, interruption and overlay cases; no actual guest boot after install or recovery is available.
- **Artifact identity:** Disposable virtual NOR fixtures only
- **Remaining blocker:** Requires the actual virtual persistent boot path and guest recovery boot.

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

## State definitions

- `TODO`: work has not started.
- `IN_PROGRESS`: partial work or investigation exists.
- `IMPLEMENTED`: source exists without sufficient execution validation.
- `HOST_VALIDATED`: host-side checks passed.
- `EMULATOR_VALIDATED`: relevant actual Linux guest behavior passed in LavEmu.
- `HARDWARE_VERIFIED`: behavior was observed on the physical phone for the listed artifact.
- `HARDWARE_PENDING`: physical verification remains applicable and outstanding.
- `BLOCKED`: evidence-backed technical blocker remains.
- `DEFERRED`: work is outside the current authorized physical or Stage 0–3 boundary.
- `SUPERSEDED`: a newer evidence-backed implementation replaces the old requirement or failure state.
- `NOT_APPLICABLE`: the requirement does not apply to this platform or scope.

Update this file and its JSON counterpart whenever evidence changes. Historical failures stay in the source evidence logs.
