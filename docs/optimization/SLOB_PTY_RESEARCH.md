# OPT-06 — PTY-Enabled SLOB Research (`S3-15`)

Date: 2026-12-27  
Status: **`BLOCKED`** (SLAB remains the canonical allocator baseline).

## Existing Matched Measurements (No-PTY Physical)
| Allocator | MemTotal (KiB) | MemFree (KiB) | MemAvailable (KiB) | Δ MemAvailable |
|---|---:|---:|---:|---:|
| **SLAB** (canonical) | `3,024` | `2,596` | `2,340` | baseline |
| SLOB (no-PTY) | `3,028` | `2,628` | `2,360` | **`+20 KiB`** |

## Current Blocker & Trade-off
- Historical PTY-enabled SLOB (`configs/mt6261_emulator_rtc_slob_defconfig`) stalled during `pty_init()`.
- Given that SLOB provides only **`+20 KiB`** `MemAvailable` on matched no-PTY hardware while introducing allocation/fragmentation risk and blocking UNIX98 PTY init, **SLAB remains the canonical baseline**.
- Next viable step if revisited: bounded LavEmu `initcall` trace comparing `configs/mt6261_emulator_rtc_slob_defconfig` vs `configs/mt6261_emulator_rtc_slob_no_pty_defconfig` at `pty_init()`.
