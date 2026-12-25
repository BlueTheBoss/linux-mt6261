# LavEmu kernel execution evidence

## Direct Image probe

The bounded direct-image probe loaded the existing target raw Image into
guest PSRAM at `0x8000`, wrote the existing CORE/MEM/NONE ATAG list at
`0x2000`, and entered ARM/SVC with IRQ/FIQ masked and the project machine
ID/ATAG pointer. This mode bypasses BootROM, USB, and the SYSRAM loader.

Command from the repository root:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-usb-serial/arch/arm/boot/Image --instructions 100000
```

Observed bounded host runs on 2026-12-25:

- Image: 977,504 bytes, SHA-256
  `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
- Unicorn ARM926 candidate with CP15 guard; 100,000-instruction budget.
- At 100,000 instructions, the trace at `0x3000` contained magic
  `0x4c415654`, version 1, checkpoint 4, `r0=0`, `r1=0x4c415631`,
  `r2=0x2000`, and software CPU ID `0x4c415637`. Checkpoint 4 is the first C
  marker in `start_kernel()`. The guest wrote `PMU_KPLED_CON0` 3 then 0.
- At 1,000,000 instructions, guest execution progressed through
  `mt6261_init_cirq()` and GPT register setup. Trace checkpoint 6 was written
  (`CIRQ initialized`).
- The separate `mt6261_emulator_defconfig` disables the physical diagnostic
  LED busy-loop while preserving trace writes. With that image, a 5,000,000
  guest-instruction budget observed 464 virtual GPT events and 461 injected
  IRQ entries, without an emulator fault. At the budget boundary PC was
  `0x00046e4c`, inside `kstrdup`; trace stage 7 remained the latest value.
  This does **not** establish scheduler progress, completed initcalls, or
  userspace execution. The prior pulse-enabled image spent much of the same
  budget in its deliberate LED delay loop.
- GPT events are an accelerated deterministic test profile: one tick is
  injected per configured number of guest instruction callbacks (default
  10,000), and each event is labeled virtual 10 ms. This is not a silicon
  clock model or target-rate estimate. IRQ injection exercises the guest
  vector path under Unicorn; it is not evidence of ARM7EJ-S silicon fidelity.
- A 10,000,000-instruction run with trace-write capture recorded stages
  `1, 3, 4, 6, 7, 10, 11`. In the tracked kernel patches, stages 10 and 11
  are writes from `rest_init()` and entry to `kernel_init()`, respectively.
  Stage 12 is after `kernel_init_freeable()` and was not observed within this
  budget. At this point kernel thread creation and entry to `kernel_init()`
  executed, but rootfs setup completion and the first `/init` attempt did not.
  The later SVC-routing run below advances this boundary. Sparse PC samples
  also visited allocator, scheduler,
  sysfs/TTY, and VFS functions; they are instruction-location samples, not
  proof that those subsystems reached an acceptance condition.
- A 20M-budget run reached the UDC-enter marker (stage 64) at instruction
  17,234,537, then stopped at `0xA0010324` from guest PC `0x000b4d48`. The
  legacy USB source documents this as a 32-bit CTL1 CLR write with bit 2
  enabling the USB clock. LavEmu now accepts only that exact write and records
  it in the hardware specification as `LEGACY_IMPLEMENTATION`; this is not a
  measured clock state. The rerun then faulted on an unmapped 32-bit read at
  `0xA0170140`, from the UDC UPLL setup. The pinned legacy header declares
  `UPLL_CON0` at that address as 16-bit and legacy cold USB init sets bit 0
  using that definition. The tracked Linux UDC patch uses 32-bit `readl` /
  `writel`. The mismatch is documented; no 32-bit read semantics or adjacent
  register behavior have been invented. With the isolated 16-bit candidate,
  the same 20M budget passed UPLL setup and next stopped at unmapped 32-bit
  access `0xA0900240` from `pullup()`. Legacy firmware declares this as the
  32-bit `USB_CTRL_CON`; bit 0 is D+ pull-up and bit 5 is `NULLPKT_FIX`.
  LavEmu now models only those documented bits, with a synthetic reset value
  of zero. Physical Linux USB enumeration is a separate historical observation
  and does not independently validate emulator reset assumptions. The next
  guest access was the 32-bit read at `0xA09108C4`. Legacy declares this as
  `USB_PHY_CON4` and cold USB init clears bit 15; `USB_PHY_CON0` at
  `0xA09108C0` has bit 11 set in that same sequence. LavEmu models only these
  documented width/bit operations. Their reset values remain virtual
  assumptions. A 17.3M-instruction run passed the startup sequence and
  captured stage 66 (`CTRL_READY`) and stage 67 (`PULLUP`) with no emulator
  error. This only proves the guest completed its local UDC startup path under
  the no-host virtual profile; it does not prove USB bus reset, EP0, or Linux
  gadget enumeration. The next run extends the kernel-init budget.
- The 100,000-instruction run took about 0.74 host seconds; the 1,000,000
  run about 7.07 seconds; and the 5,000,000 run about 49.19 seconds. These
  are host measurements, not target timing. The 10M instrumented run took
  about 102.09 host seconds.

This is genuine execution of the target Linux ARM Image in an emulator. It is
not hardware evidence and does not establish target CPU fidelity. A limited
CIRQ/GPT model produces deterministic virtual ticks and injected IRQ entries;
it is not a physically calibrated timer. The later run below updates the
kernel-init/userspace boundary. USB/MMC native host transactions remain
unmodeled. Current MMIO behavior is intentionally sparse; unknown accesses
stop the guest. The direct-image path does not test the stage's
CRC/copy/handoff code.

Do not interpret the accelerated timer count as physical timing or hardware
evidence. The existing physical hardware milestone is separate in
`HARDWARE_BRINGUP_LOG.md`.

## SVC routing and first bFLT syscall path

The exception hook initially treated Unicorn's ARM interrupt number 2 as a
fatal exception. A bounded 25M-instruction run stopped at `0x000dc064` with
CPSR user mode and `svc #0`, and the saved ABI registers identified syscall
number 21. Inspection of the embedded `/init` showed that this is its first
`mount(NULL, "/proc", "proc", ...)` call. Its bFLT text had been loaded over
reclaimed `.init.text` storage after Linux's `free_initmem()`; the matching
instruction bytes and ARM user-mode state confirm that this address is now
guest process text, not a live kernel function.

The emulator now implements the ARM SVC exception entry needed by the guest:
it saves the old CPSR in banked SPSR_svc, sets LR_svc, and transfers control to
the guest low vector at `0x8`. It does not implement syscall return values
itself; Linux executes the real vector, dispatch and return code. A focused
ARM test verifies user → SVC vector → user return.

The target Image was rerun with an 18,000,000-instruction budget:

- Actual guest executed 18,000,000 instruction callbacks in 184.24 host
  seconds; this is not target timing.
- Linux trace writes included stage 12 (`kernel_init_freeable()` complete)
  and stage 13 (the `/init` execution attempt).
- Five SVCs entered the guest vector: three `mount` calls (syscall 21),
  `open` (5) for `/dev/ttyGS0`, and `write` (4) of the startup greeting.
- The guest returned to subsequent userspace code after the earlier mount and
  open calls, then the CPU reached `arch_cpu_idle` without an emulator fault.
  No host USB peer is modeled, so this run cannot establish that the greeting
  write completed or that a terminal received it.
- The virtual GPT profile counted 1,764 ticks, with 1,761 injected IRQ
  entries. These remain accelerated model counts.

This is emulator evidence that the current Linux guest reaches and executes
the beginning of the actual bFLT userspace path, including Linux syscall
dispatch. It is not physical hardware evidence, full userspace validation,
native USB communication, or ARM7EJ-S silicon validation. Next, the emulator
needs explicit syscall-return / console observations and a bounded virtual
host path for the existing gadget serial configuration.

## Scripted virtual USB bus reset

`UsbDeviceControl` has an opt-in `host_reset` profile. Once the guest enables
the documented pull-up and reset interrupt, the profile schedules one virtual
bus reset and raises CIRQ source 25. The controller model exposes the reset
status as a read-and-clear event, following the source's existing status-read
pattern. This profile has no setup packets or host endpoint transactions.

Command:

```sh
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-emulator/arch/arm/boot/Image \
  --instructions 18000000 --usb-host-reset
```

The 18M run completed its budget in 191.42 host seconds with no emulator
fault. The controller event log recorded one virtual reset at guest instruction
17,237,456. Linux's UDC interrupt handler wrote trace stage 68 (`BUS_RESET`).
The run counted 1,762 injected IRQ entries and 1,764 virtual GPT events. These
are deterministic model results, not USB waveform/timing or physical
measurements. Device descriptor enumeration and all USB data transfers remain
future work.
