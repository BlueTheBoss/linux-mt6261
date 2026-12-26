# MT6261 MSDC0 hardware findings

**SD-001 verified on Lava A3.** Under RAM boot, bypassing the stock
CONDD override allowed reset to self-clear and CMD0 to complete. SD-001C
then identified and selected an SDHC card. SD-002 verified Linux read-only
mmcblk0 and repeated sector reads. See the [investigation log](SD_INVESTIGATION.md)
for per-image hashes, actual register samples and private evidence locations.

## Provenance and confidence

- **HW** means recorded A3 Linux output. Register meanings below are separately
  sourced. No physical scope trace or clock measurement exists.
- **Manual** means [MT6261D v0.4, §3.16, printed pp. 442–459 and GPIO tables](https://github.com/ronenkr/ultra700/blob/b9b5bd3a167fd4dad622eedc7520e21b66bbf16e/MT6261D%20Data%20Sheet_v0.4.pdf)
  (PDF SHA-256 `db0a10703c06580821f74788aff925c70100fa783303bca54776d22084948266`).
  High confidence for documented fields. Exact correspondence to this
  6261:8000 stepping requires measurement. The related
  [MT2503A, §3.16](https://fccid.io/m/9bb47e464fb822c99a7f8f9ec79954edc9960e7246644098c55856d1694f4b3c.pdf)
  agrees on standby and command status. Neither source verifies this board.
- **Stock** means independently disassembled Thumb in local `dump.bin` at
  VA 0x10000000 + offset, SHA-256
  `104b56708d6a5706304b5d0ec796b6853650c877a052a9568287847d1e589c7e`.
  Accesses and constants have high confidence. Runtime branches, indirect
  calls and hardware effects remain unobserved. No stock content is included.
- **Legacy** paths below are relative to `references/re-mt6261/firmware`
  at `630d5e3652751ba615e855f7d25c2177e86890c7`. Reports of working I/O
  belong to that firmware. Linux line numbers refer to prepared
  `arch/arm/mach-mt6261/msdc_r2_diag.c` through 0034 unless marked 0035.

## Command path in execution order

All controller offsets below are aligned **32-bit** accesses from 0xA0130000.
Legacy uses volatile REG32 (hal/mt6261.h:8, hal/sd.c:11–30), Linux uses
readl/writel. Stock LDR/STR confirm word transfers. Byte stores to stock
RAM context after reads do not imply byte-wide MMIO.

| Step | Legacy hal/sd.c:68–115,538–546 | Linux 44–76,171 onward | Stock Thumb |
|---|---|---|---|
| Idle | GPT4, poll +2c bit 0 up to 250 ms, recheck | ktime, same mask and nominal limit, -EBUSY before launch | 10037ffa bit 0 with timer/context checks. STOP template 438c instead tests bit 1 at 1003801e |
| Consume stale events | R +40, +44 | R +40, +44 | 10038060–70 R +08, +40, +44, +24. Copies low status bytes to context |
| Argument | W +28 = 0 | W +28 = 0 | 100126ac–b2 passes two zeroes to 10037fbc. STR at 10038088 |
| Launch | W +24 = opcode OR response type shifted 7, plus data fields when needed. CMD0 = 0 | W +24 = literal template 0 | 1003808a–90 ORs template with runtime word at f00c1f70 then STR +24. Final stock bus value unknown |
| Wait | GPT4, R +40 until low three bits nonzero or 100 ms | ktime deadline after W, R +40 until same mask or 100 ms | 10038092 calls 10012718. LDR at 10012748 tests low 16 bits for nonzero with timer/context exits, then reads +08 at 10012780 |
| Classify | Bit 1 or empty mask fails, bit 2 fails except R3. No mandatory ready for CRC-only R3 | Bit 1 or missing bit 0 returns -110 before CRC check. 0035 reports non-R3 CRC first after hardware timeout, still requires ready | 10012786–da tests bits 1, 2, 0 in order, returning 1, 9, or context-dependent c7/0. 10037f84 reads RESP0 for callers needing a card-status check |
| Next | 1 ms after success then CMD8 | R2 diagnostic proceeds directly to CMD8. SD-001A always stops | 1000ea92 calls CMD0 wrapper then branches on return |

Manual pp. 453–458 gives a distinct answer to the completion question.
Writing CMD launches it. Bits 9:7 encode response type, including zero
for CMD0. There is no independent GO bit. The controller supplies 128
pre-command clocks for GO_IDLE_STATE. **CMDRDY bit 0 applies to no-response
commands too**. Bit 1 indicates a hardware response timeout and bit 2 a
response CRC error. No other protocol error is defined here. Check each
response's own protocol fields separately. CMDSTA and DATSTA hold events
until read, with no W1C acknowledgement. A fast completion before the first
poll should survive unless another consumer reads it or state resets.
No competing reader was identified. The old log saved the terminating
sample, not necessarily the first read. Zero at deadline means software
expiry without a recognized event. It cannot establish absence of wire traffic.

The alleged line 125 mismatch does not identify a status check in the
0034 source. It declares the guard for the bit-2 pulse. The real mismatch
at lines 69–74 maps CRC-only 4 to -110. It cannot explain a sampled zero.
0035:52–84 retains both the first and decisive samples without a second
acknowledgement and reports CRC-only CMD0 as -EILSEQ.

## GPIO and pad ownership

Stock 1000e0fe–1000e11e calls MODE, DIR, PULLSEL, PULLEN, DINV, DOUT,
PUPD, R0, R1 in that order. In particular 10010268, 1001020c, 100102fa,
100102ca and 1001032a store words from the table at 10083c14 with a 16-byte
bank stride. 10010356 and 1001037e store zero words in both resistor banks.
DINV at 1001023a uses STRH, unlike the legacy LCD word stores. This is
outside the SD changes. Legacy hal/lcd.c:104–144 and Linux 0027 write the
direction/output/pull table before MODE. Neither the stock constants nor
a full-word write imply every bit exists.

- GPIO base A0020000. DIR +000, PULLEN +100, PULLSEL +500, PUPD +a00,
  R0 +b00 and R1 +b20 use bank offset 0x10 × (pin >> 5), bit pin & 31.
  Read value at +0, bitwise SET/CLR at +4/+8 where defined. Stock uses
  value stores for these table entries. Legacy macros are at hal/mt6261.h:65–78.
- MODE +c00 has eight slots per word, four-bit spacing, three documented
  mode bits. GPIO31 MCCK uses +c30 slot 7, GPIO32 MCCM0 and GPIO33–36
  MCDA0–3 use +c40 slots 0–4. Mode 1 selects SD. The other MODE3 nibbles
  differ between isolated and integrated runs.
- Manual A0020110 and A0020510 list only pins 43,44,52–55. Mask
  **00f01800** predicts both readbacks exactly. 00e0113f AND mask =
  00e01000 and 0020113f AND mask = 00201000. No evidence of a failed
  write to a supported pull bit. Aliases do not add fields.
- GPIO31–36 use the GPIO PUPD/R1/R0 mechanism (manual pp. 241–263,
  MCCK group table). PUPD selects polarity. With both resistor bits zero
  the resistors are disabled for either polarity. The name PUPDEN in old
  code is misleading. Stock and LCD setup request both zero. No live R0/R1
  measurement or proof of external pull wiring. MSDC PAD_CTL is separate.
  0035 leaves board policy intact and retains the SD mode selection.

## Clock, reset and initialization dependencies

1. BootROM RAM handoff and stock BL1 boot may inherit different clock
   state. Stock 10001cf0–1d90 programs PLLs, including a **16-bit**
   MPLL_CON0 (A0170100) write at 10001d26 and bit 0 RMW at 10001d30–34.
   CLK_CONDA/C are words at A0010100/108. Legacy boot/start.S sets stacks,
   watchdog and runtime state. main.c:3682–3745 sets analog PMU clock,
   RTC/power hold, build-dependent PMU setup, gates, GPT4, USB and LCD.
   hal/lcd.c:228–231 selects SIF timing using CONDC bit 9. This is a
   proxy for clock selection, not a lock indicator. The pinned hardware
   notes lines 176,189–194 describe historical clock code absent from
   current main.c. Do not assume a stock clock setup on RAM entry.
2. Legacy main.c:3778–3808 runs keypad, battery and services on the full
   path. services/ui_shell.c:11530–11539 calls sd_init after power policy.
   The diagnostic command at main.c:3527 is another entry. SD ensures
   PSRAM mapping for its own buffers (hal/sd.c:494–499). Linux already
   runs from remapped PSRAM and uses a late initcall. No evidence that LCD
   or any application itself is an SD prerequisite.
3. Legacy hal/sd.c:501–512 and Linux through 0035 write 8 to A0010324, OR bit 0 at
   A001010c and OR bit 0 using **16-bit** VMC A07001c0 before mode and
   5 ms settling. Stock gate helper 1003c918, called with zero at
   1000e26c, writes 8 to CLR at 1003c946. The opposite branch reads
   MSDC_INT then writes 8 to SET A0010314. Stock PMU 1000f820–28 uses
   LDRH/STRH, without proving voltage or slot supply. Stock 1000e9d8,
   1000ea14 call 1003c794 with 0 then 1 around a timed loop. Its indirect
   service effect remains unresolved. No voltage or power trial is justified.
4. Legacy hal/sd.c:514–533 separates enable and reset. Linux combines
   them, holds 1 ms then clears reset. Stock 1000ea3a calls 10037408,
   tests bit 1 before setting and polls it with a timed software clear.
   Reset is synchronous. A clear bit after a software write alone is weak
   evidence of completion. **CFG[2] is NOCRC**. 0026 pulsed this field,
   despite the legacy FIFOCLR name. Manual p. 445 places FIFOCLR at
   **MSDC_STA[14]**. 0035 drops the pulse and adds no FIFO write.
5. Stock 1000ea3e calls 1000e2f4 (IOCON low byte from another routine,
   bits 19/21 and field 25:24, PAD word 00022222 at 1000e330). Linux and
   legacy use fixed 01280000 and 00022222. Stock 1001063c clears +80
   bit 7, sets DTOC 50, ORs CONDD bit 0 at 10010656–5e, clears CFG[4:3],
   then seeds 17ffc and passes **target** f0 to 10011ee0. With division
   as inferred in legacy SD_RESEARCH §2, ceil(98300/240)=410 then
   ceil(410/4)=103. The target is not a literal divider. SIEN (+20 bit 16)
   is disabled around the divider write then enabled. Stock clears MDLEN
   at 1000ea46–50 and +80 bit 6 via 100106b6. Linux preserves +20 bits
   23:16, observed MDLEN=0, uses divider ff and 512 bytes. Both pulse
   CFG[7] SCLKON (stock 1000ea5a–90). No measured pulse count.
6. Manual pp. 442–444 gives CFG reset 04000020. Bit **5 STDBY** is a
   persistent RW field supporting detection during power-down. Both legacy
   and Linux preserve it, as does stock's mask at 10010666. No reason to
   change it. CFG[4:3] is CLKSRC, **INTEN is bit 16**, DMAEN bit 17.
   Zero FIFO threshold is documented invalid for DMA, not proven to mean
   one word. Observed ff21 has DMA and IRQ off. Gate bit 3 clear does
   not measure parent clock. Manual CLKSRC=00 depends on the phone clock
   profile and CONDA[15]. The precise CONDD override and polarity remain
   open. A and B both read MPLL_CON0=2800, CONDC=9010 and gate1=dff3.
   Only A forced CONDD bit 0. Its reset sample 04000023 and zero CMDSTA
   changed to 04000021 and CMDRDY on B, with the same delays and ff21.
   Avoid the override on this RAM path. B/C leave the word untouched.
   The native host requires inherited bit 0 clear. Neither enables MPLL.
7. Legacy hal/sd.c:548–592 attempts CMD8, CMD55/ACMD41 with HCS for v2,
   records OCR ready/CCS, sends CMD2 (0102), CMD3 (0083), CMD7, CMD16
   for SDSC and tries speed changes. Linux's 0034 R2 path stops on a
   failed CMD8/echo byte, uses 40300000, then CMD2 (0502 with IDRT).
   Stock 100109f4 uses 0502 and the legacy template inventory lists 0303
   for R6. 0037 adds RCA, CSD, CMD7 and CMD13 checking on the inherited path.
8. Legacy hal/sd.c:166–213 uses sector addresses for SDHC, byte offsets
   for SDSC, CMD17 and 128 FIFO words under guards. 0038 uses
   Linux's address conversion (drivers/mmc/card/block.c, mmc_blk_rw_rq_prep),
   checks ready TRAN via CMD13 and uses CMD16 for byte-addressed cards.
   For single-block CMD17 (0891) set +20[11:0] to 512, drain +10 on
   !STA[1], accumulate read-clear DATSTA and require BLKDONE, no error,
   FIFO empty and SDC_STA[0] clear before copying. Timeout 500 ms for PIO.
   SCR, SD status and function query use 8/64-byte transfers. Disable
   further I/O on transfer failure until fresh RAM boot. No DMA or hotplug.

## Physical PIO result

SD-002 read through Linux mmcblk0 on the SD32G card. Eleven successful
CMD17 completions include three explicit reads. For each, the only
successful path through msdc_host.c:80–109,134–214 consumed 128 words,
observed BLKDONE, found no reported data timeout or CRC error and waited
for idle. These are inferences from executed code, without a bus trace.
Different CRC32 values on first and last sector and successful partition
recognition support the data path. No claim of bit-perfect independent
media verification, direct event timing, interrupt delivery or write support.

## Response, interrupt and model handoff

Stock 10010a04–12 copies +30 through +3c in ascending order. Decoder
10012134 reads buffer byte 15 first, then 14 and 13, consistent with MID
in RESP3[31:24]. Manual pp. 456–457 assigns RESP0 the low 32 bits,
RESP3 the high 32, and short responses bits 39:8 in RESP0. The SD-001C
physical CID and CSD independently support this placement. Both CRC7/end
bits pass together only in RESP3..0 order (MSB first per word). Linux
therefore uses +3c,+38,+34,+30 as resp[0..3], without a byte shift.
CSD v2 C_SIZE edc8 yields 62,333,952 sectors. No independent reader
comparison. C argument evaluation order does not guarantee the old
printk reads in display order.

The [Ultra700 reference](https://github.com/ronenkr/ultra700/blob/b9b5bd3a167fd4dad622eedc7520e21b66bbf16e/src/Application/Drivers/sd_minimal.c#L117-L187)
is cross-board evidence only. Its idle snapshot around line 125 is distinct
from its send loop at 154–164. It prints RESP3 first and uses RESP2/1 for
C_SIZE near line 303. Its [PLL header](https://github.com/ronenkr/ultra700/blob/b9b5bd3a167fd4dad622eedc7520e21b66bbf16e/src/Lib/MT6261/Drivers/pll.h#L63-L65)
names CONDD bits 0 and 4 as separate 26 MHz selectors. Its driver touches
bit 4 and assumes a shared root. Do not transpose that board's settings.
No root license found and no implementation copied.

For LavEmu review only, model aligned MMIO, implemented pull masks,
separate clock/reset state, SIEN and launch on zero. Preserve a stuck
backend profile independently of card absence. Model latched read-clear
CMDSTA, DATSTA (block done 0, timeout 1, CRC 9:2), and separate read-clear
INT (+08, command/data sources 2/3 subject to enables and masks). IRQ 26
is a legacy assignment without Linux delivery evidence. Keep card
detection unknown. For the A3 profile use the measured R2 mapping and
separate RCA, selection and TRANSFER state. Support 8/64/512-byte reads
with independent FIFO drain and BLKDONE timing. Model FIFO +10 and STA count 7:4, empty 1,
full 0 separately from NOCRC. Manual p. 445 contradicts itself on STA[15]
polarity. Keep that bit raw. No Stage 2 code changes.
