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

## Integration checkpoint

A and C INTEGRATED in 938d76e. B ESCALATED during review.
Principal compared 0x100465CC descriptor dereferences and 0x1005B8CE
register shift with the legacy selector mask and confirmed three mismatches.
Replaced the direct-copy assumption with checked input spans and added
a bounded Unicorn arithmetic comparison. See AUDIO_STOCK_FIRMWARE_XREF.md.

G (gpt-6-luna) REVIEW_PENDING, independent review and regression in the
same audio tree. The probe was already present in tools/audio/guest.py.
Both collections use the same bounded helper. Added a capture limit
regression, stopped-state checks, STOP failure logging and release tracing.
139/140 initially, then 140/140 with pinned evidence available.
H (gpt-6-luna) VALIDATED static size comparison against linked ELFs.
I (gpt-6-luna) DELEGATED synthetic decoder cost study.
F2 (gpt-6-luna) IN_PROGRESS to close stale checkpoint and timeout cases.
