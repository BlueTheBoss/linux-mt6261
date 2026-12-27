# Audio delegation ledger

All tasks use gpt-6-luna (explicit runtime identifier), read-only base 4241aa7
and isolated /tmp/audio-* deliverables for principal review on feat/audio-dsp.
No device access. No main checkout edits. Commit IDs follow integration.

| Task | Stream and review result | Status | Integration |
|---|---|---|---|
| A | Legacy failure report checked against P14 and PCM implementation | INTEGRATED | 938d76e |
| B | Stock analyzer and cross-references, corrected table interpretation | INTEGRATED | a4f223a, 5e999bd |
| C | Hardware spec and register map, conflicting labels retained as unknown | INTEGRATED | 938d76e |
| D | Native diagnostic, audited bFLT and two guest cycles | INTEGRATED | 4257c78 |
| E | Synthetic LavEmu model and tests, independently verified WAV | INTEGRATED | 4257c78 |
| F, F2 | Offline checkpoints, strengthened ordering, input bounds and error tests | INTEGRATED | 5e999bd |
| G | Independent driver review and regression, issues resolved below | INTEGRATED | 4257c78, 5e999bd |
| H | Memory and Linux choices, corrected DRAM arithmetic and added guest results | INTEGRATED | 5e999bd |
| I | G.711 benchmark, sign vectors corrected, host and guest results reproduced | INTEGRATED | 5e999bd |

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

G (gpt-6-luna) review, independent review and regression in the
same audio tree. The probe was already present in tools/audio/guest.py.
Both collections use the same bounded helper. Added a capture limit
regression, stopped-state checks, STOP failure logging and release tracing.
139/140 initially, then 140/140 with pinned evidence available.
H (gpt-6-luna) VALIDATED static size comparison against linked ELFs.
I (gpt-6-luna) reproduced 67,699 instructions including checksum.
F2 (gpt-6-luna) closed stale checkpoint and timeout cases. Principal added a hard cap on overlong-line draining.

## DSP continuation from af7ac7e

All assignments below use the explicit gpt-6-luna identifier. Three returning
agents share read-only evidence and write separate /tmp/dsp-{a..f} drafts.
Principal review and integration take place only on feat/audio-dsp.

| Task | Agent and objective | Review evidence and escalation | Status |
|---|---|---|---|
| DSP-A | stock, task factories | Primary table confirmed. Principal traced ALICE factories through secondary descriptors into L1Audio | ASTRA_RESOLVING |
| DSP-B | legacy, selector arithmetic | Compared 1005B8CC–D8 and legacy audio_pcm.c:704–712, including shift widths | VALIDATED |
| DSP-C | hardware, C12 and result | Descriptor 1007B590, checked output length independently. Separate legacy errors from stock timeout calls | VALIDATED |
| DSP-D | legacy, interrupt chain | Trace 1001A148 upstream and into event slots | IN_PROGRESS |
| DSP-E | stock, offline diagnostics | Correct registration site vs Thumb callback pointer, retest | REVIEW_PENDING |
| DSP-F | hardware, alternate path and replay review | Evaluate F030390C against the replay boundary | IN_PROGRESS |

### Integration and escalation review

The preceding table records the first checkpoint. After a session reset
the uncommitted temporary drafts were unavailable. Runtime discovery again
listed gpt-6-luna. Three fresh agents used /tmp/dsp-d2, /tmp/dsp-e2 and
/tmp/dsp-g. The principal reconstructed the reviewed replay, followed the
unresolved task and IRQ edges and handled the alternative path directly.
No agent was assigned device access. The following states supersede the
initial checkpoint, all on feat/audio-dsp.

| Task | Agent, review and escalation disposition | Status | Integration |
|---|---|---|---|
| DSP-A | stock, validated task identities. Principal resolved the factory → descriptor → 1024EB1E → 10013834 edge and separated the five HISR slots from the task loop | INTEGRATED | 610f3a1, bf93a8e |
| DSP-B | legacy, stock low-byte shift vs masked legacy aliases. Principal independently ran strict CPU comparison | INTEGRATED | 1ae3009, 610f3a1 |
| DSP-C | hardware, C12 and loader semantics. Principal validated all decoder lengths and actual type-3 writer with guard words | INTEGRATED | 1ae3009, bf93a8e, 5e69c2c |
| DSP-D | legacy, interrupted before final review. D2 used new secondary decoder and cross-image veneers | BLOCKED | Superseded by D2 |
| DSP-D2 | irq, legacy CIRQ and slot analysis. Principal corrected the classification of F027D514/522/530 as dispatch calls, found installation at F027016A and tested masked lanes. Mapped source remains unknown | INTEGRATED | 610f3a1, bf93a8e |
| DSP-E | stock, initial review caught registration PC substituted for callback address. Temporary draft lost | BLOCKED | Superseded by E2 |
| DSP-E2 | diagnostics, revised schema with F03037B1, two replies and selector 24. Principal added duplicate rejection and partial failure tests | INTEGRATED | 610f3a1, 5e69c2c |
| DSP-F | hardware, interrupted alternate path draft. Principal examined F030390C → F0305248 → F02B69B8. No evidenced DSP bypass | BLOCKED | Analysis in bf93a8e |
| DSP-G | emutest, six checks and temporary regression. Principal added counter timeout and callback service execution. Integrated 148/148 | INTEGRATED | 610f3a1, bf93a8e |
| DSP-R | diagnostics, independent review of replay and tests. Reviewer lacked configured image. Principal verified ArmCpu.run already checks end PC, added explicit assertion. Signed displacement concern resolved by modulo 22-bit re-encoding and matching complete translated digest | INTEGRATED | bf93a8e |

DSP-A through R here denote work assignments. See AUDIO_ACCEPTANCE.md
for the separate DSP-01 through DSP-14 engineering gates.
