# MT6261 timing diagnostic

Updated: 2026-12-29

LavOS uses GPT4 as the Linux clocksource and GPT1 as its periodic clockevent.
The registered GPT4 rate and GPT1 rate are nominal software assumptions. This
diagnostic reports them as assumptions and records raw register observations;
it does not calibrate or change a timer.

## Native data path

`CONFIG_MT6261_TIMER_DIAG` exposes a read-only `/proc/mt6261-timing` node in
the development profile. It reports GPT4 raw value/control, GPT1 control,
match and prescaler registers, kernel `HZ`, the nominal rate constants, and
the timer IRQ count. The driver deliberately never reads `GPT_STA`, because
that status register is read-clear. The timer interrupt count is also read
from `/proc/interrupts` by `/bin/lavtime`.

`lavtime [samples]` defaults to 180 one-second intervals. Each record includes
GPT4 start/end and unsigned modulo-32-bit delta, observed wraps, requested
sleep, elapsed `CLOCK_MONOTONIC`, elapsed realtime, `/proc/uptime`, and GPT1
interrupt deltas. Sampling at one-second intervals can observe ordinary
single-wrap behavior when the nominal GPT4 rate is close to the currently
registered rate; it cannot count multiple wraps within one interval. GPT1's
data register is reported as the programmed match value, not represented as a
free-running raw counter because the current driver does not establish that
semantics.

The nominal GPT4 rate of 26,041,000 Hz implies a 32-bit wrap after about
164.93 seconds. A 180-sample run should therefore include one wrap if the
hardware rate is close to that assumption. That expectation is not a physical
result.

## Source cross-check and rate provenance

The GPT1 value is source-derived rather than independently measured. The
pinned firmware writes `GPT1_PS &= ~0xf` and `GPT1_DAT = 80`, with a comment
that this is approximately 5 ms at the power-on prescaler. The Linux driver
uses the same prescaler write, assumes 16,000 input counts per second, and
programs `GPT1_DAT = rate / HZ`. With `CONFIG_HZ=100`, that is 160 counts per
10 ms tick. The arithmetic is internally consistent with the firmware's
80-count estimate, but the timer input frequency and physical tick period
still need a host-correlated hardware capture.

The firmware identifies GPT4 as a free-running 26 MHz timer and repeatedly
converts it using 26,041 ticks per millisecond. GPT4's control bit is enabled
if clear, while its data counter is read for elapsed-time deltas. This is
consistent source usage, not an independent frequency calibration. The Linux
driver registers the counter at 26,041,000 Hz and relies on the clocksource
framework to extend the 32-bit counter across wraps. A materially different
physical input rate would scale monotonic time, timeouts, and scheduler-facing
time conversions together.

The reported GUI date jump and the timer-rate question remain separate
observations. The development libc previously used a 64-bit userspace time
layout against Linux 3.18's 32-bit syscall ABI; that defect is corrected in
the development profiles, but the original physical GUI artifact has not
been re-run with the corrected ABI. The current evidence therefore does not
assign the physical symptom to either the GPT rate or the libc mismatch.

## Host comparison

The host capture tool sends the diagnostic command over USB gadget serial,
timestamps the complete run with the host's monotonic clock, and writes a JSON
comparison. It also records host receipt times for each LAVTIME-SAMPLE line,
aligns the first-to-last host sample span with guest intervals 2..N, records
command-write duration, and reports missing sample lines. USB latency, jitter
and line batching remain an explicit unadjusted residual; no transport
correction is assumed. Opening the serial port does not assert anything about
the device until a real capture is completed. This host comparison is the
independent elapsed-time oracle; LavEmu's accelerated timer profile is
synthetic and cannot establish silicon timer rates. The owner-operated
Campaign C batch contains 60-second and 180-second commands. Tool tests are
recorded in docs/evidence/product/pe04-host-timing-capture-tool.json.

The timing development Image currently contains this diagnostic code. It is
not a reviewed physical-installation candidate. The host capture script has
unit coverage. A LavEmu guest run confirmed the 32-bit `time_t` and 8-byte
`timespec` ABI and completed a one-sample diagnostic through virtual USB
serial. The emulator uses accelerated synthetic timers: its host runtime is
not a silicon elapsed-time comparison. The raw GPT rate and physical timer
behavior remain `HARDWARE_PENDING`.

## Linux 3.18 userspace time ABI

uClibc-ng 1.0.50 enables `UCLIBC_USE_TIME64` by default on ARM. Linux 3.18.140
does not implement ARM `clock_gettime64` or the later time64 syscall family.
With time64 enabled, libc exposed 64-bit `time_t`/`timespec` layouts while the
kernel wrote legacy 32-bit structures. This made `clock_gettime` and
`gettimeofday` observations invalid. Both the normal and PIC NOMMU profiles
now disable time64, and their build scripts check the effective configuration
and installed headers. This restores the old kernel ABI; it also retains the
32-bit time range limitation. Physical GUI time still needs a hardware run
before assigning this mismatch as the cause of the earlier device symptom.
