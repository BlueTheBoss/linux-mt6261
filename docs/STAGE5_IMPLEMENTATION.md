# LavOS Stage 5 — Native Applications & SDK Implementation

Status: `IN_PROGRESS` (independent development on `stage4/gui`; formal milestone acceptance and physical hardware validation remain pending).

## 1. Scope

Stage 5 builds on the Stage 4 `LavShell` runtime and `liblavui` design system to deliver:
1. A compact C application SDK (`userspace/lavsdk/`).
2. A versioned application manifest format compatible with the existing `lavos-app-v1` `.lapp` container (`tools/lavos_app_package.py` / `docs/applications/PACKAGE_FORMAT.md`).
3. Built-in native applications following the official SVGs in `docs/design/references/`.
4. Lifecycle management (launch, activate, suspend/state save, unload, error recovery).
5. Host validation and LavEmu guest validation of manifests, SDK, and built-in apps.

## 2. Application Architecture

Built-in applications register as lightweight `lavapp_desc_t` descriptors inside `LavShell`:
- Zero duplicated LVGL/font code per app.
- Single active foreground application at a time.
- Explicit `on_enter(ctx)`, `on_exit(ctx)`, `on_key(ctx, key, event)`, `on_tick(ctx, now_ms)`, `on_softkey(ctx, slot)` callbacks.
- Optional bounded persistent state struct saved on exit / restored on re-entry.
- Application failures return a status code and display the reusable Error state view with a Back/Retry action instead of crashing `LavShell`.

External native executables (such as `busybox` or standalone `.bflt` tools packaged via `.lapp`) can be launched via `vfork()` + `execve()` (never `fork()`, which NOMMU does not support).

## 3. Application Manifest Compatibility

Existing host packer (`tools/lavos_app_package.py`) produces deterministic stored ZIP `.lapp` archives with `META/manifest.json`:
- `format`: `"lavos-app-v1"`
- `app_id`: reverse-DNS identifier (e.g. `lavos.notes`)
- `version`: semantic version string
- `name`: display name
- `entry`: canonical relative path to executable entry
- `license`: SPDX license expression
- `minimum_system`: optional minimum LavOS version
- `memory_limit_kib`: optional memory budget hint

Extended optional SDK fields (validated by `lavsdk_manifest.c` without breaking `lavos-app-v1` compatibility):
- `sdk_version`: e.g. `"1.0"`
- `app_type`: `"builtin"` | `"native-bflt"` | `"script"`
- `icon`: optional monochrome icon ID or path
- `capabilities`: declarative list (e.g. `["storage", "settings", "notifications"]`) — **informational only; NOMMU has no hardware memory protection or enforced sandboxing.**
- `storage_limit_kib`: optional storage requirement
- `dependencies`: optional list of package IDs

## 4. Built-in Native Applications (per `docs/design/APPLICATION_GUIDELINES.md`)

| App | Reference SVG | Real Data Sources / Capabilities |
|---|---|---|
| Files | `files.svg` | Real POSIX directory listing (`opendir`/`readdir`/`stat`), navigation, create/rename/delete (gated on writable FS), view text |
| Terminal | `terminal.svg` | Command input via multi-tap/keyboard, real bounded execution via `vfork()`/`execve()` + pipe to `/bin/sh` or BusyBox, monospaced output ring buffer |
| System | `system.svg` | Real `/proc/meminfo`, `/proc/uptime`, `/proc/version`, `/sys/class/power_supply` (shows `—` when unavailable; never fabricates data) |
| Processes | `processes.svg` | Real `/proc/<pid>/stat` & `comm` listing, aligned PID/name/size, safe confirmation dialog for termination |
| Settings | `settings.svg` | Theme (Obsidian/Paper), keymap/repeat tuning, display info, about/version, persisted to bounded config file when writable |
| Notes | `notes.svg` | Reusable multi-tap text editor, bounded buffer, saved/unsaved indicator, exit confirmation guard, real file save/load |

## 5. Security & NOMMU Honesty

- `capabilities` in manifests are **declarative metadata**, not kernel-enforced isolation.
- All NOMMU processes share a single flat physical address space.
- `audit_bflt.py` checks executable structure and memory estimates, not runtime safety.
- Unavailable telemetry (e.g., battery percentage, cellular signal, writable SD) is explicitly rendered as `—` or `OFFLINE` / `UNAVAILABLE`.

## 6. Verification Status (2026-12-27)

- `build/out/test_lavsdk`: **ALL PASS** (`test_manifest_valid`, `test_manifest_rejects_traversal`, `test_manifest_rejects_over_budget`, `test_multitap_textin`).
- Built-in apps (`Files`, `Terminal`, `System`, `Processes`, `Settings`, `Notes`) compile cleanly into both host simulator (`lavshell-headless` / `lavshell-sim`) and native ARMv5TEJ `lavshell.bflt`.
- Example SDK manifest and metadata live in `userspace/lavsdk/examples/hello_lavos/`.
- Formal guest & physical acceptance remain pending.
