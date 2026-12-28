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

## Host comparison

`tools/mt6261/capture_timing.py` sends the diagnostic command over the USB
gadget serial port, timestamps the complete run with the host's monotonic
clock, and writes a JSON comparison. Opening the serial port does not assert
anything about the device until a real capture is completed. This host
comparison is the independent elapsed-time oracle; LavEmu's accelerated timer
profile is synthetic and cannot establish silicon timer rates.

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
