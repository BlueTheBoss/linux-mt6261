# LavOS Stage 4–5 Readiness Classification

| Classification | Status | Notes |
|---|---|---|
| 1. UI implementation readiness | **READY** | Modern Monochrome Brutalism refined; 15 native 128×160 screenshots verified. |
| 2. Native GUI execution readiness | **EMULATOR_VALIDATED** | Genuine ARMv5TEJ Linux 3.18.140 + LVGL 8.3.11 executed inside LavEmu (`error=None`, `pixel_overflow=0`). |
| 3. Native application functionality readiness | **HOST_VALIDATED** | 10 built-in apps + decoupled `lavui_audio.c` WAV/PCM pipeline (`test_closure` ALL PASS). |
| 4. SDK and packaging readiness | **READY (SOFTWARE)** | `lavsdk` v1.0, `tools/lavpkg.py`, `hello_lavos.lavpkg`, standalone `hello_native.bflt` (`16,172` B, audit PASS) & `hello_native.lavpkg`. |
| 5. Software acceptance readiness | **PARTIAL / EXPANDING** | Automated host + headless + LavEmu runner `tools/lavgui_acceptance.py` active. |
| 6. Foundation integration readiness | **COMPATIBLE** | Clean against `origin/main` (`da31cc7`); isolated `configs/mt6261_gui_dev_defconfig`. |
| 7. Physical acceptance readiness | **HARDWARE_PENDING** | RAM-only artifacts & hashes ready; awaiting Codex Stage 0–3 sign-off & owner authorization. |
| 8. Formal Stage 4 completion | **NOT YET** | Blocked on physical hardware LCD/keypad acceptance. |
| 9. Formal Stage 5 completion | **NOT YET** | Blocked on physical acceptance, persistent writable SD/NOR guest app install & audio DSP. |

## Key Engineering Findings

1. **Critical ARM32 evdev ABI Bug Fixed & Verified in LavEmu (`pal_linux_kpd.c`)**: Linux 3.18.140 ARM32 emits `16`-byte `struct input_event` (32-bit `timeval`), whereas uClibc-ng 1.0.50 headers define `24`-byte `struct input_event` (64-bit `timeval`). Fixed with an explicit 16-byte wire struct on `__arm__`. Verified end-to-end inside LavEmu: `RIGHT` moved Home focus from `Files` → `Terminal` (`sha256 e32f73ec...`), and `F1` opened the `Apps` Launcher (`sha256 0f2b26d8...`).
2. **Draw-Buffer Sweep (`8/10/16/20` rows)**: `16` rows (`4,096` B) is optimal — `10` init flushes, `3` focus-move flushes, `11,592` B (`-71.7%` vs `40,960` B full screen), zero flush penalty vs `20` rows.
3. **LavShell Font Footprint (`nm --size-sort`)**: Built-in Montserrat bitmaps + kerning account for **`~158 KiB`** (~50% of `.text`). Replacing `montserrat_30`/`36` with digits+colon subsets will save ~85 KiB.
4. **LavShell PIC/GOTPIC XIP Feasibility**: **`0` text relocations** in `LavShell`, `LavUI`, and `LVGL 8.3.11`; only `11` relocs in `libgcc` unwind (`unwind-arm.c` / `pr-support.c`). Estimated RAM if XIP: **`66,860` B (`65.3 KiB`)** vs **`382,880` B (`373.9 KiB`)** RAM-loaded (~`316 KiB` potential RAM savings).
5. **4 MiB NOR Storage Budget**: Current combined allocation (256 KiB protected + 1.2 MiB kernel + 317.2 KiB LavShell + 20.9 KiB `gui_run_init` + 15.8 KiB `hello_native` + 213.0 KiB BusyBox PIC XIP + 128 KiB ROMFS overhead) = **`2,178.9 KiB`**, leaving **`1,917.1 KiB`** headroom.
