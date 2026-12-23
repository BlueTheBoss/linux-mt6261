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

At the end of Session 0, no physical evidence had been collected. Device
identity, board variant, BootROM enumeration, available RAM transport,
PSRAM map, SYSRAM behavior and diagnostic readback were unresolved then.

## Session 1 — BootROM and SYSRAM transfer

**Date:** 2026-12-23
**Target mode:** BootROM over USB
**Persistent writes:** none
**Last confirmed execution checkpoint:** BootROM connection/version query

### Confirmed reads and RAM transfer

- Legacy `mtk_dump connect bl_ver` succeeded. BootROM version was `0x05`;
  the tool reported hardware `6261:8000` and software `CB01:0001`.
- A bounded 16-byte `read32` at `0x70008800` succeeded. The resulting
  bytes are retained at `/tmp/mt6261-sysram-70008800.bin`, SHA-256
  `5838cd3e8923d9b392b7daf4576ee7e186d006035f315d5ab2226efd2ea5e205`.
- Before transfer, 488 bytes at the legacy-documented SYSRAM load address
  `0x70008800` were saved to `/tmp/mt6261-sysram-before-stage.bin`, SHA-256
  `c5f2ee45a8e2a6fe085557a4e493f83b11fc1acce543ea07f52635bc40a4b9f1`.
- BootROM `send_da` transferred the audited 488-byte Linux stage to that
  address without executing it. A 488-byte `read32` readback matched the
  host stage byte-for-byte, SHA-256
  `84334fd4601763c1afa00605ae35bb73c4170b59b85534fbd39cd749cca58ce3`.
- The saved 488 bytes were sent back to SYSRAM and then read again. The
  restored readback matched the saved snapshot byte-for-byte and retained
  the same SHA-256. The transfer test therefore restored the SYSRAM bytes
  it replaced.

### Stage preflight and stop condition

Read-only 16-bit reads of the documented preflight registers returned
`EMI_REMAP=0x0000` at `0xA0510000` and `CACHE_CON=0x010d` at `0xA0530000`.
The exact width and addresses come from pinned legacy
`firmware/hal/mt6261.h` and the Linux stage source. The stage requires
`(EMI_REMAP & 3) == 3` and `(CACHE_CON & 3) == 0`; neither condition holds
in the observed BootROM state. The stage was not executed. No PSRAM address
was read or written, and no kernel checkpoint was observed.

This confirms BootROM connection, bounded SYSRAM readback, a non-executed
488-byte transfer and restoration, plus read access to two documented
registers. It does **not** validate the PSRAM map, PSRAM initialization,
Linux package transport, stage execution, kernel entry or `start_kernel()`.
The next required evidence is a documented, reversible RAM bootstrap path
that establishes the stage preconditions and permits bounded PSRAM
readback. Do not change stage logic to bypass these preconditions.
