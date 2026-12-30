# LavOS Stage 0–3 Peripheral Closure Notes (`CL-05`, `CL-06`, `CL-07`)

Date: 2026-12-27

## CL-05 — LavBoot LCD Console Readability (`patches/0031`)

- **Current implementation:** `arch/arm/mach-mt6261/lcd_console.c` registers a `CON_PRINTBUFFER` console at `console_initcall()` using the `6x10` bitmap font (`lib/fonts/font_6x10.o`) on the `128 × 160` RGB565 panel (`21` columns × `13`–`14` rows below the `y=24` header).
- **Physical feedback:** Real Linux `printk` lines are visible on the physical LCD, but long lines wrap/mix untidily.
- **Identified cause & minimal fix scope (non-blocking for Stage 0–3 persistent boot):**
  - `mt6261_lcd_console` replays early buffered `printk` lines containing log-prefix metadata and long paths.
  - Because `cursor_x` / `cursor_y` advance by glyph width/height without clearing the full target row on wrap/scroll or normalizing `\r`, lines can overwrite stale glyphs.
  - Keep the console strictly minimal and Modern Monochrome Brutalist (black background, white glyphs, zero graphics/animations). Full row-clear on newline/wrap and clean `\r` handling are scoped as a small kernel patch rather than Stage 4 UI work.

## CL-06 — Keypad Simultaneous `1+2` Rollover Analysis

- **Verified baseline:** All 20 individual keys are physically verified (`/dev/input/event0`, `mt6261-kpd`).
- **Source comparison (`patches/0016` vs `references/re-mt6261/firmware/hal/keypad.c`):**
  - Both `KEY_1` (`word=1, bit=3`) and `KEY_2` (`word=1, bit=9`) reside in the **same 16-bit KPD scan word** (`0xA00D0008`, `KPD_MEM_BASE + 4`).
  - `mt6261-kpd.c` debounces by comparing the **entire 5-word snapshot** (`memcmp(raw, kpd->candidate, sizeof(raw))`). Any transient transition on either key resets `candidate_since = jiffies` for the entire keypad until all 5 words remain unchanged for `20 ms`.
  - In contrast, legacy `keypad.c` diffs each word/bit directly without a whole-matrix debounce window.
- **Rollover contract:**
  - Single-key press/release for all 20 keys: **`HARDWARE_VERIFIED`**.
  - Arbitrary simultaneous multi-key rollover (specifically `1+2` in `word=1`): **`HARDWARE_PENDING`** raw-matrix readback to distinguish hardware matrix masking from whole-matrix debounce suppression. Do not claim NKRO.

## CL-07 — Read-Only RTC Calendar Semantics

- **Verified baseline:** `drivers/rtc/rtc-mt6261.c` (`patches/0017` + `patches/0030`) reads `MT6261_RTC_BASE = 0xA0710000` (`TC_SEC=0x14`, `TC_MIN=0x18`, `TC_HOU=0x1c`, `TC_DOM=0x20`, `TC_DOW=0x24`, `TC_MTH=0x28`, `TC_YEA=0x2c`) with a 4-attempt `sec_before == sec_after` consistency loop.
- **Physical observation (`RTC-001`):** Across three stable samples in one physical read-only run, the seconds field changed from 22 to 35 to 48; this establishes observed progression for that run, not absolute rate or long-duration accuracy. Raw `TC_MTH` was `0` (`tm_mon = 0 - 1 = -1`), so `rtc_valid_tm()` correctly rejects each sample with `-EINVAL`; `patches/0030` logs raw fields without mutating RTC state. The pasted owner output has no retained raw-log path.
- **Limitation & policy:** Physical RTC writes remain **prohibited**. Full calendar validity requires either initialized hardware RTC fields or an explicitly authorized future RTC-set policy; until then, expose monotonic/uptime and raw read-only seconds only.
