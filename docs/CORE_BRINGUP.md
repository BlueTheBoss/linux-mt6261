# Phase 4.1 core Linux bring-up

## First host build

The first CIRQ/GPT image passed `mt6261-audit` at 816,576 bytes. The
incremental initramfs image also passed `mt6261-audit`. It contains a 184-byte
static ARM EABI bFLT PID 1. It writes a kernel message to `/dev/kmsg`, writes
the documented keypad LED ON value as a one-time userspace checkpoint, then
waits. No C library is included. `Makefile` builds the bFLT and cpio source
list in the output tree and configures Kbuild to embed it. ELF
text/data/BSS are 761,852/66,732/44,036 bytes. Linked span is 876,580 bytes.
The 556-byte SYSRAM stage is unchanged. A host build cannot verify bFLT
execution or that user-mode MMIO access works on hardware.

The RAM loader pins Image SHA-256
`2a8037a29c8dd5c0a91e8b765e66b07da2b8ef7eb94c1e4a4d3900885e666454` and
package SHA-256
`02a043cc96d3d166742bbdae182fca31fe6b8b62ff22daa1529aa82191f19c50`.

## First physical CIRQ and GPT run

Session `build/out/mt6261/hardware/linux-ram-20261224-112634/` staged and
read back the full package and stage. Cache and remap readbacks passed, then
the jump command returned status 0. The owner saw the keypad blink twice and
then turn off. That is consistent with the image's CIRQ setup marker and GPT1
tick markers at roughly 0.25, 0.5 and 1 second. It is not a register readback
and does not prove which marker caused each transition. Scheduler progress
and userspace remain unverified. No flash write occurred.

The user then tested the bFLT initramfs build with the `kernel_init()` and
pre-`/init` checkpoints. They reported the same two-blink, then off pattern
as the prior run. The new checkpoint markers did not produce a distinct
reported indication. This leaves the boundary after timer IRQ setup
unresolved. The run does not verify `/init`, and does not establish whether
the init task started, the bFLT exec failed, or the userspace LED store ran.

The next image contains the bFLT initramfs above. In session
`build/out/mt6261/hardware/linux-ram-20261224-113836/`, the user saw the same
two blinks followed by LED off. This does not confirm entry into the init
thread or execution of `/init`. The image's embedded cpio was inspected on
the host and contains the expected `/init` plus device nodes. The next
instrumented image marks `kernel_init()` and the point before its `/init`
exec separately. See hardware session logs for matching package readback.

Linux 3.18.140 starts from the RAM loader and ARM7EJ-S NOMMU ABI used by
the physically verified `start_kernel()` checkpoint at `4d2ed97`. The local
tag `phase3.6-startkernel-4d2ed97` preserves that baseline. The LCD history
and hardware observations are in [LCD early console](LCD_EARLY_CONSOLE.md).
The active config excludes the LCD backend. To reproduce an LCD diagnostic,
enable `MT6261_IRQ_GATE` and `MT6261_EARLY_LCD` together. The gate also works
on its own as a keypad checkpoint.

## Boot dependencies

| Boundary | Linux 3.18.140 source | Requirement and evidence |
|---|---|---|
| Architecture | `init/main.c:start_kernel`, `arch/arm/kernel/setup.c:setup_arch` | Validate ATAGs, select the static machine and cacheless CPU, reserve low memory and install per-mode CPU stacks. Only entry to `start_kernel()` is physically confirmed. |
| Allocators and vectors | `init/main.c:mm_init`, `arch/arm/kernel/traps.c:early_trap_init`, `arch/arm/mm/nommu.c` | The vectors and stubs use physical zero and 0x1000. Legacy low vectors work in the flash context. Linux entry, return and memory reservations still require on-target validation. CP15 and the architectural MPU path are excluded by config and image audit. |
| Scheduler and IRQ | `start_kernel` calls `sched_init`, `early_irq_init`, then `init_IRQ` | Linux owns the exception stubs and dispatches through the machine's `handle_irq` callback. Platform setup masks both banks and enables only the GPT source. |
| Timing | `arch/arm/kernel/time.c:time_init` and `timer_tick` | The AT91X40 reference demonstrates the native legacy ARM `timer_tick()` contract. MT6261 uses its own GPT1 periodic IRQ and a GPT4 clocksource. |
| Threads and initcalls | `init/main.c:rest_init`, `kernel_init_freeable`, `do_basic_setup` | Starts PID 1 and kthreadd. The scheduler must dispatch them and rootfs initcalls must run before the kernel opens `/dev/console` and checks `/init`. |
| First executable | `init/main.c:kernel_init`, `fs/binfmt_flat.c`, `init/initramfs.c` | A built-in cpio with a tiny static EABI bFLT `/init` avoids block storage. The current image has no init binary. |

## Hardware provenance and next validation

The pinned legacy source is `630d5e3652751ba615e855f7d25c2177e86890c7`.
`firmware/hal/mt6261.h:283-348` and `firmware/hal/irq.c:139-169,245-300`
document CIRQ mask aliases, the active-low pending flag (bit 8 means no
IRQ), six-bit source IDs, source-number EOI and level-sensitive GPT IRQ
0x17. Linux uses a fast EOI IRQ flow so it reads the GPT timeout status
before completing CIRQ service. Pending unrelated sources are masked and
completed. FIQ and unrelated peripheral interrupts are left masked.
`docs/SCHEDULER.md:54-67,119-121` reports working GPT1 interrupts in
legacy flash execution and warns that overwriting the full GPT1 prescaler
can stop GPT4. Those tests do not establish behavior after the Linux RAM
handoff.

GPT1 has auto-repeat and one-shot controls. The driver uses auto-repeat
and derives a **provisional** 16 kcounts/s from the legacy 80-count,
approximately 5 ms setting; at `CONFIG_HZ=100`, Linux programs a 160-count,
approximately 10 ms period. The rate is source-derived, not independently
measured. GPT4 is modeled as a 32-bit free-running
counter at the legacy nominal 26.041 MHz, with an expected wrap after about
165 seconds. The source is tied to the hardware timebase described in
`docs/HARDWARE_NOTES.md:185`, independent of CPU PLL. Exact tick frequency,
wrap, the GPT4 rate and sustained delivery need target measurements.

After the raw entry blink, look for the keypad lighting at CIRQ setup,
then going **off, on, off** as GPT1 interrupts drive the native Linux tick.
The last two transitions distinguish repeated IRQ service from the CIRQ
marker alone. Timing is approximate. This image can halt in later generic
boot code or panic for lack of init. Record the LED sequence and where it
settles, ideally on video. A host jump acknowledgment does not establish
any of these checkpoints.

## Shortest path to a shell

1. Validate IRQ entry and sustained tick delivery, then instrument the
   `kernel_init` thread and first execution on the same boot path.
2. Use a tiny static ARM EABI bFLT init with direct Linux syscalls to prove
   userspace entry. The bare-metal compiler can assemble a freestanding
   probe, but does not supply a Linux C library or bFLT conversion. A
   Linux NOMMU C library and elf2flt-capable pipeline are required for the
   proposed static BusyBox shell. Verify loader relocations and stack size
   before adding applets. The default rootfs is ramfs in this build.
3. Bring up a PIO USB device path using the pinned legacy EP0/EP1 evidence
   (`firmware/hal/usb_serial.c:133-165,1188-1250`). BootROM enumeration
   alone says nothing about kernel endpoint state. A polled printk backend
   still needs USB clocks/PHY, EP0 reset and enumeration plus bounded TX;
   no verified UART path is available. Prefer implementing a minimal UDC
   usable by native CDC ACM and TTY over maintaining two USB stacks.
   Linux `USB_G_SERIAL` still requires a matching UDC; the tree has no
   MT6261 glue. Legacy EP TXMAXP/TXCSR/RXMAXP use byte accesses at
   0x10/0x11/0x13, while Linux's MUSB endpoint offsets and access widths
   vary by layout and need explicit mapping. Control requests and an
   enumeration cycle can run by polling,
   but reusing the native gadget stack requires normal kernel initialization.
4. Open the confirmed TTY from init and add BusyBox shell, procfs, dmesg and
   bounded file transfer over the same link. Keep USB, TTY and the applet
   set out of the first IRQ image so their allocations can be measured
   separately.

## Memory accounting

The loader reserves 0x00000000–0x00007fff for vectors, ATAGs and tracing.
The published RAM end is 0x003fb000, leaving 20 KiB out of the nominal
4 MiB bank. The staging package at 0x00200000 is loader scratch. The SYSRAM
stage finishes both CRCs before branching and Linux does not reference the
source package thereafter. Under the current ATAG layout staging pages
are reusable when the allocator takes ownership of RAM. Do not expect
those bytes to survive post-handoff allocation.

Measure loaded Image and resident ELF separately. Account for page
metadata, allocator and slab objects, the 16 KiB printk buffer, IRQ
descriptors and 8 KiB per kernel thread stack with 4 KiB pages
(`arch/arm/include/asm/thread_info.h`). A built-in compressed cpio
would overlap extracted files during unpack, and FLAT text/data/stack
allocations consume additional peak RAM. For a tiny initial archive,
compare plain cpio against compressed cpio before enabling a decompressor;
there is no separate block-device RAM disk requirement. Runtime heap,
peak boot use, usable free memory and userspace size are pending physical
execution and memory telemetry.

## Phase 4.2 execution boundary audit and grouped diagnostics

The last user report before this instrumentation was the same two keypad
blinks followed by off as the earlier CIRQ/GPT image. That observation does
not identify a later checkpoint: GPT tick markers, `start_kernel()` and
`kernel_init()` all previously reused plain on/off writes. It does not prove
scheduler progress.

The pinned 3.18.140 source path after `start_kernel()` is now documented in
execution order:

1. `start_kernel()` completes early IRQ setup, registers the clocksource,
   enables IRQs, initializes memory/time/kernel services, and calls
   `rest_init()` (`init/main.c`).
2. `rest_init()` calls `kernel_thread(kernel_init, ...)`, creates kthreadd,
   completes `kthreadd_done`, then calls `schedule_preempt_disabled()`.
3. The scheduled PID 1 kernel thread enters `kernel_init()`, where
   `kernel_init_freeable()` first waits for `kthreadd_done`, then initializes
   traps, memory, scheduler, IRQ/timekeeping, remaining caches and rootfs,
   and finally returns to its caller.
4. `kernel_init()` synchronizes async work, frees init sections, sets the
   system running, then invokes `run_init_process(ramdisk_execute_command)`.
   A successful `do_execve()` replaces PID 1's kernel context with userspace;
   an error returns to the kernel fallback path and ultimately panic if no
   alternative init exists.

The ARM exception source uses the legacy ARMv4/5 SVC/IRQ save and `svc_exit`
path in `entry-armv.S`; this config has `CONFIG_CPU_ARM7EJS=y`, NOMMU, no SMP,
no preemption, and no CPU CP15 selection. Static source and build audits found
no new instruction-set/config mismatch in the newly reachable generic path.
That is a host audit only: successful IRQ exception return, scheduler switch,
rootfs setup and ARM7 task context switch remain unverified on the handset.
The GPT frequencies remain nominal, and a visually repeated tick pattern
cannot establish exact rate, scheduler progress, or absence of later faults.
No current evidence singles out bFLT as the first blocker.

Patch `0011` adds one grouped diagnostic image. Approximate CPU-loop pulse
codes do not use GPT timing; the exact stage ID is also written to the
reserved low-memory trace word. Pulse counts are:

| Pulses | Stage | Meaning |
|---:|---:|---|
| 1 | 10 | `start_kernel()` completed the pre-`rest_init()` path |
| 2 | 11 | PID 1 kernel thread entered `kernel_init()` |
| 3 | 12 | `kernel_init_freeable()` returned, including kthreadd wait and remaining setup |
| 4 | 13 | Immediately before `/init` exec |
| 5 | 14 | `/init` exec returned an error |
| brief single flash after the 4-pulse group | userspace | bFLT entry executed its first user-mode instruction sequence |
| brief single flash after the 4-pulse group | userspace | bFLT entry executed its first user-mode instruction sequence |
| steady on after the brief entry flash | userspace syscall | the bFLT program returned from a complete Linux write syscall |

The CPU-loop lengths are only intended to make pulse groups visible; they are
not calibrated time measurements. GPT markers still precede these later
checkpoints. A five-pulse group means `/init` exec returned an error. A four-pulse group
followed by the short userspace-entry flash but no steady light means the
bFLT entry ran, but its complete `/dev/kmsg` write did not return; a missing
flash leaves the pre-exec/exec boundary unresolved. User-mode MMIO remains
unvalidated. A steady indication means the complete write syscall returned
and the process executed its following store; it still does not prove a usable
shell. The next physical test should use the new pinned Image once and
report the complete later pulse sequence after the familiar early timer
transitions. The first physical result is recorded below.

Current host artifact after patch `0011`:

- Image: 841,184 bytes, SHA-256
  `6a4014f8c76d5f6d4d35ec5e2f49632266a3179cdc902a976262f7d9b0a49094`.
- Staging package: 841,200 bytes, SHA-256
  `551aabd0fbb7dd429ecf4c4657968478d322b91e40aa7d9626999309e4786bac`.
- `vmlinux` text/data/BSS: 762,072 / 66,740 / 44,036 bytes.
- `make mt6261-image JOBS=12` and `make mt6261-audit JOBS=12` passed. This
  verifies host compilation, ARMv5TE/NOMMU static checks and package integrity,
  not execution on hardware.

### First userspace `/init` syscall observed

In the RAM boot associated with session
`build/out/mt6261/hardware/linux-ram-20261224-115955/`, the owner reports that
after the initial kernel indication and roughly 16 seconds, the LED produced
repeated long pulses at roughly 5–10 second intervals for about 2–3 minutes,
then remained lit. The session package readback is 841,200 bytes and matches
SHA-256 `551aabd0fbb7dd429ecf4c4657968478d322b91e40aa7d9626999309e4786bac`;
stage readback is 556 bytes and matches the expected artifact. Cache and EMI
remap readbacks matched the prepared configuration. `jump_da` returned status
zero, which alone is not execution evidence.

The final persistent LED state matches the new bFLT code path: after the
pulse-coded kernel checkpoints, `/init` emits a brief entry indication,
attempts `/dev/kmsg` (with a stdout fallback), writes its message, verifies
the returned byte count, and only then sets the LED steadily on before
pausing. The reported repeated
pulses followed by steady-on are therefore independent physical evidence that
Linux progressed through the PID 1 startup path, entered the bFLT userspace
program, and returned from a complete write syscall (to `/dev/kmsg` or its
stdout fallback). The long pulse interval
is consistent with the deliberately uncalibrated CPU-loop pulse code; it is
not a GPT frequency measurement.

This verifies first userspace execution and a syscall round trip. It does not
verify a persistent console, a shell, reliable periodic timekeeping, or a
complete functional Linux boot. In particular, entry of the initial PID 1
thread does not by itself establish sustained GPT ticks. No raw kernel log or
PSRAM trace was read back during this run. No persistent flash writes
occurred.

The next PC-accessible shell dependency is Linux USB gadget support. The pinned
BareOS CDC ACM hardware evidence, Linux 3.18.140 MUSB register-width mismatch,
and proposed UDC-to-`g_serial` path are recorded in
[USB console roadmap](USB_CONSOLE_ROADMAP.md). No Linux USB code has been
implemented or enabled yet.
