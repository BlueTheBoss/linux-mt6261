# LavEmu SD protocol fixture

Status: `EMULATOR_VALIDATED` for the Linux diagnostic command path through
CMD2, with a deliberately fail-closed unknown-R2 profile and a separate
synthetic-order completion test. There is no Linux guest block/MMC integration,
controller data-FIFO path, or physical SD evidence.

## Evidence boundary

`VirtualSdCard` models the command-level SD v2 initialization slice required by
the current Linux read-only R2 diagnostic: CMD0, CMD8, CMD55/ACMD41, CMD2,
CMD3, CMD7, CMD16 with the fixture's 512-byte block size, and single-block
CMD17/CMD24 semantics. Card protocol behavior is based on SD Association *Physical Layer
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
- An SDHC/SDXC fixture remains busy when the first ACMD41 omits HCS and can
  enter READY after CMD0 restarts initialization with HCS set. Standard-
  capacity fixtures ignore HCS. This follows SD Association *Physical Layer
  Simplified Specification* v7.10 §4.2.3.1.
- CMD16 is accepted only after card selection and only for the 512-byte block
  size represented by this fixture. Other block lengths remain outside this
  model. The SD specification defines fixed 512-byte memory blocks for
  SDHC/SDXC regardless of CMD16; this fixture does not model partial-block
  SDSC support.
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
  R2 response words without an explicitly selected synthetic ordering. The
  mapping has been exercised by the actual Linux diagnostic guest.
- Limited separate board-init register fixtures for the documented clock,
  GPIO, and PMU writes exercised by the diagnostic path. These do not model a
  complete clock tree, electrical pins, controller timing, DMA, or IRQs.
- No guest data FIFO, block requests, partition scanning, general Linux MMC
  host driver, or physical controller validation.

This remains a partial synthetic model, not proof that Linux command words,
response encoding, clock, pins, reset values, or controller status semantics
match silicon. Unknown R2 ordering is an intentionally exposed boundary.

## Validation

Run from the repository root:

```sh
PYTHONPATH=emulator python3 -m unittest emulator.tests.test_sdcard -v
PYTHONPATH=emulator python3 -m lavemu selftest
PYTHONPATH=emulator python3 -m lavemu regression \
  --image build/out/mt6261-emulator-msdc/arch/arm/boot/Image \
  --profile msdc --instructions 22000000 \
  --result build/out/lavemu-regression-msdc.json
```

The SD/storage tests cover valid identification, application-command ordering,
argument stability, state errors, injected card failures, selected-state
CMD16 (512-byte fixture constraint), single-block reads and writes, sparse
image bounds, read-only behavior, storage faults, strict
register widths, command dispatch, fail-closed unknown R2 order, and board
setup subsets.

## Linux diagnostic guest runs

The isolated config `configs/mt6261_emulator_msdc_defconfig` copies the
emulator config, disables long LED checkpoint loops, and enables only the
existing read-only CMD2 diagnostic. Its Image is 977,504 bytes with SHA-256
`5ad4f25db90e66862d5c66cd3b26babcb4a06085cf8394c3f9cc53bd25d89ce0`.
`tools/mt6261/audit.py` passed: entry `0x8000`, linked RAM end `0x00102730`,
text/data/BSS 902,696/73,036/48,336 bytes.

With `--msdc-profile unknown-r2` and a 22M instruction budget, the actual
Linux guest issued CMD0, CMD8, two CMD55/ACMD41 pairs, and CMD2. LavEmu stopped
at the first R2 response-register read with
`MSDC0 R2 RESP0..3 ordering is unknown` at 17,278,387 guest instructions. This
is expected failure behavior and establishes guest-to-model access through
CMD2; it does not establish physical command semantics.

With `--msdc-profile synthetic-wire-r2` and an 18M budget, the guest executed
the same seven commands and reached the init-process attempt without an
emulator fault. The selected CID-word mapping is a test fixture only and says
nothing about actual MT6261 R2 ordering. Both runs use direct Image entry,
which skips the SYSRAM loader and BootROM. Their raw results are ignored build
artifacts under `build/out/` and are not tracked. The refreshed `lavemu
regression --profile msdc` run after CMD16/HCS changes completed in 415.98 host
seconds, passed all 99 LavEmu unit tests, and passed both expected guest-
boundary checks. Linux sent ACMD41 argument `0x40300000`, including HCS. The
unknown-R2 guest stopped at the R2 read; the synthetic wire-order guest reached
the init-process attempt. Result JSON is
`build/out/lavemu-regression-msdc-hcs.json`, SHA-256
`7ccfdd37d47260a68e707ae07d02d4bd58973845dadb3b0aba48662c1873997e`.

## Sources

- SD Association, [Simplified Specifications download index](https://www.sdcard.org/downloads/pls/) (records public simplified specification releases and warns that implementations may require licensing).
- SD Association, [Physical Layer Simplified Specification v7.10 PDF](https://www.sdcard.org/cms/wp-content/themes/sdcard-org/dl.php?f=Part1_Physical_Layer_Simplified_Specification_Ver7.10.pdf), §§4.2–4.2.3, especially card reset, CMD8 validation, ACMD41 ready/CCS semantics, and CMD2/CMD3 identification sequence.
- Pinned legacy reference, `references/re-mt6261/firmware/hal/sd.c`, commit `630d5e3652751ba615e855f7d25c2177e86890c7`.
- Repository source audit: [`MSDC_AUDIT.md`](../MSDC_AUDIT.md) and `docs/reports/re2-artifacts/sddma/cmd_templates.csv`.

The specification text is not copied into the implementation. Review the SD
Association terms before any redistribution or product implementation.
