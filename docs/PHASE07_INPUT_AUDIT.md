# Phase 07 input and indicator source audit

This is a source audit only. It does not establish Linux keypad or backlight
operation. References point to the pinned legacy source at
`630d5e3652751ba615e855f7d25c2177e86890c7`, Lava A3 variant A.

## Keypad matrix

| Item | Finding | Evidence / unresolved point |
|---|---|---|
| Controller | KPD block base `0xA00D0000`; status and MEM1–MEM5 are 16-bit at offsets 0x00 and 0x04,0x08,0x0c,0x10,0x14. Debounce and enable registers are declared at 0x18 and 0x24. | `firmware/hal/mt6261.h:18,108–116`. Register definitions alone do not prove write semantics. |
| Scan method | BareOS samples five MEM registers and reports changed bits as press/release events. A released bit is 1; a pressed bit is 0. | `firmware/hal/keypad.c:49–110`. It seeds state from hardware to avoid phantom presses and emits one changed bit per poll. |
| Key map | Twenty mapped matrix positions cover digits, star/hash, navigation, OK, soft keys and call. Linux emitted the expected individual code on press and release for all twenty physical keys. | `firmware/hal/keypad.c:16–38` plus INPUT-001 physical captures in `docs/HARDWARE_BRINGUP_LOG.md`. Simultaneous physical 1+2 produced codes 2+4 in two scans; rollover/ghosting cause is unknown. |
| Power/end key | Sampled separately from 16-bit analog-die address `0xA0730048`, bit 0 active-low, with 20 ms software debounce. | `keypad.c:58,63–89`. Power/PMU access and suspend semantics are not established for Linux. |
| Pin configuration | Stock board setup writes whole GPIO direction, pull, mode and RESEN banks. It is called from LCD setup and routes the KCOL/KROW pins. | `firmware/hal/lcd.c:97–145,378,388`; `docs/HARDWARE_NOTES.md:48`. Calling the full function from an input driver would reconfigure unrelated LCD and GPIO pins. |
| Interrupt | CIRQ source 0x15 is named KPAD. | `firmware/hal/mt6261.h:374`. Linux currently enables GPT and USB, not KPAD. Legacy implementation polls MEM, so polling is the lower-risk first Linux path after pin setup is isolated. |
| Timing | END debounce uses a 20 ms GPT4 interval; matrix scan path has no software debounce in the cited function. | `keypad.c:66–85,91–108`. Linux scan interval and hardware debounce behavior require device measurements. |

## Linux keypad implementation status

An optional built-in driver is tracked in patch
`0016-input-add-mt6261-polled-keypad.patch`. It uses Linux 3.18's polled
input API, seeds the initial matrix state from the five documented 16-bit
KPD MEM words, and applies a 20 ms stable-state debounce. The map above is
translated to Linux key codes. It does not enable the separate analog-die
power key or KPAD interrupt.

The driver changes only GPIO pins 12–21. It read/modify/writes the documented
pull-enable, pull-select and pull-up/down-enable fields from the stock board
table, and sets each corresponding MODE nibble to mode 1. Other register
fields are preserved. Host compilation and individual press/release codes
for all twenty mapped keys are verified. The physical multi-key anomaly
remains unresolved, as do the electrical details of these pin fields.

The driver is selected only by `configs/mt6261_usb_serial_kpd_defconfig`.
The stable serial configuration does not enable it. `CONFIG_INPUT_EVDEV` is
enabled in the isolated configuration so Linux exposes `/dev/input/event0`
after init mounts devtmpfs.

The isolated bFLT serial init now accepts `keys`. It opens
`/dev/input/event0` nonblocking, polls once per second, prints each returned
16-byte Linux input event as hex, and returns to the prompt after ten seconds
without an event. This test interface avoids assuming the userspace event
structure layout.

Host validation passed: the tracked patch series applies from the pinned
upstream tree, the ARM7EJ-S driver compiles, and `tools/mt6261/audit.py`
accepts the isolated raw Image and 556-byte SYSRAM stage. Physical event
captures confirmed all twenty mapped keys individually, including star in
an isolated follow-up. A repeated simultaneous 1+2 scan yielded codes 2+4;
do not treat multi-key behavior as verified. The strict transcript decoder
also needs to account for an observed serial record duplication. See
`INPUT-001` in `docs/PENDING_HARDWARE_TESTS.md`.

LavEmu's guest test scripts all twenty matrix positions from the key map
above, pressing and releasing each one in order. On the current dedicated
keypad image it completed 40 matrix transitions and five serial commands; the
captured `/dev/input/event0` scan contained 80 input events and matched every
Linux `EV_KEY` code/value and associated `SYN_REPORT` in order. The recorded
guest stopped at 33,673,349 instructions with no emulator error. See
[`keypad-guest-regression.json`](evidence/optimization/keypad-guest-regression.json)
for the artifact identity and result. This validates only the scripted virtual
model and guest path; physical matrix wiring, GPIO electrical behavior,
silicon debounce, simultaneous-key rollover and keypad-to-display latency
remain pending in `INPUT-001`.

## Indicators and backlight

Legacy hardware notes report `PMU_KPLED_CON0` at `0xA0700C80` with value 3 as
a visible keypad LED state (`docs/HARDWARE_NOTES.md:163–165`). That register
has already been used for bounded bring-up indications; this is not yet a
Linux LED-class driver contract. The LCD backlight uses three ISINK channels,
and its enabling sequence is coupled to panel power/init (`HARDWARE_NOTES.md`
and `firmware/hal/mt6261.h:118–126`). Do not turn on these rails as part of a
keypad probe.

Patch 0018 adds the isolated Linux LED-class driver. Its optional serial image
enables SYSFS, and its bFLT initramfs now creates `/sys` before mounting it;
without that directory, the mount failed and the guest reported the LED
interface unavailable. LavEmu's scripted `ledon`/`ledoff` run exercises the
actual guest driver and checks the final PMU write sequence (3 then 0) using an
explicit synthetic reset value. This validates the guest control path only.
Whether those writes physically control the Lava A3 keypad LED remains
`HARDWARE_PENDING` in LED-001.
