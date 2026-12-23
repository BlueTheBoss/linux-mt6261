# LavProbe interactive hardware diagnostics

LavProbe is a proposed development framework for Linux on MT6261. Once a
known-good kernel is running, ordinary experiments should use the same
RAM-booted kernel and a local host session. Change bounded diagnostic
settings and run independent userspace probes without repackaging firmware.
Keep code changes, driver bring-up and experiments that affect the boot ABI
on the normal kernel rebuild path.

## Prerequisites and sequence

1. Finish the current CPU milestone. Obtain fresh RAM checkpoints through
   `start_kernel` and verify the memory map and exception path. The current
   image deliberately stops before enabling interrupts. Preserve its
   [RAM handoff and trace format](BOOT_ARCHITECTURE.md).
2. Validate CIRQ, the timer and minimal NOMMU userspace. Measure free and
   contiguous RAM before adding diagnostics. Keep a known-good raw RAM image
   and the simplest proven readback mechanism available for recovery.
3. Bring up a USB device transport and live logging. Then add read-only
   snapshots and interrupt/timer reports, followed by typed controls and
   standalone probes. Check RAM overhead and recovery at each step.
4. Evaluate modules and KGDB in separate development builds only when they
   are needed. Neither is a prerequisite for interactive diagnostics.

“Persistent” means an available, repeatable development session after each
RAM boot. The host stores logs and experiment records across reset. The
device need not persist a debugger, a shell or diagnostic settings in NOR.

## USB and kernel logs

The preferred interactive link is a USB CDC ACM gadget with a host serial
endpoint and a target TTY. First prove controller reset, clocks, PHY,
enumeration and timeout handling using bounded transfers. Legacy firmware
reports USB CDC and bulk behavior, with reset and packet boundary issues.
That supports investigating the controller. Linux needs an MT6261 gadget
controller driver or validated MUSB integration and platform glue before
`USB_G_SERIAL` can provide an ACM device. See
[hardware evidence DIAG-1](HARDWARE_EVIDENCE.md) and pinned Linux
`drivers/usb/musb/Kconfig` and `drivers/usb/gadget/legacy/Kconfig`.

Keep early `printk` in its bounded kernel ring. Once userspace and the
transport work, a small privileged collector can relay `/dev/kmsg` where
available. Track log sequence numbers, note overwrites and reconnect
without clearing the ring. Rate-limit diagnostic output and keep capture
off interrupt paths. Normal USB gadget traffic may stop during a panic,
an IRQ-off hang or disconnect. Retain the independent RAM checkpoints for
early failures. The Linux 3.18.140 implementation of `/dev/kmsg` is in
`kernel/printk/printk.c`. Budget the log ring before enabling verbose output.

Use a short request/response protocol for LavProbe. Separate log events from
replies with framing and request IDs. Negotiate a protocol version and
capabilities after enumeration. Recognize the boot-stage/device mode using
a positive protocol response, since legacy interfaces can share a USB ID.
Use one request at a time initially, bounded lengths and timeouts. On
reconnect, query a fresh session identifier and clear stale requests.
Keep a general serial login shell separate from the diagnostic interface.

## Diagnostic operations and access policy

Expose named operations under a development-only DebugFS directory such
as `/sys/kernel/debug/lavprobe`. DebugFS is a kernel debugging interface
without a stable ABI. The host protocol can use a versioned subset through
a small userspace service, while DebugFS remains local and privileged.
Keep the device interface inaccessible to unprivileged processes and
restrict the host link to the local development session. See Linux
`Documentation/filesystems/debugfs.txt`.

| Operation | Initial contract |
|---|---|
| Register inspection | Enumerate allowlisted fields by symbolic name. Each entry records block, offset, documented access width, clock/power prerequisites, owner and evidence. Use driver accessors and serialization. Refuse unknown or unsafe registers. A register may clear status, dequeue input or fault when read. Use a driver shadow where appropriate. |
| RAM snapshot | Export explicitly registered diagnostic buffers or trace records, with owner, data format, maximum range and lifetime. Validate offsets and length before copying. Use bounded chunks and a consistent generation or sequence. Exclude arbitrary physical addresses, kernel pointers, user data and stock flash. |
| Interrupt monitoring | Report driver-maintained counters, overflow or storm counts, and last event information where safe. Avoid diagnostic reads of acknowledge or read-clear registers. Bound sampling rate so diagnostics cannot starve the IRQ path. |
| Timer monitoring | Expose measured clock source, ticks, wraps or missed events through the timer owner. Define clock units and timestamp validity. Avoid busy-wait sampling and preserve timer acknowledgements for the driver. |
| Runtime settings | Permit typed allowlisted settings such as log verbosity, capture rate and capture length. Check ranges, incompatible states and resource limits. Return the applied value and reset to defaults at a new session or reboot. |
| Experimental hardware changes | Require a separate, explicitly enabled development capability and a documented driver-owned operation. Check ownership, limits, idle state and reversibility before action. Prefer timed or session-scoped changes that can restore a known state. Never offer arbitrary address/value writes. |

Do not use `/dev/mem`, `/dev/kmem`, arbitrary physical dumps or raw MMIO
passthrough as the public diagnostic interface. Leave cache/MPU controls,
remap, power controls, watchdog controls, flash program/erase, vector memory
and active DMA control outside generic probes. This policy limits what
LavProbe exposes. NOMMU does not supply process memory isolation.

## Host automation and independent probes

A host Python client can enumerate capabilities, subscribe to logs,
perform named reads, request a bounded snapshot and apply allowed settings.
Record the board and boot session, kernel build ID or image digest, config
digest, command parameters, units and results. Prefer small text records
and stream binary captures directly to host storage. Include response
timeouts, operation cancellation where supported, and tests with a fake
transport before connecting hardware. Recover on detach rather than
automatically replaying a state-changing request.

Build independent probes as small userspace executables against a verified
NOMMU format and runtime, such as BFLT if the final loader and toolchain
support it. Transfer them to a verified bounded RAM filesystem or to SD
once supported. Keep test vectors, probing policy and output formatting
in userspace. Use kernel operations for MMIO and driver work. Budget
executable layout, stack, heap, transfer buffer and output. Run one probe
at a time until concurrency and lifecycle costs are measured. A probe
may be replaced without relinking the kernel if the underlying diagnostic
operation is already exposed.

## Development and production profiles

The current `mt6261_minimal_defconfig` remains the CPU bring-up configuration.
Once supported, maintain separately tracked development and production
profiles built from the same kernel baseline and hardware support. Keep
outputs separate and record the exact configuration with each image.

| Facility | Development | Production |
|---|---|---|
| printk | Bounded ring with measured logging rate and optional live export | Small ring and operational logs where useful |
| USB diagnostic console and DebugFS | Enable after memory and USB validation. Mount DebugFS only in the development session. | Disable LavProbe transport, DebugFS diagnostics and debug shell. Ordinary USB functions are a separate choice. |
| Userspace probe runner | Optional and explicitly enabled | Omit development probes and runner |
| Loadable modules | Separate opt-in config for per-driver experiments | Disable unless a later product requirement justifies enabling them |
| KGDB | Separate local lab profile if polling transport and exception tests pass | Off |
| Raw register and destructive operations | Named, driver-mediated reads by default. Explicit gates for approved experiments. | Omit development register access and experiment controls |

## Modules and KGDB feasibility

Linux 3.18.140 includes module loading support and ARM relocation handling.
Before enabling `CONFIG_MODULES`, link a tiny matched module and inspect its
ARM/Thumb attributes and relocations. Measure contiguous executable
allocation and load/unload peaks, including symbols and init/exit memory.
Validate cache and instruction visibility, bounded ownership of device
resources and unload cleanup. Prefer built-in diagnostic hooks and
independent userspace probes if module overhead is excessive. See
`init/Kconfig` and `arch/arm/kernel/module.c`.

The ARM tree advertises `HAVE_ARCH_KGDB`, but that does not establish
compatibility on this ARM7EJ-S path. Review the undefined-instruction
breakpoint hooks, ARM and Thumb exception returns, instruction visibility,
and any single-step limitations. `kgdboc` needs a TTY with polling
callbacks that work with interrupts stopped. An ordinary enumerated ACM
console does not establish that property. Prefer testing an independently
verified polled UART if available, otherwise defer KGDB pending a safe
transport. Use the exact unstripped `vmlinux` on the host for symbolizing
RAM traces even before interactive debugging works. See
`lib/Kconfig.kgdb`, `drivers/tty/serial/kgdboc.c` and
`arch/arm/kernel/kgdb.c` in the pinned source.

## RAM loading and crash recovery

Use the existing [raw Image handoff design](BOOT_ARCHITECTURE.md) as the
recovery base. Host-side automation should select the known-good image and
validate its expected layout, payload integrity and matching symbols
before loading into independently verified RAM. RAM transport and
diagnostic readback are still open. Keep flash commands out of LavProbe.
If the link drops or a probe wedges the system, stop issuing commands.
Collect the last host log and RAM trace if the readback path remains
available, then re-enter the verified RAM boot path. Preserve the stock
firmware. If reset destroys the RAM record, record that loss rather than
claiming a crash signature.

On hardware, record boot and reconnect reliability, log loss, peak and
contiguous RAM use, capture latency, sampling overhead and recovery time.
Exercise disconnects, oversized requests, rejected register reads, timeouts
and the crash fallback. This is a design plan. Bring-up code and configs
are unchanged by this document.
