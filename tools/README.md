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

## Phase 4 LCD tests

The Phase 4A build selected `CONFIG_MT6261_LCD_TEST_SOLID=y` and attempted a
white fill on the 128x160 RGB565 display. The Phase
4B printk-console build staged successfully, but the owner observed a white
screen without visible text. The current tracked config selects a solid
black-fill diagnostic to test pixel transfer after display-on independently
of console registration. Phase 4C stayed white. Phase 4D repeats the fill
with corrected panel-ID read timing and read-selector handling. The
diagnostic parks at the IRQ gate. The Phase 4D Image SHA-256 is
`c1bc2fa1358a5ab3efbf1e8e3425227964b14703a8c6a9196fe6c1e38e608aa4`. The
staged package SHA-256 is
`a55b2a6b431aef08f34f95cc65495b412ca21b112aa01a46c6a5facc797d6ebb`. Run the
RAM command after manually entering battery-installed BootROM:

```sh
python3 tools/mt6261/lavos_boot.py boot
```

Expected result for this isolated build is a black screen with the keypad
LED still on. The LED is an init-in-progress marker, not proof of LCD output.
Report the screen and LED separately. The run is RAM-only; recovery requires
reset and BootROM re-entry. The completed Phase 4B Image SHA-256 was
`b3d7ed89b6b641a8412b6034d754aa576793f3add5d38545b0a968f731633a51` and its
package SHA-256 was
`f7b7f7ace9fb39de9c6656c6f9d88e48a3b800e78e107aeb20ae71443faa0932`. See
[LCD early console](../docs/LCD_EARLY_CONSOLE.md). The Phase 4A Image SHA-256 was
`39ad3efb2ef200961bc05dba3a04355e30b57c2c354576e308eed52e966487c8` and the
package SHA-256 was
`6d2310d9127ac72eb429fe1c4aef7b389035f706c8e81415a7aabe9ecce57c96`.
