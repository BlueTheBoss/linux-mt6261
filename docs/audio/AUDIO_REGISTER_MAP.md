# MT6261 Audio Register Provenance Map

Scope: static mapping from the read-only pinned `re-mt6261` source at commit
`630d5e3652751ba615e855f7d25c2177e86890c7` plus inherited probe notes. This is
not a silicon manual. Register-width claims below mean the access width used by
that source, not an independently verified bus/register specification.

Evidence labels:

- **SOURCE_SUPPORTED** — address/width/operation appears in checked-in source.
- **HARDWARE_PENDING** — a legacy probe note reports readback or behavior; raw log is
  not included in this deliverable and the result was not reproduced here.
- **HYPOTHESIS** — interpretation inferred from call sites or comments.
- **UNKNOWN** — insufficient evidence for a safe definition.
- **BLOCKED** — requires board measurement or non-public/uncopied evidence.

## Register groups

| Block / address | Width in source | Access/field evidence | Status and provenance |
|---|---:|---|---|
| Audio clock gate words `0x82C00020`, `0x82C00028`, `0x82C00038` | 16-bit | Legacy `audio_init` writes CLR aliases with masks `0x8342`, `0x0320`, `0x0320`; labels them AFE/VAFE/APC gates. | **SOURCE_SUPPORTED** addresses/access width and literal writes: `firmware/hal/audio.c:8-11,50-58`. **HYPOTHESIS** gate names/mask-to-clock mapping: `docs/reports/AUDIO_RESEARCH.md:52-60,147-154` warns old one-shot values came from fernly and are unverified on this base. Do not reuse as authoritative clock programming. |
| Clock-mode/TDMA words `0x83000018`, `0x83000028`, `0x83000098` | 32-bit | Mode table supplies masked words (`w0/w1 & 0x100D`); programmed alongside AFE gate words. `0x83000098` is an extra mode-3 write. | **SOURCE_SUPPORTED**: `firmware/hal/audio_pcm.c:330-363`. Field names and clock identities beyond source labels: **UNKNOWN**. |
| Clock-mode words `0x82C00010`, `0x82C00018`, `0x82C00020`, `0x82C00028` | 16-bit | Mode-specific masks (`0x0002`, `0x0220`) and route helper writes bit `0x0100` to `+0x28`. | **SOURCE_SUPPORTED**: `audio_pcm.c:344-361,378`; historical reverse engineering says `+0x20` is SET/CLR-style: `docs/reports/AUDIO_RESEARCH.md:57,147-154`. Exact bits/gates: **UNKNOWN**. |
| AFE gate `0x82CE0000` | 16-bit | Clock mode writes 1 or 0 after mode transition; source uses a delay before enabling. | **SOURCE_SUPPORTED** access: `audio_pcm.c:357-362`; interpretation as AFE gate is source-backed but no field map. Do not conflate with register block at `0x82CD0000`. |
| AFE control base `0x82CD0000`: `+0x00`, `+0x04`, `+0x08`, `+0x0C`, `+0x10`, `+0x18`, `+0x1C`, `+0x20`, `+0x24` | 16-bit | `audio.c` defines names for `+0,+4,+8,+C,+10,+24` but explicitly says several are unverified at this base and removes their writes. PCM route/init code reads/writes `+0,+C,+18,+1C,+20,+24`; route also uses `+0x210/+0x214`. | **SOURCE_SUPPORTED** access/offsets: `audio.c:13-23,81-84,227-237`; `audio_pcm.c:365-390,514-519,558-568`. Named register meanings and most fields: **UNKNOWN**. `AUDIO_RESEARCH.md:43-46,57-59` distinguishes `0x82CD0000` route registers from `0x82CE0000` gate; this corrects earlier address ambiguity but remains reverse-engineered, not a public spec. |
| AFE route extension `0x82CD0210`, `0x82CD0214` | 16-bit | Enable route writes `0x0060` and mode-dependent low nibble; disable clears selected bits. | **SOURCE_SUPPORTED** operations: `audio_pcm.c:378-390`. Pin/output meaning: **UNKNOWN**. |
| PMU speaker amp `0xA0700D00` (`CON0 +0x00`, `CON3 +0x0C`, `CON6 +0x18`, `CON7 +0x1C`) | 16-bit | `CON0 bit0` enable; `CON0[5:4]` 2-bit volume; `CON3` masked programming; `CON6` masked programming; `CON7 bit8` bias/power-good per comments. Power-up sequence turns CON0 on, waits, programs analog regs, then volume. | **SOURCE_SUPPORTED** access and field comments/operations: `audio.c:25-35,65-79,107-118`. Values/semantics are inherited reverse engineering; analog characterization is **UNKNOWN**. `AUDIO_RESEARCH.md:54-60,77-100` corroborates register roles. |
| Board PA GPIO 2 | GPIO controller, register definitions in `mt6261.h` | GPIO2 mode/direction/output used for external PA enable; beep toggles PMU speaker enable at the requested tone rate. | **SOURCE_SUPPORTED**: `audio.c:60-63,127-157`; pin identification comment `mt6261.h:130`. Whether GPIO2 is required by this board and safe state at boot: **HYPOTHESIS**; stock call-site review says no corresponding stock action (`AUDIO_RESEARCH.md:47-48`). |
| PMIC/analog audio area `0xA0720080`, `+0x9C`, `+0xA0`, `+0xA4`, `+0xA8`, `+0xAC`, `+0xB8`, `+0xBC` | 16-bit | Route-on sequence powers/configures these words, sets a speaker-mode-dependent field, then route-off clears selected fields. | **SOURCE_SUPPORTED** exact offsets/accesses: `audio_pcm.c:365-390`. Block identity and per-bit meanings: **UNKNOWN**. Do not label as headphone/earpiece without additional evidence. |
| AFE sample-rate selector `0x82CD0024[9:6]` | 16-bit | Helper selects a 4-bit index (`idx`) and updates bits 9:6. | **SOURCE_SUPPORTED**: `audio_pcm.c:419-422`. Meaning of selector codes/rates: **UNKNOWN** without table/call evidence. |
| DSP program-memory aperture `0x82000000` | 32-bit writes in PM24 helper | `bank << 16`, `off_words << 2`; emits 24-bit big-endian payloads in 32-bit stores. Comments state AP cannot read back PM. | **SOURCE_SUPPORTED** helper/address arithmetic: `audio_pcm.h:12-14`, `audio_pcm.c:664-680`. **HARDWARE_PENDING** readback returns zero despite writes: `docs/HW_PROBES.md:208-210,528-530`; bus semantics and readable status are **UNKNOWN**. No payload data reproduced here. |
| DSP data/shared-memory aperture `0x82100000` (also DM3/table destination `0x82130190`, `0x82130234`, `0x82130284`) | 16-bit | DM helper writes 16-bit words; table initializer writes to fixed addresses. | **SOURCE_SUPPORTED**: `audio_pcm.h:12-14`, `audio_pcm.c:181-199,683-700`. DSP address-space mapping and ownership beyond named data/table usage: **UNKNOWN**. |
| DSP DPRAM `0x82200000` | 16-bit | Helper uses 16 banks of 64-KiB byte stride and word offsets; DSP RAM includes code/data/mailbox regions. `audio_pcm.c` accesses it as AP-visible shared memory. | **SOURCE_SUPPORTED**: `audio_pcm.c:16-40,55-71`; constants `audio_pcm.h:12-19`. Bank aperture size/alias details are source assumptions. **HARDWARE_PENDING** bank-0 read scan and static samples are in `HW_PROBES.md:214-220`. |
| PCM ring descriptor `0x82207E6C`, `+0x02`, `+0x04`; cursor `0x82207E10`; PCM control `0x82207E0C` | 16-bit | Descriptor fields are offset, frame length, bank; comments apply `&0x3fff` / `&0xf`. Control enum: IDLE 0, INIT 1, READY 2, START 4, RUNNING 8, ABORT `0x40`. Cursor read/reset used by start flow. | **SOURCE_SUPPORTED**: `audio_pcm.h:15-25`; protocol: `audio_pcm.c:775-811`. **HARDWARE_PENDING** INIT remains 1 and geometry/cursor remain zero in inherited hardware notes (`HW_PROBES.md:338-349,460-471`). Treat enum/protocol as a software transcription, not proven functional behavior on this board. |
| DSP status/mailbox words `0x82207C58`, `0x82207C5A`, `0x82207DCA`; boot flag/control/status `0x82207CF4`, `0x82207E76`, `0x82207E78` | 16-bit | Probe reads status values; boot handshake writes control and waits for `0x8888` flag. | **SOURCE_SUPPORTED**: `audio_pcm.h:26-31`, `audio_pcm.c:703-773`. Exact mailbox bitfields are **UNKNOWN**. Boot ACK is **HARDWARE_PENDING** in `HW_PROBES.md:198-202,220-221`. |
| DSP rate/control words `0x82207E50`, playback config `0x82207DF0..F8`, frame count `0x82207E7E`, flags `0x82207E7A`, `0x82207B14`, `0x82207CC8` | 16-bit | Playback helper sets rate divider, selected fields, frame size, and FLEXI bits; teardown clears bits. | **SOURCE_SUPPORTED** accesses: `audio_pcm.h:32-33,35-40`, `audio_pcm.c:412-457`. Field identity except source comments: **UNKNOWN**. No claim that these settings make the DSP process PCM. |
| DSP reset/boot-control `0x82CC0100`, `0x82CC0000..0x1C`, `0x82C00040`, `0x83030000`, `0x83030008` | 16-bit | Cold boot sequence reads/writes the clock word, writes reset/control sequence, clears a word and populates two patch slots; boot handshake toggles TDMA control. | **SOURCE_SUPPORTED** sequence: `audio_pcm.c:220-243,703-758`; `DSP_TDMA_CTRL_H` definition `audio_pcm.h:33`. Exact reset fields and whether these are a complete reset: **UNKNOWN**. These are high-risk init writes and must not be copied into a new driver without confirming board ownership/order. |
| DSP2CPU IRQ code `0x1F` | CIRQ source number | Legacy CIRQ header names `IRQ_DSP2CPU_CODE`; generic IRQ path reads encoded CIRQ status and EOI. | **SOURCE_SUPPORTED** identifier: `mt6261.h:300-348,384`; generic controller dispatch/EOI `irq.c:98-149`. No DSP IRQ handler is registered in this audio source and no PCM IRQ route/ack protocol was found. **UNKNOWN** whether audio requires IRQ vs polling. |
| DSP-to-MCU pending/status `0x82CA0010` | 16-bit per inherited note | Reported post-probe value 0. | **HARDWARE_PENDING** only: `docs/HW_PROBES.md:523-527`. Field semantics and interrupt relationship are **UNKNOWN**. |
| Internal FM controller (FSPI) `0xA0260000`: `+0,+4,+8,+0xC,+0x14,+0x30,+0x48` | 16-bit | Command, target register, write value, read value, helper/control and reset words; writes are bounded by a command-clear poll. | **SOURCE_SUPPORTED**: `firmware/hal/fm.c:20-27,47-90`. Internal FM label and reset order are in comments `fm.c:6-18`; reg-field meanings require separate FM decode. FM audio output route is **UNKNOWN**. |
| FM receiver register index space | 16-bit serial transactions via FSPI | Code programs an init table, tune stream, and reads RSSI-related values; it powers VCAMA and opens/closes FSPI gate. | **SOURCE_SUPPORTED**: `fm.c:101-122,157-188,192-240`; **HARDWARE_PENDING** chip/tuning/RSSI activity is summarized in `HW_PROBES.md:350-379`. No proof of FM-to-speaker/headphone analog route or usable decoded PCM stream. |
| Audio DMA/FIFO registers | — | No dedicated audio DMA programming or memory-mapped audio FIFO was found in reviewed source. PCM path instead writes DSP ring words in shared DPRAM. | **UNKNOWN** whether a hardware FIFO/DMA exists but is unused. Do not infer “no hardware DMA” from code search alone. |

## Unresolved register conflicts / cautions

1. The old speaker-only `audio.c` comments say AFE named offsets are unverified and that its digital writes were removed (`audio.c:13-23,81-84`). The later PCM implementation programs AFE routing/clock fields at `0x82CD0000` and neighbors (`audio_pcm.c:365-390,514-519`). This appears to be a later reverse-engineering update; the historical hardware notes show PCM still fails. The map therefore lists access as source-supported, but field names and functional routing remain uncertain.
2. `AUDIO_RESEARCH.md:43-46` resolves two nearby blocks (`0x82CD0000` route register block vs `0x82CE0000` gate) but does not provide a public silicon-level field specification.
3. One-shot gate masks in `audio.c` cite fernly and are explicitly cautioned as unverified by `AUDIO_RESEARCH.md:147-154`. Prefer neither those writes nor an assumed clock order as a new Linux driver's binding until validated against stock source/probe trace.
4. Legacy reports claim the DSP boot ROM acknowledges island boot, while PCM task startup never advances. Treat ROM boot ACK and PCM execution as different milestones.

## Provenance and licensing boundary

The pinned source tree has commit ID above. This report contains register addresses, access widths, high-level field descriptions, and source line references only; it does not reproduce firmware arrays, extracted proprietary payloads, ROM/DSP instruction data, or stock binary material. A web search located an MT6261D technical brief mirror, but the document itself is marked MediaTek confidential/proprietary, so it was not used as a distributable source or quoted. No vendor register manual with a permissive public license was found during this pass.

## Stock interrupt and startup refinements

**SOURCE_SUPPORTED** by the hash-pinned ARM images. Sites are virtual
addresses in hex, with the generic CIRQ labels from pinned mt6261.h:300–348.
These are observed accesses in code. Field meaning, permitted physical
access and live mapping remain separate questions.

| Location | Access | Evidence and limit |
|---|---|---|
| A0060080/84 | 32-bit write | 100409AC–D8 selects a bit for mapped logical 26 with argument zero from F027015C. Actual mapped source UNKNOWN |
| A0060020/24, A0060040/44 | 32-bit write | Mask at 1003FE74–86, unmask at 10040A66–78 using translated ID. No confirmation of legacy source 31 |
| A00601A0, A00601A8 | 32-bit read, write | 100C269C checks bit 8, returns low byte if active. 100C2672 → 100C29C4 → 1000C978 writes controller EOI after dispatch |
| 82CA0010 | 16-bit read | F027D4B0 samples status. Bits 4/5/6 gate three input lanes in this handler. Read side effects UNKNOWN |
| 82CA0060/64/68 | 16-bit reads | F027D504/518/526, nonzero IDs, first lane excludes 8888. Reads precede bit tests. No lane uniquely assigned to PCM |
| 82CA007C | 16-bit write | 1001A16E writes 1 before event decode. Peripheral ACK semantics UNKNOWN |
| 82207410 | 16-bit writes | 10028DA0 and F030A3B0, conditional pre/post control, field role UNKNOWN |
| 82207E7A, 82207CC8 | 16-bit writes | F02D1340 clears common, F03038B2 ORs 5 into FLEXI before selector 24. F03052FC ORs 8 into common on a separate path |
| 82207CE0, 82207E84 | 16-bit writes | F0306FEC clears bit 0, F03037BE clears a halfword before callback service. No asserted ACK meaning |
| 82207E0C/0E/10 | 16-bit reads and writes | F03038CE requests INIT, F030363C–5A consumes READY and saves W/R, then clears them and requests START |
| F008CF54, F008CFEC | ARM RAM byte lookup and 12-byte records | 10040A04–14 maps logical ID to source, stores handler and name. Table initializer UNKNOWN |
| F006149C, F00614B0, F00614BC, F00614D0 | ARM RAM 32/16/32/16-bit | 1005B6FC, 1001B5E4 and 10013774, five functions, IDs, arguments and a pending mask |
| F00AC794, F00AC788–8D, F008E4B4 | ARM RAM byte, three halfwords, halfword | F03038BE reads mode, F0303644–50 saves geometry, F02B6BB2 sets service bit 20 hex. None is PCM CTRL |

See [dispatch graph](DSP_INITIALIZATION.md) for sequencing. No new MMIO
behavior has been enabled in the standard emulator or Linux platform.
