# Audio memory and PCM path budget

HOST_VALIDATED paired Linux 3.18.140 NOMMU builds and a separate
EMULATOR_VALIDATED synthetic guest. The latter replaces the serial init
with a small test process. No measurement describes physical audio.

## Static size delta

| Artifact | Base | ALSA | Delta |
|---|---:|---:|---:|
| `arch/arm/boot/Image` bytes | 1,002,656 | 1,078,976 | +76,320 |
| `vmlinux` file bytes (ELF with symbols) | 1,401,116 | 1,503,704 | +102,588 |
| `arm-none-eabi-size` text | 923,196 | 999,376 | +76,180 |
| data | 73,476 | 76,084 | +2,608 |
| BSS | 48,156 | 49,392 | +1,236 |
| text+data+BSS | 1,044,828 | 1,124,852 | +80,024 |

The on-disk `vmlinux` delta includes ELF metadata/symbols and is not the runtime RAM delta. The `Image` delta is the direct flat-image comparison; linked text+data+BSS is a separate static memory indicator. Neither accounts for runtime allocations, initramfs residency, bootloader reservations, stacks, DMA, or device-specific reservations.

Prepared ALSA objects: `sound/core/built-in.o` is 77,418 bytes by `arm-none-eabi-size` (text 74,954, data 1,336, BSS 1,128); `sound/drivers/snd-dummy.o` is 5,514 bytes (4,130 / 1,280 / 104). These object totals are explanatory only and overlap the final kernel totals; do not add them again to the image delta.

Configured DRAM window is `0x003FB000` = 4,173,824 bytes at base zero (`build/audio/alsa.config:16-19`; generated `build/audio/alsa/.config:233-234`). Subtracting the flat Image leaves 3,094,848 bytes for every other use, as a simple upper-bound calculation only. The project handoff reports 4 MiB physical PSRAM but explicitly requires reservations and measured usable RAM (`docs/HANDOFF.md`, Hardware baseline / Memory and performance budget). Actual Linux headroom is not established here.

## What the ALSA config provides

- **SOURCE_SUPPORTED:** The ALSA fragment enables `SOUND`, `SND`, `SND_DRIVERS`, and `SND_DUMMY` (`build/audio/alsa.config:99-103`). The resolved config has `SND_PCM=y`, `SND_TIMER=y`, `SND_DUMMY=y`, `SND_SOC` disabled, `MMU` disabled, `SLOB=y`, `CPU_ARM7EJS=y`, and `HZ=100` (`build/audio/alsa/.config:126,179,216,261,563-593`). No MT6261 AFE/PCM ALSA backend is selected.
- **SOURCE_SUPPORTED:** The ALSA build log shows PCM core objects compiled and linked, then `sound/drivers/dummy.o`, and finally `arch/arm/boot/Image` (`build/audio/alsa.log:416-688,704-705,1171-1175`). The base log records the corresponding image build without the sound core (`build/audio/base.log:1211-1228`). This proves artifact construction only, not card registration or stream operation in a guest.
- **SOURCE_SUPPORTED:** Generic ALSA PCM core can represent periods and buffers (`sound/core/Makefile:13-34`; PCM Kconfig requires timer support at `sound/core/Kconfig:5-7`). The configured dummy card supports U8/S16_LE, 5.5–48 kHz, one or two channels, buffers up to 64 KiB and periods 64 B–64 KiB (`sound/drivers/dummy.c:48-59,525-542`). It is not a LavOS device driver.
- **SOURCE_SUPPORTED / limitation:** Dummy playback uses a timer for position/period callbacks. In this resolved config `CONFIG_HIGH_RES_TIMERS` is absent, so the dummy chooses its jiffies system timer (`dummy.c:250-323,563-575`). Its default `fake_buffer=1` sets `dma_bytes` without allocating a PCM buffer in hw_params (`dummy.c:71,544-560`); the driver is a software timing/test sink, not audio output. Its capture path cannot establish microphone or DSP capture behavior.
- **HARDWARE_PENDING:** No ALSA SoC component/DAI/codec, MT6261 PCM/AFE DMA or IRQ integration is present in this config. A real Linux PCM device still needs an MT6261-specific backend that owns clocks/route, ring/buffer memory, pointer accounting, IRQ or timer completion, and recovery. The legacy DSP INIT issue remains a separate blocker; ALSA core does not solve it.

## Period, latency, and bounded streaming

The requested synthetic format is 8,000 mono S16_LE samples/s: 16,000 bytes/s. One 80-sample period is 160 bytes / 10 ms; two periods are 320 bytes / 20 ms. This is a compact, deterministic exchange window. The provided diagnostic `tools/audio/lavsound-test.c` fixes 160-byte periods, writes three periods per run, validates one returned synthetic capture period, and has no codec or physical-audio path (`tools/audio/lavsound-test.c:12-16,81-110,113-164`). The prepared bFLT `build/audio/lavsound-test` is 10,936 bytes on disk; it is userspace test code, not the kernel driver.

At `HZ=100`, one jiffy is 10 ms. A 10 ms ALSA dummy period therefore aligns with one scheduler tick in this config, with actual callback timing still subject to scheduling/IRQ delay. This does **not** demonstrate a measured 10 ms latency. The synchronous synthetic character-device exchange has no audio clock, and its period writes are protocol tests rather than a continuously scheduled ring. For real PCM, select period/buffer sizes from a measured target and instrument underruns; two periods alone only define the proposed 20 ms buffering budget.

The ALSA dummy defaults permit buffers far larger than the 320-byte synthetic ring and use fake backing memory; they do not impose the desired bound or reproduce the LavEmu queue policy (`dummy.c:48-59,71,544-560`). A purpose-built ALSA backend or an explicit userspace/plugin bridge would need to cap queued frames and define overrun/underrun behavior. Do not equate `SND_DUMMY` with the separate `/dev/lavemu-pcm` diagnostic protocol.

## Decoder feasibility

- **HYPOTHESIS (low-risk scope):** Streaming already-decoded PCM WAV frames through a two-period userspace buffer is plausible from arithmetic alone: the audio payload buffer is 320 bytes, plus small WAV header/parser state. Incremental parsing can avoid loading a whole track into RAM. This is not a measured Linux userspace budget or performance result.
- **UNKNOWN:** No Linux WAV/MP3/AAC decoder is built or benchmarked in the listed audio artifacts. The diagnostic writes fixed test samples and reads synthetic capture; it is not a decoder (`tools/audio/lavsound-test.c:81-110`). The old firmware's WAV path is separate code and does not establish a Linux NOMMU library/API or CPU cost.
- **UNKNOWN / memory gate:** The flat kernel image is about 1.08 MB against the configured 4.174 MB DRAM window, before all other runtime needs. Initramfs/user process memory, heap fragmentation under SLOB, stack sizes, DMA/coherency, and playable-track buffering need runtime measurements. Do not infer that MP3/AAC decode fits or meets timing from image size.
- **HYPOTHESIS:** Start with a tiny static BFLT client that opens an actual ALSA PCM device only after a real driver exists; parse PCM WAV incrementally and maintain a capped period queue. Measure resident memory, stack high-water, CPU per period, playback timing, and XRUN counts. Add compressed decoders one at a time only after resource measurements.

## Command record

Build from the repository root using the kernel source environment in AUDIO_BRINGUP_LOG.md.

```sh
mkdir -p build/audio
cp configs/mt6261_emulator_rtc_slob_no_pty_defconfig build/audio/alsa.config
printf '\nCONFIG_SOUND=y\nCONFIG_SND=y\nCONFIG_SND_DRIVERS=y\nCONFIG_SND_DUMMY=y\n# CONFIG_SND_SUPPORT_OLD_API is not set\n# CONFIG_SND_VERBOSE_PROCFS is not set\n' >> build/audio/alsa.config
make build CONFIG=configs/mt6261_emulator_rtc_slob_no_pty_defconfig BUILD_DIR=$PWD/build/audio/base
make build CONFIG=build/audio/alsa.config BUILD_DIR=$PWD/build/audio/alsa
```

Read-only measurement commands run:

```sh
stat -c '%n %s bytes' build/audio/base/vmlinux build/audio/alsa/vmlinux build/audio/base/arch/arm/boot/Image build/audio/alsa/arch/arm/boot/Image build/audio/lavsound-test
arm-none-eabi-size build/audio/base/vmlinux build/audio/alsa/vmlinux
arm-none-eabi-size build/audio/alsa/sound/core/built-in.o build/audio/alsa/sound/drivers/snd-dummy.o
file build/audio/base/vmlinux build/audio/alsa/vmlinux build/audio/base/arch/arm/boot/Image build/audio/alsa/arch/arm/boot/Image build/audio/lavsound-test
rg -n 'CONFIG_(SND|SOUND|MMU|SLOB|CPU_ARM7EJS|HZ|HIGH_RES_TIMERS|SND_SOC)' build/audio/base/.config build/audio/alsa/.config build/audio/alsa.config
```

Results: base/ALSA Images are 1,002,656 / 1,078,976 bytes; `vmlinux` sizes 1,401,116 / 1,503,704 bytes; ALSA PCM core and dummy object sizes as above. `file` identified both vmlinux files as statically linked ARM EABI5 ELF, Images as raw data, and `lavsound-test` as bFLT v4 RAM executable.

## Diagnostic measurements and architecture

* EMULATOR_VALIDATED in normal.json and xrun.json. Guest Image 1,010,912 B.
  Linked text/data/BSS 924,024 / 78,452 / 48,332 B. This includes a different
  initramfs. The standalone lavemu_pcm.o measures 1,053 / 52 / 175 B,
  including the 172-byte BSS transfer object. The audited test needs an
  estimated 14,880 B including 4,096 stack, before allocator rounding.
* si_meminfo at exchange boundaries recorded 645–646 free 4 KiB pages
  (2,580–2,584 KiB). This is a small isolated PID 1 run. It cannot replace
  the reported 864–1,252 KiB integrated workload measurements. It measures
  neither allocation peaks nor contiguous allocation capacity. No hardware
  buffer allocation, ISR cost, end-to-end latency or audio clock was measured.
* HOST_VALIDATED and EMULATOR_VALIDATED synthetic G.711 μ-law microbenchmark.
  `python3 tools/audio/decode_bench.py` checked 256 codes. One host run
  took 0.007727373 s for 2,000,000 samples. The freestanding 280-byte
  ARMv5TE image executed 67,699 strict LavEmu instructions for 2,048 samples,
  33.056 per sample including loops and checksum. This supports further
  low-cost voice experiments only. The model is not cycle accurate. No MP3,
  AAC, Linux scheduling or concurrent peripheral load was benchmarked here.
* Choose option C for virtual tests only. Option A, a minimal ALSA PCM
  driver, is preferred after hardware ownership is established. Use
  interleaved reads/writes and a bounded buffer without requiring mmap.
  Validate allocation, pointer updates and period callbacks under NOMMU.
  The measured dummy build establishes a cost comparator only. Option B,
  ASoC, needs evidence of independently controllable CPU/codec DAIs and
  clock/route dependencies. Its incremental cost remains UNKNOWN.

Repeat the budget against the reconciled integrated profile before enabling
anything on hardware. DSP memory, cache/IRQ constraints and competing
framebuffer/USB workloads remain BLOCKED on transport and device review.

## DSP continuation measurement

The existing development Image is 1,010,912 bytes. This continuation
changes no kernel, driver, userspace or defconfig inputs. Image growth
since af7ac7e is zero bytes by matching SHA-256. Remeasured vmlinux
text/data/BSS 924024/78452/48332 bytes and lavemu_pcm.o 1053/52/175
bytes (1,280 total). The bFLT audit again estimates 14,880 bytes with
a 4,096-byte stack. The synthetic period stays 160 bytes. Host decoder
workspaces are never allocated on the target.

The 3,066-byte C12 span is a DSP bank-3 destination for selector 6001.
It is not a measured PSRAM reservation for selector 24. The common
C03 and C02 source lengths of 207 and 5,073 bytes expand to 276 and
6,764 bytes of 32-bit aperture writes at three input bytes per word
(10044E84 and stock-inputs.txt). Actual shared RAM allocation, geometry,
ownership, interrupt rate and CPU cost remain UNKNOWN without a live
consumer and synchronized trace. No Linux ring allocation follows from
these segment lengths.
