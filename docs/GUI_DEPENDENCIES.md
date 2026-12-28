# LavOS GUI & Application Dependencies

Updated: 2026-12-27 | Branch: `stage4/gui` | Base commit: `da31cc7`

> **Historical dependency snapshot.** GUI work was consolidated into canonical
> `main`; the old branch, isolated workspace, and build paths below are not
> current commands or ownership rules. Keep the versions and hashes as
> provenance. Current build status and canonical commands are maintained in
> [`product/PRODUCT_ENGINEERING_PLAN.md`](product/PRODUCT_ENGINEERING_PLAN.md)
> and [`PERSISTENT_GUI_DEPLOYMENT.md`](PERSISTENT_GUI_DEPLOYMENT.md).

## 1. Upstream / External Dependencies

| Dependency | Version / Pin | License | Purpose | Location |
|---|---|---|---|---|
| LVGL | `v8.3.11` (`8194d83226c27c84f12dd51e16f5add9939215a5`) | MIT | Rendering engine, widgets, partial-buffer dirty-rect flusher, keypad group navigation | `build/deps/lvgl-8.3.11` (gitignored, fetched by `scripts/fetch-lvgl.sh` from `sources/lvgl.lock`) |
| uClibc-ng | `1.0.50` | LGPL-2.1 | Target ARMv5TEJ NOMMU static C library | `build/toolchain-nommu/sysroot` (or read-only reference to existing sysroot via `LAVOS_SYSROOT`) |
| `arm-none-eabi-gcc` | `16.2.0-1` (host) | GPL-3.0+ | Cross-compiler for ARMv5TEJ soft-float bFLT | `/usr/bin/arm-none-eabi-gcc` |
| SDL2 | Host system library | zlib | Optional desktop 128×160 UI simulator frontend | System (`/usr/include/SDL2`, `sdl2-config`) |
| Python 3 | Host system | PSF | bFLT conversion/audit, `.lapp` packaging, LavEmu guest runner | `/usr/bin/python3` |

## 2. Shared Interfaces with Codex (`main`)

These interfaces are owned by Stage 0–3 on `main`. Changes must be inspected on every `git fetch origin` checkpoint and reconciled without modifying Codex's worktree.

| Interface | Current Contract | Source | Status |
|---|---|---|---|
| `/dev/fb0` basic | 128×160 RGB565, `read()`/`write()`, **no `mmap()`** | `patches/0032-video-add-mt6261-pio-framebuffer.patch` | `HARDWARE_VERIFIED` (fbdev), burst `EMULATOR_VALIDATED` |
| `MT6261_FB_IOCTL_FLUSH_RECT` | `_IOW('L', 1, struct mt6261_fb_rect)` | `patches/0046-lcd-add-rectangular-dirty-region-ioctl.patch` | `EMULATOR_VALIDATED` (ALL-PASS in `8eadf97`) |
| `/dev/input/event0` | `mt6261-kpd`, 20 keys (`EV_KEY`), 20 ms debounce | `patches/0016-input-add-mt6261-polled-keypad.patch` | `HARDWARE_VERIFIED` (individual keys) |
| `CLOCK_MONOTONIC` | `clock_gettime()` | Linux 3.18.140 + uClibc-ng | `EMULATOR_VALIDATED` |
| `vfork()` + `execve()` | Supported; `fork()` unavailable on NOMMU | `docs/userspace/APPLICATION_ABI.md` | `EMULATOR_VALIDATED` |
| `audit_bflt.py` / `elf2bflt.py` | bFLT v4 header + segment/stack/RAM audit | `tools/mt6261/` | `HOST_VALIDATED` |
| `lavos_app_package.py` | `lavos-app-v1` deterministic `.lapp` pack/verify/extract | `tools/lavos_app_package.py` | `HOST_VALIDATED` |
| LavEmu LCD / keypad / PPM | `VirtualLcdPanel`, `--lcd-ppm`, keypad injection | `emulator/lavemu/` | `EMULATOR_VALIDATED` |

## 3. Current Build Access

The canonical checkout pins LVGL by commit in `sources/lvgl.lock`.
`make fetch-lvgl` prepares the ignored source tree, and `make gui-image` builds
the current GUI candidate when the dependency source is available. The source
tree was absent in the 2026-12-29 workspace and the host could not resolve
GitHub, so the clean LavShell rebuild is blocked in this session.
`make gui-image-retained-shell` is a separately named integration check; its
manifest records that the preserved v6 shell binary was used.

## 4. Known Upstream / Hardware Gaps (Non-Blocking for Development)

- **Physical Config B (XIP) acceptance**: Still pending Codex's physical run. `LavShell` is sized to stay feasible under both Config A (RAM-copy, ~1.66 MiB free) and Config B (XIP, ~3.01 MiB free).
- **Physical `MT6261_FB_IOCTL_FLUSH_RECT` timing**: Emulator-validated; physical PIO burst latency pending. PAL falls back cleanly to `write()` on `ENOTTY`.
- **Battery / signal / charging telemetry**: No verified Linux `power_supply` or cellular driver yet. UI displays `—` / `OFFLINE` explicitly.
- **Writable physical SD**: Emulator-validated (`ext2` CMD24); physical SD write acceptance pending. Files/Notes gate mutating operations on actual writability (`errno == EROFS` handled cleanly).
- **Audio hardware**: Separate `feat/audio-dsp` branch. Music player screen is a design placeholder / deferred until audio API stabilizes.
- **RTC invalid month**: Known hardware issue (`docs/KNOWN_HARDWARE_ISSUES.md`); clock displays `--:--` or validated time without crashing if RTC returns invalid values.

## 5. Historical Workspace Rule Reminder

- Do NOT modify `/home/armevox/linux-mt6261` or `/home/armevox/linux-mt6261-audio`.
- All GUI builds go under `/home/armevox/linux-mt6261-gui/build/`.
- If reusing the existing uClibc-ng sysroot read-only, set `LAVOS_SYSROOT=/home/armevox/linux-mt6261/build/toolchain-nommu/sysroot` explicitly and never write to that directory.
