# LavEmu

LavEmu is an in-progress MT6261 system emulator. Its current slice uses
Unicorn for real ARM/Thumb instructions and implements a strict target memory
map. Direct-entry execution of the actual raw Linux Image reaches the
`kernel_init_freeable()` completion marker, enters its bFLT `/init`, and routes
guest SVC calls through Linux's vector and syscall path. `/init` reached mount,
open and write operations; its final TTY write has not completed because a
virtual USB host/endpoint transport is not yet present. The accelerated
deterministic timer profile injects guest IRQ entries and is not calibrated to
physical time. USB EP0/EP1 host transactions, MSDC, LCD, keypad matrix and boot
device models remain incomplete. An opt-in host profile injects one bus reset
through the Linux USB IRQ handler; it does not provide enumeration or data
transport. The ARM926 backend is not an ARM7EJ-S fidelity claim. One
narrow PMU keypad LED register is modelled for existing checkpoint writes.

## Dependencies

The current local environment has Unicorn 2.1.4 and Capstone 5.0.7. Pinned
Python versions are listed in the repository-root `requirements-emulator.txt`.
No dependency is vendored. To install in a virtual environment on a machine
with permitted package access:

```sh
python3 -m venv .venv-lavemu
. .venv-lavemu/bin/activate
python3 -m pip install -r requirements-emulator.txt
```

## Run the current checks

From the repository root:

```sh
PYTHONPATH=emulator python3 -m lavemu map
PYTHONPATH=emulator python3 -m lavemu selftest
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-usb-serial/arch/arm/boot/Image --instructions 100000
```

The CPU tests execute small ARM and Thumb instruction sequences in Unicorn,
reject conventional CP15 `MRC`/`MCR` instructions, check strict target-memory
bounds, and exercise a bounded timer/IRQ path. The IRQ result describes this
model under Unicorn; it does not prove ARM7EJ-S silicon exception behavior,
physical timing, or peripheral fidelity.

The NOR model is a read-only 4 MiB erased (`0xff`) window. Guest NOR command
semantics are not implemented. RAM regions are 4 MiB PSRAM and the 44 KiB
SYSRAM linker window. Linux's configured usable RAM span remains separately
recorded as `0x003fb000`.

See [architecture](ARCHITECTURE.md), the [hardware index](../hardware/INDEX.md),
and [master roadmap](../MASTER_ROADMAP.md) for evidence and planned gates.

The bounded direct-image run reached the target Image's real checkpoint-4
trace in `start_kernel()` under the current backend. A later 18M-instruction
run reached `kernel_init_freeable()`, attempted `/init`, then recorded five
guest SVC entries (three mount requests, opening `/dev/ttyGS0`, and writing the
greeting) through Linux's vector; execution later reached the kernel idle
loop with no emulator fault. The test demonstrates actual bFLT and syscall
path execution inside this current emulator configuration. The final TTY
write remains blocked or incomplete without a virtual endpoint/host transport. Timer cadence is
synthetic, the backend is ARM926, and this is not hardware evidence. LavEmu models the
documented keypad LED register at `0xA0700C80` only for observed 16-bit values
0 (off) and 3 (on); its reset value and other PMU registers remain unknown and
fail closed. Full probe evidence and limits are in
[kernel execution evidence](KERNEL_BOOT.md).
