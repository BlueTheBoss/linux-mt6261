# LavOS Stage 4 Implementation — Graphical Environment & LVGL

> **Historical integration record.** The work described here was consolidated
> into canonical `main`; `stage4/gui` and `/home/armevox/linux-mt6261-gui` are
> not current development interfaces. Its earlier build hashes and guest
> results remain tied to the artifacts named below. The newer physical GUI v5,
> v6 candidate, and unified-build status are tracked in
> [`PERSISTENT_GUI_DEPLOYMENT.md`](PERSISTENT_GUI_DEPLOYMENT.md) and
> [`product/PRODUCT_REQUIREMENTS.json`](product/PRODUCT_REQUIREMENTS.json).

- **Branch**: `stage4/gui` (isolated worktree `/home/armevox/linux-mt6261-gui`)
- **Base commit**: `da31cc7` (`origin/main`)
- **Previous milestone**: `122728b`
- **Status**: `EMULATOR_VALIDATED` (**native ARMv5TEJ Linux + LVGL 8.3.11 executed inside LavEmu**); physical hardware acceptance remains `HARDWARE_PENDING`.

## Verified Native LavEmu Execution Evidence

| Property | Value |
|---|---|
| Kernel defconfig | `configs/mt6261_gui_dev_defconfig` (RAM-copy, SLAB, no experimental XIP/MPU/SLOB) |
| Kernel Image | `build/out/mt6261-gui-dev/arch/arm/boot/Image` (`1.2 MiB`) |
| Kernel SHA-256 | `dde4b14deb0600e8111aaf413d4e38fdb3835f3f6f32eb51310796eb98f2949e` |
| PID 1 runner | `tools/mt6261/userspace/gui_run_init.c` (`21,396` B bFLT v4, SHA-256 `cc4fc2e720f50d362ffe746cdd2452f00c0bdd5845bfbc73cc9987df7522205c`) |
| LavShell bFLT | `build/out/lavshell.bflt` (`324,808` B, SHA-256 `541879f8bf950d93b9c31f2eba22d18fa473f054c6eb6a9ee065dbecc95157c6`) |
| bFLT audit | `PASS` (`text=319,940` B, `data=212` B, `bss=46,344` B, `stack=16,384` B, `est_ram=382,880` B, `relocs=1,148`) |
| LavEmu run | `90,038,596` instructions, `error: None`, `virtual_lcd_ramwr: 2,910`, `virtual_lcd_bytes: 1,303,107`, `pixel_overflow: 0` |
| Emulated LCD capture | `build/out/acceptance-gui/lavemu-gui-lcd.ppm` (`128×160` RGB565 → exact Obsidian Home screen, real guest clock `06:57`, `MON 22 JAN`, unavailable battery `--` dash) |
| Dirty-rect efficiency | Headless init `40,960` B → single Home focus move `11,592` B (**-71.7%**) |

> [!NOTE]
> `build/out/acceptance-gui/lavemu-gui-lcd.png` is a genuine ARMv5TEJ Linux 3.18.140 guest render through `pal_linux_fb.c` → `MT6261_FB_IOCTL_FLUSH_RECT` → MT6261 PIO framebuffer → ST7735S virtual LCD. No `mmap()`, no duplicate `write()`, no host rendering substitution.

## UI Refinement Summary (Modern Monochrome Brutalism)

- **Typography & Notes**: Replaced chunky `unscii_8` in `Notes` with readable proportional `Montserrat 10`; visible `_` cursor; input mode displayed **once** (soft-key center only); `unscii_8` reserved for `Terminal` and raw file viewer.
- **Status bar & soft keys**: Unavailable battery displays a distinct dashed outline (never implies 0%); soft keys sit at `y=148` below divider `y=145` for clean bottom clearance.
- **Home**: Removed hardcoded `OFFLINE`; shows connectivity only when known, or `SIM`/`HOST` in simulator modes, clean blank in native offline guest. Preserves incremental 2-tile focus update (`-71.7%` bytes).
- **Launcher**: Dynamic scrolling 2-column grid supporting up to 16 apps with scrollbar (currently 10 built-in apps).
- **Lock**: Removed redundant `PRESS OK TO UNLOCK` text; single `UNLOCK` soft-key action.
- **Quick Settings**: Backlight slider explicitly marked disabled/unavailable (`BACKLIGHT (HW N/A)`) until a verified MT6261 driver exists.
- **Files**: No `..` at `/`; compact 9×9 folder icon instead of `/`; clear parent label `.. (Up)`; mono viewer.
- **System**: Prefers `MemAvailable` over `MemFree` with smart KiB/MiB formatting, readable uptime (`1h 05m`), untruncated kernel release (`3.18.140`), dynamic list-row value column width so no label truncates.
- **Settings**: User-facing hierarchy (`Appearance`, `Display`, `Storage`, `System`, `Developer`, `About LavOS`) with sub-pages.
- **Themes**: Both `Obsidian` and `Paper` validated in headless regression (`GUI-07: PASS`).
- **Environment separation**: `LAV_ENV_TARGET_SIM` (default for host/headless with deterministic MT6261 fixtures), `LAV_ENV_HOST`, and `LAV_ENV_NATIVE` (real guest `/proc` & RTC).

## Developer Commands (fish)

```fish
# Build headless, SDL2 simulator, and ARMv5TEJ bFLT
make -C userspace/lavshell headless sim bflt

# Launch interactive desktop simulator (4x nearest-neighbor)
./build/out/lavshell-sim

# Run Stage 4-5 acceptance suite (host + headless)
python3 tools/lavgui_acceptance.py

# Run LavEmu native Linux + LVGL boot
python3 -m emulator.lavemu direct-image build/out/mt6261-gui-dev/arch/arm/boot/Image \
    --execution-profile accelerated --instructions 90000000 \
    --lcd-panel st7735s --lcd-ppm build/out/acceptance-gui/lavemu-gui-lcd.ppm \
    --allow-upll-word-access --usb-host-rtc
```
