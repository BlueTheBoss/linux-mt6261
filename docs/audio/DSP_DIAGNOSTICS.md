# Offline DSP initialization snapshot

`dsp_init.py` classifies one bounded JSON snapshot; it never accesses MMIO,
USB, audio hardware, or a stock image. `classify(snapshot)` is pure and uses
`dsp_selector.stock_word`, `dsp_load.required_segments`, and
`dsp_load.validate_load` from the supplied audio tools directory.

## Snapshot schema

The top-level object requires exactly these fields (extra fields are rejected):

```json
{
  "selector": 24,
  "initialization": {"stage": "pcm_start", "result": 0},
  "load": {"result": 0, "segments": [[255, 4, 268872784], [24, 4, 268872564]]},
  "handshake": {"expected": [34952, 34952], "observed": [34952, 34952]},
  "selector_word": {"observed": 32768},
  "task_registration": {"expected": true, "observed": true},
  "event": {"expected_key": 5, "observed_key": 5,
    "expected_callback": 4029691825, "observed_callback": 4029691825, "delivered": true},
  "irq_ack_error": "",
  "timeout_reason": "none",
  "dsp_state": "running",
  "pcm_state": ["INIT", "READY", "START", "RUNNING"],
  "observation_log": ["bounded text"]
}
```

Any observation not available must be JSON `null`. `timeout_reason: "none"`
explicitly records no timeout; `null` means unknown and fails closed. Load
segments are exact ordered `[table_selector, bank, table_va]` keys, or `null`
when unknown. The log allows at most 128 strings of 256 characters. The CLI
accepts at most 65,536 input bytes. The PCM history must explicitly contain
the consecutive stock progression `INIT`, `READY`, `START`, `RUNNING`; repeated
current states are allowed, skipped states are never filled in.

Known stock references encoded here are event key 5 at `0xF0303838`, callback
`0xF03037B1`, and selector 24 at `0xF03038B6`. `selector_word.observed` must
match the 16-bit word calculated by `stock_word(selector)`. The PCM selector
must be 24. Each of two handshake checkpoints expects `0x8888`; each observed
value is supplied independently as caller evidence. A missing individual
reply can be null, e.g. `[34952, null]` preserves a phase-two timeout.

## Exit status

- `0`: all supplied observations agree and the full explicit PCM progression
  was recorded (`TRACE_CONSISTENT`, with `hardware_success: false`). This is a
  snapshot classification, not hardware success.
- `3`: valid JSON but a mismatch, failure, timeout, missing observation, or
  incomplete state progression was reported.
- `2`: malformed/oversized input or schema violation.

The example above is a synthetic schema illustration. The label
`dsp_state` must be supplied as `running` for consistency. This is a caller
observation, with no register encoding inferred. An empty `irq_ack_error`
means the caller explicitly reports no error. Use null when unknown.
For an incomplete offline fixture, the following must return 3.

```sh
python3 tools/audio/dsp_init.py tools/audio/init-timeout.json
```
