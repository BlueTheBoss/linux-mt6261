# MT6261 MSDC0 source audit

See [current hardware findings](MSDC_FINDINGS.md) and [test log](SD_INVESTIGATION.md).
These supersede the historical field names and pending-test statements below.

### Stage 1 archive

Status: **`BLOCKED` at `CMD0`** after three materially distinct evidence-backed
physical attempts (`clock-fast`, `fifo-clear` patch `0026`, and integrated
`gpio-pull+gate-snapshot` patch `0034`). Legacy evidence is tied to
`references/re-mt6261` commit `630d5e3652751ba615e855f7d25c2177e86890c7` and
Lava A3 variant A.

### Attempt 3 — Integrated `SD-001` with `GPIO31–36` pulls & gate/pull snapshot (2026-12-26)

- Config: `configs/mt6261_usb_dev_sd_defconfig`, `Image` `5b8d3e7181e778a18d1be34ce12b4a76d7aec32abeb56a8551e33ecf34e6d611`.
- Result: identical `CMD0 failed ret=-110 cmdsta=00000000 sdcsta=00008003 msdcsta=00008002 ps=01ff0008`.
- New snapshot fields: `gate1=0000dff3` (bit 3 = 0, clock un-gated), `dir1=0003eec0`, `pullen1=00e01000`, `pullsel1=00201000`, `pupden1=000fe6c0`.
- Resolved by the implemented mask 00f01800. `PULLEN1`/`PULLSEL1` bits 0..4 read back `0` even after explicit writes of `0x1f`, and `SDC_CMDSTA` stays `00000000` with `SDC_STA=00008003` / `MSDC_STA=00008002`. See SD-001A for new clock and reset observations.

## Evidence ledger

| Area | Finding | Evidence and limit |
|---|---|---|
| Register map | MSDC0 base `0xA0130000`; registers at offsets 0x00–0x44 and 0x80 are declared 32-bit. | Legacy `firmware/hal/sd.c:11–30`; inherited reverse-engineered comments. Linux accessors must preserve those widths. |
| Clock and power | Legacy enables MSDC clock gate bit 3, sets `CLK_CONDD` bit 0 and VMC LDO bit 0. | `sd.c:501–504`. This sequence is code evidence; no standalone Linux cold-start validation exists. |
| Pins | GPIO31 MCCK, GPIO32 MCCM0, GPIO33–36 MCDA0–3. | `sd.c:505–512`. Pin configuration includes a 5 ms delay. Start in one-bit mode; exact four-bit operation needs validation. |
| Reset and PIO setup | Enables controller, pulses reset and toggles NOCRC (misnamed FIFOCLR); sets IOCON `0x01280000`, PAD_CTL `0x00022222`, block length 512, and clears DMAEN and CLKSRC fields. | `sd.c:514–527`; inherited register values, not a Linux initialization recipe proven on cold hardware. |
| Card power-up | Requests a slow clock, times an SCLKON interval, then issues CMD0, CMD8, CMD55/ACMD41, CMD2, CMD3 and CMD7; CMD16 is skipped for SDHC. | `sd.c:529–575`. Legacy README reports PIO mount/sector reads, but does not provide a trace for every card/board variant. |
| Command layout | Command field uses opcode bits 5:0 and response encoding beginning at bit 7; single-block data and write bits are set separately. | `sd.c:67–114`. Linux MMC command flags require an explicit mapping. |
| PIO read | CMD17 uses sector addressing for SDHC and byte addressing for SDSC; code moves 128 32-bit FIFO words per 512-byte block and handles unaligned destinations. | `sd.c:166–180` onward. Legacy README and `docs/HW_PROBES.md:P6` report reads; no Linux driver validation yet. |
| Timeouts | GPT4 bounds command/data waits; command pre-wait allows 250 ms and response wait 100 ms. | `sd.c:46–52,67–114`; timing uses the legacy GPT4 rate estimate. Reconcile with the Linux timer driver. |
| Completion/error state | Legacy polls controller and data status and includes reset/FIFO cleanup after DMA failures. It records `SDC_STA` bit 15 as permanently set at idle and treats bit 0 as busy. | `sd.c:130–164`; `docs/HW_PROBES.md:P11`. Do not copy the historical `&0x8001` busy check. |
| Interrupt | CIRQ source number 0x1a is named MSDC. | `firmware/hal/mt6261.h:379`. Legacy PIO polls; Linux CIRQ currently services GPT and USB only. No MSDC IRQ delivery evidence is claimed. |
| Card detect | `MSDC_PS` is declared, but reviewed SD code does not establish a card-detect bit or removal behavior. | `sd.c:16`; no safe `get_cd` mapping can be inferred. |
| DMA | Legacy reports aligned DMA reads through channel 2, and channel 1 timed out in a probe. | `sd.c:117–120`, README and probe notes. DMA is out of scope for first Linux support; cache coherency is unresolved. |
| Linux reuse | Linux 3.18.140 contains no MT6261/MSDC host driver in `drivers/mmc/host`. | Prepared upstream source inventory. MMC core and block layers can be reused with a board-specific PIO host. |

## Linux integration plan

Implement an optional MT6261 MMC host driver that registers with the Linux
3.18 MMC core. Keep the known-working USB serial configuration separate from
an SD test configuration. Start with one-bit, 512-byte PIO reads and bounded
polling. Let MMC core perform card identification and block requests; do not
reuse the BareOS FAT parser or write path. Initially reject writes at the
host capability level and test only disposable read-only media.

Before hardware validation, establish correct command/response flag
conversion, R2 register ordering, status clear semantics, timeout sources,
FIFO completion/error handling, clock divider meaning, card presence and
reset/retry behavior. Do not advertise multi-block support unless implemented.
No Linux MMC host driver or hardware-tested SD block path exists. An opt-in
`MT6261_MSDC_R2_DIAG` initcall now performs only the source-derived one-bit
card identification sequence and logs raw RESP0–RESP3 after CMD2. It does not
decode the CID or issue sector commands. The diagnostic image has passed host
compilation and ARM instruction audit, but has not been run on hardware. This
is not MMC core integration. Never format or repartition the owner's card
during bring-up.

The legacy command wait allows for delayed card programming, and its
`SDC_STA` bit-15 value is not a busy indication. An older IOCON brute-force
search was removed because it could stall firmware for seconds. Linux probe
and recovery paths must stay bounded.

## Isolated R2 diagnostic boundary

The diagnostic uses the documented gate/power/pin setup in legacy
`firmware/hal/sd.c:501–533`, SD v2 setup through CMD0, CMD8 and CMD55/ACMD41,
and the stock CMD2 template `0x0502` identified in the pinned stock binary
audit at `docs/reports/re2-artifacts/sddma/cmd_templates.csv`. It polls
command completion with 100 ms and controller-idle with 250 ms deadlines;
ACMD41 has a 100-iteration bound. On success it prints the raw register words
in ascending address order. It makes no claim that ascending register order
matches CID byte order. No FIFO, DMA, interrupt, block transfer, or card data
write path is enabled.

The diagnostic reads only the card's identification response, but it does
change documented controller, pinmux and VMC power state for the diagnostic
boot. Physical operation and actual response values remain pending in
`docs/PENDING_HARDWARE_TESTS.md` as SD-001.

## External MT6261 cross-reference candidate

On 2026-12-25, a public project at
[`ronenkr/ultra700`](https://github.com/ronenkr/ultra700) was found. Its README
describes a bare-metal MT6261-class Ultra 700 demo and claims SD/MSDC probing,
CMD0/CMD8/ACMD41/CMD2/CMD3/CMD9/CMD7/CMD17, R2/R6 parsing, and block reads.
This is a `CROSS_REFERENCE` lead only: the visible README does not establish
that its board is the Lava A3 variant A, provide raw CMD2 register values, or
prove the R2 word mapping independently. Its source has not been audited in
this workspace, and the repository page does not expose an explicit project
license; no source or binary has been copied. The README also lists an
MT6261D datasheet, whose redistribution terms need separate review.

Next source-only step, when repository contents can be inspected through an
approved path: record the upstream commit, license, exact `RESP0..3` reads,
byte/word assembly, command-completion snapshot order, and whether it was
tested on the same silicon/board. Compare those details against the pinned
legacy source and our saved `SD-001` plan. Do not change the Linux R2 decoder
or LavEmu's fail-closed default from the README claim alone.

The first corrected candidate still differed from legacy `sd_init()` in its
reset and clock settling intervals: it held MSDC reset for 100 µs rather than
the source's 1 ms and did not wait 2 ms after the divider update. The latest
isolated candidate matches those two source-documented intervals and keeps
the `SDC_CFG` bit-16 divider-apply toggle. Its Image is 977,504 bytes,
SHA-256 `fc96d1958857f7e4684d3eb9803c5e1ff46c572b586fd609947e1edd79aa97ed`;
the package is 977,520 bytes, SHA-256
`a001be3b087cf1e03fa1536e5287e2d8189d3f72ea091b973863f659a6ebe33f`.
`tools/mt6261/audit.py` passed. No hardware retry has been made, so these
changes are not evidence that CMD0 will succeed.

## CMD0 status handling and cross-reference

The public 2015 MT2503A datasheet lists the same MSDC0 base `0xA0130000` and
states that writing `SDC_CMD` starts a command transaction; its GO_IDLE_STATE
path clocks the bus before sending CMD0. It also describes `SDC_CMDSTA` as
read-to-clear. This is `CROSS_REFERENCE` evidence only: MT2503A is not the
MT6261, and these semantics have not been independently confirmed for this
Lava A3. Source: [MT2503A SoC Processor Datasheet, §3.16.3, pp. 416–419]
(https://fccid.io/m/9bb47e464fb822c99a7f8f9ec79954edc9960e7246644098c55856d1694f4b3c.pdf#page=417).

The reference is consistent with the legacy driver writing a zero-valued
CMD0 word and polling command status; it does not justify adding a separate
GO bit. The current isolated diagnostic preserves the first `SDC_CMDSTA`
sample and, on CMD0 failure, records bounded read-only snapshots of controller
busy state, pin status, clock/configuration, pad configuration, clock
gate/source, VMC and the two SD pinmux words. This improves fault isolation
without changing the controller setup or issuing any card data command.

The updated candidate is built from
`configs/mt6261_usb_serial_msdc_r2_clock_fast_defconfig`. Its Image is
985,696 bytes (SHA-256
`1372ccb37188a9d26141fdf424364d8c19944230c9adf28f74347ced1e2c12d5`); the
staging package is 985,712 bytes (SHA-256
`4870ab5aa88a7eee92dd628ffb419c584ca291b5aeb9cfaeb140209a49545611`). The
ARM/layout audit passed and the diagnostic initcall is present in the linked
image. This candidate has not been run on physical hardware.

## Related MediaTek R2 ordering references (cross-reference only)

An external source review found two MediaTek Linux controller implementations
that read an R2 response into the MMC core response array in descending
register order: `SDC_RESP3`, `SDC_RESP2`, `SDC_RESP1`, then `SDC_RESP0`.
The Android MediaTek 3.18 tree does this in its MT8173 dump driver, and the
MT6582 driver does the same in `msdc_command_resp()`. A public MT7628 datasheet
describes that controller's 32-bit R2 register composition as `RESP0` = bits
31–0 through `RESP3` = bits 127–96.

Evidence classification: `CROSS_REFERENCE`. These are related MediaTek
implementations, not MT6261 evidence. The MT7628 register offsets differ from
the offsets in the pinned MT6261 legacy header, and no source establishes
identical silicon behavior. This supports a plausible normalized Linux-array
ordering candidate only; it does not establish how the Lava A3's physical
`RESP0..RESP3` registers read, their reset/side-effect behavior, or the
correct CID assembly for this variant. Keep the current LavEmu default
fail-closed and retain raw-word capture as the physical SD-001 objective.

References:

- [Android MediaTek Linux 3.18 MT8173 diagnostic driver, `RESP_R2` case](https://android.googlesource.com/kernel/mediatek/+/android-mtk-3.18/drivers/mmc/host/mediatek/mt8173/mt_dump.c#750)
- [Android MediaTek MT6582 driver, `msdc_command_resp()`](https://android.googlesource.com/kernel/mediatek/+/58a89abc8fc05796b12fd8829dac415c9e3f01e2/drivers/misc/mediatek/mmc-host/mt6582/sd.c#3502)
- [MT7628 datasheet, MSDC SDC_RESP3 field description](https://widora.cn/_media/zh/mt7628_datasheet_full.pdf#page=301)
