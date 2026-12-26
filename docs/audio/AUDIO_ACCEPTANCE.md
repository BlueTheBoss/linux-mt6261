# Audio acceptance

The diagnostic transport passes its virtual scope. Physical Linux audio
is BLOCKED. No gate has new physical evidence.

| Gate | Current evidence | Remaining requirement |
|---|---|---|
| AUDIO-A architecture | SOURCE_SUPPORTED, partial | Resolve DSP ISA, clock/reset fields, interrupt ownership and analog routes. |
| AUDIO-B stock | HOST_VALIDATED primary loader, SOURCE_SUPPORTED inherited secondary flow | Independently recover secondary task and ISR, decoded modules and call ordering. |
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
