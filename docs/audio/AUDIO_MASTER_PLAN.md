# LavOS audio campaign

Worktree linux-mt6261-audio, branch feat/audio-dsp, base 4241aa7. Linux
3.18.140 ARM NOMMU. No modifications to existing device profiles. All
physical audio paths remain disabled. Start with [acceptance](AUDIO_ACCEPTANCE.md)
and [integration](AUDIO_INTEGRATION.md) for the current results.

## Evidence vocabulary

UNKNOWN means evidence is absent or inconclusive. HYPOTHESIS is a proposed
explanation. SOURCE_SUPPORTED covers cited code, static firmware analysis
and attributed historical reports. IMPLEMENTED denotes available code.
HOST_VALIDATED applies to host tests or build checks. EMULATOR_VALIDATED
requires a guest result with a declared model. HARDWARE_VERIFIED requires
attributable physical logs. HARDWARE_PENDING awaits coordinated testing.
BLOCKED names a missing prerequisite. No current audio result is
HARDWARE_VERIFIED. Historical observations remain attributed to their authors.

## Roadmap

| ID | Scope and decision | Evidence or next dependency |
|---|---|---|
| AUD-01 | Map ARM control, DSP services, digital and analog paths | [Hardware](AUDIO_HARDWARE_SPEC.md), [registers](AUDIO_REGISTER_MAP.md). Exact fields still incomplete. |
| AUD-02 | Recover stock loader and table ownership | [Cross-references](AUDIO_STOCK_FIRMWARE_XREF.md). Secondary recovered. Resolve live service options and source mapping. |
| AUD-03 | Distinguish ROM reply, task startup and consumption | [INIT investigation](AUDIO_DSP_RESEARCH.md), offline checkpoint analyzer. Missing runtime dispatch. |
| AUD-04 | Prefer the stock DSP-managed DPRAM sink if ownership is proven | No evidenced bypass. Slot 5 identified. Confirm live lane, pointer units and bounds first. |
| AUD-05 | Exercise native guest writes and restart | Synthetic endpoint only. Physical playback blocked by AUD-03/04 and route review. |
| AUD-06 | Exercise bounded reads from synthetic capture | No physical microphone access. ADC, source selection and termination unresolved. |
| AUD-07 | Temporary character device for diagnostic images. Aim for ALSA PCM | [Budget](AUDIO_MEMORY_BUDGET.md). ALSA dummy compiled separately. |
| AUD-08 | LavEmu model and deterministic Linux test | [Commands and results](AUDIO_BRINGUP_LOG.md). No DSP status fabrication. |
| AUD-09 | Native diagnostics, regression, performance and integration | Planning designation for the remaining campaign sections. The request supplied no separate AUD-09 specification. |

## Transport decision

SOURCE_SUPPORTED by pinned audio_pcm.h:11–38, audio_pcm.c:460–552,573–654,
775–812 and reports/AUDIO_RESEARCH.md §5. The available producer is an
ARM copy of 16-bit samples into DSP DPRAM. The stock sink and legacy
ping-pong implementation provide leads. A valid length alone cannot grant
ownership. A fallback, ARM-preloaded descriptor or nonmoving cursor must
never permit physical output. Confirm two nonoverlapping slots clear of
mailboxes, reserve their full spans, observe DSP progress, then prove the
producer cannot overwrite the active slot. Confirm barriers and visibility
on the actual mapping. Keep PCM copy endianness separate from the BE24/BE16
loader. No rate, channel layout, slot wrapping, DMA coherency or refill IRQ
is verified for Linux. The legacy fallback 16 kHz setting proves no rate.

Polling a documented service flag would simplify bring-up. No verified
FIFO data/level pair, threshold IRQ, DMA request or ARM DAC route was
found. A legacy beep and an FM tune do not justify those alternatives.
The first physical candidate therefore remains BLOCKED. ALSA should report
only confirmed formats, implement prepare/trigger/pointer and bounded
period notification, stop on lost ownership, synchronize handlers before
free, and avoid mandatory mmap on NOMMU. Keep WAV and compressed decoders
above the transport. Voice, FM and telephony require independently reviewed
routing and exclusivity. No mixer controls are authorized by this evidence.
