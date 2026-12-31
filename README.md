# LavOS — Linux on MediaTek MT6261 (Lava A3)

**LavOS** is an independent, genuine **Linux 3.18.140 NOMMU** port for the **Lava A3** feature phone (MediaTek MT6261, ARM7EJ-S ARMv5TEJ, 4 MiB PSRAM, 4 MiB SPI NOR, 128×160 RGB565 LCD).

> **Current milestone:** Persistent boot and LavShell v5 have physical evidence. The current 56-patch GUI Image, initramfs, RAM and GOTPIC shells, simulator, and headless runner build from pinned LVGL. The guest reaches Linux initialization and renders in LavEmu; eight GUI checks pass, and a separate basic guest run passes USB EP0 enumeration. These are host/emulator results, not physical responsiveness, persistent current-source boot, or full USB recovery acceptance. Complete application acceptance remains open.

## Overall Progress

Progress is generated deterministically from the Stage 0–3, optimization, and supplemental product ledgers. Implementation coverage and host/emulator validation remain separate from physical silicon verification.

<!-- BEGIN:GENERATED:PROGRESS -->
| Metric | Progress Bar | Count / Total | Notes |
|---|---|---:|---|
| Stage 0–3 validation coverage (Host/Emu/HW) | ![Stage 0-3 validated](docs/assets/progress/stage0_3_validated.svg) | **27/61** (44.3%) | `HW:4` `EMU:18` `HOST:5` (NOT strict completion) |
| Stage 0–3 emulator+silicon coverage | — | **22/61** (36.1%) | Excludes host-only checks |
| Stage 0–3 physical silicon verified | ![Stage 0-3 hardware](docs/assets/progress/stage0_3_hardware.svg) | **4/61** (6.6%) | `PENDING/IP/TODO:29` `BLK:2` `DEF:3` |
| Optimization (OPT-01..OPT-07) emu/host | ![Optimization](docs/assets/progress/optimization.svg) | **7/7** (100.0%) | Physical verified: **0/7** |
| Product engineering PE-01..PE-13 implementation | — | **23/98** | Supplemental product ledger; implementation state only. |
| Product engineering PE-01..PE-13 validation | ![Product validated](docs/assets/progress/product.svg) | **47/98** | `HARDWARE_VERIFIED:6`; physical coverage is separate. |
<!-- END:GENERATED:PROGRESS -->

## Key Physically Verified Capabilities

- **Persistent SPI NOR cold boot (`Gate I`):** Cold-boots Linux `3.18.140` from Winbond `0xef7016` NOR (`0x00A000..0x1FC000`) with `RTC_BBPU=0x430C` power latch — stays ON on battery after releasing power button.
- **Native NOMMU userspace:** Static non-PIC `uClibc-ng 1.0.50` + `bFLT v4` executables (`lavinit`, `lavsh`, `lavxfer_tty`, BusyBox `1.36.1`).
- **USB gadget serial (`0525:a4a6`) & reconnect (`CL-03`):** Hardened reset/reconnect (`patches/0041`), automatic `LavFlash` attachment, and physical `LXF1` framed binary transfer (`CL-02`, `2,953.6 B/s`, embedded `0x00`s, corrupt-frame rejection).
- **Display & input:** `128×160` RGB565 PIO LCD (`LavBoot` printk console + `/dev/fb0`), 20 individually verified keypad keys, and keypad LED class (`/sys/class/leds/lavos:keypad/brightness`).
- **Graphical system:** LavShell GUI v5 was physically displayed after persistent cold boot. A fresh unified Image displayed the retained v6 shell in LavEmu; v6 physical responsiveness remains pending.
- **Storage:** Physical read-only SDHC (`CMD0`–`CMD13`, 11× `CMD17`, `/dev/mmcblk0p1`). Physical SD writes remain disabled until a disposable test card is approved.
- **Tooling:** `LavFlash` (curses TUI for RAM boot, guarded NOR flash `F`, 2-pass backup `R`) and `LavEmu` (Unicorn ARM emulator + PySide6 Wayland frontend `16/16`).

## Target Hardware

| Component | Specification |
|---|---|
| SoC / CPU | MediaTek MT6261 — ARM7EJ-S (ARMv5TEJ, no CP15 MMU/cache) |
| Volatile RAM | `4 MiB` PSRAM (`DRAM_BASE=0x00000000`, `DRAM_SIZE=0x003fb000`) |
| Persistent Storage | `4 MiB` Winbond `0xef7016` SPI NOR (`0x10000000`, `4 KiB` erase; `0x000000–0x00A000` & `0x1FC000–0x400000` protected) |
| Removable Storage | MicroSD / SDHC via MSDC PIO (`0xA0130000`) |
| Display | `128×160` RGB565 serial interface panel (`ST7735S`/`GC9106`) |
| Input / Indicator | 20-key matrix keypad + single keypad LED |
| Host Link | USB 1.1 full-speed gadget (`g_serial`, `0525:a4a6`) |

## Complete Project Roadmap (Stages 0–7 & Phases 01–13)

| Stage | Scope | Status | Phases Covered | Notes |
|---|---|---|---|---|
| **Stage 0** | Foundations & developer tooling | `HARDWARE_VERIFIED` | Phase 01, 02 | Cross-toolchain, patch series, `LavFlash`, `LavBoot`, hardware spec validator |
| **Stage 1** | Physical hardware bring-up | `HARDWARE_VERIFIED` (core) | Phase 03, 04, 07 | RAM boot, IRQ/GPT, LCD/fb0, 20 keys, LED, USB-007; preserved audio research does not establish physical audio output |
| **Stage 2** | `LavEmu` emulator & fidelity | `EMULATOR_VALIDATED` | — | Unicorn ARMv5, strict MMIO bus, Wayland Qt frontend (`16/16`), virtual NOR/SD/USB/LCD/cache/MPU |
| **Stage 3** | Native system foundations & optimization | `IN_PROGRESS` (closing) | Phase 05, 06, 08, 09 | Persistent boot (`Gate I`), `LXF1` (`Gate B`), Kernel XIP (`OPT-04`, emu), burst PIO LCD (`OPT-07`, emu), AHB cache/MPU (`OPT-02/03`, emu); physical XIP & disposable-card SD writes pending |
| **Stage 4** | LVGL & graphical system | `IN_PROGRESS` | Phase 10 | Unified Image and retained v6 shell reached the home screen in LavEmu; source-built current LavShell and physical v6 response remain open. See [`docs/product/PRODUCT_PROGRESS.md`](docs/product/PRODUCT_PROGRESS.md). |
| **Stage 5** | Applications, SDK & package manager | `IN_PROGRESS` | Phase 11 | Ten built-in application prototypes and native package tooling exist; complete functionality and native package lifecycle remain open. |
| **Stage 6** | Connectivity & communication | `IN_PROGRESS` (research) | Phase 12 | Hardware capability research remains; modem, networking and communication features are not established. |
| **Stage 7** | Production stability & release readiness | `IN_PROGRESS` (planning and tooling) | Phase 13 | Recovery and acceptance tooling exist; release hardening and full stability campaigns remain open. |

<details>
<summary>Phase 01–13 Reference Index</summary>

| Phase | Scope | Status |
|---|---|---|
| 01 | Hardware research & build foundations | `HOST_VALIDATED` |
| 02 | ARM architecture & kernel support | `HARDWARE_VERIFIED` |
| 03 | Physical Linux boot | `HARDWARE_VERIFIED` |
| 04 | Kernel core & native execution | `HARDWARE_VERIFIED` |
| 05 | USB, native userspace & developer interaction | `HARDWARE_VERIFIED` (`CL-02`, `CL-03`) |
| 06 | SD & storage | `HARDWARE_VERIFIED` (RO) / `EMULATOR_VALIDATED` (RW ext2) |
| 07 | Hardware drivers & peripherals | `IN_PROGRESS` (LCD, KPD, LED verified; rollover/RTC/audio open) |
| 08 | Memory management & optimization | `EMULATOR_VALIDATED` (XIP `+1,408 KiB`, AHB cache/MPU, SLAB canonical) |
| 09 | Persistent installation & recovery | `HARDWARE_VERIFIED` (`Gate I`, `RTC_BBPU` latch, 2-pass backup) |
| 10 | Graphical system & LVGL | `IN_PROGRESS` (v5 physical display; retained-v6 unified guest screen; source-built shell and full acceptance open) |
| 11 | Applications & SDK | `IN_PROGRESS` (prototypes exist; app contracts and native lifecycle open) |
| 12 | Connectivity & communication | `IN_PROGRESS` (research; functionality hardware-pending) |
| 13 | Production stability & release readiness | `IN_PROGRESS` (recovery/test foundations exist; hardening open) |

</details>

## Optimization Campaign Dashboard (`OPT-01`–`OPT-07`)

<!-- BEGIN:GENERATED:OPTIMIZATION -->
| ID | Workstream | Status | Physical Status | Key Blocker / Note |
|---|---|---|---|---|
| **OPT-01** (`S3-13`) | Physical-capable SD write driver (CONFIG_MMC_MT6261_PHYS_RW) | `EMULATOR_VALIDATED` | `DEFERRED_AWAITING_DISPOSABLE_CARD` | Physical CMD24 write testing requires a separately approved disposable microSD card (existing 32 GB card must not be modified). |
| **OPT-02** (`S3-19`) | External AHB cache (0xA0530000) + Linux Config C & D | `EMULATOR_VALIDATED` | `HARDWARE_PENDING` | Physical DMA coherency & matched physical NOR-cache speedup measurement remain pending. |
| **OPT-03** (`S3-19`) | External AHB static MPU (0xA0540000) + Linux region 1 | `EMULATOR_VALIDATED` | `HARDWARE_PENDING` | Hardware supports static bus-level protection only (no CP15 MMU/per-process isolation). |
| **OPT-04** (`S3-20`) | Kernel Execute In Place (XIP from NOR) | `EMULATOR_VALIDATED` | `HARDWARE_PENDING` | Physical XIP deployment awaits supervised acceptance. |
| **OPT-05** (`S3-21`) | Native application Execute In Place (non-FLAT_FLAG_RAM bFLT XIP) | `EMULATOR_VALIDATED` | `HARDWARE_PENDING` | Physical application-XIP acceptance, protected-region review, recovery compatibility, and measured physical memory savings remain pending. The GOTPIC BusyBox Hush echo/grep pipeline now passes twice in an actual Linux virtual-NOR guest; normal product-rootfs/package discovery, the full applet sweep, and broader shell workloads remain open. |
| **OPT-06** (`S3-15`) | PTY-enabled SLOB allocator | `EMULATOR_VALIDATED` | `HARDWARE_PENDING` | Physical allocator stability, recovery compatibility, and a supervised memory comparison are pending. SLAB remains the canonical HW-A allocator; SLOB remains an emulator-validated RAM-only experimental profile. |
| **OPT-07** (`OPT-I`) | LCD burst PIO + rectangular dirty-region ioctl + bFLT benchmarks | `EMULATOR_VALIDATED` | `HARDWARE_PENDING` | Awaiting physical benchmark latency measurement on Lava A3. |
<!-- END:GENERATED:OPTIMIZATION -->

## Verified Memory & Performance Metrics

| Metric | Config A (RAM-copy, verified) | Config B (Kernel XIP, LavEmu) | Evidence Type |
|---|---:|---:|---|
| Kernel RAM residency | `1,690,744 B` | **`171,128 B` (-89.9%)** | Linker / LavEmu |
| `MemTotal` | `2,400 KiB` | **`3,808 KiB` (+1,408 KiB)** | Physical (A) / LavEmu (B) |
| `MemFree` | `1,660 KiB` | **`3,012 KiB` (+1,352 KiB)** | Physical (A) / LavEmu (B) |
| `MemAvailable` (RAM-copy idle) | `1,472 KiB` | — (physical XIP pending) | Physical (`Gate I`) |
| Boot stub instructions | `1,599,904` | **`59`** | LavEmu |
| `LXF1` USB throughput | `2,953.6 B/s` (`300 B`, `5/5` ACKs) | — | Physical (`CL-02`) |
| LCD full-frame MMIO wait ops | `163,840` extra/frame | **`1` per burst (`patches/0044`)** | Source / LavEmu `14/14` |
| LCD bus theoretical ceiling | — | `~31.5 ms` @ `26 MHz` XTAL / `~22 ms` @ `132 MHz` MPLL | Source-backed calculation |

> Emulator instruction counts and host wall-clock seconds are **not** silicon throughput measurements.

## Hardware & Software Compatibility Matrix

| Subsystem | Status | Validation Level | Notes |
|---|---|---|---|
| ARM7EJ-S CPU / CIRQ / GPT | Working | `HARDWARE_VERIFIED` | `Err: 0` over 836s+ uptime |
| PSRAM (`4 MiB`) | Working | `HARDWARE_VERIFIED` | `SLAB` canonical (`SLOB` saves only `+20 KiB`) |
| SPI NOR (`4 MiB` `0xef7016`) | Working | `HARDWARE_VERIFIED` | Readback-verified `0x00A000..0x1FC000`; protected bounds enforced |
| Persistent cold boot (`RTC_BBPU`) | Working | `HARDWARE_VERIFIED` | Battery-powered standalone boot |
| Kernel XIP (`CONFIG_XIP_KERNEL`) | Working (emu) | `EMULATOR_VALIDATED` | `53932523…`, `6/6` virtual recovery scenarios pass |
| External AHB cache / MPU | Modelled | `EMULATOR_VALIDATED` | `AhbCacheMpuModel` + ARM MMIO probe pass; silicon DMA test pending |
| App XIP (non-`FLAT_FLAG_RAM` bFLT) | Working in LavEmu | `EMULATOR_VALIDATED` | PIC/GOTPIC app and a BusyBox `true` probe ran from virtual NOR; physical acceptance and broader app coverage remain pending |
| LCD (`128×160` RGB565) & `/dev/fb0` | Working | `HARDWARE_VERIFIED` / `OPT-07` emu | Burst PIO + dirty-row patch `0044` ready for physical bench |
| LCD DMA | Not used | `SOURCE_SUPPORTED` | BareOS keeps `dma_dead=1u` (PIO sufficient) |
| Keypad (20 keys) | Working | `HARDWARE_VERIFIED` | Individual keys OK; `1+2` simultaneous rollover open |
| Keypad LED | Working | `HARDWARE_VERIFIED` | `/sys/class/leds/lavos:keypad/brightness` |
| USB gadget serial & reconnect | Working | `HARDWARE_VERIFIED` | `0525:a4a6`, `CL-02` LXF1 & `CL-03` reconnect verified |
| SDHC read-only | Working | `HARDWARE_VERIFIED` | `CMD0`–`CMD13`, 11× `CMD17`, `/dev/mmcblk0p1` |
| SDHC writes (`CMD24` / `ext2`) | Emu only | `EMULATOR_VALIDATED` | Deferred on hardware until disposable test card approved |
| RTC (read-only) | Partial | `HARDWARE_VERIFIED` | Seconds counter ticks; calendar month anomalous |
| Audio DSP | Research preserved | `HARDWARE_PENDING` | See `archive/audio-dsp-721c35a`; physical output is not established |
| FM / BT / Camera / GSM / GPRS / SMS | Not implemented | `TODO` | Stage 6 scope |

## Build & Development Workflow (`fish`)

```fish
# Build the reproducible unified GUI candidate (fetches pinned LVGL when missing)
make gui-image JOBS=4

# Build the GUI acceptance artifacts: unified Image, RAM/PIC shells, simulator, headless
make gui-acceptance-build JOBS=4
python3 tools/lavgui_acceptance.py --with-lavemu

# Run LavFlash RAM-boot / guarded NOR flash TUI
python3 tools/lavflash.py

# Run LavEmu unit & regression checks
PYTHONPATH=emulator:tools python3 -m unittest emulator.tests.test_cache_mpu emulator.tests.test_lcd emulator.tests.test_persistent_boot emulator.tests.test_usb emulator.tests.test_frontend -q

# Regenerate / verify README progress bars
python3 tools/docs/generate_readme.py --check
```

## Known Issues & Limitations

- **Physical SD writes (`OPT-01` / `S3-13`):** Blocked on hardware by lack of an approved disposable test card (existing 32 GB card must not be modified).
- **Physical Kernel XIP (`OPT-04` / `S3-20`):** Virtually verified (`53932523…`, `6/6` recovery scenarios); not yet flashed over working RAM-copy installation (`48debaf` / `206fadbc…`).
- **SLOB (`OPT-06` / `S3-15`):** The later matched LavEmu four-way matrix passed with and without PTY. SLAB remains canonical until SLOB physical stability and recovery are checked; the no-PTY physical comparison showed only a modest available-memory gain.
- **Fast physical time and slow GUI input:** Observed with GUI v5; the GPT/RTC timing root cause is not established. GUI v6 redraw behavior has not been confirmed physically.
- **Unified GUI build:** The current 56-patch GUI-profile kernel, initramfs, RAM and GOTPIC LavShells, simulator, and headless runner build from pinned LVGL. The exact current Image reached the Linux init execution attempt and rendered through LavEmu; the GUI suite reports 8 host/emulator passes and 1 physical pending check. This does not verify persistent boot, full USB recovery, physical responsiveness, or physical application-XIP behavior. See [`docs/evidence/product/pe10-gui-acceptance.json`](docs/evidence/product/pe10-gui-acceptance.json) and [`docs/product/PRODUCT_BLOCKERS.md`](docs/product/PRODUCT_BLOCKERS.md).
- **Application completeness:** The ten built-in applications have interfaces and selected software tests, but most do not yet meet the complete product acceptance contract.
- **Keypad `1+2` rollover:** Reported as `2+4` simultaneous codes.
- **Linux `3.18.140` kernel age:** Selected intentionally as the minimal NOMMU baseline for 4 MiB PSRAM.
- **Audio DSP:** Preserved in the `archive/audio-dsp-721c35a` reference tag; physical output remains unverified and is not integrated into the product profile.

## Documentation Index

- Master roadmap: [`docs/MASTER_ROADMAP.md`](docs/MASTER_ROADMAP.md)
- Product engineering ledger: [`docs/product/PRODUCT_ENGINEERING_PLAN.md`](docs/product/PRODUCT_ENGINEERING_PLAN.md) · [`docs/product/PRODUCT_REQUIREMENTS.json`](docs/product/PRODUCT_REQUIREMENTS.json) · [`docs/product/PRODUCT_PROGRESS.md`](docs/product/PRODUCT_PROGRESS.md)
- Application acceptance matrix: [`docs/product/APP_ACCEPTANCE_MATRIX.json`](docs/product/APP_ACCEPTANCE_MATRIX.json)
- Optimization plan & backlog: [`docs/optimization/OPTIMIZATION_MASTER_PLAN.md`](docs/optimization/OPTIMIZATION_MASTER_PLAN.md) · [`docs/optimization/OPTIMIZATION_BACKLOG.json`](docs/optimization/OPTIMIZATION_BACKLOG.json)
- Progress policy: [`docs/roadmap/PROGRESS_POLICY.md`](docs/roadmap/PROGRESS_POLICY.md)
- Stage 4 readiness handoff: [`docs/STAGE4_READINESS.md`](docs/STAGE4_READINESS.md)
- GUI dependencies and pinned LVGL source: [`docs/GUI_DEPENDENCIES.md`](docs/GUI_DEPENDENCIES.md) · [`sources/lvgl.lock`](sources/lvgl.lock)
- Design language: [`docs/design/DESIGN_LANGUAGE.md`](docs/design/DESIGN_LANGUAGE.md)
- Hardware log & pending queue: [`docs/HARDWARE_BRINGUP_LOG.md`](docs/HARDWARE_BRINGUP_LOG.md) · [`docs/PENDING_HARDWARE_TESTS.md`](docs/PENDING_HARDWARE_TESTS.md)
- Original handoff: [`docs/HANDOFF.md`](docs/HANDOFF.md)

## License

GPL-2.0-only. See [`LICENSE`](LICENSE). Private handset backups and proprietary firmware dumps are never committed to Git.
