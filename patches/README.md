# Kernel patch series

Every project-owned Linux source change belongs in a numbered patch listed in
[`series`](series). The pinned upstream checkout under `build/` is kept clean;
`make prepare-kernel` exports the pinned source and applies this ordered series
to an ignored generated tree.

The current patch updates three ARM assembly section declarations to modern
GNU assembler syntax. Linux 3.18.140's ARM7TDMI source otherwise fails with the
pinned Binutils 2.47 assembler before it can build the reference image. This is
a build compatibility patch, not MT6261 hardware support.

Patch 0002 fixes the decompressor's BSS size lookup in a fresh output
directory. The lookup now uses the top-level output path directly.

Patch 0003 makes Kbuild honor an explicitly pinned timestamp when reusing an
output directory previously built with different metadata.

Patch 0054 applies that explicit timestamp to regular-file entries in the
initramfs cpio archive as well as directories and special entries. Without an
explicit `KBUILD_BUILD_TIMESTAMP`, regular-file source mtimes remain intact.
`python3 tools/mt6261/test_gen_init_cpio_timestamp.py` checks both behaviors
against the freshly prepared host utility.

Patch 0056 refreshes the MT6261 Kconfig and machine descriptions. The earlier
RAM bring-up label no longer described the implemented platform and active
profiles; the new wording identifies the target without implying that every
cache, memory, or peripheral gate is complete.

Patch 0004 adds an ARM7EJ-S NOMMU processor record and the uncached,
no-CP15 CPU setup. Patch 0005 adds the MT6261 machine, reserves low
boot memory and records the raw entry and kernel milestones. See
[MT6261 bring-up](../docs/MT6261_BRINGUP.md).

Patch 0008 adds the first MT6261 polling LCD path. Its compile-time solid
diagnostic isolates panel initialization and pixel transfer before printk
text registration. The diagnostic color is selected in this tracked patch.
It uses a 6x10 kernel bitmap font for the later native boot console and
registers through Linux printk with buffered-message replay. It leaves the
intentional IRQ gate in place and does not enable fbcon, VT, DMA, or a full
framebuffer. See [LCD early console](../docs/LCD_EARLY_CONSOLE.md).

Patch 0009 makes the LCD and IRQ stop optional. The core configuration
uses Linux IRQ dispatch, GPT1 periodic ticks and a GPT4 clocksource.
See [core bring-up](../docs/CORE_BRINGUP.md).

Patch 0012 moves MT6261 Kconfig controls out of the ARM architecture choice,
fixing recursive dependencies on clean configurations. It adds an opt-in
USB PHY/controller attach probe that enables the documented pull-up but does
not service EP0 or USB IRQs. It uses GPT4 for a bounded settling interval.
This is a host-observed attach probe, not a UDC or enumeration implementation.

Patch 0013 adds the optional MT6261 PIO UDC and a separate
`mt6261_usb_ep0_defconfig`. Its initial gadget is Linux Gadget Zero for
standard EP0 enumeration testing (`0525:a4a0`). It is not CDC ACM and does not
yet provide functional bulk requests. Register setup and the USB path remain
unverified on the device.

Patch 0014 implements bounded PIO queues for the shared-index EP1 bulk IN/OUT
pair. It switches the indexed EP1 MODE bit around FIFO/register access and
rejects packets larger than the configured 64-byte maximum. It remains
hardware-unverified until the libusb Gadget Zero source/sink probe passes.

Patch 0011 adds CPU-loop pulse-coded checkpoints to the post-timer startup
path and moves the `/init` LED indication to after its first Linux syscall
returns. The pulses are independent of GPT tick timing; they are approximate
visual identifiers, while the reserved trace word stores each exact stage.
This diagnostic image is intended to distinguish start_kernel continuation,
`rest_init`, `kernel_init`, return from `kernel_init_freeable`, pre-exec, and a
failed init exec from a userspace syscall return. The pulse delays are not
clock measurements.

Patch 0025 adds an opt-in, emulator-oriented initcall checkpoint at reserved
trace RAM `0x3100`. It records the last initcall sequence, function address,
and either an incomplete sentinel or its return value. It is disabled by
default and only enabled in isolated SLOB diagnostics; it does not change the
stable hardware configuration or define a userspace ABI.
