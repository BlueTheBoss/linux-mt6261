# Audio delegation ledger

All tasks use gpt-6-luna (explicit runtime identifier), read-only base 4241aa7
and isolated /tmp/audio-* deliverables for principal review on feat/audio-dsp.
No device access. No main checkout edits. Commit IDs follow integration.

| Task | Stream | Status | Deliverable |
|---|---|---|---|
| A | Legacy | VALIDATED | AUDIO_DSP_RESEARCH.md |
| B | Stock | DELEGATED | AUDIO_STOCK_FIRMWARE_XREF.md and analyzer |
| C | Hardware | VALIDATED | AUDIO_REGISTER_MAP.md and AUDIO_HARDWARE_SPEC.md |
| E | Synthetic PCM | IN_PROGRESS | LavEmu model and tests |
| D | Native diagnostic | IN_PROGRESS | lavsound-test.c |
| F | DSP checkpoints | IN_PROGRESS | Offline trace analyzer and tests |

A reviewed against audio_pcm.c:432,522–550,775–797 and HW_PROBES.md:446–486,542–551.
Escalation resolved for interpretation only. A ROM reply and a retained B14
are insufficient to infer execution. Physical dispatch remains BLOCKED.

C escalated conflicting clock/AFE comments versus route writes. Reviewed
audio_pcm.c:339–390,514–519 and audio.c:13–23. Retain access widths as
implementation evidence only. No physical writes accepted.
