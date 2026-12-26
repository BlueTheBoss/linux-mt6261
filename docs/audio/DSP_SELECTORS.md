# DSP selector request word audit

**Scope and evidence.** Static selector arithmetic only. The audio working tree was at `af7ac7e7779da199657b3119bfcaeefc398ceecf`; pinned legacy reference is `/home/armevox/linux-mt6261/references/re-mt6261` at `630d5e3652751ba615e855f7d25c2177e86890c7`. Local stock image was read-only `/home/armevox/lava/dump.bin`, exactly 4,194,304 bytes. The analyzer printed register words, table metadata and digests only. No firmware bytes were copied into these files; no device, USB, microphone or analog access occurred.

## Result

| Selector | Stock `STRH((1 << r5) \| 0x8000)` | Legacy `uint16_t mode` with `1u << (mode & 0x0f)` | Difference |
|---:|---:|---:|---|
| 0 | `0x8001` | `0x8001` | same |
| 5 | `0x8020` | `0x8020` | same |
| 7 | `0x8080` | `0x8080` | same |
| 24 | `0x8000` | `0x8100` | legacy adds bit 8 |
| 25 | `0x8000` | `0x8200` | legacy adds bit 9 |
| 6001 (`0x1771`) | `0x8000` | `0x8002` | legacy adds bit 1 |

The bit word is a mailbox/request field at `0x82207E76`, not the selector-table lookup itself. Stock saves the unmodified selector from entry `r0` into `r5`; it uses that selector later to dispatch descriptors. Its pre-load request is a halfword store of `(1 << r5) | 0x8000` (`REPORT.md:93-95,115-121`; selector event metadata `ddl_sites.csv`, row for `0x1005B8D8`). The `STRH` makes the output 16-bit. The pure `stock_word()` mirrors ARM register LSL: shift amount is `r5[7:0]`; zero preserves the one, `1..31` shifts a 32-bit value, and `>=32` yields zero before the halfword truncation. Thus 24 and 25 set bits above the stored halfword, while 6001 has low shift byte `0x71` (113), also yielding zero. The independent arithmetic check against the five stock Thumb instructions agrees for additional boundaries including 31, 32, 255, 256, 257, `0x10000`, and `0xffffffff`.

The legacy function takes `uint16_t mode` and explicitly masks with `0x0f` before shifting (`references/re-mt6261/firmware/hal/audio_pcm.c:704-712`). It therefore aliases many selectors onto low request bits. Its usual ID values 0, 5, 7 happen to agree with stock, masking the discrepancy for larger module IDs.

## Selector IDs are not the request-word bits

**SOURCE_SUPPORTED:** SDK labels include AAC=5, EES/AEC/NR=7, AudioHeader=24 (`0x18`), I2S=25 (`0x19`), and speech TCH IDs 6001–6003 (`SDK_SOURCES.md:22-24`; expanded labels in `HW_PROBES.md:287-296`). The descriptor dispatch uses the full selector ID and selector tables; for example, stock loader (except selector 30) processes `0xff` and `0x18`, skips an additional selector-specific load for selector 0 or `0x18`, selects selector 5’s extra bank-6 chunk, and dispatches secondary chunks for applicable IDs (`REPORT.md:145-159`). This is separate from the 16-bit status word written before the DSP handshake.

**SOURCE_SUPPORTED:** Selector 6001 (`0x1771`) has both a bank-4 main segment and a bank-3 type-3 segment (manifest metadata only: `stock-inputs.txt:12,19`; selector dispatch details in `REPORT.md:167-170,300-309,328-337`). The legacy source has a special `mode==0x1771` branch which loads only its bank-4 payload; selector 25 gets its own branch (`audio_pcm.c:728-745`). The stock/legacy word comparison by itself cannot establish DSP execution, and the source/ledger says the legacy 6001 path omits the stock bank-3 segment (`AUDIO_STOCK_FIRMWARE_XREF.md:104-119`).

**UNKNOWN / BLOCKED:** The exact hardware meaning of status bits for full IDs above 15 is not documented by this arithmetic check. The stock implementation demonstrably writes busy bit plus the computed/truncated selector mask; do not infer that a zero selector mask means the descriptor is skipped, or that changing the legacy mask would fix the PCM INIT failure. Existing P14 reports say different selectors do not start PCM (`HW_PROBES.md:287-320,455-471`). The stock loader also calls pre/post helpers around download and has a status timeout/poll protocol (`REPORT.md:105-134,316-339`), so request-word equivalence alone is not complete loader equivalence.

## Files and reproduction

- `dsp_selector.py`: pure `stock_word(selector)` and `legacy_word(selector)` models; accepts only exact Python `int` values in the 32-bit ARM register range `0..0xffffffff`; rejects bool, non-int, negative and out-of-range values with `ValueError`.
- `test_dsp_selector.py`: six register-result fixtures from the local `--check-loader` run, ARM shift and halfword edge cases, legacy low-nibble alias cases, and invalid-input tests.

Commands/results:

```sh
python3 tools/audio/stock_audio.py --check-loader /home/armevox/lava/dump.bin
# SELECTOR rows: 0 -> 8001/8001; 5 -> 8020/8020; 7 -> 8080/8080;
# 24 -> 8000/8100; 25 -> 8000/8200; 6001 -> 8000/8002.

python3 -m unittest discover -s tools/audio -p test_dsp_selector.py
# Ran 4 tests: OK.
```

For 10 edge selectors, a separate in-memory Unicorn call executed only the same five arithmetic instructions already isolated by `stock_audio.py:79-96`, and every output matched `stock_word()`: selectors 14, 15, 16, 31, 32, 255, 256, 257, `0x10000`, `0xffffffff` all PASS. No dump bytes were emitted or saved.

## Next step

Keep this as a host regression for selector-word semantics. For any loader change, separately review selector descriptors, bank-3/bank-6 segments, pre/post refcount helpers and handshake timing. Current evidence does not resolve why PCM control remains INIT; selector arithmetic is one concrete source discrepancy, not a demonstrated root cause.
