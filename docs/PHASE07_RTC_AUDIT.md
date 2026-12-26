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
valid after Linux handoff. The first physical Linux read-only test registered
`rtc0`, but `/proc/driver/rtc` returned only `24hr : yes` twice. Linux 3.18
prints the calendar fields only when `.read_time` succeeds, so this is a
failed/invalid sample rather than a valid calendar result. The driver does
not yet expose the raw sample or error in logs; a bounded read-only diagnostic
candidate will do so. No RTC or oscillator writes were attempted.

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

## LavEmu guest-path validation

An isolated `configs/mt6261_emulator_rtc_defconfig` enables the same read-only
driver and the serial bFLT init. LavEmu's `VirtualRtcRegisters` is an
explicitly synthetic fixed fixture for 2024-02-29 12:34:56; it permits only
16-bit reads at the seven source-derived offsets and rejects writes and all
other accesses. The scripted host asks the real guest for `rtc` twice. Its
regression contract requires both complete ordered read sequences and the
matching procfs text. This tests driver, procfs, bFLT userspace and serial
integration against fixture inputs; it cannot establish actual RTC behavior.

The image is 1,011,328 bytes, SHA-256
`2554dca7f612ba8bf0c2b24bc33a3f6daa73b435655f14e71e5db5166d95ce81`; the
staged package is 1,011,344 bytes, SHA-256
`636fd3003636d7f782ba9fefb331bccb5e3812200b4a16c6518cfa5dd3a65b0e`. ARM
and memory-layout audit passed. The actual guest regression passed in 200.27
host seconds at 18,155,288 guest instructions: USB enumeration completed, the
guest returned all three scripted commands (help and two RTC reads), and the
host transcript had no integrity errors. LavEmu recorded 24 reads, comprising
three complete ordered calendar snapshots. Raw result
`build/out/mt6261-emulator-rtc/rtc-regression.json`, SHA-256
`912b776407e0742772f76d36544a2eaf45fa60da5ade91ca9f94b9d0b565cf33`.
This is `EMULATOR_VALIDATED`; RTC-001 remains `HARDWARE_PENDING`.

## Pending physical validation

RTC-001 first registered the RTC class but omitted time/date because the
calendar callback failed. The raw-sample diagnostic below has since isolated
the invalid month field while showing seconds progression. A valid result
still requires plausible calendar values and repeated progression. Do not
attempt speculative PMU or RTC writes.

Patch 0030 implements that bounded diagnostic and was built in the isolated
`build/out/mt6261-usb-rtc-diag` tree. Image size is 994,112 bytes and SHA-256
is `61e3dc52db62a13af964aa5c2dfa4300fda955ac10a84296520fcb018970417f`;
package and stage hashes and the exact RAM-only command are recorded in
`docs/PENDING_HARDWARE_TESTS.md`. Host build and audit passed. The diagnostic
physical run remains pending.

The diagnostic was then run on hardware. Three stable reads produced seconds
22, 35 and 48, while the other raw fields remained minute 44, hour 0, day 23,
weekday 7, month 0, year 2. Each callback returned `-EINVAL`. Legacy source
uses month values 1–12 and weekday values 1–7, so weekday 7 is valid under the
existing `% 7` Linux conversion; month 0 makes `tm_mon` negative and explains
the validation failure. This verifies read access and observed seconds
progression, but not a valid calendar. Root cause of the zero month remains
unresolved; no register writes were performed. The owner supplied pasted
output but no saved log path.

## Remaining uncertainties

- Whether the register base and field layout match the particular Lava A3
  hardware revision.
- Whether RTC power and its 32 kHz source are active after the RAM loader and
  BareOS-to-BootROM path.
- Why the physical month field is zero while seconds advance.
- Whether field masks cover every supported chip revision.
- Whether time survives reset or power removal. This driver makes no such
  claim and does not test persistence.
