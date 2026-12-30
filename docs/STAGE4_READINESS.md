# LavOS Stage 4 Readiness & Architecture Handoff

Updated: 2026-12-27
Repository: `linux-mt6261` (`main`), based on `da31cc7` with uncommitted closure work.
Stage 4, LVGL, graphical shell, and consumer applications have not started.

> **Historical snapshot, superseded 2026-12-29.** The Stage 4/5 implementation
> was later consolidated into canonical `main`. LavShell v5 was physically
> displayed on Lava A3; v6 remains hardware-pending. The fresh unified GUI
> kernel build and full application acceptance remain open. Use
> [`product/PRODUCT_ENGINEERING_PLAN.md`](product/PRODUCT_ENGINEERING_PLAN.md),
> [`product/PRODUCT_REQUIREMENTS.json`](product/PRODUCT_REQUIREMENTS.json),
> and [`PERSISTENT_GUI_DEPLOYMENT.md`](PERSISTENT_GUI_DEPLOYMENT.md) for the
> current status. The dated estimates and guest results below remain historical
> evidence for their identified artifacts.

All later graphical interface decisions remain governed by the official
[design language](design/DESIGN_LANGUAGE.md) and [SVG references](design/README.md).

## 1. Readiness distinctions

| Question | Current assessment | Evidence and limit |
|---|---|---|
| Is Stage 4 technically possible? | **Yes, as a future development task.** | Linux 3.18.140 boots on the Lava A3, and the existing physical record covers persistent boot, USB/LXF1, LCD framebuffer, keypad, LED, and read-only MMC. This does not establish that every Stage 0–3 gate is formally accepted. |
| Is the recommended Stage 4 foundation ready? | **No.** | The current HW-A candidate ran all 15 native diagnostics in actual Linux under LavEmu. The run had real HW-03 and HW-05 failures, a blocked battery test, and guided confirmation requirements. EP0/EP1 and protocol validation passed. Physical acceptance, matched memory, and LCD timings are pending. |
| Is the optimization campaign accepted? | **No.** | Physical kernel XIP, writable SD, physical cache/MPU, and physical app XIP remain pending. The PIC libc app-XIP prototype passes in the actual Linux guest only. |
| Are Stage 0–3 formally accepted? | **No.** | Mandatory physical, guest, and peripheral requirements remain open in the canonical ledger. Keep the OPT-A through OPT-J gates unchanged and withhold final tags. |

## 2. Current conservative acceptance candidate

The current primary software candidate is `configs/mt6261_hardware_acceptance_defconfig`:

- Linux 3.18.140 NOMMU, SLAB, native uClibc-ng/bFLT and USB gadget serial;
- burst PIO LCD and rectangular framebuffer updates;
- keypad, LED, read-only MMC, RTC read-only path and recovery compatibility;
- Unix98 PTYs with devpts multiple-instance support;
- experimental cache/MPU disabled and physical MMC writes disabled.

Current built artifact:

| Field | Value |
|---|---|
| Image | `build/out/mt6261-hardware-acceptance/arch/arm/boot/Image` |
| Size | 1,796,672 bytes |
| SHA-256 | `d4035e8b0b46d02d445df897af1c33c4ab6454d6a62b334fd9dc5f67fbdade1c` |
| Config SHA-256 | `878fe3624b2228e0bbbd6ed1ab943742b95df73f1b685570024f114df521d9a8` |
| Source basis | `da31cc7` plus the current working tree |
| Diagnostic package | 11 native bFLT files, 446,636 bytes total, plus an explicit RAM-root marker |
| Readiness | Actual guest suite executed; RAM-boot candidate; complete acceptance is not established |

The final actual Linux guest reported `MemTotal=2396 KiB` and
`MemAvailable=1072/1052/1072 KiB` before, during, and after the bounded 16 KiB
allocation test. `MemFree` was `996/976/996 KiB`. These are virtual results for
one HW-A profile, not a matched A/B/C/D profile or physical measurements.
The dedicated HWA RAM-root marker keeps LavTest available when an SD card is
present and leaves SD access through the read-only block device.

## 3. Existing physical memory evidence

The exact HW-A image above has not been run on the Lava A3. Existing physical
records are tied to older artifacts and checkpoints:

- `docs/evidence/STAGE0_3/persistent/cl02-physical-lxf1.json` reports
  `MemTotal=2400 KiB`, `MemAvailable=1372 KiB` before a small LXF1 transfer and
  `MemAvailable=1368 KiB` after it. The test also recorded 300-byte LXF1
  transfer integrity, GPT1/USB IRQ counts, and uptime progression.
- `docs/MEMORY_PROFILE.md` records a separate verified serial session with
  `MemTotal=3016 KiB`, `MemAvailable=1724 KiB`, `Slab=1020 KiB`, and
  `KernelStack=104 KiB`.
- The current HW-A physical kernel residency and post-suite memory fields are
  not measured.
- Config B kernel XIP has guest evidence for 171,128 bytes of kernel RAM span,
  `MemTotal=3808 KiB`, and `MemFree=3012 KiB` (`+1408 KiB MemTotal` versus the
  2400 KiB RAM-copy guest baseline). This is LavEmu evidence, not a physical
  XIP measurement.

For the exact HW-A artifact, physical `MemTotal`, `MemAvailable`, kernel RAM
residency, native app memory, and post-suite memory have not been measured.
The latest older physical CL-02 checkpoint reports `MemTotal=2400 KiB` and
`MemAvailable=1368 KiB` after a 300-byte LXF1 transfer; it is not an HW-A
measurement. Physical LCD full-screen and rectangular latency are also not
measured. The actual guest measurements above are virtual only.

Do not compare these records as if they were the same image or runtime
checkpoint.

## 4. Optimization and peripheral decisions

| Area | Current evidence | Current choice / remaining gate |
|---|---|---|
| Kernel XIP | Config B and D boot in LavEmu; B virtual MemTotal gain is 1408 KiB; virtual recovery matrix passed. | Keep as a candidate. Physical supervised cold boot, full native workload, memory and recovery acceptance remain pending. |
| App XIP | A PIC uClibc-ng GOTPIC app ran twice from virtual NOR in actual Linux. Text was 16,892 bytes at `0x10191140`; 0 text bytes were copied to RAM. A 217,760-byte PIC/GOTPIC BusyBox image also ran `true` twice from NOR with 213,448 bytes of text mapped and 0 copied. A follow-up actual Linux LavEmu run passed two Hush `echo | grep` pipelines; the shell and four echo/grep applet executions all used the same NOR text address and 32 KiB private allocations. Data, BSS, and stack remained RAM-backed. | Guest prototypes validated. Physical execution, protected-region review, recovery, product-rootfs discovery, full applet sweep, and measured physical memory savings remain pending. |
| LCD | The final actual guest model matched 18 ordered update windows, each RGB565 payload hash, 7,680 rectangle payload bytes, 49 RAMWR starts, 313,600 total pixel bytes, zero overflow, and the expected final framebuffer hash. | Keep burst PIO and rectangular updates in the candidate. Physical visible confirmation and original-versus-optimized latency remain pending. HW-05 rejects the current LavEmu timing samples, so no FPS or throughput claim is made. |
| LCD DMA | Research exists; no accepted physical PIO-vs-DMA evidence. | Optional deferral if PIO meets measured Stage 4 needs. Do not block Stage 4 on DMA research. |
| Writable SD | Physical ordinary reads are recorded; disposable virtual driver tests exist. | Physical writes stay disabled until a separately approved disposable card passes exact data, sync, remount, reboot, and filesystem checks. |
| NOR cache and static MPU | Virtual C/D boot and limited modeled tests exist; emulator is not cycle-accurate and cannot prove physical semantics. | Keep disabled in the canonical candidate. Physical cache benefit and MPU contract remain unresolved. |
| SLAB/SLOB | The actual Linux guest matrix completed with and without PTY for both allocators. SLOB+PTY measured +120 KiB pre-workload and +124 KiB post-workload `MemAvailable` versus SLAB+PTY, with +8 KiB `MemTotal`; both completed PTY and LavSH workloads. | Keep SLAB as canonical until supervised physical stability and recovery checks. SLOB has measurable guest memory benefit but no physical adoption evidence. |
| Audio and later-stage devices | Audio is independently owned by Astra. Speaker, microphone, FM, Bluetooth, camera, GSM/GPRS, SMS, telephony, and broad power management are not established here. | Preserve ownership and roadmap status. Do not treat them as implemented or start later-stage application work. |

## 5. LavTest status

The host runner now has a live serial execution path, hash/profile validation,
per-test session checkpoints, resume, timeout/disconnect handling, and report
generation. Focused host tests cover session and transport failures. LavFlash
has a Hardware Acceptance view with live progress, counts, elapsed time,
artifact, user interaction, report destination, resume, report, and abort
controls.

The final HWA run executed all 15 native diagnostic IDs against actual Linux in
LavEmu with scripted USB EP1 commands and a disposable read-only SD fixture.
EP0 enumeration, EP1 exchange, and protocol validation passed. HW-02, HW-08,
HW-11, HW-12, HW-13, and HW-14 passed. HW-03 and HW-05 failed. HW-09 was
blocked. HW-01, HW-04, HW-06, HW-07, HW-10, and HW-15 require guided
confirmation. The overall profile correctly remains failed. HW-11 read sector
0 twice and compared all 1,024 returned bytes; the controller model observed
43 CMD17 commands and zero CMD24 commands. The LCD model matched the exact
rectangles and full RGB565 frame, but physical pixel visibility still needs
guided confirmation. LavEmu timing does not support an LCD performance claim.
The report bundle contains `report.json`, `report.md`, `measurements.csv`,
`serial.log`, and `events.jsonl`. Sanitized evidence is in
[`lavtest-hw-a-final-guest-e2e.json`](evidence/optimization/lavtest-hw-a-final-guest-e2e.json).

HW-03 confirmed correct mixed signed/unsigned 32/64-bit formatting, libc smoke,
exec_repro, BusyBox true/false, Hush, redirection, and repeated execution. Its
supported pipeline exited 139 and concurrent BusyBox children failed. Those
remain implementation and memory-boundary work, not passes.

The physical user workflow is `python3 tools/lavflash.py`; select **Hardware
Acceptance**. The TUI does not deploy persistent NOR or write physical SD.

## 6. Future GUI memory planning envelope

The following is an estimate for a modest 128×160 RGB565 Stage 4 display, not a
measured LVGL build. A full RGB565 frame is `40 KiB`; two application draw
buffers therefore use `80 KiB`. The kernel may already own a framebuffer; do
not count its memory twice.

| Component | Planning estimate | Basis |
|---|---:|---|
| Kernel and current userspace baseline | measured separately; physical examples above | Do not combine unlike artifacts or checkpoints. |
| LVGL core and port | 64–128 KiB | Future estimate; selected version and enabled features not yet built. |
| Two full-screen draw buffers | 80 KiB | `128 × 160 × 2 bytes × 2 buffers`. Partial buffers can reduce this. |
| Fonts | 96–192 KiB | Estimate; glyph set and sizes determine final value. |
| GUI state and navigation | 48–96 KiB | Estimate. |
| Input/event processing | 8–16 KiB | Estimate. |
| Filesystem and asset buffers | 64–128 KiB | Estimate; no Stage 4 asset workload exists. |
| One application | 128–256 KiB | Estimate; application XIP may reduce executable text only. |
| System services | 96–192 KiB | Estimate. |
| Safety margin | 256–384 KiB | Planning reserve. |
| **Additional Stage 4 allowance** | **840–1,472 KiB** | Sum of the estimates above, excluding the measured kernel/userspace baseline. |

The higher estimate is larger than the 1,368 KiB `MemAvailable` in the physical
CL-02 checkpoint. A physical configuration and measured LVGL port could change
this budget. Use the conservative RAM-copy configuration as the initial
engineering baseline, and evaluate physical kernel XIP as a separate candidate
before selecting a final Stage 4 foundation.

## 7. Exact unresolved gates

- HW-03 pipeline exit 139 and failed concurrent BusyBox child launches.
- HW-05 has no valid LCD timing result; the current LavEmu timer samples are
  rejected. Physical latency measurements are required.
- Guided HW-01 identity, HW-04 visible display, HW-06 keypad, HW-07 LED,
  HW-10 exact USB/LXF1/reconnect, and HW-15 combined-workload confirmations.
- HW-09 battery telemetry is blocked because no established read-only
  power_supply fields are exposed; no AUXADC or electrical settings were
  probed.
- HW-A physical boot identity, full memory checkpoints, native shell/concurrency,
  guided LCD pixels and timing, keypad sweep/rollover, LED confirmation, RTC,
  battery, USB/LXF1 reconnect, MMC read consistency, LavVM, PTY, timer and
  integrated stability.
- Original versus burst/rectangular LCD physical comparison with supported
  timer measurements.
- Physical Config B XIP cold boot and complete workload/recovery acceptance.
- Physical disposable-card MMC writes; the existing 32 GB card is excluded.
- Physical cache/MPU tests only after reviewed semantics and readiness; keep
  uncertain prohibited-access tests in virtual guests.
- Physical application XIP, protected-region review, recovery validation, and physical memory savings. PIC BusyBox `true` and two Hush `echo | grep` pipelines run in LavEmu; broader applet coverage and physical XIP remain open.
- SLOB matched PTY/no-PTY result; retain SLAB if unreliable or marginal.
- Requirement-specific evidence mapping, full repository regression, strict
  README metrics, and reconciliation of all Stage 0–3 canonical requirements.

Stage 4 remains unstarted. Do not create `lavos-optimization-final` or
`lavos-stage0-3-final` until their existing mandatory physical and guest gates
pass without changing acceptance criteria.
