# Audio bring-up log, 2026-12-26–27 IST

Base 4241aa7. Read docs/HANDOFF.md and the pinned legacy evidence at
630d5e3652751ba615e855f7d25c2177e86890c7. Linux 3.18.140 upstream
6b1ae527b1fdee86e81da0cb26ced75731c6c0fa, ARM GCC 16.2.0, binutils
2.47.20260726, Python 3.14.10, Unicorn 2.1.4 and Capstone 5.0.7.
No physical devices accessed.

## Commands

From the audio worktree. Inputs below are existing read-only trees.
Use equivalent local kernel and uClibc-ng sysroot paths on another host.

```fish
set -lx GIT_OPTIONAL_LOCKS 0
set -lx KERNEL_SRC /home/armevox/linux-mt6261/build/linux-3.18.140
set -lx LAVOS_SYSROOT /home/armevox/linux-mt6261/build/toolchain-nommu/sysroot
set -lx PYTHONDONTWRITEBYTECODE 1
python3 tools/audio/stock_audio.py --check-loader /home/armevox/lava/dump.bin
python3 -m unittest discover -s tools/audio
python3 tools/audio/dsp_trace.py tools/audio/stuck-init.jsonl
tools/audio/build_guest.sh
python3 tools/mt6261/audit_bflt.py build/audio/lavsound-test --min-stack-bytes 4096
python3 tools/audio/guest.py --wav build/audio/guest.wav
python3 tools/audio/guest.py --inject-xruns
python3 tools/audio/guest.py --profile strict --instructions 12000000
python3 tools/audio/decode_bench.py
env PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests
```

The last command assumes the pinned submodule is populated. In this isolated
worktree the first run failed only the missing evidence path check (139/140).
Reran against a temporary copy of emulator/ with the audio tree's docs, tools,
configs, patches, scripts and userspace linked and references linked to the
read-only pinned tree. All 140 passed. No submodule content was committed.

## Results and failures

1. HOST_VALIDATED. The report snippets include AUDSTART ctl=1 TIMEOUT.
   The 50 ms JSONL fixture is synthetic, not a recovered transcript.
   Expected result STUCK_INIT, exit 3. Input errors exit 2, reported source
   errors 4. A zero exit denotes a completed analysis without these errors,
   never proof of readiness. Use one ordered trace per attempt. See the
   analyzer EVENT_FIELDS for the strict schema. A candidate requires sampled
   READY and START even though polling may miss them.
2. HOST_VALIDATED. Twenty-five tools tests passed including descriptor,
   Thumb conditional-branch, timeline reset/timeout, and decoder checks.
   The primary arithmetic and input comparisons are in stock-inputs.txt.
   Secondary dispatch and scheduler state remain unresolved. See
   AUDIO_STOCK_FIRMWARE_XREF.md for the failed raw decoder trials.
3. HOST_VALIDATED. The initial C utility build needed sys/ioctl.h. Final
   bFLT audit passed, 73 relocations, no issues. Linker warnings include
   missing GNU-stack metadata in pr-support.o and RWX load segments. No
   changes to the shared toolchain. The paired ALSA build is documented
   separately in AUDIO_MEMORY_BUDGET.md.
4. Initial guest stopped reading 0xa0710014 because the selected base
   defconfig probes RTC. Enabled the existing virtual RTC profile
   (cpu.py:96–100) in the harness. No new MMIO responses. First successful
   guest was then strengthened with explicit release, missing STOP logging
   and single-retry xrun checks. Use only the final hashes below.
5. EMULATOR_VALIDATED. Final accelerated [normal](normal.json) and
   [fault](xrun.json) runs reproduced exactly on rerun. The [strict](strict.json)
   cross-check matched the PCM digest at 4,676,127 instructions. Events are
   operation, emulator instruction counter, and free pages. Accelerated counts
   are estimates. The harness observes the final release signal, then stops
   before userspace resumes. No USB shell or device coexistence claim.

## Test protocol

Only the opt-in kernel defines lavemu_pcm_port in ordinary BSS. The harness
locates it from the matching ELF. Request, acknowledgement and free-page
count are three 32-bit words followed by 160 sample bytes. There is no
MT6261 register mapping. A missing synchronous reply yields ETIMEDOUT.
BEGIN=1, PLAY=2, CAPTURE=3, STOP=4, FINISH=5 are local test operations.
A mutex serializes the single open stream. FORMAT reports 8000/1/16/160.
The explicit COMPLETE ioctl stops the second run. Release clears the buffer.

Each pass checks exclusive open, wrong lengths, three signed ascending
periods and one generated capture period. Two runs give 480 playback frames
and 160 capture frames. Fault injection returns a synthetic EPIPE before
the first write and read transfer. The client retries once. This exercises
error handling independently of the host queue's silence/drop recovery.
The queue advances by explicit periods only. WAV is written only on request
and read back using the standard wave parser for exact format and data checks.

## DSP continuation, 2026-12-27 IST

Resumed af7ac7e on feat/audio-dsp. Same Python 3.14.10, Unicorn 2.1.4
and Capstone 5.0.7. Stock inputs were read privately. Ghidra was unavailable.
Earlier raw decoder attempts lacked translated dictionary and wrapper
context. Recovered both from the primary, pinned format notes and
instruction analysis. See [decoder provenance](AUDIO_STOCK_FIRMWARE_XREF.md).

```fish
set -lx PYTHONDONTWRITEBYTECODE 1
set -lx MT6261_STOCK_DUMP /home/armevox/lava/dump.bin
python3 tools/audio/dsp_load.py $MT6261_STOCK_DUMP docs/audio/stock-inputs.txt
python3 tools/audio/stock_replay.py $MT6261_STOCK_DUMP | cmp - docs/audio/dsp-replay.json
python3 -m unittest discover -s tools/audio
python3 tools/audio/dsp_init.py tools/audio/init-timeout.json
env PYTHONPATH=emulator python3 -m unittest discover -s emulator/tests
python3 tools/audio/guest.py | cmp - docs/audio/normal.json
python3 tools/audio/guest.py --inject-xruns | cmp - docs/audio/xrun.json
python3 tools/audio/guest.py --profile strict --instructions 12000000 | cmp - docs/audio/strict.json
arm-none-eabi-size build/audio/guest/vmlinux build/audio/guest/drivers/misc/lavemu_pcm.o
python3 tools/mt6261/audit_bflt.py build/audio/lavsound-test --min-stack-bytes 4096
sha256sum build/audio/guest/arch/arm/boot/Image build/audio/lavsound-test docs/audio/dsp-replay.json
```

* **HOST_VALIDATED.** 52/52 with local input, 49 passed and 3 optional
  skips without it. Six selector and 15 table records verified. Thirteen
  compressed segments returned zero and consumed and produced the recorded
  sizes. Two were stored directly. Changed selector, length and offset
  rejected. Timeout fixture returns 3 with INIT as sole observation and
  hardware_success false. Loader failures -1/-2 override cached success.
* **EMULATOR_VALIDATED.** 148/148 including all original 140. Used the
  same temporary-copy layout documented above, with only references
  linked to the read-only pinned parent checkout. Eight added tests
  cover strict ArmCpu execution and host preflight. The four private
  instruction tests require the image. No new default peripheral responses.
  Neither a synthetic ACK nor a generated READY is used to satisfy a poll.
* All three Linux JSON reports matched the committed baseline byte for byte.
  Image and bFLT hashes unchanged, bFLT audit passed with 73 relocations.
  No firmware bytes, disassembly dumps, kernel artifacts or live audio
  captures entered Git. No physical access was attempted.
