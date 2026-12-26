# Autonomous development progress

Updated: 2026-12-26

## Current Stage 0–3 campaign reconciliation

The following older sections are preserved as dated history. Their “current”,
“next”, and blocked statements are not authoritative where they conflict with
the 2026-12-26 evidence and [unified backlog](STAGE0_3_BACKLOG.md). In
particular, the legacy BusyBox/toolchain blocker and Stage 1 LED/CMD0 queue
below are superseded: the target build path and selected BusyBox guest probes
exist, LED-001 and SD-002 have later hash-bound physical evidence, while
physical BusyBox/hush, filesystem mounting, and broader USB acceptance remain
open. Exact scope and artifact identity are in the backlog.

## Dedicated SD follow-up · fix/msdc-sd

[SD-001 and SD-002](SD_INVESTIGATION.md) supersede the Stage 1 CMD0
blocker below. Preserving CLK_CONDD on RAM boot enabled card selection
and native read-only mmcblk0 on one SDHC card. Three fresh bios passed,
including a byte-for-byte repeat. No filesystem mount or persistent writes.

## Current inserted milestone — developer tooling and boot experience

**State:** Stage 1 closure reached (2026-12-26) — `LED-001` **`HARDWARE_VERIFIED`**,
integrated `mt6261-usb-dev-led` baseline (`5dbaa08b…`, `12.069 s` handoff-to-gadget,
`MemAvailable: 1888 kB`) physically verified alongside `mt6261-usb-dev-integrated`
fallback (`3c0a5c1f…`, `1904 kB`). `RTC-001` root cause isolated (uninitialized
`month=0` hardware calendar; read-only kept, LavEmu `rtc-001-invalid-month`
profile added). `INPUT-001` single-key table matches BareOS identically;
`1+2 → 2+4` shares `KPD_MEM2` (word 1) with `3`. `SD-001` **`BLOCKED`** at
`CMD0` after 3 distinct evidence-backed attempts (`gate1=0000dff3`,
`pullen1`/`pullsel1` bits 0..4 read back `0`). `LavEmu` `112/112` tests pass.
Stopping before Stage 2.

- LavFlash stdlib curses workflow: `HOST_VALIDATED` on host. It uses the existing
  `lavos_boot.py` backend and libusb bridge, requires explicit audited image
  selection, separates USB enumeration from handshake/Linux evidence, and
  stores user-owned session logs under XDG state. Eight host tests pass,
  including PTY navigation and resize; RAM-boot and console integration remain
  physical-hardware-pending.
- Existing `lavos_boot.py` records JSONL monotonic/UTC intervals for
  validation, each bundled BootROM/libusb transaction, completed RAM-send
  chunks, handoff response, gadget enumeration and observation timeout. The
  helper reports completed 1 KiB sends at 64 KiB intervals; LavFlash shows a
  recent host-measured chunk rate and does not invent kernel progress or ETA.
- LavBoot printk console after platform time initialization: `HOST_VALIDATED`
  candidate. Image 985,760 B, SHA-256
  `8cff1a90e769f374bd23e6652cf6d157126cd8aae78b62ca2cebc7dfe30b337a`.
  Physical splash and printk output remain untested.
- Integrated USB serial + LavBoot + framebuffer + keypad/evdev candidate:
  `HOST_VALIDATED` build and artifact audit. Diagnostic pulse loops and legacy
  BSD PTYs (`# CONFIG_LEGACY_PTYS is not set`) are disabled; `lcd_fb_init()`
  now runs via `late_initcall` after `fbmem_init` creates `fb_class`, and
  console wrap clears one 10-pixel text row instead of leaving stale text or
  holding IRQs off for a full-screen clear. Image 1,334,464 B, SHA-256
  `3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5`;
  package 1,334,480 B, SHA-256
  `cea025351babc3063db4e714a3b018126a1e975a423b56e936f3e655460d7026`;
  stage 556 B, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`;
  linked text/data/BSS 1,251,624 / 78,196 / 89,588 B, resident RAM span
  1,424,052 B. Its fbdev shadow is 40 KiB, RGB565 read/write, no mmap.
  LavFlash (`tools/lavflash/tui.py`) resets stale transfer state and switches
  to RAM Boot on start, guards `session.json` updates, caches history, and
  redraws cleanly after console exit; `lavos_boot.py` error output now points
  to `command-XX.stdout`. Physical coexistence and all framebuffer operations
  remain pending.
- Frame capture/conversion code is preserved but excluded from this milestone.
  No guest capture command or physical screenshot is claimed.
- LavEmu's 111-test suite, LavFlash's 8-test suite, and
  `test_lavos_boot_progress` pass. Prior 30M/50M initcall-traced runs on the
  previous integrated build (`c49d898a…`) confirmed
  `mt6261_lavboot_console_init` completed (`display_on: true`, 5,581 commands,
  1,854 `ramwr_start`, 400,731 bytes) and initcall #83 (`0x00139550`) was
  `pty_init`, with trailing PC samples inside `update_wall_time()` due to the
  accelerated GPT4 profile jumping ahead of GPT1 IRQs.
  LavEmu remains ARM926-backed and its LCD panel model is synthetic, so a pass
  does not constitute physical LCD evidence.

**Next:** perform one integrated physical RAM boot through LavFlash to check
boot text, automatic USB console, keypad coexistence, fbdev commands, runtime
memory, and monotonic boot timing. Physical verification is not available to
the agent. Stage 1 remains paused at LED-001 and will not resume as part of
this milestone.

Current continuation: USB-007 sequential traffic is hardware verified. The
original SD-001 clock-fast image reached its diagnostic and timed out on CMD0
(`ret=-110`, first `cmdsta=00000000`). A source-backed candidate with the
legacy post-reset FIFO-clear sequence (patch 0026) compiled and passed the
ARM/layout audit. Its first RAM boot did not enumerate the Linux gadget, but a
retry connected `g_serial` and the actual MSDC diagnostic ran. CMD0 again
timed out with `ret=-110`, `cmdsta=00000000` and the same snapshot; CMD2 was
not sent. The FIFO-clear change did not resolve this symptom. SD root cause,
card presence, and R2 order remain unknown. Do not repeat this candidate
unchanged. The first LCD candidate left the physical panel white. Source
review found it used only a GPIO45–51 subset; patch 0027 now applies the
complete documented legacy GPIO table in the isolated test configuration.
The new 1,002,016-byte Image passed ARM/layout audit and focused LavEmu SIF
regression (SHA-256
`f4e2b75edcecda43242d34c463f69f39788acd0760c69140b9794e92e1ae4b1a`). The
full-table physical test also produced a white LCD with the keypad LED lit.

The offline emulator work remains preserved: the focused no-PTY SLAB/SLOB
profiles reached serial init, and the earlier SLOB stall was localized to
`pty_init`. LavVM append-mode protection and virtual NOR rollback/install
fault coverage are host validated. The most recent full acceptance is
`build/out/lavos-acceptance-overlay-preserve.json` (108 LavEmu tests plus host
suites, `hardware_verified:false`); details remain in the ledger below.

LavVM rejects borrowed descriptors with `O_APPEND`, because Linux `pwrite()`
appends regardless of the requested block offset in that mode. The temporary-
file regression, ASan/UBSan run and full acceptance pass. MSDC documentation
now records related MT8173/MT6582 and MT7628 R2 ordering sources as
cross-reference only; MT6261 ordering remains unverified and the emulator
continues to fail closed by default.

Latest continuation note: physical MEM-002 matched no-PTY images both reached serial userspace. SLOB reported 2,628 KiB MemFree/2,360 KiB MemAvailable versus SLAB's 2,596/2,340 KiB; both had 104 KiB KernelStack and progressing GPT1/USB IRQ and uptime counters. Each USB trace contained one exact txprobe payload. This does not validate PTY-enabled SLOB. Physical details, image/session hashes and scope are in `docs/MEMORY_PROFILE.md`.

Previous continuation note: `7fcce63` and the preceding continuation work are pushed. LavEmu's
USB completion-IRQ delay can now be swept explicitly (bounded 0–10,000,000
guest instructions) while retaining the fixed delayed-IRQ regression as the
default. The actual guarded 977,504-byte Linux guest (`fa3e8eeb…`) passed its
enumeration and four-command serial integrity oracle at delays 64, 2,048 and
65,536, in addition to the existing 512-instruction matched-control result.
Each run recorded 0 integrity errors. Results are uncommitted build outputs;
the reproducible commands and SHA-256 values are in
`docs/emulation/KERNEL_BOOT.md`. These synthetic timings do not establish the
physical USB root cause or resolve USB-007. An attempted run with the older
queued guard artifact never entered USB initialization and was excluded as an
invalid image/config comparison. The consolidated host acceptance then passed
101 LavEmu tests plus all existing host component suites in 7.69 host seconds;
result `build/out/lavos-acceptance-usb-delay.json`, SHA-256
`e4c99eaab1fd10f437a4a4399222f2c5178ec99d2f9a114fd42f8b9b7242b863`,
`hardware_verified:false`. A report-only legacy NOR layout fixture now feeds
the auditor regression and is rejected by verified-evidence mode. Consolidated
acceptance passed 101 LavEmu tests and all component suites, including five
GFH scan cases and nine layout cases, in 7.68 host seconds; result
`build/out/lavos-acceptance-nor-map.json`, SHA-256
`c54f9e22d139cbecb39e4c3bf517ba95e90adc63543db129632378cc6ebdb85c`,
`hardware_verified:false`. Focus next on independent Phase 05/09 host work;
physical writes remain prohibited.

Phase 09 now also has `tools/mt6261/gfh_scan.py`, a read-only scanner bounded
to regular files and 64 MiB by default, with candidate and nesting limits. It
found four structurally plausible FILE_INFO headers in the private pinned
4 MiB stock dump; the last header's entry offset precedes its payload. This is
metadata inventory only, not signature authentication or boot evidence. Five
synthetic tests pass; no stock image or scan artifact was committed. Existing
GFH/layout tests pass (7 and 9 cases). Acceptance includes scanner and
reported-map fixture tests; result and SHA are in the continuation note above.

Previous continuation note: `501c94f` is pushed. Phase 11 now has a source-backed, explicitly
unselected shortlist in `docs/applications/BACKEND_RESEARCH.md` (TinyExpr,
minimp3, TJpgDec and BusyBox). No upstream source was added. ARMv5TEJ/NOMMU
builds, bFLT compatibility, target memory costs and actual guest execution
remain unvalidated. Phase 08 LavVM now reports requested allocation bytes for
its context, slot array and cache payload, and rejects `size_t` overflow in
the complete allocation sum. `make -C userspace/lavvm check` passed with the
new accounting and overflow cases. This is host-only accounting; target ABI
allocator overhead and filesystem cache remain outside the reported total.
Phase E11 gained a bounded Capstone literal-pool scanner with ARM/Thumb fixture
tests and a cross-check of the selected stock LCD function range. The virtual
SD card fixture now accepts the Linux-used 512-byte CMD16 after selection,
fails closed for unsupported block sizes, and keeps SDHC busy if the initial
ACMD41 omitted HCS. A new validator checks the machine-readable hardware
spec's evidence labels, memory bounds, alignment, and local citations. Full
basic acceptance passed with 99 LavEmu tests, 4 firmware-xref tests, and 5
spec-validator tests; `hardware_verified:false`. Result
`build/out/lavos-acceptance-hw-spec.json`, SHA-256
`d989062087b4e770e5a7e7f9e53129afbb3a4e3c9c6e4b49650afe083e6fb5da`.
The 22M-instruction MSDC guest regression passed in 415.98 host seconds with
the recorded 977,504-byte image (`5ad4f25d…d89ce0`): unknown R2 failed closed
at the R2 read and synthetic R2 reached `/init`. Result
`build/out/lavemu-regression-msdc-hcs.json`, SHA-256
`7ccfdd37d47260a68e707ae07d02d4bd58973845dadb3b0aba48662c1873997e`.

## Current state

- **Current phase:** focused physical validation campaign, using LavEmu as a
  reference while preserving the emulator-first work.
- **Current task:** inserted Developer Tooling Milestone, LavFlash foundation. Original Stage 1 resume point is LED-001. LavFlash has a standard-library curses TUI, audited artifact discovery, existing loader integration, user-writable session metadata and existing bridge attachment; host tests and a PTY UI smoke test pass. LavBoot, profiling, framebuffer, integrated kernel and physical TOOL tests are pending. RTC-001 has partial physical evidence: stable raw reads and seconds progression, but month 0 causes `-EINVAL`; calendar root cause remains unresolved. LCD-003 visible PIO frames, all twenty individual keypad mappings and matched no-PTY SLAB/SLOB runtime snapshots are hardware-verified. Key rollover and PTY-enabled SLOB remain unresolved. Git index writes fail with a read-only
  filesystem error. The working tree retains all pending changes. The SYSRAM stage acceptance now injects a post-copy destination
  byte fault and verifies the real guest status `0x105`, in addition to the
  valid handoff and prior four rejection boundaries. Six artifact-dependent
  profiles pass against `build/out/mt6261-emulator`; no physical result is
  implied. LavEmu now exports the guest-generated LCD fixture surface to
  native-size PPM for headless inspection. The persistent virtual NOR overlay
  now drops an incomplete trailing append while preserving prior valid records;
  fully present records with bad CRCs remain fatal. Whole-project acceptance
  now passes 97 LavEmu tests. Next focus: close identified emulator or
  transfer/storage gaps
  with host/guest tests while preserving hardware-pending distinctions.
  Earlier task detail: connect the now-tested host LXF1 stream sender and ACK
  tracker to a future Linux raw-TTY transport. The host sender uses two bounded
  file passes and refuses to emit COMMIT if the second pass differs in length
  or CRC. ACK tracking validates session/type/sequence/accepted length, holds
  exact retry bytes, suppresses duplicate ACKs and surfaces matched ERROR
  responses. This is protocol code only; there is still no raw TTY process,
  target libc, Linux NOMMU integration or hardware transfer. The C dispatcher
  accepts exact BEGIN/COMMIT retries and suppresses duplicate DATA. The
  freestanding ARMv4T probe exercises transaction and response vectors. The
  POSIX writer is host-tested for no-overwrite atomic publication. Integrated
  acceptance passes with 93
  LavEmu tests. The CPU adapter rejects ARM modes absent from ARM7EJ-S when
  set through the host API or a privileged guest `MSR CPSR_c` instruction;
  this is a policy guard on the Unicorn backend, not full ARM7EJ-S fidelity.
  The host Python sender has 19 tests including changed-source, response retry,
  duplicate ACK and mismatched ERROR cases. No Linux target libc/toolchain was
  found locally, so target runtime integration remains blocked.
  The guarded/unguarded EP1 race result remains the synthetic match described
  under task 5.4-j and in `docs/emulation/KERNEL_BOOT.md`.
  See `docs/emulation/KERNEL_BOOT.md`. An earlier LCD-001 source
  comparison used masked GPIO45–51 and the stock RAM-write sequence.
  The SLAB guest memory profile returns actual `/proc/meminfo` and increasing uptime through gadget serial;
  two matched SLOB images passed static audit but stalled before USB
  enumeration at 24M instructions, including one with the original printk
  buffer. A third 32M trace still stopped before stage 12 and collected GPT
  ticks/IRQs without an exception; samples show allocator and scheduler work,
  not a proven deadlock. No SLOB runtime numbers were produced. Further work
  needs focused initcall/allocator instrumentation; this emulator blocker is
  parked and the physical comparison remains independent.
  The Phase 7 RTC guest slice is complete against a fixed
  synthetic fixture: the actual Linux image returned two `/proc/driver/rtc`
  reads over the scripted USB TTY and the oracle checked 24 ordered 16-bit
  reads. Its 1,011,328-byte Image passed ARM/layout audit; the current LavEmu suite has 93 passing tests
  and whole-project basic acceptance pass. The refreshed acceptance record
  `build/out/lavos-acceptance-usb-race.json` passed with guest Image SHA
  `fa3e8eeba36e8183d04fb99206e78d419775bcf6858cbd7f2a2ca615d7087cf2` and
  result SHA `14c10f69a978c5d586b77891aeab8e4ecd1841d8bd2a64393d493d58fe862326`.
  Latest whole-project acceptance after the LCD GPIO/transfer-start candidate:
  `build/out/lavos-acceptance-lcd.json`, SHA-256
  `c7b5c15641c19c00e6bb0f4f29a3fe8a87275bff1b8a7860f3fe7e4772659f08`;
  94 emulator tests and host/component checks passed. The candidate Image is
  1,002,016 bytes and records `hardware_verified: false`.
  RTC and LED physical tests remain
  pending. The keypad LED profile also passed actual guest execution with
  three commands and final modeled register writes 3→0. The current LCD source
  audit found Linux omits the legacy direction/pull/output GPIO board table;
  this is a candidate for the white panel, not an established cause. The
  strict panel model captures guest writes and checks bounds but does not
  treat the driver sequence as an independent hardware oracle. Existing
  unblocked Phase 5 work includes the fixed-memory LXF1
  parser and host codec, but no target toolchain, raw TTY file transaction or
  executable loader. Static XIP snapshots execute actual ARM instructions in
  a read-only test window; the SFI fixture still keeps explicit BROM versus
  legacy-DA status candidates unresolved. Phase 11 `.lapp` host packaging is
  tested but has no target installer or app runtime. E10 now has 90 unit tests
  plus optional guest and stage gates. USB queued/concurrent transport and
  physical EP1 behavior remain unresolved. The complete scripted twenty-key
  guest test remains emulator-validated only.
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
- **Latest relevant commits:** `aed8d89` adds native-size guest LCD PPM export;
  `58a9fb5` adds post-copy SYSRAM destination CRC
  fault validation; `5081ab9` preserves CMD0 status and records the audited
  SD diagnostic candidate; `f5c0691` corrects isolated LCD pin and
  RAM-write transfer setup; `c80166c` wires the LavXfer DATA callback into
  the C file transaction; current ARM-execution test changes are not committed.
  Earlier milestones include `318b39b`, which documents the NOMMU toolchain candidate;
  `56140d4` adds the bounded LXF1 C receiver; `cf9d827` adds the consolidated host acceptance
  runner; `bf5fd6b` adds the bounded `.lapp` host format; `42ff15e` records
  the SFI ARM-to-MMIO probe;
  `fe321a6` adds that probe; `4daab7a` adds explicit source-candidate SFI
  fixture tests. `9f4d367` refreshed the emulator ledger. `dacef76` made XIP
  overlay snapshot loading
  read-only and fail-closed; `2c9f3e2` added read-only guest XIP snapshots;
  `fd25978` hardened NOR overlay lifecycle and reconciled stock NOR evidence;
  `9f946a3` inventoried emulator dependencies/licenses; `20e8392` added
  virtual NOR install checks;
  `6802a14` clarified the candidate NOR identity
  against Winbond's W25Q32JV datasheet; `e8953fe` added persistent disposable
  NOR sidecars; `633c9e1` added the initial COW image helper; `d180a23` fixed
  LavVM cache invalidation after
  short backing reads; `e674000` integrated both MSDC guest boundary
  checks; `1636f12` fixed the omitted MSDC initcall and isolated test configs;
  `eb4feee` added the host-side MSDC fixture. `ef6ae4d` added the synthetic keypad matrix and
  passing guest input test; `0c07991` added ARM SVC vector entry and
  documented first guest bFLT syscalls; `cc25abb` added automated USB-007 regression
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
  `main` and pushed to `origin/main`; the pinned legacy submodule is unchanged.
- **Preserved hardware baseline:** Linux 3.18.140 ARMv5TEJ/NOMMU, verified
  RAM boot, first userspace, USB EP0 enumeration, EP1 bulk transport, and
  generic gadget serial remain separate from the pending diagnostic image.
- **Pinned legacy submodule:** unchanged.
- **Third-party inventory:** `THIRD_PARTY_NOTICES.md` now records the installed
  emulator dependencies and their upstream licenses; no application backend
  has been selected or copied.
- **Flash writes:** none.
- **LavEmu architecture:** interim Unicorn 2.1.4 + Capstone Python 5.0.9
  (engine API 5.0.7) backend
  selected. ARM926 is only a backend candidate, not ARM7EJ-S identity; a code
  hook rejects conventional CP15 MRC/MCR operations. The machine map loads
  from `docs/hardware/mt6261-spec.json` and enforces 4 MiB PSRAM, 44 KiB
  SYSRAM, and read-only erased 4 MiB NOR.
- **LavEmu validation:** the focused suite currently passes 94 tests covering ARM/Thumb
  execution, CP15 rejection, mapped keypad LED writes, fail-closed unknown PMU
  reads, CIRQ mask/status/EOI, GPT setup and virtual tick, IRQ entry/return,
  strict memory bounds, and read-only NOR. A 100k-instruction direct Image
  run reaches trace checkpoint 4 (`start_kernel()`); a 1M run reaches
  checkpoint 6 (CIRQ initialization). An isolated `mt6261_emulator_defconfig`
  disables the physical LED delay loops while retaining trace markers. Its
  5M-instruction run observed 464 accelerated virtual GPT ticks and 461
  injected guest IRQ entries, with no emulator fault. A 10M run captured trace
  writes for stages 10 (`rest_init`) and 11 (`kernel_init`). The latest
  18M-budget run wrote stages 12 (`kernel_init_freeable()` completed) and 13
  (`run_init_process()` attempt), entered the bFLT `/init`, and routed five
  actual guest SVC instructions through the Linux vector: three mount calls,
  open of `/dev/ttyGS0`, and a write attempt. The guest then reached the
  kernel idle loop without an emulator fault. Progress past each successive
  SVC establishes that earlier calls returned; the later virtual host captured
  gadget TTY output and exercised one command.
  The run took 184.24 host seconds, not a target performance estimate. Current base serial Image
  SHA is `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
  The emulator-only Image is 977,504 bytes, SHA-256
  `e92c054861165cb28cbfcffe6977868a9736f4a473ba9a44a90d37e709886bc6`.
  A 20M run reached UDC-enter stage 64 at instruction 17,234,537, then stopped
  on guest write `0xA0010324` (USB CTL1 CLR, bit 2) at PC `0x000b4d48`. The
  legacy firmware and tracked Linux UDC both document this gate write. LavEmu
  now accepts only that exact write; the reset state is still synthetic. A
  rerun then stopped at an unmapped 32-bit read from `0xA0170140`. The legacy
  header declares `UPLL_CON0` there as 16-bit, while Linux patch 0013 uses
  `readl`/`writel`. Patch 0023 adds an opt-in 16-bit access candidate, enabled
  only by `mt6261_emulator_defconfig`; default hardware configs retain the
  original access. With the 16-bit candidate, the guest passed UPLL setup and
  then read the legacy-documented `USB_CTRL_CON` at `0xA0900240`, followed by
  the `USB_PHY_CON4` read at `0xA09108C4`. A 17.3M run captured UDC stages 64,
  65, 66, and 67 (`UDC_ENTER`, `PHY_READY`, `CTRL_READY`, `PULLUP`) without a
  model fault. This is guest-local startup only, with no external USB host;
  EP0/enumeration was subsequently modeled and exercised as described below.
  LavEmu models only documented
  `USB_CTRL_CON` bits 0/5 and PHY bits CON4[15]/CON0[11], each under an
  explicitly synthetic reset profile. The emulator Image ELF text/data/BSS are
  901,652/73,028/48,336 bytes; linked RAM span is 1,025,840 bytes.
- **Virtual USB reset:** a separate 18M guest run with the explicit
  `--usb-host-reset` profile delivered one scripted bus reset after Linux
  enabled its pull-up. Guest trace stage 68 was written by the Linux UDC IRQ
  handler; total counts were 1,762 injected IRQ entries and 1,764 virtual
  ticks, no emulator fault. A later scripted host profile handles EP0
  enumeration; that does not yet implement EP1 transactions.
- **Virtual USB EP0 enumeration:** patch 0024 was added after guest execution
  exposed `ep0_send()` using the currently selected EP1 register bank. It now
  explicitly selects endpoint zero. The isolated emulator Image is 977,504
  bytes, SHA-256
  `63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81`;
  ELF text/data/BSS are 901,652/73,028/48,336 bytes and the ARM/layout audit
  passed. The 18M actual-guest run completed five scripted standard requests;
  device/config descriptors and address/configuration state all validated.
  It reached the gadget TTY greeting write path, but the host did not ACK EP1
  or send data. Host JSON is retained at
  `build/out/mt6261-emulator/logs/usb-enumeration-0024.json`, SHA-256
  `5ba00bf6d81a55d4aab347d01f32d76a146f36ecbe19a5991e019178ad2592cc`.
  Duration 189.56 host seconds, 1,764 accelerated virtual ticks, 1,773
  injected IRQ entries. This is emulator evidence, not physical USB evidence.
- **Virtual gadget serial:** a scripted host ACKed guest EP1 IN packets and
  exchanged one `help\n` plus three `txprobe\n` OUT packets. All four actual
  guest responses validated; each probe returned exactly 64 `A` bytes and 48
  `B` bytes. One earlier capture omitted `ledon `, so no repeatability or
  physical root-cause claim is made. Stress JSON is in
  `build/out/mt6261-emulator/logs/`, SHA-256
  `e79924b590e0bfa3742dae1935344a95edb01f5ed2189d0dcc30c838f54df3e0`.
  Host run duration was 243.65 seconds, not target timing.
- **SYSRAM stage execution:** `lavemu stage-boot build/out/mt6261-emulator`
  executed the actual 556-byte stage and 977,520-byte package. Guest stage
  status reached 9 (`final Linux handoff`); relocated kernel bytes matched the
  Image immediately before entry; the guest reached Linux trace checkpoint 7
  in a 2M traced-instruction continuation. Untraced stage runtime was 1.161
  host seconds; traced kernel runtime was 21.246 host seconds. These are host
  measurements only. Image SHA-256
  `63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81`,
  package SHA-256
  `e825e2251174db2a3c4751c19a6d0719b63ae8b40ad447d9098016a20948f5a5`,
  stage SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  CACHE_CON and EMI_REMAP initial state comes from the existing loader's
  `setup_args` values, not silicon reset state. Raw JSON is ignored under
  `build/out`. The stage artifact selftest additionally passed the guest
  rejection statuses for bad remap (`0x101`), active cache (`0x102`), bad
  header (`0x103`) and bad source CRC (`0x104`). Destination corruption is
  not yet covered.
- **Pending local work:** repeat non-repeating serial payloads across EP1
  packet/request boundaries and trace the initial missing-token capture. Do
  not infer physical serial reliability from the emulator script.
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
| 5.4-g | Default-depth EP1 in-flight guard | `HARDWARE_VERIFIED` (sequential) | Patch 0021 passed 10 + 100 fixed-pattern probes and eight varied responses. Physical cable reconnect and simultaneous traffic are pending. |
| 5.4-h | Saved USB trace response auditor | `HOST_VALIDATED` | New stdlib-only `usb_trace_audit.py` reconstructs IN data, accounts for terminal backspace editing, and checks txprobe response contents. Five synthetic tests pass. It reanalyzed saved evidence: USB-005 4/4 exact; USB-006 2/3 exact (the first had one extra B packet). No device interaction. |
| 5.4-i | Bounded USB-007 regression orchestration | `HOST_VALIDATED` | `usb_serial_regression.py` drives ten sequential `txprobe` commands and one `meminfo` over the existing libusb bridge, saves raw terminal/transfer evidence, and invokes the trace auditor. Its PTY orchestration passed a host-only fake-bridge test. It has not been run on the device; USB-007 remains `HARDWARE_PENDING`. |
| 5.4-j | Delayed EP1 completion IRQ race stimulus | `EMULATOR_VALIDATED` (synthetic ordering only) | A matched build pair used the same config/initramfs and differed only by patch 0021. Under the same 512-instruction synthetic ACK-to-IRQ delay, the unguarded 977,504-byte Image (`bf79a6e3…`) duplicated the `help` response across two ACKed IN packets and failed transcript integrity; the guarded Image (`fa3e8eeb…`) completed four commands/20 ACKs without errors. This validates the regression stimulus and guard in the model, not MT6261 latency or a physical fix; USB-007 remains `HARDWARE_PENDING`. Full hashes and captures are in `docs/emulation/KERNEL_BOOT.md`. |
| 5.4-k | EP1 deferred-completion sensitivity sweep | `EMULATOR_VALIDATED` (synthetic ordering only) | Added a validated configurable ACK-to-IRQ delay. The guarded 977,504-byte guest completed enumeration and all four scripted commands with zero integrity errors at 64, 2,048 and 65,536 guest instructions (19, 19 and 15 deferred IRQs); the existing 512 case remains. Results and JSON hashes are in `docs/emulation/KERNEL_BOOT.md`. The initial stale queued-artifact run did not reach UDC init and was discarded from comparison. No physical USB behavior is established. |
| 5.5-a | Audit NOMMU userspace toolchain and bFLT path | `BLOCKED` (candidate researched) | `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md` records the Buildroot + uClibc-ng + ARM FLAT/elf2flt candidate and source evidence. Host recheck still finds no Buildroot, elf2flt, Linux ARM compiler or matching source archives; earlier source retrieval failed at DNS. No toolchain build or target ABI claim. Preserve the assembly init and proceed only when permitted source artifacts are available. |
| 5.5-b | Build minimal BusyBox bFLT shell and resolve initial console | `BLOCKED` | A real shell needs the unavailable NOMMU userspace toolchain. The console warning is explained in `docs/USB_CONSOLE_ROADMAP.md`: initramfs lacks an early console node and generic gadget TTY is not a printk console. The userspace command loop still works. Candidate dependencies and compatibility gates are in `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md`. |
| 5.6-a | Binary-safe host/device file transfer | `EMULATOR_VALIDATED` (parser + in-memory transaction component) | Python stream codec has 19 tests, including explicit BEGIN/COMMIT frame IDs, metadata bounds, ACK/ERROR payload vectors, bounded file streaming, empty files, source-change abort before COMMIT, exact retry bytes, duplicate ACK suppression and ERROR matching. The C receiver uses fixed frame/payload storage, checks session/sequence/CRC, suppresses exact duplicate DATA delivery, and resynchronizes after corrupt frames. Seven parser tests pass under strict warnings and ASan/UBSan. Six C wire-dispatch tests cover a fragmented complete BEGIN/DATA/COMMIT transfer, duplicate suppression, idempotent BEGIN/COMMIT retries, empty files, malformed control rejection, sequence-gap abort, caller abort and fixed response vectors. The freestanding ARMv4T probe executes that wire path and ACK/ERROR vectors under LavEmu’s ARM926 backend. This is component execution, not ARM7EJ-S, Linux NOMMU, USB or physical verification. No raw TTY adapter or executable validation exists. |
| 5.6-b | Bounded file transaction core and metadata | `EMULATOR_VALIDATED` (component only) | Portable C transaction state machine streams through caller-provided object callbacks, bounds declared size, checks final length and whole-file IEEE CRC32, and commits only on exact metadata. Eleven C tests pass under strict warnings and ASan/UBSan. Helpers decode eight-byte big-endian BEGIN/COMMIT fields and require control sequence zero; malformed lengths and invalid session/control sequence fail. The ARMv4T guest probe exercises valid metadata begin/commit and abort on a deliberately wrong final CRC. |
| 5.6-c | POSIX transaction writer | `HOST_VALIDATED` (host filesystem fixture only) | New adapter uses a caller-provided directory FD, rejects path components, writes a bounded transaction to an exclusive 0600 temporary file, syncs it, and publishes with `linkat` so an existing destination is not replaced. Three tests cover exact binary publication, preservation of an existing file with temp cleanup, and traversal/wrong-metadata rejection. Host strict and sanitizer runs pass. This has not been cross-built against target libc or exercised on LavOS. Latest overall acceptance is `build/out/lavos-acceptance-lcd.json`, SHA-256 `c7b5c15641c19c00e6bb0f4f29a3fe8a87275bff1b8a7860f3fe7e4772659f08`; it includes the LCD candidate Image and 94 emulator tests. `hardware_verified:false`. |
| 6-a | MSDC card identification | `HARDWARE_VERIFIED` | SD-001C captured physical R2 and selected the card. SD-002 confirmed native read-only access. |
| 6-b | SD rootfs and controlled write configuration | `TODO` | Depends on read-only card and block integrity evidence. |
| 7-a | LCD | `HARDWARE_VERIFIED` (bounded PIO pattern output) | LCD-003 patch 0029 RAM boot enumerated as 0525:a4a6. Owner observed the `pp pr pg pb pw pk pt pp` frames render; every request returned `Frame submitted.`. Serial dmesg retained step 13, 20,480 pixels, ID/retry 0x13c0, strap 0. Session `build/out/mt6261-usb-lcd-pattern/hardware/linux-ram-20261226-123427`; user trace and precise scope in `docs/PENDING_HARDWARE_TESTS.md`. Exact orientation, clipping and colour fidelity remain open; no fbdev integration yet. |
| 7-b | Polled MT6261 keypad and Linux evdev | `HARDWARE_VERIFIED` (individual keys) / `HARDWARE_PENDING` (rollover) | Image `build/out/mt6261-usb-kpd` booted and gadget enumerated. All twenty individual keys produced expected press/release codes, including star code 55 in an isolated scan. Repeated simultaneous physical 1+2 yielded Linux codes 2+4 instead of expected 2+3; USB trace carries these in distinct transfers. Cause/support unresolved. One serial-duplicated row also makes the existing strict transcript decoder reject the full capture. Evidence and scope in `docs/PENDING_HARDWARE_TESTS.md`. |
| 7-c | Read-only MT6261 RTC class driver | `EMULATOR_VALIDATED` (fixed fixture) | Patch 0017 and isolated serial+RTC config pass ARM audit. Actual Linux guest procfs returned the fixture date twice through gadget serial; the strict oracle verified three complete ordered snapshots (24 16-bit reads) at 18,155,288 instructions, with no serial errors. Result `build/out/mt6261-emulator-rtc/rtc-regression.json`, SHA-256 `912b776407e0742772f76d36544a2eaf45fa60da5ade91ca9f94b9d0b565cf33`. Fixture represents 2024-02-29 12:34:56; physical register validity and progression remain `HARDWARE_PENDING` in `RTC-001`. |
| 7-d | Keypad LED class driver | `EMULATOR_VALIDATED` (guest class path) | Patch 0018 and isolated `mt6261_usb_serial_led_defconfig` build and pass ARM audit. The actual bFLT `/init` now has its `/sys` mountpoint; the LED regression passed three serial commands at 18,097,596 guest instructions (196.77 host seconds), with no serial-integrity errors and final PMU writes 3→0. Result `build/out/mt6261-emulator-led/keypad-led-regression.json`, SHA-256 `7527a2a87649925a58ce1dfd4b289054ce39b38deec4465e24b84bf4998d286a`. Emulator config Image is 1,003,072 bytes, SHA-256 `9625d05e4a219523d856e02a0fbd7fab838b80c7bd117dc81b1c594236522767`; physical candidate Image is 985,856 bytes, SHA-256 `c1e2c1758d7119defe5239d7f43aa504c4b8e17fccb377cd0ae6bad0037b3afe`. The model uses a synthetic reset value of 0; physical on/off remains `HARDWARE_PENDING` in `LED-001`. |
| 8-a | Memory profiling/reduced config | `HARDWARE_VERIFIED` (matched no-PTY comparison); PTY-enabled SLOB `HARDWARE_PENDING` | Matched physical no-PTY builds both reached serial userspace and showed progressing GPT1, USB IRQ and uptime counters. SLAB MemFree/Available 2596/2340 KiB; SLOB 2628/2360 KiB. Both KernelStack 104 KiB. Exact metrics, artifact/session hashes and limits in `docs/MEMORY_PROFILE.md`. PTY initialization was excluded and remains unverified. |
| 8-b | LavVM file-backed buffer library | `HOST_VALIDATED` | `userspace/lavvm/` implements explicit offset reads/writes, fixed clean-first LRU cache, dirty writeback and explicit sync. It now rejects `O_APPEND` descriptors before cache writes because Linux `pwrite()` appends despite explicit offsets in that mode. The regression, `make -C userspace/lavvm check`, and ASan/UBSan (`detect_leaks=0`) pass. No device integration or hardware claim. |
| 8-e / 9-c | Disposable virtual NOR image helper and XIP snapshot | `HOST_VALIDATED` | `emulator/lavemu/nor.py` overlays changes over a read-only regular base image. Persistent sidecars are CRC checked, base/geometry bound, and single-writer locked. Reopen now preserves valid records and removes only an incomplete trailing record from an interrupted append; complete corrupt records still fail closed. Ten NOR-helper tests and two XIP-map tests pass. LavEmu can snapshot a base/overlay into the read-only guest XIP window; a test executes an actual ARM instruction from `0x10000000`. Guest SFI writes, boot image loading and cold boot remain unimplemented. |
| 9-e | SFI MAC source-candidate PIO fixture | `HOST_VALIDATED` (isolated fixture plus ARM-to-MMIO probe) | `SfiMacPioFixture` accepts only an explicit `brom` or `legacy-da` completion-bit profile and a disposable `VirtualNorImage`; four tests cover JEDEC/status/read/program/erase, fail-closed malformed accesses, and a short ARM PIO readback. The profile is not attached to the Linux guest and selects no physical behavior. BROM-versus-DA status bits and GPRAM capacity remain unresolved pending hardware evidence. |
| 11-a | Deterministic application package format | `HOST_VALIDATED` (host tooling only) | `tools/lavos_app_package.py` builds, verifies and extracts bounded `.lapp` ZIPs with per-file SHA-256, executable entry metadata, safe relative paths, duplicate rejection, duplicate JSON key rejection, and atomic no-replace extraction publication. Seven host tests pass, including publication-race and ambiguous-manifest cases. No target installer, bFLT/ARM ABI validation, SDK, app execution or dependency backend exists. |
| 10-b | Whole-project host acceptance runner | `EMULATOR_VALIDATED` (basic, keypad, LED, RTC, SLAB memory and LCD guest slices) | Whole-project basic acceptance passed after the stage-fault, PPM and NOR recovery changes: 97 LavEmu tests, target guest entry, application package, serial initramfs, GFH/layout, virtual installer, transfer, USB harness, and LavVM checks. Result `build/out/lavos-acceptance-nor-recovery.json`, SHA-256 `0688d40422e2a51aad6575ea2d2d95d2b1cdf5e0ffd0c169ca35fe1855e2608a`; 1,002,016-byte LCD guest Image SHA-256 `5b5fae27f485f64945eb4d4edcb219d8d2a0979bddaf8df5c62d8ee95266800c`. `hardware_verified:false`. |
| 10-c | EP1 configurable-delay regression acceptance | `HOST_VALIDATED` | Added configurable synthetic IRQ delay and two focused parameter tests. Full host acceptance passed 101 LavEmu tests and all component suites in 7.69 seconds; result `build/out/lavos-acceptance-usb-delay.json`, SHA-256 `e4c99eaab1fd10f437a4a4399222f2c5178ec99d2f9a114fd42f8b9b7242b863`, `hardware_verified:false`. Three separate actual-guest serial runs passed at 64, 2,048 and 65,536 guest-instruction delays; details in `docs/emulation/KERNEL_BOOT.md`. |
| 9-f | Bounded GFH container inventory | `HOST_VALIDATED` | New read-only `gfh_scan.py` inventories structural header metadata in regular files without extracting payloads; strict scan-size/candidate/relation bounds and five synthetic cases pass. Local pinned dump inventory reports four headers, one with invalid entry offset. No firmware payload or private dump is emitted; no bootability or authentication claim. |
| 9-g | Historical NOR map fixture | `HOST_VALIDATED` | Added a machine-readable legacy-reported 4 MiB map with six `reported`/`unknown` regions and no placements. The layout auditor accepts its arithmetic but reports incomplete evidence and rejects `--require-verified-evidence`; the fixture test passes. It is explicitly not a current-handset layout or installation plan. |
| 9-d | Manifest-driven virtual NOR install | `HOST_VALIDATED` | `tools/mt6261/virtual_nor_install.py` defaults to plan-only. Explicit virtual apply requires a layout-audited placement, regular fixture files, an empty overlay, and erased destination bytes; it writes only the COW sidecar and reads back the payload. Four temporary-file tests cover plan-only, apply/readback, rejection, and symlink base handling. No guest boot, physical device or flash write is involved. |
| 8-c | External AHB cache feasibility | `BLOCKED` | Read-only audit in `docs/CACHE_FEASIBILITY.md` found no Linux-safe maintenance path or verified controller completion/coherency contract. Keep cache disabled; do not test raw controller writes. |
| 8-d | NOR kernel/application execute-in-place | `BLOCKED` | `docs/XIP_FEASIBILITY.md` records Linux NOMMU and bFLT mapping requirements. XIP kernel probe at `0x1000A000` fails the current MT6261 raw-Image linker assertions; application XIP needs a validated direct-mapping file backend. No NOR reads/writes or hardware claim. |
| 9-a | Flash layout, persistent image and recovery tooling | `HOST_VALIDATED` (virtual host slice) | `gfh_audit.py` and `flash_layout_audit.py` remain read-only validators. `virtual_nor_install.py` performs plan-only output by default and can apply a placement only to disposable regular-file fixtures through a COW sidecar, requiring an empty overlay and erased destination. Eight layout-audit tests plus seven virtual-installer tests pass, including injected mid-install interruption cleanup, source-payload drift rejection against the exact bytes to be written, and preservation of a valid pre-existing overlay when apply is refused. The partial overlay is discarded and the base remains unchanged. No handset manifest or physical write backend exists; raw Image still lacks GFH/cold RAM setup. |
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

## Historical actionable-work snapshot (superseded by campaign ledger)

The owner restored BootROM communication, RAM-booted USB-007, and completed
its 100-probe sequential integrity run. The 0026 SD-001 candidate has now
reached the real MSDC diagnostic over Linux gadget serial on retry, where CMD0
failed identically; the detailed line and transcript hash are in the hardware
log. After three distinct setup attempts (initial setup, corrected divider
update, then FIFO clear), stop changing CMD0 setup without new evidence.
Continue with LCD, keypad, matched allocator, RTC, LED, extended USB and SD.
No persistent operation is authorized.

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
| E01-a | Repository/tool/evidence audit | `HOST_VALIDATED` | Local stock dump and BootROM image are confined to the pinned legacy submodule; legacy README warns dump contains device-unique NVRAM. No copies or generated derivatives were made. Ghidra/Rizin/QEMU/Renode are unavailable; Unicorn 2.1.4, Capstone package 5.0.9 (engine API 5.0.7) and ARM binutils are available. `THIRD_PARTY_NOTICES.md` records current emulator dependency licenses. |
| E01-b | Sourced hardware specification seed | `IN_PROGRESS` | Added source-indexed SoC, memory, register, boot and flash docs plus JSON. Reconcile entries against subsystem reports and targeted disassembly; this is not a complete register contract. |
| E02-a | ARM/Thumb execution substrate | `HOST_VALIDATED` (limited) | Unicorn ARM926 backend runs short actual ARM/Thumb instruction sequences. CP15 MRC/MCR is rejected by Capstone code hook. Host CPSR setup and privileged guest `MSR CPSR_c` writes reject modes absent from ARM7EJ-S. This is a compatibility guard, not full CPU fidelity; exception/abort fidelity and physical comparison remain limited. |
| E02-b | Target memory/access enforcement | `HOST_VALIDATED` (limited) | 4 MiB PSRAM, 44 KiB SYSRAM and read-only 4 MiB erased NOR map from JSON. Bounds/overlap tests pass; all MMIO except the narrow LED model fails closed. |
| E02-c | PMU keypad LED, boot setup, CIRQ and GPT init MMIO subset | `HOST_VALIDATED` (partial) | PMU values 0/3 only; loader-seeded CACHE_CON/EMI_REMAP reads, CIRQ mask/status/EOI and GPT init pass focused tests. The virtual GPT profile generates modeled CIRQ source 23 and injects guest IRQ entries. Timing and reset state remain synthetic assumptions. |
| E02-d / E07-input | Virtual keypad matrix and Linux input driver path | `EMULATOR_VALIDATED` (scripted subset) | Synthetic active-low 5×16-bit matrix, scheduled transitions, and exact GPIO/KPD subset have host unit tests. With isolated `mt6261_emulator_keypad_defconfig`, actual guest execution enumerated EP0, ran bFLT serial `/init`, accepted `help`, three `txprobe` commands and `keys`, emitted ordered press/release events for all twenty mapped keys plus SYN records through `/dev/input/event0`, and returned to the prompt at 33,082,236 guest instructions. Physical key mapping, debounce and silicon remain `HARDWARE_PENDING`. |
| E03-a | Direct raw Image entry | `EMULATOR_VALIDATED` (partial) | At 100k instructions guest trace checkpoint 4; at 1M, checkpoint 6 after CIRQ init and GPT setup. See `docs/emulation/KERNEL_BOOT.md`. This bypasses SYSRAM stage and BootROM. |
| E03-b | SYSRAM stage execution | `EMULATOR_VALIDATED` (RAM handoff slice) | Actual stage status 9, pre-entry copied Image byte equality, and Linux checkpoint 7 verified. Six artifact-dependent profiles pass: valid handoff and rejection of bad remap, active cache, bad header, bad source CRC, and a destination byte corrupted after guest copy completion (status `0x105`). |
| E03-c | Virtual BootROM/NOR cold boot | `TODO` | Static XIP snapshots can now be mapped and execute actual ARM instructions, but no virtual NOR controller, GFH image loader or cold-boot path exists. |
| E04 | Guest IRQ/timer/kernel init | `EMULATOR_VALIDATED` (initial guest userspace path) | The 18M guest run reached stage 12, attempted `/init`, entered bFLT, and executed three mount calls plus open/write calls through the real guest SVC vector. Guest later reached `arch_cpu_idle`; virtual timer cadence remains accelerated and ARM926-based. |
| E05 | USB host and gadget transport | `EMULATOR_VALIDATED` (scripted subset) | Final keypad image passes five EP0 requests and five sequential guest TTY commands (help, 3×txprobe, keys); the complete 20-key matrix event sequence (40 EV_KEY transitions and 40 SYN records) was captured and verified before prompt return. The strict transcript oracle rejects an injected duplicate response. This is not concurrent-transfer/stress/reconnect validation; the physical serial duplication defect and USB silicon behavior remain unresolved. |
| E06 | SD card, image, and MSDC command-register fixture | `EMULATOR_VALIDATED` (diagnostic slice) | Fourteen focused SD tests and the prior 67-test full suite passed. The isolated emulator Image is 977,504 bytes, SHA-256 `5ad4f25db90e66862d5c66cd3b26babcb4a06085cf8394c3f9cc53bd25d89ce0`, and passes the ARM/layout audit. The real Linux diagnostic guest issued CMD0/CMD8/two CMD55-ACMD41 pairs/CMD2, then the unknown-order profile stopped at R2 response read (17,278,387 guest instructions). An explicitly synthetic R2 order completed the diagnostic and reached the init-process attempt at 18M instructions. The integrated `lavemu regression --profile msdc` run passed in 366.75 host seconds. No hardware order is claimed; no guest block/FIFO path or physical result. The shared suite later reached 71 tests after SFI fixture coverage, 72 after CPU-mode banking, 73 with the ARM transfer-parser probe, and now 75 with strict keypad matrix transcript and regression-contract checks. |
| E07–E09 / E11 | Peripherals, virtual persistent boot, and stock analysis | `IN_PROGRESS` | The actual Linux guest has scripted keypad matrix and LED-class slices; LCD SIF black-fill now has an isolated synthetic panel fixture and bounded framebuffer capture. SD is a bounded diagnostic fixture and NOR is a host-side COW fixture. Virtual NOR append failures now roll back to the last record boundary; if rollback fails, the open image refuses later mutations. Thirteen helper tests cover append rollback, seek failure, and corruption handling. No complete LCD controller, MSDC, NOR boot, or stock-firmware execution models exist. |
| E10 | Headless regression orchestration | `EMULATOR_VALIDATED` (initial slice) | 108 LavEmu unit tests pass, including initcall-record decoding and NOR append/seek failure injection. Consolidated acceptance `build/out/lavos-acceptance-overlay-preserve.json` (SHA-256 `f8de23ef8b64d240f55fde1173fbc679b2b5aeb1982336afa386b2b2969c679c`) passed in 7.68 host seconds with `hardware_verified:false`. The virtual installer has seven tests, including interrupted apply cleanup, exact-payload digest checking, and preservation of an existing valid overlay when apply is refused. Actual keypad guest passed all 20 ordered press/release pairs; LED and RTC slices passed under synthetic profiles. Matched no-PTY SLAB/SLOB guests reached serial init and returned actual memory/uptime data. Full peripheral/fault coverage remains TODO. |
