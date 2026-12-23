# Physical hardware bring-up log

This log records observations made on a physical MT6261 target. Host-only
build and static audit results belong in
[MT6261 bring-up](MT6261_BRINGUP.md), not in the hardware result column.
Record every attempted range, operation, readback and checkpoint verbatim.
Do not infer a successful boot from an image build or a tool exit status.

## Session 0 — access and transport inventory

**Date:** 2026-12-23  
**Result:** blocked before device interaction  
**Phase 2 source commit:** `af80cec`  
**Last confirmed target checkpoint:** none in this session

### Host observations

- `lsusb` reports `unable to initialize libusb: -99`.
- `/dev/bus/usb`, `/dev/ttyUSB*` and `/dev/ttyACM*` are absent.
- The session runs as `armevox`; it has no USB device node available to open.
- No target command, USB transfer, reset, RAM write or flash operation was
  attempted. Stock firmware and device storage were not accessed.
- Phase 2 previously recorded a 488-byte SYSRAM stage and an 816,288-byte
  raw Image. These are host artifact measurements, not physical results.

### Legacy loader boundary

The pinned legacy `lava_flasher.py` option 2 runs the legacy RAM firmware
(`fw_ram.bin`) through `mediatek_flash` and its simple download agent. The
legacy build documentation describes that BareOS image as linked for
SYSRAM at `0x70008800`. This establishes a candidate tool path for a
future **loader transport investigation**, but does not show that the
existing tool accepts the Linux staging package, initializes PSRAM,
transfers Linux bytes to `0x00200000`, verifies PSRAM readback, or returns
diagnostic bytes from the Linux trace at `0x00003000`. No transport
capability is claimed until source behavior and a bounded device session
confirm each step.

The legacy TUI also has flash backup, program and restore actions. It was
not launched. Do not use its flash actions for this milestone. The legacy
USB monitor describes the post-handoff BareOS EP1 console; its availability
and protocol under the Linux stage are unverified.

### Next gated actions

Resume only when a target and authorized BootROM USB access are visible to
the host. First inspect the existing loader's exact command semantics and
confirm that the chosen invocation is RAM-only. Then run a small bounded
SYSRAM read/write/readback operation in a documented scratch range that
does not overlap the live loader, stage, stack or firmware state. Record
original bytes where readable, write a reversible pattern, verify it, and
restore it before proceeding. Do not probe guessed PSRAM addresses.

After a board-specific PSRAM map and alias behavior are supported by
read-only evidence, test only explicitly bounded PSRAM windows. Validate
the 488-byte stage transfer and SYSRAM status readback before sending the
full Image. Preserve raw transfer logs and status bytes. Only a fresh
stage checkpoint and kernel trace may establish stage execution and
kernel entry; checkpoint 4 in the reserved kernel trace is required to
claim that `start_kernel()` was reached.

No physical hardware evidence has yet been collected. Device identity,
board variant, BootROM enumeration, available RAM transport, PSRAM map,
SYSRAM behavior and diagnostic readback remain unresolved.
