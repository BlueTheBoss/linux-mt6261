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

For the first kernel attempt, `tools/mt6261/lavos_boot.py` reuses the pinned
legacy `mtk_dump` transport and the audited Image, package and stage. The
owner enters battery-installed BootROM manually, then runs:

```sh
python3 tools/mt6261/lavos_boot.py status
python3 tools/mt6261/lavos_boot.py boot
```

`boot` validates pinned artifact lengths/hashes and package CRC, performs the
documented cache-off/invalidate/PSRAM-remap sequence, transfers the existing
package and SYSRAM stage, verifies register and full RAM readback, clears the
stage status, reapplies controls in the same connection as the stage jump,
then makes one bounded best-effort read of stage status and kernel trace.
Host logs and collected bytes go under ignored `build/out/mt6261/hardware/`.
No NOR/flash command is exposed. Readback may be unavailable after a
successful jump because the raw kernel does not yet provide USB. Tool exit
or USB enumeration is not boot evidence; only valid stage/kernel trace
bytes count. See [RAM boot architecture](../docs/BOOT_ARCHITECTURE.md) and
[hardware log](../docs/HARDWARE_BRINGUP_LOG.md).
