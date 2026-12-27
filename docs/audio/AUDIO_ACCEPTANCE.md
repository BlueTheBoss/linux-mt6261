# Audio acceptance

The diagnostic transport passes its virtual scope. Physical Linux audio
is BLOCKED. No gate has new physical evidence.

| Gate | Current evidence | Remaining requirement |
|---|---|---|
| AUDIO-A architecture | SOURCE_SUPPORTED, partial | Resolve DSP ISA, clock/reset fields, interrupt ownership and analog routes. |
| AUDIO-B stock | HOST_VALIDATED decoded images and AP fragments | Correlate startup options, live dispatch and DSP execution. |
| AUDIO-C startup | BLOCKED | Prove task execution, geometry and consumption, or document an independent PCM port. |
| AUDIO-D guest playback | EMULATOR_VALIDATED synthetic Linux transport | Repeat against an evidenced MT6261 backend. |
| AUDIO-E physical playback | HARDWARE_PENDING | Coordinated digital and conservative acoustic acceptance after C. |
| AUDIO-F capture | EMULATOR_VALIDATED synthetic reads, physical BLOCKED | ADC routing, format, completion, timing, user start/stop and privacy review. |
| AUDIO-G Linux interface | IMPLEMENTED diagnostic, HOST_VALIDATED ALSA dummy build | Standard PCM backend pending C. No production device. |
| AUDIO-H resources | HOST_VALIDATED size and decoder tests, EMULATOR_VALIDATED isolated free pages | Integrated workload, latency, CPU, IRQ, contention and leak checks on real transport. |
| AUDIO-I LavEmu | EMULATOR_VALIDATED synthetic endpoint | No silicon DSP, DMA, IRQ, AFE or clock simulation claimed. |
| AUDIO-J integration | Review package prepared | Reconcile main and review changes. Physical gates stay open after any diagnostic integration. |

Evidence is in [bring-up log](AUDIO_BRINGUP_LOG.md), [memory budget](AUDIO_MEMORY_BUDGET.md)
and [pending review](AUDIO_PENDING_TESTS.md).

## DSP continuation gates

These checkpoints supplement AUDIO-A through J. [AP graph](DSP_INITIALIZATION.md),
[replay](dsp-replay.json) and [test log](AUDIO_BRINGUP_LOG.md) define the scope.

| Gate | Classification | Evidence or blocker |
|---|---|---|
| DSP-01 | SOURCE_SUPPORTED | Reconstructed reported start=1, geom=0 and b14=8000. Original timestamped trace unavailable |
| DSP-02 | HOST_VALIDATED, EMULATOR_VALIDATED | Selector 24 yields 8000 hex vs legacy 8100 |
| DSP-03 | HOST_VALIDATED, EMULATOR_VALIDATED | Selector 25 yields 8000 vs 8200 |
| DSP-04 | HOST_VALIDATED, EMULATOR_VALIDATED | Selector 6001 yields 8000 vs 8002 |
| DSP-05 | HOST_VALIDATED | C12 decoded and stock type-3 writer checked. DSP use UNKNOWN |
| DSP-06 | SOURCE_SUPPORTED, EMULATOR_VALIDATED in part | Legacy -1/-2, discarded result and stock error call edges. Return from stock error handler UNKNOWN |
| DSP-07 | SOURCE_SUPPORTED in part | Factories, L1Audio, service branch and HISR slots resolved. Live task scheduling and originating media messages BLOCKED |
| DSP-08 | SOURCE_SUPPORTED in part | Registration, three mailbox lanes, event 5 and controller EOI identified. Mapped line and peripheral ACK BLOCKED |
| DSP-09 | IMPLEMENTED | Directed software graph with explicit gaps at DSP execution, ownership and READY |
| DSP-10 | HOST_VALIDATED | Offline bounded snapshot and explicit phase failures. No device collector |
| DSP-11 | HOST_VALIDATED, EMULATOR_VALIDATED in part | Selector, timeout, slot and callback fragments tested. End-to-end DSP startup BLOCKED |
| DSP-12 | BLOCKED | No reviewed digital access contract or safe RAM candidate |
| DSP-13 | HARDWARE_PENDING | No board access, DSP readiness unverified |
| DSP-14 | EMULATOR_VALIDATED | 148/148 including 140 baseline. All three Linux fixtures match saved reports |
