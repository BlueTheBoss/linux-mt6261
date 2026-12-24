# Phase 4.1 core Linux bring-up

## First host build

The first image with the LCD path excluded and Linux CIRQ/GPT support linked
passed `make mt6261-image JOBS=12` plus `tools/mt6261/audit.py`. It is 816,576
bytes. ELF text/data/BSS are 744,900/65,836/43,596 bytes. The linked span is
860,132 bytes. The existing SYSRAM stage remains 556 bytes. The image audit
checks CPU attributes, entry, low vector/stub placement and required platform
symbols. The image has no initramfs yet. These are host build results only.

The RAM loader now pins Image SHA-256
`4fb02c096699f210394f29e5da6d0492bd52f14244726fc5894532d50b8813e1` and
package SHA-256
`c0501e4788ae429ca572d0ae822d65b180fa7499bb07e57daf9e14505c53e059`.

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
approximately 5 ms setting. GPT4 is modeled as a 32-bit free-running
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
