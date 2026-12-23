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

The current SYSRAM stage has compile-time diagnostic stops at boundaries
1–9. The normal stage records 3 at C entry, 4 after cache/remap checks, 5
after package validation, 6 after source CRC, 7 after copy, 8 after
destination CRC, and 9 immediately before the Linux branch. Error values
are `0x101`–`0x105` for remap, cache, header, source CRC and destination CRC
failures. Diagnostic variants park at one selected checkpoint and turn on
the documented keypad LED; they do not enter Linux. Checkpoints 1 and 2 are
written by assembly before C. A parked LED is independent visible evidence
that the selected stage path executed, while a dark LED is inconclusive
about reset, LED power state or execution before the selected boundary.

`make mt6261-stage-diagnostics` rebuilds only these small SYSRAM artifacts,
not the Linux kernel. It verifies ARMv5TE ELF attributes, rejects selected
coprocessor/later-ISA instructions, checks stage bounds and writes a SHA-256
manifest. The normal stage and every diagnostic binary are copied into the
ignored output tree. Readback files and command logs from the host utility
remain under the session directory. The diagnostic stop at boundary 9 is
still before the actual branch; only a normal stage run can test Linux entry.

The kernel record at 0x3000 has seven little-endian u32 fields: magic
`0x4c415654`, format version 1, checkpoint, entry r0, r1, r2, and software
CPU ID. Checkpoint 1 is raw entry, 2 is rejected ABI or ATAGs, 3 is BSS and
stack ready, 4 is the first C checkpoint in `start_kernel`, and 5 is the
deliberate stop in IRQ initialization. The stage invalidates the prior
record immediately before a new handoff. Record the latest SYSRAM status
and PSRAM bytes together. Reset or power loss can destroy this evidence.
See [MT6261 bring-up](MT6261_BRINGUP.md) for the memory map and validation
gates.

## Phase 3.1: operating-state and evidence limits

The owner reports that the battery is removed and the phone is powered from
USB during BootROM work. Without an established host connection, BootROM
enumeration cycles; after a host process communicates, the session is
reported stable. These conditions were not characterized electrically.
Voltage, reset cause, watchdog state, USB PHY state and whether a USB
re-enumeration corresponds to a CPU reset remain unknown.

The pinned legacy host tool at
`references/re-mt6261/mediatek_flash/mtk_dump.c` explicitly writes the WDT
mode register during `connect`, then runs its requested commands and closes
the libusb handle before exit (lines 796–800, 1175–1178 at submodule commit
`630d5e3652751ba615e855f7d25c2177e86890c7`). This does not establish what
BootROM does when the host is idle or whether the WDT write is necessary for
session stability. A process holding an open libusb handle without sending
commands did not prevent observed USB device-number changes; active repeated
reads completed through observed changes. Therefore enumeration/device
number observations are not a reset detector.

There is also a startup-state difference to investigate. At the same pinned
legacy revision, `firmware/main.c:3682–3703` enables the PMU 26 MHz clock,
calls `rtc_latch_power()`, then performs RAM-build PMU/charger-related
register setup before `usb_serial_init()`. The Linux SYSRAM stage does not
perform this sequence: it only reads the documented EMI remap and external
cache controls, checks its staged package and jumps. This is evidence that
Linux does not reproduce all legacy RAM startup work; it is not evidence
that any particular PMU operation is required for a Linux jump. No PMU or
power-control writes were made during this analysis.

The immediate predecessor in the successful marker path is not BareOS
`main()`: the legacy custom DA's `payload/entry.c:168–235` obtains the
existing USB I/O context and loops over protocol commands. The inspected
entry loop contains no PMU/RTC startup sequence. The host `connect` command
does issue the legacy WDT write before later commands, but whether it was
effective or needed for the Linux attempts is not separately established.
`docs/HARDWARE_NOTES.md:124–128` also records a no-battery/USB keep-alive
sequence attributed to `fernly/main.c` (`PMIC_CTRL10=0x8000`,
`PMIC_CTRL9=0x0002`). That is a historical reference, not a validated
instruction for this board/session or a safe sequence to transplant.

The earliest confirmed boundary has advanced beyond the returning custom-DA
marker. With the battery installed, the owner observed the keypad LED turn
on about five seconds after the normal RAM-stage jump and remain on. The
stage clears this LED immediately before branching; the Linux head turns it
on only after validating the entry registers and bounded ATAG list. This
independently confirms raw Linux entry and accepted ABI/ATAGs. It does not
confirm `start_kernel()` or explain the earlier uninstrumented handoffs.
USB loss, blank display, timeout, or lost DA protocol still cannot alone
prove execution or reset.

## Phase 3.6 handoff instrumentation (raw entry and `start_kernel()` observed)

Source audit of pinned legacy `mtk_dump.c` at submodule commit
`630d5e3652751ba615e855f7d25c2177e86890c7` resolves the warning text. In
`send_buf()`, the tool reads a status after a RAM-write command header and
again after the data payload. It expects both to equal 1. Any other value
sets a generic flag, then prints `warning: odd bytes are zeroed by BROM`.
This is not an alignment diagnostic: `send_buf()` rejects unaligned
address/length before transfer. The old message does not identify command,
address, phase or actual status. In the previous handoff log it followed the
final session's stage-status/cache/remap writes; the captured output cannot
identify which one or whether its value was 0, another status, or a protocol
issue. Earlier RAM readbacks were from a different session and cannot
verify the final settings.

The local pinned-source build patch now prints failing write address, phase
and status and exits before continuing. Its `jump_da` log records protocol
status but explicitly leaves execution unknown. The controller keeps
pre-existing status read, final cache/remap writes, final readback and jump
on one BootROM handle. It does not write the SYSRAM status word: a later
diagnostic returned BROM status 3 for that `write32` command before payload
transfer, and the stage itself writes a fresh checkpoint. The controller
persists command stdout/stderr, raw readbacks, staged inputs and a text
state classification in each ignored session directory. It does not
reconnect automatically after jump.

The stage variants park with the keypad LED on at: 1 initial assembly entry;
2 SVC mode/stack setup; 3 C entry; 4 cache/remap validation; 5 package
header; 6 source CRC; 7 copy complete; 8 destination CRC; 9 final handoff
preparation. Boundaries 1 and 2 need only the stage transfer. Boundaries 5–9
also require the previously verified PSRAM package. Boundary 9 stops before
branching; it is not Linux execution. The regular stage is needed afterward
to test raw kernel entry and the existing kernel trace.

The host build verified ARMv5TE ELF attributes, instruction exclusions and
SYSRAM bounds for the ten artifacts. Boundary 1 staging and byte-for-byte
readback succeeded. The first attempt stopped before jump when the
SYSRAM status-clear command returned status 3. On the second attempt, final
cache/remap reads matched and the jump response was status 0; the owner then
reported the keypad LED on, confirming the boundary-1 visible indication.
Boundary 2 also reached its LED indication after the `msr` and stack-pointer
setup instructions. Boundary 3 reached the first C loader checkpoint, as
the LED changed from off in the assembly prefix to on in C. Boundaries 4
and 5 reached their LED indications: the C loader passed cache/remap checks
and validated the staged package header/bounds; package readback matched.
Boundary 6 completed source CRC after about six seconds, boundary 7
completed the kernel copy after about eight seconds, and boundary 8 passed
the destination CRC after about eight seconds in owner-timed runs. These
are approximate single-run observations. Boundary 9 reached final handoff
preparation and ATAG construction, parking immediately before the branch.
The existing trace at `0x3000` has not been read after prior non-returning
handoffs. Patch 0006 adds a raw-entry marker after the kernel validates
`r0`–`r2` and the ATAG terminator; the normal SYSRAM stage clears the LED
just before branching. The owner observed LED-on about five seconds after
the new normal-stage jump, and it stayed on. This confirms raw Linux entry
and accepted ABI/ATAGs. It does not confirm `start_kernel()`: processor
lookup and initialization follow the marker. Patch 0007 adds a second
marker at the first C checkpoint: `start_kernel()` writes LED OFF before
processor setup. The owner observed the LED turn on briefly and then off
about seven seconds after the normal RAM boot jump. This matches the two
instrumented writes and confirms execution reached the `start_kernel()`
checkpoint. It does not prove later kernel initialization or successful
operation beyond the marker; the PSRAM trace remains unread.
The loader retains the 13-million-bit-step CRC workload
(two passes over 816,288 Image bytes); no runtime cost has been measured and
CRC was not removed. Static review finds a word-aligned stage entry, SVC
mode setup with IRQ/FIQ masked, an eight-byte-aligned stack at `0x7000b000`,
read-only cache/remap checks, bounded package checks, a non-overlapping copy
to the `0x8000` kernel destination, CRC validation, and ATAGs at `0x2000`.
The BROM entry mode/register state before the stage remains unverified on
hardware. Raw Linux ABI and ATAG acceptance are supported by the observed
entry LED marker. The separate `start_kernel()` LED-off checkpoint has also
been observed; execution after that first C checkpoint remains unverified.
