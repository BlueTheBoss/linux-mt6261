# LavEmu Stage 2 — SD Model Assumptions & SD-Agent Integration Checklist

Status: `EMULATOR_VALIDATED` (`verified-a3-r2` profile added from physical SD-001C evidence; `unknown-r2` remains fail-closed for unspecified profiles) /
Physical `SD-001` and `SD-002` **`HARDWARE_VERIFIED`** on `fix/msdc-sd` (merged into `main` at `169d347`).

## 1. Confirmed physical observations (merged SD-001/SD-002 baseline)

- `CLK_CONDD=1` holds controller reset/busy (`CMDSTA=0`, `SDC_STA=0x8003`, `CMD0` times out `-110`).
- Preserving inherited `CLK_CONDD=0` allows reset to self-clear and `CMD0` to complete (`CMDSTA=1`).
- `GPIO32–36` use dedicated `PUPD` and `R0`/`R1` pull configuration; previous zero `PULLEN1`/`PULLSEL1` readbacks match documented register mask `0x00f01800` (not failed writes).
- `SD-001C` captured unique 1-of-48 CID/CSD CRC7 match: **`RESP3..RESP0`, MSB first (`(3, 2, 1, 0), step=1`)** (`tools/mt6261/check_msdc_r2.py`).
- Card product `SD32G`, CSD v2 capacity **`62,333,952` sectors of `512` bytes**; card reached transfer-ready status through `CMD13`.
- `SD-002` (`configs/mt6261_usb_dev_sd_native_defconfig`, `Image` SHA-256 `8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f`) demonstrated native read-only Linux `/dev/mmcblk0`, partition `mmcblk0p1`, 11 successful `CMD17` reads, identical repeated sector-0 contents, USB enum `12.592 s` after handoff.
- No write/erase support is claimed or enabled (`CONFIG_MMC_MT6261_RO=y`).

## 2. LavEmu model integration

- Added `MsdcController.VERIFIED_A3_R2_ORDER = (3, 2, 1, 0)` and `--msdc-profile verified-a3-r2`.
- Kept `unknown-r2` (`r2_register_order=None`) **fail-closed** as the default.
- Added `condd_reset_asserted=True` option mirroring `SD-001A` (`SDC_STA=0x8003`, `CMDSTA=0`).
- Synthetic CID fixtures only — never embed real card serial numbers or private sector contents.
- Unit regression coverage added in `emulator/tests/test_sdcard.py`.

## Purpose

This document isolates what LavEmu's virtual SD/MSDC model assumes versus what
has been observed on physical Lava A3 hardware, so the Stage 2 emulator agent
and the parallel physical MSDC/SD agent do not talk past each other or merge
conflicting assumptions.

LavEmu does **not** modify the production physical MSDC driver on
`stage2/lavemu`.

## 1. Confirmed physical observations (Stage 1 baseline at `872b8a6`)

From `SD-001` attempts 1–3 (`ram-mt6261-usb-dev-sd-20261226T131348.943679Z`):

- Base address: `0xA0130000`, 32-bit register accesses.
- `CMD0` times out on physical silicon with:
  - `ret=-110`
  - `cmdsta=0x00000000`
  - `sdcsta=0x00008003`
  - `msdcsta=0x00008002`
  - `ps=0x01ff0008`
  - `sdcfg=0x50010200`
  - `cfg=0x0000ff21`
  - `clkacb=0x00000000`
  - `iocon=0x01280000`
  - `pad=0x00022222`
  - `clkcond=0x00000001`
  - `vmc=0x8443`
- Pin/clock readback captured in attempt 3 (`patches/0034`):
  - `mode3=0x11111111`, `mode4=0x11111111`
  - `gate1=0x0000dff3` (bit 3 is `0` — MSDC clock gate appears un-gated)
  - `dir1=0x0003eec0`
  - `pullen1=0x00e01000` (bits `0..4` / GPIO32–36 read back `0` even after writing `0x1f`)
  - `pullsel1=0x00201000` (bits `0..4` / GPIO32–36 read back `0` even after writing `0x1f`)
  - `pupden1=0x000fe6c0`

## 2. Existing synthetic behavior in LavEmu

Files: `emulator/lavemu/sdcard.py`, `emulator/lavemu/storage.py`,
`emulator/lavemu/bus.py` (`MsdcController`).

- `VirtualSdCard` models SD v2 command state transitions (`CMD0`, `CMD8`,
  `CMD55`/`ACMD41` with HCS semantics, `CMD2`, `CMD3`, `CMD7`, `CMD16` 512 B,
  single-block `CMD17`/`CMD24` against a sparse regular file image).
- `MsdcController` accepts 32-bit accesses to `{0x00, 0x14, 0x18, 0x20, 0x24,
  0x28, 0x2c, 0x30, 0x34, 0x38, 0x3c, 0x40, 0x44, 0x80}`.
- Synthetic reset/idle assumption: `0x2c` (`SDC_STA`) defaults to `0x8000`.
- Synthetic `CMDSTA` (`0x40`) read-consumes status bits.
- Synthetic `CMDSTA` bits: `READY=1<<0`, `TIMEOUT=1<<1`, `CRCERR=1<<2`.
- Default profile (`unknown-r2`) **fails closed** on the first `RESP0..3` read
  after `CMD2` (`MSDC0 R2 RESP0..3 ordering is unknown`).
- Opt-in profile (`synthetic-wire-r2`) uses `(0, 1, 2, 3)` word order strictly
  for plumbing tests.
- Data FIFO path (`R1+DATA` transfers from guest Linux) is **not** modeled in
  `MsdcController` yet (raises `MmioFault`).
- Host-side `VirtualSdCard` + `storage.py` support disposable read-only and
  copy-on-write 512-byte sector operations with fault injection.

## 3. Unresolved register semantics & reported source findings (Astra)

Reported source-derived findings from parallel agent **Astra** (`fix/msdc-sd`,
treated as **unverified source findings** until backed by physical logs):

- `MSDC_CFG` bit 5 is reportedly standby for card detection.
- `MSDC_CFG` bit 2 is reportedly `NOCRC`.
- `CMD0` should reportedly assert `CMDRDY` without a card response.
- `GPIO32–36` use dedicated `PUPD` and `R0`/`R1` pull configuration.
- Previous `PULLEN1`/`PULLSEL1` readback values appear consistent with
  documented register masks.
- Parent clock and reset dependencies remain under investigation.

Do **not** promote any of these to `HARDWARE_VERIFIED` or modify
`MsdcController` assumptions until Astra provides physical register logs.

The following remain **unknown** on MT6261 silicon:

1. Exact reason physical `CMD0` leaves `cmdsta=0x00000000` and
   `sdcsta=0x00008003` (`msdcsta=0x00008002`).
2. Why `pullen1` / `pullsel1` bits `0..4` (GPIO32–36) read back `0` after
   explicit writes of `0x1f` (read-only/protected/wrong bank/power domain?).
3. Actual `SDC_RESP0`–`SDC_RESP3` word ordering for 136-bit `R2` responses.
4. Actual `MSDC_STA` (`0x44`), `SDC_STA` (`0x2c`), and `SDC_CMDSTA` (`0x40`)
   reset values, clear semantics (R1C vs. W1C vs. next-command clear), and
   exact bit definitions.
5. `MSDC_PS` (`0x08` / card detect) electrical polarity and debounce behavior.
6. `MSDC_DAT` (`0x18`) / FIFO / DMA burst behavior and IRQ line semantics.

## 4. Model interfaces affected by future physical MSDC changes

- `emulator/lavemu/bus.py`: `MsdcController.REGISTERS`, `READY`/`TIMEOUT`/
  `CRCERR`, `read()` status-clear semantics, `r2_register_order`, and
  `GptClockGate` / `KeypadGpio` / `PmuKeypadLed` board-init registers.
- `emulator/lavemu/kernel_probe.py`: `msdc_profile` selection and
  `virtual_msdc_commands` summary.
- `emulator/lavemu/regression.py`: `MSDC_COMMAND_SEQUENCE` and
  `MSDC_UNKNOWN_R2_ERROR` assertions.
- `emulator/tests/test_sdcard.py`: negative/positive contract tests.
- `docs/emulation/SD_MODEL.md`: update evidence table after physical logs.

## 5. SD-agent integration checklist (do NOT auto-merge)

When the parallel SD agent delivers new physical logs on its branch:

1. Review the exact physical register dump before/after `CMD0` (and `CMD8`/
   `ACMD41`/`CMD2` if reached).
2. Confirm whether `CMD0` fix required new clock, GPIO/pull, power (`VMC`),
   reset, or `MSDC_CFG`/`SDC_CFG` writes.
3. Update `MsdcController` only with **evidence-backed** register rules; keep
   any still-unobserved fields fail-closed.
4. If `CMD2` completes physically and raw `RESP0..3` words are captured, replace
   the fail-closed `unknown-r2` default only when the permutation is verified
   against the physical card CID (keep a regression test for the old assumption
   if ambiguous).
5. Re-run `PYTHONPATH=emulator python3 -m unittest emulator.tests.test_sdcard -v`
   and the `lavemu regression --profile msdc` suite on the reviewed image.
6. Record the physical log path, artifact SHA-256, and evidence classification
   in `docs/emulation/SD_MODEL.md` and `docs/HARDWARE_BRINGUP_LOG.md`.
