# LavEmu SD protocol fixture

Status: `HOST_VALIDATED` host-only protocol, disposable image helpers, and a
narrow synthetic MSDC command-register fixture. There is no Linux guest MMC
integration, controller data-FIFO path, or physical SD evidence.

## Evidence boundary

`VirtualSdCard` models the command-level SD v2 initialization slice required by
the current Linux read-only R2 diagnostic: CMD0, CMD8, CMD55/ACMD41, CMD2, and
CMD3, CMD7, and single-block CMD17/CMD24 semantics. Card protocol behavior is based on SD Association *Physical Layer
Simplified Specification*, version 7.10 (2020), §§4.2–4.2.3. The sequence
requires CMD8 before ACMD41 for SDHC/SDXC, uses the OCR busy bit to signal
initialization completion, then uses CMD2 to return CID and CMD3 to publish
RCA. The fixture tests these state transitions independently of the Linux
driver.

The MT6261 controller evidence is separate. The pinned legacy `sd.c` declares
MSDC0 at `0xA0130000`, accesses the audited command/response registers as
32-bit values, and uses the command templates cited in `docs/MSDC_AUDIT.md`.
`MsdcController` covers only this command-register slice for emulator
experiments. Its synthetic idle value, enable/reset behavior, status values,
and read-consumes-command-status behavior are explicit assumptions derived
from the existing diagnostic/legacy access sequence; they are not verified
silicon semantics. The R2 response placement/order across `SDC_RESP0`–
`SDC_RESP3` remains unknown and fails closed by default. A test-only explicit
word order exists to check plumbing, not to assert the hardware order.

## Implemented behavior

- Explicit card states: idle, ready, identification, standby, and transfer.
- CMD0 reset, CMD8 check-pattern echo, CMD55 application prefix, bounded
  ACMD41 readiness, raw 16-byte CMD2 CID, CMD3 RCA, and CMD7 selection.
- Single-sector CMD17/CMD24 helper operations against an attached virtual
  image. High-capacity sector addressing and standard-capacity byte alignment
  are distinguished. Multi-block commands are unsupported.
- Fail-closed unsupported commands and invalid command ordering.
- Deterministic fixtures for a bad CMD8 echo and ACMD41 that remains busy.
- Sparse regular-file image helper with bounded 512-byte sector reads/writes,
  read-only mode, and injected read/write failures. It is used by the host
  protocol fixture but not connected to a guest controller.
- Narrow MSDC0 command-register mapping for audited 32-bit accesses and card
  command dispatch through CMD2. It deliberately stops when the guest reads
  R2 response words without an explicitly selected synthetic ordering.
- Limited separate board-init register fixtures for the documented clock,
  GPIO, and PMU writes exercised by the diagnostic path. These do not model a
  complete clock tree, electrical pins, controller timing, DMA, or IRQs.
- No guest data FIFO, block requests, partition scanning, Linux MMC driver
  execution, or physical controller validation.

This remains a partial synthetic model, not proof that Linux command words,
response encoding, clock, pins, reset values, or controller status semantics
match silicon. Unknown R2 ordering is an intentionally exposed boundary.

## Validation

Run from the repository root:

```sh
PYTHONPATH=emulator python3 -m unittest emulator.tests.test_sdcard -v
PYTHONPATH=emulator python3 -m lavemu selftest
```

The SD/storage tests cover valid identification, application-command ordering,
argument stability, state errors, injected card failures, single-block reads
and writes, sparse image bounds, read-only behavior, storage faults, strict
register widths, command dispatch, fail-closed unknown R2 order, and board
setup subsets. No guest MMC code currently uses the model for a successful
card boot or data transfer.

## Sources

- SD Association, [Simplified Specifications download index](https://www.sdcard.org/downloads/pls/) (records public simplified specification releases and warns that implementations may require licensing).
- SD Association, [Physical Layer Simplified Specification v7.10 PDF](https://www.sdcard.org/cms/wp-content/themes/sdcard-org/dl.php?f=Part1_Physical_Layer_Simplified_Specification_Ver7.10.pdf), §§4.2–4.2.3, especially card reset, CMD8 validation, ACMD41 ready/CCS semantics, and CMD2/CMD3 identification sequence.
- Pinned legacy reference, `references/re-mt6261/firmware/hal/sd.c`, commit `630d5e3652751ba615e855f7d25c2177e86890c7`.
- Repository source audit: [`MSDC_AUDIT.md`](../MSDC_AUDIT.md) and `docs/reports/re2-artifacts/sddma/cmd_templates.csv`.

The specification text is not copied into the implementation. Review the SD
Association terms before any redistribution or product implementation.
