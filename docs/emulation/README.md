# LavEmu

LavEmu is an in-progress MT6261 system emulator. Its current slice uses
Unicorn for real ARM/Thumb instructions and implements a strict target memory
map. Direct-entry execution of the actual raw Linux Image reaches
`kernel_init_freeable()`, enters bFLT `/init`, and routes guest SVC calls
through Linux's vector and syscall path. A scripted host now drives five
standard EP0 requests against the guest Linux UDC; all five guest-generated
responses pass the model's independent checks. A scripted host also exchanges
`help\n` and three `txprobe\n` lines with the actual gadget TTY and validates
the guest's response bytes. Repeated stress and root-cause analysis of one
mismatching capture remain open.
The `stage-boot` probe also executes the built 556-byte SYSRAM stage and
package, validates the stage's guest-side CRC/copy path, and enters the real
raw Image. Its pre-kernel stage runs without Python instruction callbacks to
keep the CRC test practical; strict MMIO and guest-memory checks remain active,
and instruction/IRQ tracing is restored at the kernel entry boundary.
The accelerated deterministic timer injects guest IRQs and is not calibrated
to physical time. USB EP1 is a scripted subset. SD v2 has host-tested card and
sparse-image helpers plus a narrow synthetic MSDC command-register fixture;
there is no guest block I/O, FIFO path, or physical-controller validation.
An opt-in strict synthetic LCD SIF fixture accepts the isolated Linux
black-fill path and captures target-generated RGB565 writes into a host-side
128 × 160 surface. It is not panel/electrical validation; see
[`LCD_MODEL.md`](LCD_MODEL.md). NOR boot-device execution remains incomplete.
`direct-image --lcd-panel PROFILE --lcd-ppm PATH` exports that virtual surface
as a P6 RGB image for headless inspection; the file comes from guest MMIO
writes and is not a physical display capture.
The ARM926 backend is not an ARM7EJ-S fidelity claim. One narrow PMU keypad
LED register is modelled for existing checkpoint writes. See the
[SD fixture boundary](SD_MODEL.md).

## Dependencies

The current local environment has Unicorn 2.1.4 and Capstone Python bindings
5.0.9 (the bundled engine reports API version 5.0.7). Pinned
Python versions are listed in the repository-root `requirements-emulator.txt`.
No dependency is vendored. To install in a virtual environment on a machine
with permitted package access:

```sh
python3 -m venv .venv-lavemu
. .venv-lavemu/bin/activate
python3 -m pip install -r requirements-emulator.txt
```

The current dependency inventory and license notes are in
[`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md).

## Run the current checks

From the repository root:

```sh
PYTHONPATH=emulator python3 -m lavemu map
PYTHONPATH=emulator python3 -m lavemu selftest
PYTHONPATH=emulator python3 -m lavemu direct-image \
  build/out/mt6261-usb-serial/arch/arm/boot/Image --instructions 100000
PYTHONPATH=emulator python3 -m lavemu stage-boot build/out/mt6261-emulator \
  --stage-budget 200000000 --kernel-instructions 2000000
PYTHONPATH=emulator python3 -m lavemu stage-boot build/out/mt6261-emulator \
  --selftest
PYTHONPATH=emulator python3 -m lavemu regression \
  --image build/out/mt6261-emulator-keypad/arch/arm/boot/Image \
  --profile basic --instructions 100000 \
  --result build/out/lavemu-regression-basic.json
```

## Run the project host acceptance set

`tools/lavos_acceptance.py` runs the LavEmu unit suite, host packaging and
layout/install tests, transfer and USB harness tests, and LavVM checks. It
emits a JSON summary and never accesses a handset or physical storage:

```sh
python3 tools/lavos_acceptance.py \
  --image build/out/mt6261-emulator-keypad/arch/arm/boot/Image \
  --profile basic --instructions 100000 \
  --result build/out/lavos-host-acceptance.json
```

The optional `--image` runs an actual ARM guest probe. Without an image, the
suite reports host-only checks. A successful result keeps
`hardware_verified: false`; host and emulator execution do not establish
physical behavior. This tool validates the supplied artifact and does not
build or replace it.

The current basic acceptance run used the keypad Image (1,002,912 bytes,
SHA-256 `8abac56282cf4aef2a01cc8a75bbe4b57a8f29e5f53d7bd8f810c719c9276ba8`).
All included checks passed; its 100,000-instruction guest probe reached the
`start_kernel` C-entry checkpoint. It did not run the full scheduler/userspace
or validate hardware.

`regression` runs the complete host unit suite, then optional actual-guest and
SYSRAM-stage checks. Use `--profile enumerate`, `serial`, or `keypad` for the
corresponding scripted host scenario. `--profile msdc` runs both unknown-R2
fail-closed and explicitly synthetic-order guest checks; use an instruction
budget of at least 18 million. Set a budget large enough for the selected
scenario. `--stage-build-dir` adds the stage self-test. The command prints a
concise JSON result and can save the same result with `--result`; all elapsed
times are host-side. A passing result does not imply hardware verification.

The CPU tests execute small ARM and Thumb instruction sequences in Unicorn,
reject conventional CP15 `MRC`/`MCR` instructions, check strict target-memory
bounds, and exercise a bounded timer/IRQ path. The IRQ result describes this
model under Unicorn; it does not prove ARM7EJ-S silicon exception behavior,
physical timing, or peripheral fidelity.

The guest NOR map defaults to a read-only 4 MiB erased (`0xff`) window; guest
controller semantics are not implemented. `direct-image --nor-image FILE`
can instead map an exact-size regular-file snapshot at the XIP window, and
`--nor-overlay FILE --nor-erase-size 0x1000 --nor-page-size 0x100` snapshots
an already existing regular COW sidecar. XIP snapshot loading never creates
the overlay or follows a symlink. Guest writes still fault and cannot alter
the host files. This supports instruction-level XIP experiments, not BootROM,
GFH, SFI-controller or cold-boot emulation. The host-only copy-on-write helper
is documented in [NOR_MODEL.md](NOR_MODEL.md); it cannot write its base file
or provide guest boot. An optional CRC-checked sidecar persists overlay
records across host runs and is bound to the base-image hash. RAM regions are
4 MiB PSRAM and
the 44 KiB SYSRAM linker window. Linux's configured usable RAM span remains
separately recorded as `0x003fb000`.

See [architecture](ARCHITECTURE.md), the [hardware index](../hardware/INDEX.md),
and [master roadmap](../MASTER_ROADMAP.md) for evidence and planned gates.

The bounded direct-image run reached the target Image's real checkpoint-4
trace in `start_kernel()` under the current backend. An 18M-instruction run
reached `kernel_init_freeable()`, attempted `/init`, and recorded guest mount,
open and write SVCs through Linux's vector. The EP0 scripted-host run and its
limits are recorded in [kernel execution evidence](KERNEL_BOOT.md). Timer
cadence is synthetic, the backend is ARM926, and this is not hardware evidence.
LavEmu models the documented keypad LED register at `0xA0700C80` only for observed 16-bit values
0 (off) and 3 (on); its reset value and other PMU registers remain unknown and
fail closed. Full probe evidence and limits are in
[kernel execution evidence](KERNEL_BOOT.md).

## SYSRAM stage execution

`stage-boot` runs the actual built stage and staged package. The host loader
contract seeds CACHE_CON and EMI_REMAP from `tools/mt6261/lavos_boot.py`'s
`setup_args()` writes (`0x010c` and `3`); these are not silicon reset values.
The stage executes its own package checks, CRC passes, copy, ATAG setup and
raw kernel branch. Python instruction callbacks are omitted only during this
bounded stage run because it has IRQ/FIQ masked and does not use modeled timer
or IRQ services. MMIO callbacks, access widths, memory permissions and the
instruction budget remain enforced. Normal kernel tracing is restored at
`0x00008000`. This validates a guest path under the candidate backend, not
BootROM behavior, ARM7EJ-S fidelity, or physical hardware. `--selftest` runs
the success path and checks guest rejection statuses for bad remap, active
cache, invalid package magic, and source CRC corruption. These are targeted
stage tests, not a full machine regression suite.
