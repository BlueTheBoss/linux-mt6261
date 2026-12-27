# Stock audio and DSP static audit

Scope: static analysis and metadata only. The primary 4 MiB dump was opened read-only by the Capstone metadata analyzer. No image bytes, strings, or firmware payloads are reproduced here. No USB/device operation or mic/analog test was performed. The public reference tree was pinned at `630d5e3652751ba615e855f7d25c2177e86890c7`.

Evidence labels: **SOURCE_SUPPORTED** = backed by checked-in source/report or recorded device log; **HYPOTHESIS** = plausible but not established; **UNKNOWN** = corpus/search or mapping limitation; **BLOCKED** = requires unavailable evidence or an explicitly out-of-scope experiment.

## Executive result

- **SOURCE_SUPPORTED:** Stock audio playback is an AP media/decode pipeline feeding a sec-main `PcmSink` into DSP DPRAM, then DSP/ABB/PMU speaker path. The AP does not directly write an audio DAC. See `references/re-mt6261/docs/reports/AUDIO_RESEARCH.md:12-40` and `references/re-mt6261/docs/STOCK_RE.md:1288-1310`.
- **SOURCE_SUPPORTED:** The stock Island-A loader uses mailbox `0x82207E76/78`, handshake `0x82207CF4`, and loads selector chunks into DSP banks; the sec-main interface initialization separately primes DM3 and DPRAM configuration. Reference transcription is `references/re-mt6261/docs/reports/re2-artifacts/dsp/REPORT.md:1-36,98-132,301-337`; custom port transcription is `references/re-mt6261/firmware/hal/audio_pcm.c:181-199,220-326,703-759`.
- **SOURCE_SUPPORTED:** Host-side DSP handshake succeeds on recorded device probes, but playback remains stuck at PCM CTRL INIT (`1`), with no READY/RUNNING state or ring geometry. This does not establish successful PCM or speaker playback. `references/re-mt6261/docs/HW_PROBES.md:446-471`; later handshake and selector sweep details: `:282-340,455-477`.
- **BLOCKED:** The DSP’s PCM service gate / exact DSP-side start condition remains unknown. Existing loaded-module/mailbox scans did not find literal references in the smaller loaded modules; the executed DSP ISA is proprietary and not fully decoded. A claim that an AP-side init write is missing is not supported by the recorded source+probes.

## Source-supported call graph

```text
storage file
  -> ALICE_2 aud_player_media (alloc 0x84, vtbl dec 0xC8D10)
  -> dispatcher dec 0x43178
  -> format-open dec 0x5653C
  -> AAC / DAF / AMR / WAV / MIDI / iMelody parser or decoder
  -> MED task / AUDIO Q
  -> sec-main pcmRouteService
  -> PcmSink copy (sec-main 0xF02CD554) or silence fill (0xF02CD5A0)
  -> DSP DPRAM buffer at 0x82200000 + bank<<16 + off<<1
  -> DSP / ABB DAC / PMU SPK amp
```

Evidence: `references/re-mt6261/docs/reports/AUDIO_RESEARCH.md:12-40,188-232,245-271` and `references/re-mt6261/docs/STOCK_RE.md:1288-1322`. The PcmSink copy uses a plain 16-bit copy; the byte-swapped helpers `0x10044EC4` and `0x10044F0C` are DSP-RAM loader helpers, not PCM streaming (`AUDIO_RESEARCH.md:21-24,157-185`).

### Cold initialization and dynamic load path

1. AFE clock mode and DSP gate/reset sequencing: stock primary `0x10033D88`; sec-main cold/reset chain reported as `0xF027D720 -> 0xF028D164 -> 0xF028CFD6`. The custom transcription is `references/re-mt6261/firmware/hal/audio_pcm.c:220-260`.
2. DSP ROM/remap patch table then phase-1 DPRAM `0x5555` acknowledgment; software patch slots are populated; phase-2 `0x5555` acknowledgment follows. Config and TDMA defaults are written after phase 2 (`audio_pcm.c:261-326`). These are **AP-side init steps** and are not proof that uploaded DSP code executes.
3. Island-A selector loader (`0x1005B8A0`) requests the truncated register-shift result below, polls `0x82207CF4 == 0x8888`, expands descriptor-selected segments and completes a second handshake. Stock callers/selectors include 0, 5, 25, and 6001. Static transcription and source offsets: pinned report `REPORT.md:1-36,98-132,301-337`; probe summary `references/re-mt6261/docs/HW_PROBES.md:225-255,282-340`.
4. Audio interface init at sec-main `0xF026B8DA` stores a mailbox pointer and sets DPRAM config including `0x82207DF4/F8`, `0x82207CAA`, `0x82207AEC`, `0x82207B14`, plus `0x82CA000C`. The custom source has this table initialization at `audio_pcm.c:181-199`; it also records the attempted manual replay and status in `HW_PROBES.md:248-255,542-549`.
5. Playback start path (`0xF03038CE`): write PCM CTRL=1; stock service expects DSP CTRL=2 then consumes W/R pointers and writes CTRL=4; running is CTRL=8. Stop path (`0xF030394E`) asks for 0 and can force 0x40. Static transcriptions: `HW_PROBES.md:446-454`, custom code `audio_pcm.c:775-812`.

### Static offsets / candidate DSP areas

| Candidate | Address / offset | Confidence and evidence |
|---|---:|---|
| Primary stock firmware image | `dump.bin`, SHA-256 `104b56708d6a5706304b5d0ec796b6853650c877a052a9568287847d1e589c7e` | SOURCE_SUPPORTED as the primary dump named by the checked-in research. This hash is a whole-image digest, not a DSP-region digest. `AUDIO_RESEARCH.md:1-6`. |
| Selector-5 bank 6 | trailer VA `0x10079424`, packed offset `0x79008` | SOURCE_SUPPORTED, 1,038 input bytes, 1,028 declared output bytes. Input SHA-256 `28bfd166fc84d9c21ce9cf075f2deefd23f8316c475dfcd46925e3a76c50df31`. See descriptor review below. |
| Selector tables | See [input manifest](stock-inputs.txt) | Fifteen stored or indirect entries from pinned DSP REPORT.md:138–218. Includes separate PM and DM segments. |
| Decoded sec-main audio code | VA base `0xF02684CC` | SOURCE_SUPPORTED inventory includes media/audio, PCM route/sink, I2S/SBC/DTMF strings/code; sec-main is a RAM-decoded view, not a raw flash offset. `STOCK_RE.md:1119-1140`. |
| Island-B residual | flash `0xB1B20-0xBA253`, 34,611 B packed | DSP-patch hypothesis **REFUTED** by pinned report: 16 LZMA1 streams decode as resource tables, not DSP code. `references/re-mt6261/docs/reports/re2-artifacts/dsp/REPORT.md:1-36`. |
| Live PCM control / ring geometry | DPRAM `0x82207E0C` / `0x82207E6C..70` | SOURCE_SUPPORTED AP/DSP mailbox addresses; device probes show CTRL remains 1 and geometry remains zero. `HW_PROBES.md:216-227,446-471`. |

The primary image digest was recomputed locally. Two later 4 MiB dumps
were inventoried separately. No calibration data or per-device digests are
included. Only the named primary is used for stock interpretation.

## Capstone XIP xrefs (metadata-only)

The reproducible scanner decodes a fixed 0x100-byte Thumb window at the four documented XIP entry VAs, using XIP base `0x10000000`. It emits only call targets and PC-relative literal values. Key observations from the checked `dump.bin`:

| Entry / site | Reference | Result |
|---|---:|---|
| AFE clock mode `0x10033D88` | literal at `0x10033D8A` | `0xF036BAC0` (mode table) |
| AFE clock mode `0x10033D88` | literals at `0x10033DA6`, `0x10033DB8` | `0x82C00000` clock block |
| AFE clock mode `0x10033D88` | literals at `0x10033DD2` | `0x82CE0000` AFE gate |
| AFE clock mode `0x10033D88` | call at `0x10033DDC` | `0x1003A410` delay helper |
| Island loader `0x1005B8A0` | calls at `0x1005B916`, `0x1005B934`, `0x1005B95A` | selector lookup `0x10030780` |
| Island loader `0x1005B8A0` | literal at `0x1005B978` | indirect table `0x10079424` |
| Island loader `0x1005B8A0` | call at `0x1005B97E` | descriptor/decoder helper `0x100465CC` |
| selector lookup `0x10030780` | calls at `0x100307A2` | `0x100465CC` |
| selector lookup `0x10030780` | literals in `0x100307A0..0x100307CE` | selector table pointers including `0x1006ADEC`, `0x1006AB74`, `0x1006E620`, `0x10072AE8`, `0x10077184`, `0x10069794` |

The dump scanner has no function-boundary metadata, so references from its fixed windows are supporting xrefs, not a complete CFG. The checked-in disassembly reports remain the source for semantic interpretation.

## PCM, FM, and capture findings

- **PCM — SOURCE_SUPPORTED:** PcmSink destination is `0x82200000 + (bank<<16) + (off<<1)`; descriptor count is 16-bit samples. Sink start and stop state machine are above. Static code and address census: `references/re-mt6261/docs/reports/AUDIO_RESEARCH.md:188-232,234-243`.
- **PCM — SOURCE_SUPPORTED:** probe results: handshake `0x5555/0x8888` can pass, but PCM CTRL is stuck at 1; PcmSink has not been shown to consume audio. `HW_PROBES.md:446-471`.
- **FM tuner — SOURCE_SUPPORTED:** stock FSPI power sequence is at sec-main dec `0xEE5A4/0xEE614`, with delays 23/4; tuning/RSSI are separately reported as verified in handoff. **FM audio routing is UNKNOWN**: route veneer identities remain unknown, and RDS search was negative. `references/re-mt6261/docs/STOCK_RE.md:1316-1317`; handoff audio/FM status `docs/HANDOFF.md` (peripheral inventory section).
- **Capture/record — SOURCE_SUPPORTED, route incomplete:** recording symbols/states, 0x3000/0x4000 buffers, AMR framing and file destination are present. This establishes a stock recording subsystem, not a verified microphone route, capture format end-to-end, or Linux capture interface. `references/re-mt6261/docs/STOCK_RE.md:1320-1322`; `AUDIO_RESEARCH.md:271`.
- **Microphone / analog behavior — BLOCKED:** not probed in this task; no mic test or analog route inference is made.

## HYPOTHESIS / UNKNOWN boundaries

- **HYPOTHESIS:** A DSP-side service enable or an IPC interrupt may be needed before PcmSink transitions beyond INIT. This is explicitly unresolved in `HW_PROBES.md:460-471`; no specific interrupt/register value is proposed here.
- **UNKNOWN:** whether the loaded selector modules execute in the observed firmware state is unresolved; nondeterministic DPRAM checksums are not valid execution proof (`HW_PROBES.md:472-478`).
- **UNKNOWN:** precise FM-to-speaker/earpiece routing and microphone capture route. No route veneer identity or hardware evidence in this audit resolves these.
- **BLOCKED:** instruction-level interpretation beyond the documented DSP memory-op family; no public ISA reference is present (`HW_PROBES.md:422-445`).

## Descriptor and handshake review

SOURCE_SUPPORTED by the primary dump, checked with Capstone 5.0.7 and
arm-none-eabi-objdump 2.47 in Thumb mode. Compare pinned
`docs/reports/re2-artifacts/dsp/REPORT.md:93–246` with
`firmware/hal/audio_pcm.c:320–326,704–758`. These more specific findings
supersede the selector labels in HW_PROBES.md:228–232.

* At 0x1005B978 r2 receives a trailer address, r1 is zero. The helper
  at 0x100465CC distinguishes this from the r1 direct-copy branch.
  0x100465FA–0x10046618 dereferences the backlink for destination/size,
  allocates, then uses packed pointer and length at +4/+8. The resulting
  destination word 0x1400 in bank 6 agrees with the legacy call. The
  earlier direct-payload interpretation of 0x10079424 is rejected.
  Host raw LZMA1 trials using the reported properties and standard defaults
  failed on this span. Output contents remain UNKNOWN. Manifest hashes
  cover input only, with no claim about code execution.
* The shift at 0x1005B8CE uses r5 directly before a halfword store at
  0x1005B8D8. The optional Unicorn check executes just five arithmetic
  instructions, stopping before any memory access. The masked legacy
  selector agrees for 0, 5, 7 and differs for 24, 25 and 6001. See
  stock-inputs.txt. Legacy clears busy immediately. Stock initially waits,
  calls a pre-helper at 0x1005B8C8 and later a post-helper. Their 0x82207410
  refcount context is absent from the legacy handshake.
* The stock 6001 case includes C12 (type 3, 3,066 declared bytes at word
  0x400) as well as C06. The legacy 0x1771 branch writes PM only.
  Its result cannot exclude a missing data segment. The stock selector-5
  call context includes a separate service protocol (REPORT.md:232–246).
  Cold legacy init marks booted before discarding the mode-0 load result.
  Neither a booted flag nor the selector experiments establish equivalence.
* HYPOTHESIS only. These differences could affect some experiments. They
  cannot alone explain the mode-0 or selector-5 failures. Compare actual
  task entry, state transitions and interrupt delivery before any replay.

## Reproduction

From the audio root with the local primary read-only, run

```sh
python3 tools/audio/stock_audio.py --check-loader /home/armevox/lava/dump.bin
python3 -m unittest discover -s tools/audio
```

The manifest retains only SELECTOR and TABLE rows. The other stock
call graphs here are inherited transcriptions. No regenerated secondary
image was located. Ghidra was unavailable on PATH.

Independent stored-chunk check, HOST_VALIDATED. Parsed only the byte
literals inside dsp_island_c03_pm24 and dsp_island_c02_pm24 in pinned
firmware/hal/dsp_patch_data.h:34–35,57–58. Their 207 and 5,073 byte
digests match both stored input rows exactly. This verifies those two
source arrays only. It does not prove either was transferred or executed.

## Continuation from af7ac7e

**HOST_VALIDATED.** This supersedes the initial decoder failure and inherited
secondary-only status above. [Dependency graph](DSP_INITIALIZATION.md)
gives the decoded AP sites, branch split, interrupt handler, task descriptors
and confidence limits. [Replay metadata](dsp-replay.json) contains all 15
segment hashes and the exact AP test observations. Only the pinned 4 MiB
input was decoded. The location /root/stock could not be inspected due to
permissions. No assumption about its contents is necessary.

| Local input | SHA-256 |
|---|---|
| dump.bin | 104b56708d6a5706304b5d0ec796b6853650c877a052a9568287847d1e589c7e |
| dump_20261222_220123.bin, inventory only | 220e19645541d6af1b8c6a7a13107d767d357a14071c0f3fa8bb972152177941 |
| dump_20261222_224350.bin, inventory only | 0226f7956c3749d20ec8aa6b50ab0c098b2d2e1d9e927bbf044cfc0f5af4ee31 |

The ALICE decoder follows the [public format reference](https://github.com/donnm/mtk_fw_tools/blob/master/unalice.py)
and pinned docs/reports/RESEARCH.md:223–288. It uses the stream at
17F608 and dictionary at 2B0FEC (file offsets, hex), reapplies block-local
branch transformations and checks the translated digest. The stock secondary
decoder requires the translated dictionary and the wrapper context recovered
from 1000F1C6–1FE and 100297F0–983C. It consumed 694,225 bytes after the
13-byte header at file offset C3440. A raw stream decoder alone omitted this
context. Both translated image digests match the pinned research.

| Decoded image | Bytes | SHA-256 |
|---|---:|---|
| ALICE at 1024C800 | 1571040 | f236ca9051d8926e1c742ed9d74354c69e48767b1cd3cd7690ce6b408b404fcf |
| Secondary at F02684CC | 1470428 | 9d303042c11cd2ff4d00af1d01f5b04fe1df54f6bfe3c890d856dbfba1546a32 |

The offline Unicorn harness substitutes a scratch allocator and no-op free.
Each fragment has an instruction limit, a 30-second ceiling and a checked
stop PC. No device registers are mapped to the host. The open test omits
the actual loader, supplies all ones in r0 after that call and checks the
next branch. The ISR lane tests start after masking, with status and three
input lanes backed by private RAM. The slot tests start separately with
an explicit event, omit timestamp/debug/peripheral accesses and stop before
OS scheduling. On a match they explicitly enter the HISR after its pre-helper,
omit critical-section calls and stop before refill. All other RAM starts
zero. The test does not run the scheduler, emulate an interrupt source,
simulate the DSP or establish AP timing.
