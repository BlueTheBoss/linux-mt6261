# DSP load validation (metadata-only)

## API

`dsp_load.py` is a small offline validation helper for a future audio/DSP load
call site. It does not perform MMIO, call USB, decode or write DSP payloads, or
claim that uploaded code executes.

- `required_segments(selector) -> tuple[SegmentKey, ...]` returns the stock
  ordered list of exact segment keys. `SegmentKey` is
  `(table_selector, bank, table_va)`.
- `validate_load(selector, banks, result) -> None` accepts only the exact
  ordered, duplicate-free `SegmentKey` sequence and integer zero result. It
  raises `LoadValidationError` on unknown/missing/extra/out-of-order segments,
  invalid result type, or any nonzero result. Plain bank IDs are rejected.
- `validate_stock_inputs(dump_path, manifest_path)` validates manifest selector
  arithmetic and every table metadata row using `stock_audio.selector_words`,
  `stock_audio.TABLES`, and `stock_audio.descriptor`; its return and CLI output
  contain only counts and selector IDs.

Example in the existing audio checkout:

```sh
python3 tools/audio/dsp_load.py /home/armevox/lava/dump.bin docs/audio/stock-inputs.txt
python3 -m unittest discover -s tools/audio -p 'test_dsp_load.py'
```

The only image file read is the specified 4 MiB dump. It is size-bounded, its
stock selector check requires the pinned whole-image digest in the existing
`stock_audio.selector_words`, and no dump bytes or computed input digests are
printed by this helper. The manifest reader is capped at 128 physical lines and
1,024 characters/line. `stock_audio.selector_words` runs a five-instruction
Thumb arithmetic window before the store; it does not run the loader or touch a
device.

## Required segments and exception behavior

| Loader selector | Required ordered segments | Source basis |
|---:|---|---|
| 0 | C03 bank 4, C02 bank 4 | Loader first calls `sel1(0xFF)` and `sel1(0x18)` then branches to selector-2 path for selector 0. |
| 24 (`0x18`) | C03 bank 4, C02 bank 4 | Same common pair; `sel==0x18` branches before its own `sel1(sel)` call. |
| 5 | C03 bank 4, C02 bank 4, C01 bank 4, C09 bank 6, C10 bank 3 | Common pair, generic selector table, then type-6 C09 and type-3 selector-2 entry. |
| 7 | C03 bank 4, C02 bank 4, C05 bank 4, C11 bank 3 | Common pair plus selector-1 and selector-2 entries. |
| 25 | C03 bank 4, C02 bank 4, C04 bank 4 | Common pair plus selector-1 entry. |
| 6001 (`0x1771`) | C03 bank 4, C02 bank 4, C06 bank 4, C12 bank 3 | Common pair, selector-1 C06, selector-2 C12. This exposes the legacy custom branch's missing DM3 segment. |
| 6002 | C03 bank 4, C02 bank 4, C07 bank 4, C13 bank 3 | Common pair plus both selector tables. |
| 6003 | C03 bank 4, C02 bank 4, C08 bank 4, C14 bank 3 | Common pair plus both selector tables. |
| 30 (`0x1E`) | C15 bank 3 only | Stock loader checks selector 30 before loading the common pair and jumps directly to selector-2. |

The exact keys in code include the selector-table VA, which distinguishes same-
bank chunks: C03 uses table `0x1006AC50`, C02 uses `0x1006AB74`, C06 uses
`0x10072AE8`, and C12 uses `0x1007B590`. No bank-set-only validation is used.

## Descriptor, address and transformation evidence

`stock_audio.TABLES` provides 15 table rows (`tools/audio/stock_audio.py:16-25`)
and `descriptor` validates stored vs indirect descriptor layout, backlink,
input span, and input digest (`:28-43`). The validator recomputes those row
fields and requires manifest order and values to match exactly.

The pinned ARM disassembly report documents the expansion rules
(`references/re-mt6261/docs/reports/re2-artifacts/dsp/REPORT.md:191-200`):

- Type 4 uses base `0x82000000`, `dest=base+(type<<16)+(A<<2)` and BE24 input
  groups written as 32-bit values. Type 4 therefore has 4-byte destination
  alignment from its word offset. It consumes complete three-byte input groups.
- Type 3 uses base `0x82100000`, `dest=base+(type<<16)+(A<<1)` and BE16 to
  little-endian 16-bit writes. Type 3 requires an even word-derived address
  and consumes complete 2-byte input groups.
- Type 6 is the same word/endianness loop as type 3 but uses base
  `0x82200000`.

For C12, the manifest and descriptor metadata identify selector 6001, bank 3,
type-3 destination word `0x400`, declared output length 3,066 bytes, packed
input length 2,359 bytes. Applying the documented formula gives destination
`0x82100000 + (3 << 16) + (0x400 << 1) = 0x82130800`, naturally 2-byte aligned.
The output span is 3,066 bytes, ending exclusive at `0x821313FA`. The existing
manifest digest is checked against the descriptor input span; no payload bytes
or digest are emitted by the new tool. [Stock replay](dsp-replay.json) records a
bounded in-memory decoder check of C12 with 2,359 input bytes consumed and
3,066 output bytes produced.

## Missing C12 and discarded result

The pinned report says loader selector 6001 dispatches C06 (type 4, bank 4)
and C12 (type 3, bank 3) after the common C03/C02 pair
(`REPORT.md:145-159,174-188,242-246`). The custom `audio_pcm_dsp_boot_handshake`
handles `mode==0x1771` by writing only the bank-4 PM segment at word `0x460`
(`references/re-mt6261/firmware/hal/audio_pcm.c:717-745`); it has no bank-3
C12 write in that branch. Therefore `required_segments(6001)` returns the
four exact keys listed above and `validate_load(6001, common_plus_C06, 0)` fails
closed with a C12 omission. This is a structural mismatch, not proof that C12
alone explains the stuck PCM state.

For cold init, source sets `g_dsp_booted = 1`, calls the mode-0 handshake with
its return discarded via `(void)`, then returns success (`audio_pcm.c:323-326`).
The handshake itself returns 0 only after the later ack and `-1`/`-2` on its
bounded poll failures (`audio_pcm.c:703-759`). `audio_pcm_init` later trusts
`g_dsp_booted` and sets the cached boot result to 0 (`audio_pcm.c:495-511`).
That path can convert a failed mode-0 load result into cached “booted” state;
the new pure validator rejects a nonzero or unknown result rather than treating
presence of the boot flag as a successful load.

The mode-0 handshake still loads the common C03+C02 pair before it enters the
selector-specific branches. Selector 24 also takes the common-only path. The
30 exception is explicit in stock disassembly: it jumps to selector-2 before
common loading (`REPORT.md:145-159`). Tests retain those distinctions.

## Stock manifest validation results

Using `stock_audio.py --check-loader` against the private dump produced six
selector arithmetic rows. The existing manifest contains six selector rows and
15 table rows; the new validator recomputes all of them. The recorded values
show stock vs legacy shift results disagree for selectors 24, 25, and 6001
(`docs/audio/stock-inputs.txt:1-6`; selector shift site explained in
`docs/audio/AUDIO_STOCK_FIRMWARE_XREF.md:104-110`). The selector check executes
the five Thumb arithmetic instructions before the halfword store, so it
validates the arithmetic only, not loader memory effects or runtime behavior.

## Evidence limits

- C12's destination/alignment/transformation and descriptor metadata are
  source/disassembly-backed; no claim is made that a copied segment executes.
- A zero loader result is a software return condition, not proof of DSP
  execution, PCM readiness, cursor progress, or audible output.
- The input digest covers packed descriptor input, not decoded content or runtime
  memory.
- No hardware/USB/audio tests were run. No proprietary bytes or decoded payload
  data are included.

## Independent stock writer check

**HOST_VALIDATED.** At 100307F8 the secondary selector compares 6001
and takes 10030830 to the C12 trailer at 1007B590. 10030836 calls
100465CC and the selector returns a presence flag. 100465FA–10046620
obtains dimensions from the backlink, allocates via 1003A110 and passes
the packed span to 10045428 → 10045444 → 10030B54. The call at 10046618
is immediately followed by setting a byte flag to 1. The caller does
not check the decoder return there. This is separate from both the
legacy load return and the stock outer polling protocol.

The packed span starts at file offset 7AC4C hex. The replay checks
decoder return and both actual lengths before running the stock type-3
writer at 10044F0C–42 with a scratch destination. All 1,533 halfwords
matched the independent swap and both adjacent guard halfwords were
unchanged. See the bank-3 selector-6001 record in [replay](dsp-replay.json)
for decoded and written SHA-256. This supports a data-memory destination.
The purpose of the data and any internal DSP validation remain UNKNOWN.

**HOST_VALIDATED.** Separately parsed only uint8_t initializer byte
literals from the pinned firmware/hal/dsp_island_data.h and dsp_patch_data.h.
All nine legacy array sizes and SHA-256 values matched the corresponding
decoded segments, including C06 (dsp_sel1771_b4), selectors 5 banks 4/6/3,
7 banks 4/3, 25 bank 4 and the two stored common segments. Neither a C12
write nor a C12 array was found there. No array was exported.
