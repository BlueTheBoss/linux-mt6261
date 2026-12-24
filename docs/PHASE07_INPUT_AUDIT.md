# Phase 07 input and indicator source audit

This is a source audit only. It does not establish Linux keypad or backlight
operation. References point to the pinned legacy source at
`630d5e3652751ba615e855f7d25c2177e86890c7`, Lava A3 variant A.

## Keypad matrix

| Item | Finding | Evidence / unresolved point |
|---|---|---|
| Controller | KPD block base `0xA00D0000`; status and MEM1–MEM5 are 16-bit at offsets 0x00 and 0x04,0x08,0x0c,0x10,0x14. Debounce and enable registers are declared at 0x18 and 0x24. | `firmware/hal/mt6261.h:18,108–116`. Register definitions alone do not prove write semantics. |
| Scan method | BareOS samples five MEM registers and reports changed bits as press/release events. A released bit is 1; a pressed bit is 0. | `firmware/hal/keypad.c:49–110`. It seeds state from hardware to avoid phantom presses and emits one changed bit per poll. |
| Key map | Twenty mapped matrix positions cover digits, star/hash, navigation, OK, soft keys and call. | `firmware/hal/keypad.c:16–38`. The map is labelled verified in source; independent Linux key-event evidence is absent. |
| Power/end key | Sampled separately from 16-bit analog-die address `0xA0730048`, bit 0 active-low, with 20 ms software debounce. | `keypad.c:58,63–89`. Power/PMU access and suspend semantics are not established for Linux. |
| Pin configuration | Stock board setup writes whole GPIO direction, pull, mode and RESEN banks. It is called from LCD setup and routes the KCOL/KROW pins. | `firmware/hal/lcd.c:97–145,378,388`; `docs/HARDWARE_NOTES.md:48`. Calling the full function from an input driver would reconfigure unrelated LCD and GPIO pins. |
| Interrupt | CIRQ source 0x15 is named KPAD. | `firmware/hal/mt6261.h:374`. Linux currently enables GPT and USB, not KPAD. Legacy implementation polls MEM, so polling is the lower-risk first Linux path after pin setup is isolated. |
| Timing | END debounce uses a 20 ms GPT4 interval; matrix scan path has no software debounce in the cited function. | `keypad.c:66–85,91–108`. Linux scan interval and hardware debounce behavior require device measurements. |

## Implementation gate

The kernel should eventually use the Linux input subsystem, with a bounded
polling driver and a documented keymap. Before coding a probe, extract only
the KCOL/KROW pinmux and pull configuration from the stock board table into
per-pin read/modify/write operations; do not call the whole LCD GPIO setup.
Verify that those pins are not already claimed and that their mode fields are
not shared with an active peripheral. Keep the separate analog-die power key
disabled until its read-only power/clock prerequisites are documented.

The active Linux USB serial configuration has no LCD dependency, and the
previous LCD path is intentionally disabled. Keypad support must be built as
an isolated optional configuration. Its hardware test should press and
release each key once and report Linux input events, with no LED state used as
the sole evidence.

## Indicators and backlight

Legacy hardware notes report `PMU_KPLED_CON0` at `0xA0700C80` with value 3 as
a visible keypad LED state (`docs/HARDWARE_NOTES.md:163–165`). That register
has already been used for bounded bring-up indications; this is not yet a
Linux LED-class driver contract. The LCD backlight uses three ISINK channels,
and its enabling sequence is coupled to panel power/init (`HARDWARE_NOTES.md`
and `firmware/hal/mt6261.h:118–126`). Do not turn on these rails as part of a
keypad probe.
