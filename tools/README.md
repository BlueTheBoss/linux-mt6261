# Host tools

`make size-report` runs `kernel_size_report.py` against the ARM NOMMU
reference output. The report uses GNU Binutils to show ELF headers,
attributes, segments and sections, plus binary sizes and SHA-256 digests.
It needs Python 3 and the pinned ARM cross tools. It uses only host files.

The Phase 1 transport audit references the legacy tools in
[Legacy integration](../docs/LEGACY_INTEGRATION.md). The Linux RAM loader
requires a verified boot contract before implementation.

`make mt6261-audit` audits the native raw Image and SYSRAM stage and writes
a staging package for an independently verified RAM transport. These tools
read host files and invoke the pinned cross tools. The separate device-side
stage reads the documented remap/cache state and copies only within the
provisional RAM ranges. See [MT6261 bring-up](../docs/MT6261_BRINGUP.md).

For the Phase 3.1 USB-lifetime observation, `tools/mt6261/build_mtk_dump_hold.sh`
copies the pinned legacy `mediatek_flash` sources into ignored
`build/out/mt6261/host-tools/`, applies the tracked
`mtk_dump_hold.patch`, and builds a separate host executable. The added
`--hold-after-jump N` option keeps the libusb handle open for 1–300 seconds
after a returning jump command; it sends no keepalive traffic. It is an
observability aid, not a BootROM keepalive mechanism, and the experiment
showed passive handle retention did not prevent observed USB enumeration
changes. Build requires a C compiler and libusb development files. The
legacy source remains unchanged in its pinned submodule. See
[hardware log Session 3](../docs/HARDWARE_BRINGUP_LOG.md#session-3--batteryless-operation-and-handoff-observability)
for the measured limits and interpretation.

`tools/mt6261/standalone_probe.S` is a separate 20-byte ARMv5TE probe for
execution-boundary testing. It writes the documented 16-bit keypad LED ON
value at `PMU_KPLED_CON0` and loops in SYSRAM. It does not initialize the
PMU, alter watchdog state, depend on USB after entry, or touch flash. The
probe has been cross-compiled and disassembled, then transferred and
byte-verified before jump. A run requires the owner to observe the LED and
coordinate recovery; the probe does not return to the DA. Results are in
[hardware log Phase 3.2](../docs/HARDWARE_BRINGUP_LOG.md#probe-run--standalone-sysram-entry).

A separate LavOS controller at `tools/mt6261/lavos_ram_probe.py` repurposes
the legacy flasher's RAM-only workflow (USB status, transfer/readback, then
explicit jump) while leaving the pinned legacy submodule unchanged. Its
commands are:

```sh
python3 tools/mt6261/lavos_ram_probe.py status
python3 tools/mt6261/lavos_ram_probe.py prepare
python3 tools/mt6261/lavos_ram_probe.py verify
python3 tools/mt6261/lavos_ram_probe.py jump
python3 tools/mt6261/lavos_ram_probe.py hold 30
```

`status` reads sysfs enumeration. `prepare` transfers exactly the verified
20-byte probe and checks readback. `jump` and `hold` re-read and compare the
probe before jumping. `hold 30` leaves the libusb handle open for 30 seconds
without sending traffic. This utility contains no flash, erase, backup,
restore, or update command. It requires the legacy `mtk_dump` executable and,
for `hold`, the locally built `mtk_dump_hold`; it does not install
dependencies. See [the battery RAM runbook](../docs/BATTERY_RAM_VALIDATION.md).

For RAM diagnostics, first build the small SYSRAM variants and the local
patched copy of the pinned transport:

```sh
make mt6261-stage-diagnostics
tools/mt6261/build_mtk_dump_hold.sh
python3 tools/mt6261/lavos_boot.py status
```

The build does not rebuild Linux. Diagnostic stage 0 is the normal loader;
stages 1–9 park with the keypad LED on at progressively later boundaries.
The manifest records sizes and hashes. `mtk_dump_diagnostics.patch` is
applied to a working copy under ignored `build/out/`; the legacy submodule
is unchanged. RAM writes must return status 1 in both protocol phases or
the patched tool exits with the address, phase and actual status. The
historical warning saying “odd bytes” referred to these status mismatches,
not alignment. A `jump_da` response is logged numerically but is not treated
as execution evidence.

The owner enters battery-installed BootROM manually and runs one boundary at
a time, starting with:

```sh
python3 tools/mt6261/lavos_boot.py diagnose 1
```

Only stage 1 is transferred. Report whether the keypad LED turns on and
remains on. Do not reset until the result is recorded. If boundary 1 is
verified, coordinate a new BootROM entry before testing boundary 2, then
continue in order. Boundaries 5–9 additionally transfer the already
verified PSRAM package. A dark LED or unavailable USB response is
inconclusive. Boundary 9 parks before the kernel branch.

The normal Linux RAM attempt is separate and must wait until stage
boundaries are understood:

```sh
python3 tools/mt6261/lavos_boot.py boot
```

It validates the pinned Image/package, verifies full RAM staging, records the
pre-existing stage status without interpreting it, applies and reads final cache/remap controls in the same
session as jump, and records every raw artifact under ignored
`build/out/mt6261/hardware/`. No NOR/flash command is exposed. The tool does
not reconnect after jump. Jump response, tool exit and USB enumeration do
not prove Linux execution; only a valid stage/kernel checkpoint or an
independent observable indication does. See [RAM boot architecture](../docs/BOOT_ARCHITECTURE.md)
and [hardware log](../docs/HARDWARE_BRINGUP_LOG.md).

The current audited Image includes a keypad-LED marker after Linux validates
its raw-entry registers and ATAG terminator, then turns the LED off at
`start_kernel()`. Stage 0 clears the LED before branching. The on-then-off
sequence indicates raw entry followed by the first C kernel entry. The
second indication has now been observed on hardware. This confirms entry to
the instrumented `start_kernel()` path, not completion of kernel
initialization. The kernel later intentionally halts during platform IRQ
initialization.

`gfh_audit.py` is a read-only structural checker for candidate GFH FILE_INFO
images. It reports declared length, payload/jump offsets, address arithmetic,
entry word and SHA-256. It neither creates nor modifies images, does not
authenticate signatures, and does not prove that a bootloader accepts an
image or that it can boot Linux. Its synthetic host tests run with:

```sh
python3 tools/mt6261/test_gfh_audit.py -v
```

The host-only binary transfer codec, bounded stream decoder and sequence guard
are in `lavos_xfer_protocol.py`. Tests cover arbitrary chunk boundaries,
concatenated frames, corruption recovery, frame bounds, CRC, sessions and
sequence behavior without USB hardware:

```sh
python3 tools/mt6261/test_lavos_xfer_protocol.py -v
```

`flash_layout_audit.py` validates an author-supplied NOR layout manifest
without opening a device or writing storage. It checks declared capacity,
region and placement bounds, overlaps, evidence labels and candidate file
hashes. It does not infer layout from legacy notes or decide that an image is
safe to install. No verified handset manifest currently exists.

```sh
python3 tools/mt6261/flash_layout_audit.py --help
python3 tools/mt6261/test_flash_layout_audit.py -v
```

`usb_trace_audit.py` reads the `--trace` output from the libusb serial
terminal. It reconstructs the captured IN stream, recognizes `txprobe` after
terminal backspace editing, and checks each response against exactly 64 `A`
bytes followed by 48 `B` bytes. For a fixed-count hardware run, use
`--expect-count N`; a missing, incomplete, extra or malformed reply returns
failure. It does not communicate with the phone.

```sh
python3 tools/mt6261/usb_trace_audit.py --expect-count 10 path/to/trace.txt
python3 tools/mt6261/test_usb_trace_audit.py -v
```

This is protocol validation only. The Linux device init still lacks a raw TTY
receiver and temporary-file writer, so no file transfer is yet available.

## Phase 4.1 core bring-up

From the repository root, run the current audited RAM image with the
battery installed and the device in BootROM.

```sh
python3 tools/mt6261/lavos_boot.py boot
```

Watch the keypad after handoff. An initial entry blink is followed by the
CIRQ setup marker (on). Repeated GPT1 interrupts should produce a further
off, on, off sequence. Report the sequence and final keypad state.
The screen is not a diagnostic for this image. See
[core bring-up](../docs/CORE_BRINGUP.md) for expectations and hardware evidence.

The Phase 4 LCD tests and exact historical artifacts are recorded in the
[hardware log](../docs/HARDWARE_BRINGUP_LOG.md). Optional LCD settings are
documented in [core bring-up](../docs/CORE_BRINGUP.md).
