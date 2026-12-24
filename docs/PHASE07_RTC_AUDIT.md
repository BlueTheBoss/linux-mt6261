# MT6261 RTC read-only audit

## Scope and decision

This change exposes the documented MT6261 current-time registers through the
Linux RTC class. It is a read-only diagnostic driver. It does not initialize
the RTC power domain, write time, configure alarms, or change oscillator or
charging settings. Enabling the driver is optional and isolated from the
known-good USB serial configuration.

## Evidence and provenance

The register base and field offsets are taken from the pinned
`references/re-mt6261` source at commit
`630d5e3652751ba615e855f7d25c2177e86890c7`:

| Evidence | Legacy source | Use in Linux | Level |
|---|---|---|---|
| RTC base `0xA0710000` | `firmware/hal/mt6261.h:30` | Read-only MMIO base | Source-defined; not independently probed in this phase |
| Current second/minute/hour/day/weekday/month/year offsets `0x14` through `0x2c` | `firmware/hal/mt6261.h:169-184` | 16-bit calendar field reads | Source-defined; not independently probed in this phase |
| Year is displayed as 2000 plus the RTC year field; month is presented 1-12 | `firmware/main.c:1333-1339` | Convert to `struct rtc_time` year/month conventions | Legacy software behavior |
| Legacy RTC time-setting sequence | `firmware/main.c:1371-1380` | Explicitly excluded | Not used; Linux driver has no write operation |
| Legacy RTC power/latch setup writes BBPU, WRTGR, PWRKEY and oscillator controls | `firmware/main.c:286-330` | Explicitly excluded | Not used; hardware side effects are not required for this read-only driver |

The legacy source is research evidence, not proof that these values remain
valid after Linux handoff. No RTC register read has yet been observed on the
physical device through Linux.

## Implementation behavior

`drivers/rtc/rtc-mt6261.c` reads only the seven current-time fields. It reads
seconds before and after the calendar fields and retries at most four times
if the second changed during sampling. It validates the resulting
`struct rtc_time` with the Linux RTC helper. It has no `.set_time`, alarm,
update-interrupt, power, or oscillator operation.

The board registers the platform device only when `CONFIG_RTC_DRV_MT6261` is
enabled. `configs/mt6261_usb_serial_rtc_defconfig` enables the RTC class and
proc interface while leaving `RTC_HCTOSYS` and `RTC_SYSTOHC` disabled. The
userspace diagnostic init adds `rtc`, which reads `/proc/driver/rtc` and
returns to the existing prompt.

This is intentionally not an RTC clocksource. GPT4 remains the verified
Linux clocksource; the RTC is only a calendar-time readout. Whether the RTC
is powered, advances, or has a meaningful epoch during RAM boot is unknown.

## Host validation

The isolated RTC configuration built with the pinned project build flow and
passed `tools/mt6261/audit.py`. The config resolves with RTC class and
`RTC_DRV_MT6261` enabled and both automatic system-time synchronization
options disabled. The current host artifact is recorded in
`docs/AUTONOMOUS_PROGRESS.md`; successful compilation does not establish
physical RTC behavior.

## Pending physical validation

Run `RTC-001` from `docs/PENDING_HARDWARE_TESTS.md` when the device is
available. A valid result requires the Linux gadget shell to report plausible
calendar values and repeated reads to advance consistently. A missing proc
file, invalid fields, frozen values, or read error must be recorded as a
failure; do not attempt to fix it with speculative PMU or RTC writes.

## Remaining uncertainties

- Whether the register base and field layout match the particular Lava A3
  hardware revision.
- Whether RTC power and its 32 kHz source are active after the RAM loader and
  BareOS-to-BootROM path.
- Whether the field masks and weekday numbering cover every supported chip
  revision.
- Whether the RTC advances while Linux is running.
- Whether time survives reset or power removal. This driver makes no such
  claim and does not test persistence.
