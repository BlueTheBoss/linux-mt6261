# Lava A3 / MT6261 Audio Hardware Spec (Evidence-Bounded)

## Scope and confidence

This spec is for the MT6261 on the Lava A3 project. It describes what can be
supported by the pinned reference tree and the legacy written probe history. No
hardware was connected or touched for this task. The pinned legacy source is
`/home/armevox/linux-mt6261/references/re-mt6261` at
`630d5e3652751ba615e855f7d25c2177e86890c7`; primary project handoff read from
`/home/armevox/linux-mt6261-audio/docs/HANDOFF.md`.

**SOURCE_SUPPORTED** means code and comments show the path/configuration;
**HARDWARE_PENDING** means legacy notes claim an on-device result but this pass did
not reproduce it; **HYPOTHESIS** is an interpretation; **UNKNOWN/BLOCKED**
means a safe implementation needs further evidence. A checked-in write is not
proof that playback works.

## Functional blocks and data path

### DSP, memory, and control

- **SOURCE_SUPPORTED:** The application processor (ARM7) controls a separate
  DSP-facing memory and handshake path. The source names `0x82000000` as DSP PM,
  `0x82100000` as DM3, and `0x82200000` as DSP DPRAM/shared region
  (`firmware/hal/audio_pcm.h:11-19`). PM payload writes use 24-bit values packed
  into 32-bit stores; DM/DPRAM use 16-bit words (`audio_pcm.c:664-700`).
- **SOURCE_SUPPORTED:** An AP PCM ring descriptor is represented by bank,
  starting word offset, and samples/frame in 16-bit DPRAM words at
  `0x82207E6C/6E/70`; a cursor and control state live at `0x82207E10/0C`
  (`audio_pcm.h:15-25`). The source's intended control transitions are
  `IDLE → INIT → READY → START → RUNNING`; stop uses IDLE and can request ABORT
  (`audio_pcm.c:775-811`).
- **HARDWARE_PENDING:** The legacy probe log says cold boot/ROM island handshake
  acknowledges, but the DSP PCM control stays at INIT, descriptor geometry and
  cursor stay zero, and samples are inaudible. This was still the status after
  the AP start request and data initialization (`docs/HW_PROBES.md:196-220,
  338-349,460-471,540-551`). It is not evidence that Linux can play audio.
- **UNKNOWN:** DSP core execution contract, active vector/entry convention,
  complete DSP image and task scheduler init, the exact relation of PM/DM/shared
  maps, DMA/FIFO topology, and whether a DSP-to-CPU interrupt is mandatory.
  Legacy notes identify IRQ number `0x1F` as DSP2CPU (`mt6261.h:384`) but do not
  demonstrate an audio IRQ servicing path.

### AFE and digital output

- **SOURCE_SUPPORTED:** AFE-related clock setup is modeled by six source modes;
  mode 0 is commented as playback, mode 3 as voice/8 kHz, mode 5 as off. The
  routine updates several clock words and a separate gate at `0x82CE0000`
  (`audio_pcm.c:330-363`, `audio_pcm.h:6-9`). Those comments are useful
  implementation clues, not an independently verified clock specification.
- **SOURCE_SUPPORTED:** The later PCM route code configures an analog-side
  sequence around `0xA07200xx`, then touches `0x82CD0000` route words and
  `0x82CD0210/214`, with a corresponding partial disable sequence
  (`audio_pcm.c:365-390`). Playback setup programs rate-related and DSP
  configuration words, frame count, and flags before asking the DSP to start
  (`audio_pcm.c:412-457,495-555`).
- **HYPOTHESIS:** The intended normal playback direction is decoded/PCM samples
  in a DSP ring → DSP audio processing → audio mixed-signal DAC/analog output.
  The reference report describes this chain, but the AP's PCM path has not been
  demonstrated to work (`docs/reports/AUDIO_RESEARCH.md:14-36`).
- **UNKNOWN:** Exact AFE register field meanings, supported sample rates/format
  combinations, clock rates and ppm accuracy, oversampling, stereo/mono mapping,
  gain/mute/power sequencing for each endpoint, and whether the route code's
  `spk_mode=0` corresponds to earpiece or headphones. Never infer codec register
  names from neighboring addresses alone.

### Analog speaker path

- **SOURCE_SUPPORTED:** Speaker amplifier controls are accessed as 16-bit PMU
  words from `0xA0700D00`. Source comments identify CON0 bit 0 as enable,
  CON0 bits 5:4 as a 2-bit volume field, and CON7 bit 8 as bias/power-good. The
  legacy path powers the amp, delays, programs CON3/CON6/CON7 and volume, then
  mutes by clearing enable (`audio.c:25-35,65-79,107-124`).
- **SOURCE_SUPPORTED:** GPIO2 is configured as an external PA enable. The legacy
  beep function toggles the speaker enable in a timed loop; its comment says
  this is a square-wave amp-switching path because stock DSP/ABB setup was not
  available there (`audio.c:60-63,127-157`). Thus “beep works” is not PCM
  playback evidence.
- **HARDWARE_PENDING:** The handoff reports audible beeps (`linux-mt6261-audio/docs/HANDOFF.md`,
  Peripheral inventory / Audio). The report is inherited; no audio log was
  supplied in this task.
- **UNKNOWN:** External PA electrical characteristics, GPIO2 necessity/polarity
  across board revisions, speaker load/maximum level, pop/click behavior,
  thermal limit, and board-specific amp tuning. Do not drive amp at full scale
  by assumption.

### Headphone, earpiece, microphone and capture

- **SOURCE_SUPPORTED:** Route helper accepts a speaker-mode parameter and changes
  one selection mask in AFE/analog setup (`audio_pcm.c:365-390`). The current
  PCM init calls it with `spk_mode=1` (`audio_pcm.c:512`).
- **UNKNOWN:** There is no reviewed implementation proving headphone insertion
  detect, headphone driver enable/volume, earpiece routing, microphone bias,
  ADC input selection, capture ring setup, or record/capture DMA. No capture
  path was found in the checked source. The handoff says analog FM route remains
  unresolved, and does not establish a working headset audio path.
- **BLOCKED:** Do not perform mic or analog tests within this task. A future safe
  validation needs board revision/schematic or conservative documented test
  points, a current-limited setup, and owner-authorized procedure. Do not infer
  input pinouts or bias settings from a generic MT6261 technical brief.

### FM receiver and audio route

- **SOURCE_SUPPORTED:** FM is controlled over internal FSPI at base
  `0xA0260000`; source defines 16-bit command/register/value/readback/reset
  words and bounds command polling (`firmware/hal/fm.c:20-27,47-90`). Init
  enables VCAMA, resets the interface, clears the FSPI gate at
  `0xA0010328 bit14`, waits, then applies receiver setup (`fm.c:157-188`).
- **HARDWARE_PENDING:** Handoff says tuning/RSSI hardware was verified on 2026-12-23
  but audio routing was not (`linux-mt6261-audio/docs/HANDOFF.md`, Peripheral
  inventory / FM). Detailed legacy notes also place audio routing as the open
  part (`docs/HW_PROBES.md:350-379`).
- **UNKNOWN:** FM's analog output or digital I2S path to AFE/DAC, pin routing,
  audio mute/gain, and whether FM audio requires the DSP PCM service. Do not
  claim “FM audio works” from successful tune/RSSI alone.

## Clocks, reset, IRQ, FIFO and DMA

- **Clocks — SOURCE_SUPPORTED:** Both a legacy one-shot clock-gate sequence and
  a later stock-derived mode table exist. They are not equivalent evidence:
  the one-shot writes in `audio.c:55-58` are explicitly cautioned as unverified
  in `docs/reports/AUDIO_RESEARCH.md:147-154`; mode routine is in
  `audio_pcm.c:330-363`. New driver initialization should preserve this
  discrepancy as unresolved until a known-good trace resolves exact sequence.
- **Reset — SOURCE_SUPPORTED:** DSP cold boot writes `0x82CC0100`, repeatedly
  writes reset/control values to `0x83030000`, and initializes two slot records
  at `0x82CC0000..1C` (`audio_pcm.c:220-243`). Later handshake sends a boot
  control word and waits for flag `0x8888` (`audio_pcm.c:703-758`). **UNKNOWN:**
  exact reset domains, reset polarity, minimum timing, and what state must be
  preserved. This is not yet a Linux reset-controller spec.
- **IRQ — SOURCE_SUPPORTED:** CIRQ header defines DSP2CPU source `0x1F`, while
  generic IRQ code uses encoded status and EOI (`mt6261.h:300-348,384`,
  `irq.c:98-149`). **UNKNOWN:** actual audio interrupt source/status bit,
  enable/ack ordering, and whether current code needs interrupts or polls.
- **FIFO/DMA — UNKNOWN:** No direct audio FIFO or DMA engine configuration was
  found in the selected source. The AP writes PCM data to shared DSP memory in
  software. This does not prove the silicon lacks a DMA/FIFO; it only means a
  Linux implementation cannot currently be specified from these sources.

## Existing capability and failure boundary

1. A speaker amp control and timed amp-toggle beep are implemented in the
   legacy firmware. Handoff reports beep behavior; precise independent logs are
   absent here.
2. FM receiver initialization/tuning/RSSI are reported working, but FM audio
   route is not established.
3. The AP-side PCM/DSP source includes extensive setup and handshake code, but
   legacy probe notes report DSP PCM state stuck at INIT and no geometry/cursor
   movement. Do not advertise PCM/music/capture support based on these functions
   existing.
4. No safe hardware test was run as part of this report. No register was read or
   written live.

## Public documentation / licensing boundary

A web search found an MT6261D technical brief mirror. The document identifies
itself as MediaTek confidential/proprietary, so it was not treated as an
openly redistributable register reference and no vendor text, tables, or values
were copied into this report. No public, permissively licensed MT6261 audio
register manual was identified during this pass. The local `lava/refs` tree
contains MT6261 scatter/boot references and generic fernly clock-gate code, but
no separate audio hardware manual. The selected legacy source contains
reverse-engineered implementation clues; verify licensing before copying it
into a new kernel driver and do not copy stock firmware arrays/blobs.

## Recommended evidence gates before Linux driver work

1. Obtain a board-specific, licensed audio/PMIC reference or a trustworthy
   stock register trace with provenance. Resolve `0x82CD...` route fields,
   `0x82CE0000` gate behavior, `0xA072...` control meanings and endpoint select.
2. Identify DSP code/task startup mechanism and prove a transition past INIT.
   Keep raw host/device logs separate from conclusions; include tool/build
   identity and exact image hash.
3. Establish IRQ-vs-polling behavior and any required DSP event path; inspect
   DMA/FIFO resources only from a safe documented map.
4. Only after that, run low-level audio tests with a reviewed safe analog setup.
   Separately validate speaker, headphones/earpiece, FM route, then capture. Do
   not use microphone or analog test paths until explicitly authorized.

## Updated ARM service evidence

The [decoded dependency graph](DSP_INITIALIZATION.md) supersedes the
initial absence of stock dispatch evidence. There is a conditional ARM
service path through a registered DSP2CPU handler, event slot 5 and the
L1Audio HISR. The logical interrupt ID is translated before controller
access. No observed data establishes the runtime mapping, DSP producer
of READY, or an independent PCM FIFO. Capture and analog limits above
are unchanged.
