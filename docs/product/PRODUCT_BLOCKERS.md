# LavOS Product Blockers

Updated: 2026-12-29

This file lists the blockers that currently prevent full product acceptance.
It is not a list of hypothetical risks. Statuses must change only when new
evidence is recorded in the relevant requirement or acceptance ledger.

| ID | Status | Blocker | Evidence / next independent action |
|---|---|---|---|
| B-PE01-01 | `HOST_VALIDATED` | The unified GUI profile was freshly built from pinned Linux 3.18.140 and all 53 current patches, then passed the ARM/layout audit. | Current timing candidate Image SHA-256 `a19b30c47de1ad30885f73f5870a26bd2827146e42cd651f8c6ade2adb07262f`; report in `docs/evidence/product/pe02-time-abi-lavemu.json`. |
| B-PE01-02 | `EMULATOR_VALIDATED` | The exact fresh Image reached the retained v6 LavShell home screen in LavEmu; direct-image mode skips SYSRAM/BootROM and used a synthetic RTC. | Screenshot and bounded report are in `docs/evidence/product/pe01-integrated-lavemu.*`; this is not physical or persistent-boot evidence. |
| B-PE01-03 | `BLOCKED` | Pinned LVGL 8.3.11 source is absent from the workspace, and the host cannot resolve GitHub to fetch it. | Source is pinned in `sources/lvgl.lock`; `scripts/fetch-lvgl.sh` performs a commit-checked fetch. Resume source build when the dependency is available. The separately named retained-shell target supports integration testing without claiming a fresh LavShell build. |
| B-PE02-01 | `HARDWARE_PENDING` | The native diagnostic ran in LavEmu, and the development uClibc ABI now matches Linux 3.18's 32-bit time syscalls. Physical clock progression and the earlier calendar symptom remain unexplained. | Run the separately identified timing candidate and compare its native records against host monotonic time over the 180-second capture. GPT4's 26,041,000 Hz value remains an assumption. See `docs/product/TIMING_DIAGNOSTIC.md` and `docs/evidence/product/pe02-time-abi-lavemu.json`. |
| B-PE02-02 | `HARDWARE_PENDING` | GUI v5 keypad response was slow and v6 throttle behavior has not been checked physically. | Instrument input-to-flush path in LavEmu, then batch physical latency acceptance. See PE02-04. |
| B-PE04-01 | `IN_PROGRESS` | The retained v6 guest showed one extra startup full-frame render; source now seeds its initial time-poll baseline. The current-source LavShell build is unavailable until pinned LVGL is available. | Rebuild current LavShell, rerun a longer native idle capture, and compare with a physical panel run. See `docs/evidence/product/pe04-startup-redraw-lavemu.json`. |
| B-PE03-01 | `HARDWARE_PENDING` | The retained v6 bFLT's source-derived minimum full-copy mapping is order 6; actual exec argv/env overhead is not captured. Exact v1–v4 binaries and the physical failure-stage allocator state remain unavailable. | Instrument NOMMU bFLT allocation/exec stages and collect a matched physical buddy snapshot. The host source audit and separate LavEmu snapshot are in `docs/evidence/product/pe03-bflt-mapping-audit.json` and `pe03-memory-buddy-lavemu.json`; neither proves the historical physical cause. |
| B-PE03-02 | `HARDWARE_PENDING` | XIP, SLOB, AHB cache/MPU and physical memory savings lack complete physical acceptance. | Keep experiments separate from recovery profile; prepare reviewed acceptance candidates only after guest coverage is sound. |
| B-PE03-03 | `IN_PROGRESS` | The native memory diagnostic records meminfo, buddy orders, and one 16 KiB probe. A separate host bFLT audit estimates the retained v6 mapping request, but runtime exec overhead and largest-allocation behavior are not measured. Boot/app transitions, storage and USB load, and heap/stack/LVGL high-water remain open. | Extend the profile by lifecycle phase and add bounded runtime allocation-stage evidence. Start with the LavTest snapshot format in `tools/mt6261/userspace/lavtest.c`. |
| B-PE05-01 | `HARDWARE_PENDING` | Physical SD writes require a separately approved disposable card or region. | Continue virtual write/persistence work. Do not write the existing card. |
| B-PE05-02 | `IN_PROGRESS` | The product filesystem and durable app-data architecture is not complete. | Define read-only recovery and writable-data behavior, including missing-card handling and partial writes. |
| B-PE07-01 | `IN_PROGRESS` | Existing ten-app GUI prototypes do not yet meet the full real-functionality acceptance contract. | Complete shared lifecycle/storage/text services first, then close app gates individually. |
| B-PE07-02 | `IN_PROGRESS` | GUI Terminal has not yet demonstrated the requested native PTY/devpts-backed interactive session. | Integrate verified PTY foundation, test terminal editing/scrollback/process cleanup, and prove native guest behavior. |
| B-PE10-01 | `IN_PROGRESS` | External package lifecycle has host and selected guest evidence but not the complete build/transfer/install/update/uninstall native flow. | Add and execute an end-to-end native guest lifecycle scenario. |
| B-PE11-01 | `BLOCKED` | Physical audio output is not established; historical DSP initialization remained at INIT. | Preserve old audio research and continue only with source-backed bounded diagnostics. |
| B-PE12-01 | `BLOCKED` | USB networking and integrated modem service interfaces are not established. | Continue hardware capability research; keep communication apps deferred. |
| B-PE13-01 | `IN_PROGRESS` | Full stability, failure-path, and reproducible-release campaigns are not complete. | Extend LavTest with bounded repeated transitions, I/O, and recovery evidence after integrated build. |

## Hardware-pending acceptance

The next physical batch should use a separately identified, freshly integrated
artifact and combine clock/timer observations, keypad responsiveness, LCD
partial/full transfer timing, app transitions, USB recovery availability, and
post-GUI memory snapshots. It must not overwrite or replace the retained v5,
v6, or known-good recovery artifacts. No physical SD writes or undocumented
power/audio configuration changes are part of this batch.
