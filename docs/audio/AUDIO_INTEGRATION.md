# Audio branch review package

Branch feat/audio-dsp from 4241aa7. No merge or physical acceptance.
Three gpt-6-luna agents handled the independent research, model, diagnostic
client, host tooling, benchmarks and review. The principal reconciled the
loader and failure evidence, implemented the diagnostic kernel patch and
guest harness, and ran integration. See [ledger](AUDIO_AGENT_LEDGER.md).

| Commit | Scope |
|---|---|
| 938d76e | Historical evidence, register map and hardware limits |
| a4f223a | Stock table and loader metadata, shift comparison |
| 4257c78 | Opt-in kernel patch, virtual PCM model, native client and Linux tests |
| 5e999bd | Checkpoint analyzer, strict profile, decoder and memory evidence |
| af7ac7e | Acceptance, test procedures, plan and ledger |

## Continuation from af7ac7e

| Commit | Scope |
|---|---|
| 1ae3009 | Correct selector model, ordered segment validation and legacy fixtures |
| 610f3a1 | In-memory ALICE and secondary recovery, AP replay, snapshot diagnostics and strict LavEmu tests |
| bf93a8e | C12 writer verification, register evidence and [initialization graph](DSP_INITIALIZATION.md) |
| 5e69c2c | Distinguish missing phase-one and phase-two replies, malformed metadata tests |

This continuation adds no kernel patches, configuration changes or native
binaries. Existing Image and bFLT digests below were rechecked. The final
[dsp-replay.json](dsp-replay.json) SHA-256 is
`cf7fc1120c1605d1cbe08a8b5f22455702a08ce49a87020a9ea311071815a569`.
Stock input and decoded image hashes are in the [xref](AUDIO_STOCK_FIRMWARE_XREF.md).
52/52 audio checks and 148/148 emulator checks passed with the private
input. All three Linux fixtures match. The offline tools and tests are
ready for branch review. Native silicon startup remains BLOCKED. No
physical RAM artifact, menu selection or launch command is approved.

## Original kernel scope

The sole new kernel patch is patches/audio-lavemu-pcm.patch, appended to
patches/series. CONFIG_LAVEMU_PCM is a default-off bool. Only
configs/mt6261_emulator_audio_defconfig requests it. The build script uses
an isolated kernel and test initramfs. No existing defconfig or normal init
was edited. No proprietary firmware, private device records or PCM files
are part of the change.

## SHA-256 of local artifacts

| Artifact | Digest |
|---|---|
| Base Image | 315e1be37fe5bd42cea5c65db65632bd0c5f8c8aba53b222f3812d88f626929e |
| ALSA dummy Image | a34fa3c3a6a7fb9f8244a402e6d758af09f9d4c342c1a66a27b9cea81a2eb6db |
| Diagnostic Image | 406552766e0fde48e0aecd06f1c5b7750fe728b0af88f80061d457fc78d453d3 |
| lavsound-test bFLT | 5748c521f89e213f75cb14532c62f2acd33c6daba5c61a6b4de88f8cb4325528 |
| WAV from diagnostic | 4071fdb692e838b16118046b0fff886e684630e27340ab8c4a5765c1483a7216 |

At af7ac7e host checks passed 25/25 and emulator regression 140/140 with pinned
evidence present. Normal, strict and injected-error Linux runs all
delivered 960 playback and 320 synthetic capture bytes. Diagnostic object
1,280 bytes linked sections, test RAM estimate 14,880 bytes. ALSA dummy
added 80,024 linked bytes. [Log](AUDIO_BRINGUP_LOG.md) and
[budget](AUDIO_MEMORY_BUDGET.md) describe measurement limits.

## Review and merge procedure

1. Compare the proposed branch against current main with
   `git diff --stat main...feat/audio-dsp`. Coordinate with Antigravity.
   This branch depends on the base's kernel patch series, RTC profile,
   LavEmu direct entry, lavos-cc toolchain and bFLT audit.
2. Reconcile concurrent changes in patches/series and kernel_probe.py
   on a separate integration branch. Keep the PCM hook optional. Verify
   the patch applies with zero fuzz and stays disabled in physical builds.
3. Rerun the log commands with matched Image and ELF, then the agreed
   integrated USB, LCD, keypad, MMC, LED and native userspace regressions.
   Present the diagnostic-only scope for review before maintainer merge.
4. Keep [physical tests](AUDIO_PENDING_TESTS.md) gated. Loader differences
   and missing live dispatch evidence prevent production startup, playback
   and recording. No physical command is approved by this package.
