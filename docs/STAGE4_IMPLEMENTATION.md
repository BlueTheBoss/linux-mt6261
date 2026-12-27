# LavOS Stage 4 — Graphical Environment Implementation

Status: `IN_PROGRESS` (independent development on `stage4/gui`; formal milestone acceptance and physical hardware validation remain pending).

## 1. Baseline & Workspace Isolation

| Item | Value |
|---|---|
| Worktree | `/home/armevox/linux-mt6261-gui` |
| Branch | `stage4/gui` |
| Starting commit | `da31cc7` (`origin/main` / `main`) |
| Primary Codex worktree | `/home/armevox/linux-mt6261` (read-only reference; never modified) |
| Target SoC / CPU | MediaTek MT6261, ARM7EJ-S (ARMv5TEJ), NOMMU, soft-float |
| Target memory | 4 MiB PSRAM, 4 MiB NOR flash (XIP base `0x10000000`) |
| Target display | 128 × 160 RGB565 (ST7735S / GC9106 variants) |
| Kernel baseline | Linux 3.18.140 NOMMU |
| Native executable format | bFLT v4 (`-march=armv5te -marm -msoft-float -Os`) |
| C library | uClibc-ng `1.0.50` static NOMMU |
| Official design spec | `docs/design/DESIGN_LANGUAGE.md` + `docs/design/tokens.json` + `docs/design/references/*.svg` |

## 2. Layered Architecture

```
+-------------------------------------------------------------------+
|  7. Built-in / Native Applications                                |
|     Files | Terminal | System | Processes | Settings | Notes      |
+-------------------------------------------------------------------+
|  6. Application Runtime & SDK (Stage 5: liblavapp)                |
|     Lifecycle | Manifest | Navigation | Storage | Settings        |
+-------------------------------------------------------------------+
|  5. LavShell (Graphical System Shell)                             |
|     Home | Launcher | Lock Screen | Quick Settings | Power Menu   |
|     Notifications | Context Menu | Status Telemetry               |
+-------------------------------------------------------------------+
|  4. LavOS Design System (Modern Monochrome Brutalism)             |
|     Obsidian & Paper themes | Sharp 0px geometry | Bitmap icons   |
|     Optimized LVGL fonts | Reusable components | Multi-tap input  |
+-------------------------------------------------------------------+
|  3. LVGL 8.3.11 Rendering Engine (pinned, MIT)                    |
|     RGB565 16-bit | Partial draw buffer | Dirty-rect flushing     |
+-------------------------------------------------------------------+
|  2. Platform Abstraction Layer (PAL)                              |
|     Display (fbdev + ioctl) | Keypad (evdev) | Clock (monotonic)  |
|     Telemetry (/proc, /sys, RTC) | Host SDL2 backend (simulator)  |
+-------------------------------------------------------------------+
|  1. Linux 3.18.140 NOMMU Kernel & Drivers                         |
|     /dev/fb0 (patches 0032/0044/0046) | /dev/input/event0 (0016)  |
+-------------------------------------------------------------------+
```

Naming note: `LavSH` is the existing Stage 3 command shell (`tools/mt6261/userspace/lavsh.c`). The graphical system shell is named **`LavShell`** (`userspace/lavshell/`) to keep them strictly distinct.

## 3. Process & Memory Architecture Decision

On a 4 MiB NOMMU platform without shared libraries (`ld.so`), spawning a separate bFLT executable per app would duplicate the entire LVGL engine, font bitmaps, and design system in PSRAM for every process.

| Model | RAM Cost per Switch | Fault Isolation | Decision |
|---|---|---|---|
| Separate LVGL bFLT per app | ~180–350 KiB duplicated | NOMMU (none anyway) | Rejected for core apps |
| **Single shared `LavShell` runtime + single active app view** | **~0 KiB extra code; bounded per-app state struct** | Explicit lifecycle & error boundary | **Selected canonical architecture** |
| Optional standalone native `.bflt` app via `vfork()`+`execve()` | Full binary + stack | Separate task | Supported by SDK/manifest for external/heavy tools (e.g. `busybox`, CLI tools) |

### Partial Draw Buffer Analysis (RGB565, 128 px wide = 256 B/row)

| Buffer height | Single buffer | Double buffer | Trade-off |
|---|---:|---:|---|
| 5 rows | 1,280 B | 2,560 B | Very low RAM, high ioctl call overhead |
| 10 rows | 2,560 B | 5,120 B | Good balance for tight RAM-copy kernel |
| **16 rows** | **4,096 B** | **8,192 B** | **Matches `docs/optimization/MEMORY_BUDGET.md` page alignment** |
| 20 rows | 5,120 B | 10,240 B | Fewer flush calls, aligns cleanly with row bands |
| 40 rows | 10,240 B | 20,480 B | Higher RAM cost |
| Full (160 rows) | 40,960 B | 81,920 B | Avoid — kernel already holds a 40 KiB shadow buffer |

Default build configuration: **16-row single partial draw buffer (4,096 B)** with compile-time override (`LAVOS_DRAW_BUF_ROWS=10|16|20|40`) to benchmark against Config A (RAM-copy) and Config B (XIP) memory budgets.

## 4. Module Layout

```
userspace/
  lavui/                # Core GUI runtime, PAL, LVGL config, fonts, design system
    lv_conf.h           # Pinned LVGL 8.3.11 minimal config (no float, no GPU, no FS bloat)
    include/
      lavui_pal.h       # Display, input, clock, telemetry abstraction
      lavui_theme.h     # Obsidian & Paper semantic tokens (from docs/design/tokens.json)
      lavui_fonts.h     # Subset bitmap font declarations
      lavui_icons.h     # Crisp 14x14 monochrome icon bitmaps (from SVG references)
      lavui_widgets.h   # Reusable Modern Monochrome Brutalist components
      lavui_textin.h    # Multi-tap keypad text entry state machine
    src/
      lavui_theme.c
      lavui_icons.c
      lavui_widgets.c
      lavui_textin.c
      pal_linux_fb.c    # /dev/fb0 MT6261_FB_IOCTL_FLUSH_RECT + write() fallback
      pal_linux_kpd.c   # /dev/input/event0 EV_KEY + configurable keymap + long press
      pal_linux_time.c  # CLOCK_MONOTONIC tick + poll()-based idle wait
      pal_linux_sys.c   # Real /proc/meminfo, /proc/uptime, /proc/stat, RTC, battery
      pal_sdl.c         # Desktop SDL2 128x160 integer-scaled simulator backend
      pal_headless.c    # Headless pixel-buffer + deterministic input runner (tests/CI)
  lavshell/             # Stage 4 graphical shell + Stage 5 built-in apps
    src/
      lavshell_main.c   # Shared entry point for native bFLT, SDL2 sim, and headless test
      lavshell_shell.c  # Home, Launcher, Lock, Quick Settings, Notifications, Power Menu
      lavshell_apps.c   # Built-in apps: Files, Terminal, System, Processes, Settings, Notes
  lavsdk/               # Stage 5 application SDK headers, manifest parser, example app
    include/lavsdk.h
    src/lavsdk_manifest.c
    examples/hello_lavos/
```

## 5. Discovered Native Display & Input ABIs

### Display (`/dev/fb0`)
- Resolution: `128 × 160`, RGB565 little-endian in userspace buffer (`px[0]` = low byte, `px[1]` = high byte).
- Kernel driver (`arch/arm/mach-mt6261/lcd_console.c`, patches `0032`, `0044`, `0046`):
  - **No `mmap()` support** (`FBINFO_DEFAULT`, `fb_mmap` not implemented on NOMMU).
  - **Rectangular flush ioctl** (patch `0046`):
    ```c
    struct mt6261_fb_rect {
        uint16_t x, y, w, h;
        const uint16_t *pixels;
    };
    #define MT6261_FB_IOCTL_FLUSH_RECT _IOW('L', 1, struct mt6261_fb_rect)
    ```
    Copies only the `(x, y, w, h)` pixels into `lcd_fb_shadow` and executes a single `pixel_window` + `sif_wait` + `sif_data_burst` PIO transfer. **Do not call `write()` before `ioctl()`** or pixels will be transferred twice.
  - **Fallback path**: If `ioctl()` returns `ENOTTY` (older kernel without patch `0046`), fall back to `lseek()` + `write()` for the dirty row span.

### Input (`/dev/input/event0`)
- Driver: `mt6261-kpd` polled keypad (patch `0016`), debounce 20 ms, poll interval 10 ms.
- Verified individual key codes (20 keys):
  - `KEY_F1` (left soft key), `KEY_F2` (right soft key / back)
  - `KEY_UP`, `KEY_DOWN`, `KEY_LEFT`, `KEY_RIGHT`, `KEY_OK`, `KEY_SEND`
  - `KEY_0`..`KEY_9`, `KEY_KPASTERISK`, `KEY_NUMERIC_POUND`
- Event format: standard Linux `struct input_event` (`EV_KEY`, `code`, `value`: 0=release, 1=press, 2=repeat).
- No simultaneous multi-key combinations assumed.

### Timing
- `CLOCK_MONOTONIC` via `clock_gettime()` (verified in `lavfb_bench.c` and `libc_smoke.c`).
- Idle waiting via `poll()` on the keypad fd with timeout equal to `lv_timer_handler()` return value (bounded 1–250 ms) to avoid busy looping.

## 6. LVGL Selection

Pinned release: **LVGL `v8.3.11`** (MIT License).
Why `v8.3.11` over `v9.x`:
- Mature, smaller flash/RAM footprint with predictable static allocations.
- No heavy rendering pipeline abstraction overhead or mandatory extra draw-unit threading.
- Proven ARMv5TE / GCC soft-float compatibility with zero C99/C11 toolchain friction.
- First-class partial-buffer dirty-rectangle flushing, keypad `LV_INDEV_TYPE_KEYPAD`, and subset bitmap fonts.
- MIT license compatible with LavOS GPL-2.0-only userspace and third-party notices.

## 7. Measured Build & Rendering Artifacts (2026-12-27)

### Native ARMv5TEJ bFLT (`build/out/lavshell.bflt`)
| Metric | Value |
|---|---:|
| LVGL version | `v8.3.11` (MIT, SHA-256 `83b7325a...db46`) |
| Compiler / ABI | `arm-none-eabi-gcc -march=armv5te -marm -msoft-float -Os`, uClibc-ng `1.0.50` static NOMMU |
| File size | `312,524` B (`305.2 KiB`) |
| `.text` / `.data` / `.bss` | `308,592` B / `216` B / `43,212` B (includes 32 KiB static LVGL heap + 4 KiB 16-row partial draw buffer) |
| Stack | `16,384` B |
| Relocations | `913` |
| Estimated total RAM | **`368,404` B (`359.8 KiB`)** |
| SHA-256 | `57551300dc5ea5d88ac9ab2c865a7db5ee11dfe15118b93cd39b62d9e4e2e5c0` |
| `audit_bflt.py` | **PASS** (`issues: []`) |

### Dirty-Rect Transfer Measurement (`build/out/lavshell-headless`)
| Operation | Flushes | Pixels | Bytes | Notes |
|---|---:|---:|---:|---|
| Full screen init (`128 × 160`) | `10` | `20,480` | `40,960` B | 16-row (`4,096` B) partial draw buffer |
| Home focus move (before incremental) | `10` | `20,480` | `40,960` B | Full screen rebuild |
| Home focus move (**after incremental**) | **`3`** | **`5,796`** | **`11,592` B** | **-71.7% bytes transferred** |

### Headless Screenshots Generated (`build/out/shots/`)
`home-obsidian.ppm`, `home-paper.ppm`, `launcher.ppm`, `lock.ppm`, `quick-settings.ppm`, `system.ppm`, `files.ppm`, `settings.ppm`, `notes.ppm` (all visually verified at 4× nearest-neighbor).

## 8. Implementation Checklist

- [x] Repository discovery & interface audit
- [x] Design documentation & token mapping (`docs/STAGE4_IMPLEMENTATION.md`, `docs/GUI_DEPENDENCIES.md`)
- [x] Pin & fetch LVGL `v8.3.11` under ignored `build/deps/lvgl-8.3.11`
- [x] Implement `lv_conf.h` and `userspace/lavui/` (PAL, themes, icons, widgets, text input)
- [x] Build & audit native ARMv5TEJ `lavshell.bflt` (`audit_bflt.py` PASS, `359.8 KiB` RAM)
- [x] Implement `userspace/lavshell/` (Home, Launcher, Lock, Quick Settings, Notifications, Power Menu)
- [x] Implement desktop SDL2 simulator (`build/out/lavshell-sim`, exact 128×160, 4× integer scaled)
- [x] Incremental partial dirty-rect focus update (`-71.7%` transfer bytes)
- [ ] Run `lavshell.bflt` inside LavEmu ARM Linux guest (pending guest rootfs packaging + Codex baseline sync)
- [ ] Physical MT6261 hardware acceptance (pending device access)
