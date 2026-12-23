# RAM-only Linux boot architecture

## Current evidence

The Lava A3 legacy RAM boot path uploads and executes one small image in
SYSRAM. The host checks a 10,240-byte window and stack headroom, then runs
the BootROM transfer using the firmware's expected load address. The legacy
source has generic USB transfer support and device commands, but no measured
direct BootROM upload of a Linux-sized image into newly initialized PSRAM.
See `lava_flasher.py:22–43,145–201,441–472`,
`mediatek_flash/mtk_dump.c:270–330,572–610`,
`firmware/boot/ram.ld:4–9,38–59` and hardware evidence MEM-1/MEM-2/DIAG-1.

The existing PSRAM copy/remap in `firmware/hal/irq.c:197–227` depends on a
flash load image, and `firmware/main.c:3798–3803` shows a remap before use in
the flash build. A remap changes the address view. It does not demonstrate
PSRAM initialization from the BROM handoff. The PSRAM capture host utility
receives data from a specialized payload and supplies no reverse transfer.
The legacy flash updater's staging and execution assumptions apply to running
BareOS, not to a standalone SYSRAM loader. The existing RAM-only loader
therefore cannot be credited with loading a complete Linux image.

The legacy notes report a RAM probe that initially found the boot view at
zero, then read and wrote probe words after remap. This supports PSRAM
access on the reported board, with sparse coverage. See
`docs/HARDWARE_NOTES.md:248–282,383–417`. The running flash firmware also
has a 512 KiB USB staging buffer with bounded chunks
(`firmware/main.c:1039,3097–3125`). That is larger than the compressed
reference but smaller than the raw Image. Its receive logic is a design
reference for a RAM loader. Its existing execution path serves the old
firmware updater, and it depends on USB and PSRAM already being operational.

## Proposed handoff and gates

1. Use the legacy RAM boot mechanism's bounded SYSRAM stage as a transport
   reference. Capture entry registers and CPSR and establish the watchdog,
   power, clock and remap state. Keep code and stacks in SYSRAM.
2. Confirm physical PSRAM capacity, initialization and aliasing from this
   entry path. Validate an agreed scratch interval before mapping a kernel
   destination. Reserve vectors and stubs, parameter storage, RAM trace and
   any modem or firmware carve-outs. A capacity figure is not an allocation.
3. A dedicated stage would receive offset/length bounded chunks into the
   agreed PSRAM window with an end-to-end transfer check and explicit
   completion. Define timeouts and reset recovery. Report progress via a
   bounded RAM trace, with USB or UART treated as optional readers.
4. For a raw Image, verify entry, load span, BSS and address overlap from the
   final MT6261 ELF. Use ARM SVC state, IRQ/FIQ masked, r0=0, r1 matching
   the machine descriptor and r2 pointing to validated ATAGs for the first
   legacy-style boot. Load base, accessible RAM and parameter placement
   must agree with the final port. See Linux `Documentation/arm/Booting`,
   sections 1, 4 and 6, and `arch/arm/kernel/head-nommu.S:45–85`.
5. Confirm instruction visibility and leave the agreed cache policy in place
   before transfer of control. Arrange diagnostic milestones across first
   instruction, BSS clear and start_kernel. Bring up IRQs and timer only
   after exception handling is established.

The loaded Image, BSS, parameter block and staged transport data require
disjoint or explicitly released ranges. A compressed path adds relocation
and decompression workspace. See [Memory feasibility](MEMORY_FEASIBILITY.md).
Phase 1 made no device connection, created no loader, and used no persistent
storage operations.

## Phase 2 RAM handoff prototype

`make mt6261-audit` produces an offline staging package and a separate
SYSRAM handoff stage. The package has a 16-byte little-endian header
(magic, payload size, resident end and CRC32), followed by the raw Image.
The stage expects a verified RAM transport to have already placed the
package at 0x00200000 and loaded the stage into 0x70008800. The session
must establish privileged ARM state, stable power, watchdog policy, the
verified RAM map with bank zero remapped and external cache disabled before
entering the stage. The stage checks the legacy remap and cache control
registers with 16-bit reads. It does not initialize PSRAM or change any
controller state. It checks the bounded header and input CRC, copies the
payload to 0x8000, checks the destination CRC, supplies ATAGs and jumps
with IRQ and FIQ masked. CRC32 detects transfer mistakes, without
authenticating the image or establishing that a range is safe to write.

The stage accesses RAM and performs the two documented register reads.
There is no flash command, update path or automatic device connection.
A failed precondition stops the stage without jumping to Linux. An
authorized transport and a safe diagnostic readback path still need
to be established on the target.

The SYSRAM result word at 0x7000a800 records 1 on entry, 2 for wrong remap,
3 for active cache, 4 for a bad package header, 5 or 6 for source or
destination CRC failure, and 7 before branching to the kernel. Read the
stage result before interpreting PSRAM since a failed stage can leave
a trace from a previous attempt.

The kernel record at 0x3000 has seven little-endian u32 fields: magic
`0x4c415654`, format version 1, checkpoint, entry r0, r1, r2, and software
CPU ID. Checkpoint 1 is raw entry, 2 is rejected ABI or ATAGs, 3 is BSS and
stack ready, 4 is the first C checkpoint in `start_kernel`, and 5 is the
deliberate stop in IRQ initialization. The stage invalidates the prior
record immediately before a new handoff. Record the latest SYSRAM status
and PSRAM bytes together. Reset or power loss can destroy this evidence.
See [MT6261 bring-up](MT6261_BRINGUP.md) for the memory map and validation
gates.
