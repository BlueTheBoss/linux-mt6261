# LavOS Product Engineering Plan

Updated: 2026-12-30
Canonical workspace: `/home/armevox/linux-mt6261` on `main`

## Scope

This plan supplements the original Stage 0–7 and Phase 01–13 roadmap. It does
not replace the Stage 0–3 requirement ledger, optimization backlog, LavTest
IDs, or existing acceptance evidence. Product requirements are maintained in
[`PRODUCT_REQUIREMENTS.json`](PRODUCT_REQUIREMENTS.json); application gates
are in [`APP_ACCEPTANCE_MATRIX.json`](APP_ACCEPTANCE_MATRIX.json). Progress
counts are generated from the requirement ledger.
The retained-shell direct-image screenshot and bounded report are indexed in
[`../evidence/product/README.md`](../evidence/product/README.md).
PE-02's initial native diagnostic implementation is described in
[`TIMING_DIAGNOSTIC.md`](TIMING_DIAGNOSTIC.md); silicon timing remains pending.

The current baseline is Linux 3.18.140 on MT6261 ARM7EJ-S/NOMMU. Persistent
cold boot and an initial LavShell GUI v5 have physical evidence. An earlier
unified GUI-profile Image was built from the then-current 53-patch series and
displayed the retained v6 shell in LavEmu. A later two-output clean build
comparison with the current 54-patch series produced identical kernel and
initramfs artifacts; see
[`../evidence/product/pe13-reproducible-kernel-build.json`](../evidence/product/pe13-reproducible-kernel-build.json).
The timing candidate
also ran the native GPT/time diagnostic through virtual USB serial. Its uClibc
time ABI now matches the kernel's 32-bit syscalls. Both runs used synthetic
devices and direct-image mode, so physical timing and persistent boot remain
unverified. Pinned LVGL 8.3.11 is now available. The current 56-patch GUI build
and acceptance suite are recorded in
`../evidence/product/pe10-gui-acceptance.json`.
The suite remains an emulator result; persistent boot, physical responsiveness,
and the recovery matrix remain open. The v5/v6 artifacts and recovery image
remain separately retained as documented in
[`../PERSISTENT_GUI_DEPLOYMENT.md`](../PERSISTENT_GUI_DEPLOYMENT.md).

## Execution batches

| Batch | Focus | Exit evidence |
|---|---|---|
| PE-01 | Foundation reconciliation | Clean pinned kernel build, fresh GUI initramfs, native guest run, accurate baseline docs, unified startup and recovery paths. |
| PE-02 | Timing and responsiveness | Native diagnostics, identified physical clock defect, corrected elapsed time, measured keypad-to-display latency. |
| PE-03 | Extreme memory optimization | Reproducible memory profile, allocation-failure root cause, matched XIP/allocator/cache data, lifecycle memory bounds. |
| PE-04 | Graphics optimization | Measured LCD transfer, dirty-region behavior, selected draw-buffer profile, event-driven redraw, visual regression coverage. |
| PE-05 | Storage architecture | Bounded SD/filesystem behavior, persistent data APIs, robust transfer and recovery. |
| PE-06 | System services | App lifecycle, settings, notifications, shared APIs, text input, search, and supported idle behavior. |
| PE-07 | Complete core applications | All ten existing apps meet the native functional acceptance matrix and failure-path contract. |
| PE-08 | Extended application suite | Productivity, reader, gallery, archive, storage, diagnostic, backup, and updater apps meet their scoped gates. |
| PE-09 | Premium user experience | Shared design system, consistent keypad navigation, two-theme parity, truthful feedback, visual acceptance. |
| PE-10 | SDK and application ecosystem | Documented ABI and package format, plus a full external app lifecycle in actual native Linux. |
| PE-11 | Multimedia | Preserved DSP research, tested software audio pipeline, and hardware-backed output only where supported. |
| PE-12 | Connectivity | Evidence-backed USB networking, modem research, and services; no fabricated communications capability. |
| PE-13 | Product hardening | Error and stress coverage, recovery, reproducible artifacts, NOR budget enforcement, emulator/tooling acceptance. |

## Work order

The batches are grouped into eight practical waves. Independent work can move
ahead when it does not depend on an unresolved gate.

1. **Correctness:** PE-01, then timing diagnostics and recovery work in PE-02/13.
2. **Optimization:** PE-03 and PE-04 using matched profiles and identified artifacts.
3. **System architecture:** PE-05 and PE-06, including storage and app lifecycle.
4. **Core applications:** PE-07, with each app checked against the shared matrix.
5. **Product finish:** PE-08 and PE-09 after shared APIs are stable.
6. **Ecosystem:** PE-10 and emulator/acceptance tooling in PE-13.
7. **Multimedia/connectivity:** PE-11 and PE-12, gated by hardware evidence.
8. **Hardening:** PE-13 stability, recovery, reproducibility, and release review.

## Current execution state

- The canonical branch is `main`; the PE-01, PE-02, PE-03, and PE-04
  checkpoints completed in this campaign are committed. The branch was pushed
  successfully to `origin/main` on 2026-12-30.
- Linux source is pinned to v3.18.140. The current series has 56 patches.
  Historical two-output clean HWA builds used the 54-patch series and produced
  identical `.config`, cpio, `vmlinux`, `System.map`, and raw `Image` hashes.
  Patch 0054 applied the explicit build timestamp to regular-file cpio entries;
  patch 0056 now adds machine identity/help text. Full current-series
  profile/toolchain reproducibility and the complete release manifest remain
  open.
- GUI v5 is the first physically displayed LavShell. GUI v6 is built but its
  physical responsiveness is unverified. Neither status proves that all ten
  applications meet their acceptance contracts.
- The unified Image and integrated initramfs exist, but use the retained v6
  LavShell. Building the current LavShell and validating the full GUI failure
  and recovery-shell paths remain open because pinned LVGL 8.3.11 source is
  unavailable locally and GitHub DNS resolution is failing.
- The legacy uClibc time64 setting was incompatible with Linux 3.18 ARM time
  syscalls and is disabled in both NOMMU profiles. LavEmu confirms 32-bit
  `time_t`/8-byte `timespec` and completes the diagnostic command. Physical
  clock-rate behavior and the earlier calendar symptom remain unresolved.
- The unified build target copies generated ARM wrapper headers before Kbuild
  preparation and stops on a failed preparation step. A separate native
  hardware-acceptance Image was rebuilt and run in LavEmu after this change.
- PE-03 LavTest now records three `/proc/meminfo` and `/proc/buddyinfo`
  snapshots around a 16 KiB probe. The v2 guest's highest observed free buddy
  order was 6 (262,144 nominal bytes); boot/app transitions and heap/stack/
  LVGL high-water remain open. This virtual observation does not prove the
  physical GUI v1-v4 failure mechanism.
- A host audit applies the Linux 3.18.140 bFLT and NOMMU allocation formulas
  to retained v6: its minimum request is order 6, and exec argv/env overhead
  above 13,632 bytes would raise it to order 7. That runtime overhead and the
  historical v1-v4 allocation stage remain unobserved; source analysis does
  not prove the physical failure cause.
- A fresh HWA candidate ran the bounded anonymous mmap order probe twice in
  one LavEmu boot. Both runs saw order 7 fail with ENOMEM and order 6 succeed;
  the source-correlated MemAvailable/Unevictable shift is explained by reclaim
  moving ramfs-backed initramfs pages off the file LRU. This is not a mapping
  leak finding and does not replace physical GUI failure-stage evidence.
- Legacy GPT1 source supports the provisional 16 kcounts/s estimate from an
  80-count approximate 5 ms setting; GPT4's 26.041 MHz rate remains
  uncalibrated. The physical fast-calendar symptom remains unexplained.
- The v1–v4 allocation failure mechanism is unresolved; its existing
  contiguous-allocation explanation remains a hypothesis until measured.
- Audio, radio, camera, Bluetooth, charging, and broad power features remain
  unavailable until supported by device evidence.

## Status rules

Each requirement has an implementation status and a separate validation
status. `IMPLEMENTED` means code or a defined artifact exists. `HOST_VALIDATED`
and `EMULATOR_VALIDATED` are not physical evidence. `HARDWARE_PENDING` means a
physical check remains open. `HARDWARE_VERIFIED` is reserved for a cited
physical result tied to an identified artifact. `BLOCKED`, `DEFERRED`,
`FAILED`, `SUPERSEDED`, and `NOT_APPLICABLE` keep their ordinary explicit
meaning. A product requirement is complete only when its acceptance criteria
and validation evidence both pass.

## Roadmap integration

The generator must continue deriving the original Stage 0–3 and OPT progress
from their existing ledgers. The product rollup is derived from
`PRODUCT_REQUIREMENTS.json` and is shown separately. Do not combine these
counts or use an implementation percentage as a validation percentage.
