# SD-001 dedicated investigation · 2026-12-26

Branch `fix/msdc-sd` from 872b8a6. [Controller findings and source
comparison](MSDC_FINDINGS.md). Only integrated RAM diagnostics. No NOR,
bootloader or SD storage changes. All SHA-256 values below are local.

## Evidence before the new campaign

Verified the integrated LED Image (1,342,816 bytes,
`5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297`)
and the SD Image against the primary checkout read-only. LED baseline
12.069 s handoff to gadget, 26.05 s total, MemAvailable 1888 KiB, Err 0.
See [physical log](HARDWARE_BRINGUP_LOG.md) for the original measurements.

| Stage 1 test and image SHA-256 | Evidence rechecked | Outcome |
|---|---|---|
| SIEN toggle and 1/2 ms reset/settle, 1372ccb37188a9d26141fdf424364d8c19944230c9adf28f74347ced1e2c12d5 | ~/lavos-hardware/sd-001/{terminal.txt,usb-trace.txt}, USB IN 13–16 | CMD0 -110 |
| 0026 purported FIFO clear, 28a7d2086e3f47dd5091a6f4aff15713a8af0c81564dc9aa554c99d27687d214 | ~/lavos-hardware/sd-001-fifo-clear/terminal-retry.txt | Same. The two terminal files are byte-identical (2b86655f01b39415048b443ed06762e0d7cfad2b69640c5221ce359f4ac5ab2d). Their content alone cannot identify the builds. The bit toggled is NOCRC |
| 0034 pull writes, 5b8d3e7181e778a18d1be34ce12b4a76d7aec32abeb56a8551e33ecf34e6d611 | ~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-sd-20261226T131348.943679Z/serial-transcript.bin (9f2f8401e96b76a4140ba6bc7214d31cf79828d62fb0f95187a7d988b6625f9c), boot.log, usb-trace.txt and loader timeline 184349 | Same, 1892 KiB available, Err 0 |

Common HW snapshot from terminal files (hex except ret)

```text
ret=-110 cmdsta=00000000 sdcsta=00008003 msdcsta=00008002 ps=01ff0008
sdcfg=50010200 cfg=0000ff21 clkacb=00000000 iocon=01280000 pad=00022222
clkcond=00000001 vmc=8443 mode4=11111111
```

MODE3 was 10000001 on the isolated builds and **11111111** on integrated
0034. Only the latter logged gate1=0000dff3 dir1=0003eec0 pullen1=00e01000
pullsel1=00201000 pupden1=000fe6c0. PS reports high CMD/DAT samples with
detection disabled, no presence proof. Reading PS can consume PINCHG.
None of these setups sufficed. Actual FIFO clear was never tested.

## Reproduction

Worktree /home/armevox/linux-mt6261-sd. Locally copied clean kernel source
into ignored build/linux-3.18.140. The source and archive checks passed
(v3.18.140 6b1ae527b1fdee86e81da0cb26ced75731c6c0fa, GCC 16.2.0,
binutils 2.47.20260726). Checked the pinned legacy transport Unlicense,
kept the local detached reference private. No external code imported.
Used Capstone 5.0.7 and Thumb disassembly with literal pool resolution.
Example commands from the worktree in fish

```fish
cd /home/armevox/linux-mt6261-sd
set -lx TMPDIR $PWD/build/tmp
python3 tools/firmware_literal_xrefs.py references/re-mt6261/dump.bin --map-va 0x10000000 --code-va 0x10037fbc --code-size 0xde --mode thumb --mmio-start 0xa0130000 --mmio-end 0xa0130090
arm-none-eabi-objdump -D -b binary -marm -Mforce-thumb --adjust-vma=0x10000000 --start-address=0x10037fbc --stop-address=0x1003809a references/re-mt6261/dump.bin
arm-none-eabi-objdump -D -b binary -marm -Mforce-thumb --start-address=0x4b0 --stop-address=0x524 references/re-mt6261/brom.bin
tools/mt6261/build_mtk_dump_hold.sh
mkdir -p build/out/mt6261-usb-serial/host-tools
gcc -pthread -O2 -Wall -Wextra -Werror tools/mt6261/usb_serial_terminal.c -lusb-1.0 -o build/out/mt6261-usb-serial/host-tools/usb_serial_terminal
set variant clock
set out $PWD/build/out/mt6261-usb-dev-sd-$variant
make build CONFIG=configs/mt6261_usb_dev_sd_{$variant}_defconfig BUILD_DIR=$out MT6261_BUILD_DIR=$out
and make mt6261-stage-diagnostics MT6261_BUILD_DIR=$out
and python3 tools/mt6261/audit.py $out
and python3 tools/lavflash.py --list-images
```

The literal scan finds 10037fe8 and 10038062 loading A0130000. Follow
the actual accesses in the findings. Local BROM SHA-256
`7409a962a9e331aa8b5bd4e1d87a2d88cc0f2d0195c7a72f1165d4d1936b8d61`.
BROM 04be–04d0 enables **UPLL** via halfword RMW A0170140 then uses
halfword stores 8008 and 9010 to CONDC. This matches the low half of
SD-001A's reading. It differs from stock BL1's MPLL and word-width setup.
This does not prove either access width universally safe.

Both trace configs derive from mt6261_usb_dev_led_defconfig. The linked
initramfs path differs. LCD printk, framebuffer, input, LED, USB serial,
fast checkpoints remain. MMU, legacy PTYs, diagnostic pulses, MTD, MMC
and BLOCK are off. Both traces stop unconditionally after CMD0. Build
logs build/<variant>-build.log retain upstream compiler warnings including
setup.c array bounds and the RWX segment warning. Check build/<variant>-audit.log
and each handoff directory. Common 556-byte stage SHA-256
`2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.

## SD-001A · physical CMD0 timeout

Hypothesis from stock BL1 10001cf0, legacy hal/lcd.c:228–231 and the
manual clock table. RAM boot may lack the parent clock despite gate
clear. Patch 0035 samples clock state, CFG before reset and before
software deassertion, and SDC_STA before, just after and at exit from
CMD0. No extra CMDSTA reads, logging only after the wait. Removed the
unsupported pull RMWs and NOCRC pulse. No causal attribution to either
cleanup. With -EBUSY the launch and first samples would be unused zeroes.

- Variant `clock`, Image 1342816 bytes
  `3c743e11ce310710e0e62c67550312f9ee77f0ba846dc3c97a8709ccf7b2d91a`,
  package 1342832 bytes
  `c42d2e4a325ee8b9539852cd2dd3878e70acceed9de3b59d4be61b211a9c192f`,
  CRC32 a80585c9. Audit and LavFlash discovery passed, linked span
  1432408 bytes. Object offsets 194/198 read stale statuses, 19c/1a0
  store argument/command, 1c0 reads status and 1c8 samples busy (hex).
  Local host harness build/check-poll.py exercised the actual send routine
  with mocked reads, time and writes. Eight cases passed with trace on
  and off (busy, immediate/delayed ready, zero, timeout, CRC, ready+CRC,
  all three). This tests software only.
- First LavFlash launch failed before BROM identification (`unexpected
  response`, no readbacks). Host driver detach attempted. No kernel
  result. build/state/lavflash/sessions/ram-mt6261-usb-dev-sd-clock-20261226T132838.848305Z,
  loader build/out/mt6261-usb-dev-sd-clock/hardware/linux-ram-20261226-185838.
- Owner boot succeeded. Loader linux-ram-20261226-190130 under the same
  hardware directory, matching package/stage readbacks, BROM 05,
  HW 6261:8000 SW CB01:0001. Original ~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-sd-clock-20261226T133130.334670Z.
  Private snapshot in build/evidence/SD-001A during console use.
  serial-transcript.bin SHA-256
  `5e7f015e827ec888fed225310cd4bc06c58cd7c723e4757f9fad579cbca8d066`,
  usb-trace.txt
  `b08bbbfa326b886b0f5c0bb1f69aa98381056110a97b8c8f9abc5e0f301d1910`.
  Reassembled USB IN payloads match owner output including 64 A + 48 B.

```text
SD-001A mpll=2800 conda=00000010 condc=00009010 gate1=0000dff3 condd=00000001
SD-001A cfg inherited=04000020 reset+1ms=04000023 final=0000ff21 sdcfg=50010200
SD-001A CMD0 ret=-110 first=00000000 cmdsta=00000000 sta=00008000/00008003/00008003
```

High confidence in samples. MPLL bit 0 clear, STDBY already present,
reset bit 1 still set at the nominal 1 ms sample. Backend entered busy
and stayed there. No frontend busy at the three sample times. This
narrows the problem to completion after launch, without proving clock
loss, reset failure or wire state. Handoff start to detection 12.108 s
(200467.793914 minus 200455.685893), LavFlash loader 25.538 s.
MemTotal/Free/Available 2632/2120/1888 KiB, Slab 372, KernelStack 120.
GPT1 2925, USB 174, Err 0, uptime 34.40 s. Existing initial console
warning preceded successful userspace USB. No long-duration stability claim.

## SD-001B · inherited clock control

Hypothesis (medium). Stock's CONDD override at 10010656–5e may require the
earlier BL1 MPLL setup, absent in A. The Ultra700 PLL header identifies
a selector but does not establish polarity. Patch 0036 **omits** the
CONDD RMW entirely and changes the trace label. No PLL, replacement
selector, pad, delay, reset or command change. Preserving the handoff is
a test of a dependency, not an assertion of a 26 MHz clock.

- Variant `inherit`, only additional config MT6261_MSDC_KEEP_CONDD.
  Audit and LavFlash discovery passed. Object offset 25c has the CONDD
  read for reporting with no store. One zero command at offset 194.
  Linked span 1432408 bytes. Image 1342816 bytes
  `d422b1437fb4539fb8c9079dc46598cdb1d8ef4511d6a3961974d52c4fc1e965`,
  package 1342832 bytes
  `a715d877689dd661134bbc52abb08e83de5a61deb5084f7999e6b2f1435d21c9`,
  CRC32 11715732.
- If CONDD remains 1 there is no selector contrast. If different, compare
  reset readback, busy transitions and CMDSTA to A. Require ret=0 and
  CMDRDY without errors. No inference of card presence from CMD0.

### Physical procedure for the traces

Use the designated new candidate only. Preserve completed runs. After
capturing a prior console, Ctrl-C then Q exits LavFlash. For a required
fresh handoff keep battery and card installed, power off, hold 0 or *
and connect USB. Run from fish

```fish
cd /home/armevox/linux-mt6261-sd
env XDG_STATE_HOME=$PWD/build/state python3 tools/lavflash.py --list-images
env XDG_STATE_HOME=$PWD/build/state python3 tools/lavflash.py
```

Press 3 and use j/k to select the exact audited name and SHA above
(`mt6261-usb-dev-sd-clock` for A or `mt6261-usb-dev-sd-inherit` for B).
Press B once. Allow up to 300 s for USB. To attach to an already
running Linux instance use C alone. At lavos> enter these separately

```text
dmesg
meminfo
interrupts
uptime
txprobe
```

Idle limit 250 ms, response limit 100 ms. Save the three trace lines
and console checks even on timeout. With a missing trace, error,
unexpected reset, failed audit or transport failure, stop and review.
No automatic retry. Sessions under build/state/lavflash/sessions and
build/out/<image-name>/hardware. Preserve raw bytes locally.

### SD-001B result · physical CMD0 completion

Owner LavFlash session
`~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-sd-inherit-20261226T133652.972918Z`.
Loader `build/out/mt6261-usb-dev-sd-inherit/hardware/linux-ram-20261226-190653`.
Both readback hashes match. Local snapshot build/evidence/SD-001B,
serial-transcript.bin SHA-256
`8fa18cbb3f21de662eb30ca0ee944344a28a92b3981710beaee9d37777b0bdda`,
usb-trace.txt
`bff6a6c7e9c100cd1d35a3b261848e5ef44fdce1e1996757c754e2b4e4579098`.

```text
SD-001B mpll=2800 conda=00000010 condc=00009010 gate1=0000dff3 condd=00000000
SD-001B cfg inherited=04000020 reset+1ms=04000021 final=0000ff21 sdcfg=50010200
SD-001B CMD0 ret=0 first=00000000 cmdsta=00000001 sta=00008000/00008003/0000800b
```

The stock clock override is implicated with high confidence on this
RAM boot path. Omitting the write left CONDD=0. Reset self-cleared by
the sample and the same command poll saw CMDRDY. The first sample alone
would have missed it. STDBY and final CFG were identical to A. The
completion snapshot still has busy bits set, so retain the pre-command
idle guard. Clock frequency, mux wiring and exact propagation timing
remain unknown. One controller success alone cannot demonstrate card I/O.

Handoff to gadget 12.094 s, LavFlash loader 26.072 s, uptime 35.16 s,
2632/2124/1892 KiB total/free/available, slab 368, kernel stack 120,
GPT1 3040, USB 176, Err 0. No txprobe in this snapshot.

## SD-001C · physical SD identification through transfer-ready

Patch 0037, variant `identify` (LED + R2_DIAG and KEEP_CONDD, trace off).
Hypothesis confirmed. With the selector inherited, the card answers.
The sequence in prepared msdc_r2_diag.c:156–231,277 checks v2 echo,
APP_CMD, ready and voltage overlap, records raw R2s, checks RCA, selects
and queries state. Stock Thumb calls 100124e2, 100109fc, 10010c52,
10010a3e, 10010a76 and 100373ac verified. Stop on failed gate or after
CMD13. No sector commands. Host mock build/check-identify.py passed
the successful sequence, failure at each of eight stages after CMD0
and the 100-attempt readiness limit after adding missing host typedefs.
Audit and LavFlash discovery passed, same span and stage as B.
Image 1342816 bytes
`9ac47631743e1f6ca27f8b612e40b63cd5f79933081dc43ee523d1a0144ebf5a`,
package 1342832 bytes
`c154114706afc372b13313c953456c5f058d709fe5b2e815b161259e62614abe`,
CRC32 68affa16. Same fish procedure, selecting mt6261-usb-dev-sd-identify.

Owner session ~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-sd-identify-20261226T134113.667797Z.
Loader build/out/mt6261-usb-dev-sd-identify/hardware/linux-ram-20261226-191114,
readbacks matched. build/evidence/SD-001C snapshot hashes
`0e6fd374045f412a8716437af2a13885a237fbae010a33408a37d818c2bf1aa8`
(serial-transcript.bin) and
`b351013ec2d15b15214bebd87dc85e4e5023e4a6052c2dab01b9d1deb9d85ff8`
(usb-trace.txt). 12.165 s to gadget, LavFlash loader 26.301 s.
MemTotal/Free/Available 2632/2124/1892 KiB, GPT1 2852, USB 176, Err 0.
The 512-byte console log tail starts at CMD8. Reaching it requires CMD0
success. No direct CMD0 sample retained in C.

- R7 000001aa, final CMD55 R1 00000120, ACMD41 OCR c0ff8000 after
  9 attempts, R6 aaaa0520 (RCA aaaa), CMD7 00000700, CMD13 00000900.
- Raw CID private in transcript. MID 03, OEM SD, product SD32G.
  CMD9 RESP0..3 = 0a4040c3 edc87f80 5b590000 400e0032.
  Local build/r2.py tried all 24 word permutations in both uniform byte
  orders. Only RESP3,2,1,0 with MSB first per word satisfies CRC7 plus
  end bit for **both** responses. This agrees with stock and manual.
  Per Linux drivers/mmc/core/sd.c:75–169 CSD structure 1 and
  C_SIZE 0xedc8 give 62333952 sectors of 512 bytes, 31914983424 bytes.
  SDHC sector addressing agrees with CCS. No independent reader dump.

Reassembled USB IN packets confirmed the recorded A/B/C SD lines and
memory/error readings. Replay the R2 check locally without printing
the private serial number

```fish
python3 tools/mt6261/check_msdc_r2.py build/evidence/SD-001C/serial-transcript.bin
```

## SD-002 · native Linux read-only acceptance

Hypothesis from SD-001C, manual pp. 445–459 and legacy hal/sd.c:166–213.
With the validated response mapping and inherited clock, Linux MMC can
identify the same card and read via bounded PIO. Patch 0038, variant
`native` in the build commands above. Unchanged LED base plus BLOCK, MMC,
MMC_BLOCK and MMC_MT6261_RO. No bounce buffers, MMC test, disk filesystem,
legacy PTYs or pulse loops. The identification diagnostic is excluded.
Normal MSDOS/EFI partition discovery may read sectors during registration.

- Linux 3.18.140 drivers/mmc/core/sd.c:280–309,853–886,1016,1265
  handles query, read-only flag and registration. sd_ops.c:278–377
  sets lengths and query arguments. card/block.c:1385–1445,2125–2150
  handles SDHC vs SDSC argument, single-block CMD17 and disk RO flag.
  Prepared arch/arm/mach-mt6261/msdc_host.c restricts commands and rejects
  every data direction except READ, even for raw requests. Unsupported
  SDIO/MMC probes fail locally. One fixed slot, no card detect, no speed
  or supply switching. 100 kHz is the host's nominal cap, not measured.
- Audit and LavFlash discovery passed. Linked host, mmc_add_host and
  mmc_blk_probe verified by arm-none-eabi-nm. Resident end 0019ec58,
  span 1666136 bytes. Same stage as A. Image 1575232 bytes
  `8bb9e8ed87216df391ab7dd104ac280e16a758463a34aff2c28835d20ec0ef6f`,
  package 1575248 bytes
  `4d02905fe0c3080014955a3814e81fd4f41e908085b4c07be4fc057e769df9f4`,
  CRC32 9b9193c0. See build/native-{build,audit}.log.
- Host `python3 tools/mt6261/test_msdc_host.py` compiles actual request
  code with mocked MMIO. All 64 opcodes rejected with write data,
  rejected switch mode and multi-block, checked exact 128-word copy,
  SDSC extra command, data CRC, hardware and software timeouts, single
  completion and quarantine after errors. Mock results only.
- Use the fish LavFlash procedure above with **mt6261-usb-dev-sd-native**.
  Verify AUDIT OK and Image SHA-256, press B once. Allow 300 s for USB,
  then run dmesg, meminfo, interrupts, uptime, txprobe, meminfo, interrupts
  separately. Stop on errors, reset, missing results or timeout. Save logs
  as above. No retries of an unchanged failure.
- Require mmcblk0 ro=1 sectors=62333952 logical=512. Three fresh
  FMODE_READ bios (0, last, 0), at least three additional successful CMD17s,
  512-byte equality on repeat and check=0. Report CRC32 without exposing
  data. Distinct checksums support address selection. There is no separate
  reference dump. Do not mount or replay a journal.
