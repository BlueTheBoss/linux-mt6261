# LavOS Product Blockers

Updated: 2026-12-29

This file lists the blockers that currently prevent full product acceptance.
It is not a list of hypothetical risks. Statuses must change only when new
evidence is recorded in the relevant requirement or acceptance ledger.

| ID | Status | Blocker | Evidence / next independent action |
|---|---|---|---|
| B-PE01-01 | `HOST_VALIDATED` | The timing candidate was built from pinned Linux 3.18.140 and the then-current 53-patch series, then passed the ARM/layout audit. | Image SHA-256 `a19b30c47de1ad30885f73f5870a26bd2827146e42cd651f8c6ade2adb07262f`; report in `docs/evidence/product/pe02-time-abi-lavemu.json`. Historical 54-patch reproducibility evidence is tracked separately under PE13-14; the current series has 56 patches. |
| B-PE01-02 | `EMULATOR_VALIDATED` | The exact fresh Image reached the retained v6 LavShell home screen in LavEmu; direct-image mode skips SYSRAM/BootROM and used a synthetic RTC. | Screenshot and bounded report are in `docs/evidence/product/pe01-integrated-lavemu.*`; this is not physical or persistent-boot evidence. |
| B-PE01-03 | `EMULATOR_VALIDATED` | Resolved 2026-12-30: pinned LVGL 8.3.11 (`8194d83226c27c84f12dd51e16f5add9939215a5`) fetched via `make fetch-lvgl`, fresh current-source `make gui-image JOBS=4` succeeded, and the exact fresh Image reached the LavShell home screen in LavEmu. The corrected GUI acceptance runner also passes current-source artifact, bFLT, screenshot, dirty-region, theme, text-input, and guest-boot checks. | See `docs/evidence/product/pe01-fresh-source-lavemu.json`, `pe01-fresh-source-lavemu-home.png`, and `pe10-gui-acceptance.json`. GUI recovery paths and physical current-source acceptance remain pending. |
| B-PE02-01 | `HARDWARE_PENDING` | The native diagnostic ran in LavEmu, and the development uClibc ABI now matches Linux 3.18's 32-bit time syscalls. Physical clock progression and the earlier calendar symptom remain unexplained. | Run the separately identified timing candidate and compare its native records against host monotonic time over the 180-second capture. GPT4's 26,041,000 Hz value remains an assumption. See `docs/product/TIMING_DIAGNOSTIC.md` and `docs/evidence/product/pe02-time-abi-lavemu.json`. |
| B-PE02-02 | `HARDWARE_PENDING` | GUI v5 keypad response was slow and v6 throttle behavior has not been checked physically. | Instrument input-to-flush path in LavEmu, then batch physical latency acceptance. See PE02-04. |
| B-PE04-01 | `EMULATOR_VALIDATED` | Fresh current-source LavShell (`5528d148...`) confirmed zero spurious identical startup redraws in LavEmu: render 1 and render 2 differed only in strips 2–3 (`y=20..39`, clock `00:00` → `00:01` on synthetic RTC). Partial clock-label update (instead of full `lv_obj_clean`) remains an optimization opportunity. | See `docs/evidence/product/pe01-fresh-source-lavemu.json` and `pe04-startup-redraw-lavemu.json`. Physical panel comparison remains pending. |
| B-PE03-01 | `HARDWARE_PENDING` | The retained v6 bFLT's minimum mapping is order 6, and the fresh LavEmu HWA guest failed an order-7 mmap then succeeded at order 6. Actual exec argv/env overhead, exact v1–v4 binaries, and physical allocator state at GUI failure remain unknown. | Instrument NOMMU bFLT allocation/exec stages and collect a matched physical buddy snapshot. See `pe03-bflt-mapping-audit.json` and `pe03-memory-mmap-lavemu.json`; the virtual test does not establish the historical physical cause. |
| B-PE03-02 | `HARDWARE_PENDING` | XIP, SLOB, AHB cache/MPU and physical memory savings lack complete physical acceptance. | Keep experiments separate from recovery profile; prepare reviewed acceptance candidates only after guest coverage is sound. |
| B-PE03-03 | `IN_PROGRESS` | LavTest records meminfo/buddy snapshots around a 16 KiB allocation and anonymous mappings up to 512 KiB. The v5 guest hit order-7 ENOMEM and order-6 success; source and repeated guest counters explain the MemAvailable/Unevictable shift as ramfs pages moving off the file LRU. Physical behavior, boot/app transitions, storage/USB load, and heap/stack/LVGL high-water remain open. | Add bounded phase-specific profiling for product and app transitions, then batch a physical diagnostic candidate when source/runtime evidence is ready. See `pe03-memory-accounting-lavemu.json`; it is not physical evidence. |
| B-PE05-01 | `HARDWARE_PENDING` | Physical SD writes require a separately approved disposable card or region. | Continue virtual write/persistence work. Do not write the existing card. |
| B-PE05-02 | `IN_PROGRESS` | The product filesystem and durable app-data architecture is not complete. | Define read-only recovery and writable-data behavior, including missing-card handling and partial writes. |
| B-PE07-01 | `IN_PROGRESS` | Existing ten-app GUI prototypes do not yet meet the full real-functionality acceptance contract. | Complete shared lifecycle/storage/text services first, then close app gates individually. |
| B-PE07-02 | `IN_PROGRESS` | GUI Terminal has not yet demonstrated the requested native PTY/devpts-backed interactive session. | Integrate verified PTY foundation, test terminal editing/scrollback/process cleanup, and prove native guest behavior. |
| B-PE10-01 | `IN_PROGRESS` | External package lifecycle has host and selected guest evidence but not the complete build/transfer/install/update/uninstall native flow. | Add and execute an end-to-end native guest lifecycle scenario. |
| B-PE11-01 | `BLOCKED` | Physical audio output is not established; historical DSP initialization remained at INIT. | Preserve old audio research and continue only with source-backed bounded diagnostics. |
| B-PE12-01 | `BLOCKED` | USB networking and integrated modem service interfaces are not established. | Continue hardware capability research; keep communication apps deferred. |
| B-PE13-01 | `IN_PROGRESS` | Full stability, failure-path, and reproducible-release campaigns are not complete. Two clean HWA builds now match byte for byte, but the full release manifest and profile/toolchain matrix remain open. | Extend LavTest with bounded repeated transitions, I/O, and recovery evidence after integrated build; extend reproducibility checks to other release profiles and supported host toolchains. See `docs/evidence/product/pe13-reproducible-kernel-build.json`. |

## Hardware-pending acceptance

The next physical batch should use a separately identified, freshly integrated
artifact and combine clock/timer observations, keypad responsiveness, LCD
partial/full transfer timing, app transitions, USB recovery availability, and
post-GUI memory snapshots. It must not overwrite or replace the retained v5,
v6, or known-good recovery artifacts. No physical SD writes or undocumented
power/audio configuration changes are part of this batch.
