# LavEmu

LavEmu is an in-progress MT6261 system emulator. Its first code slice uses
Unicorn for real ARM/Thumb instructions and implements a strict target memory
map. A bounded direct-entry run has reached the kernel's first `start_kernel()`
trace marker and CIRQ/GPT initialization. It is not yet a bootable system
emulator: no timer progression/IRQ delivery, USB, MSDC, LCD, keypad matrix or
boot-device model is implemented, and the ARM926
backend is not an ARM7EJ-S fidelity claim. One narrow PMU keypad LED register
is modelled for the existing kernel checkpoint writes.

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
reject conventional CP15 `MRC`/`MCR` instructions, and verify that host loads
cannot escape the target memory map. These checks validate only this slice;
they do not boot the Linux kernel or prove ARM7EJ-S exceptions, interrupt
entry, system timing, or peripheral fidelity.

The NOR model is a read-only 4 MiB erased (`0xff`) window. Guest NOR command
semantics are not implemented. RAM regions are 4 MiB PSRAM and the 44 KiB
SYSRAM linker window. Linux's configured usable RAM span remains separately
recorded as `0x003fb000`.

See [architecture](ARCHITECTURE.md), the [hardware index](../hardware/INDEX.md),
and [master roadmap](../MASTER_ROADMAP.md) for evidence and planned gates.

The bounded direct-image run reached the target Image's real checkpoint-4
trace in `start_kernel()` under the current backend. LavEmu models the
documented keypad LED register at `0xA0700C80` only for observed 16-bit values
0 (off) and 3 (on); its reset value and other PMU registers remain unknown and
fail closed. Full probe evidence and limits are in
[kernel execution evidence](KERNEL_BOOT.md).
