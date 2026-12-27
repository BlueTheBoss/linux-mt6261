# Physical hardware bring-up log

## 2026-12-26 — SD-001B and C · SDHC identification verified

B left CLK_CONDD alone. CFG at reset+1ms was 04000021 and CMD0
returned 0 with CMDSTA=1. C used this handoff for CMD8 through CMD13,
including two independently CRC-checked R2s. The selected SD32G reported
ready TRAN and 62,333,952 sectors. Both boots reported 1892 KiB available
and Err 0. See [tests, transcripts and artifacts](SD_INVESTIGATION.md).

## 2026-12-26 — SD-001A clock and command trace

[Full evidence and hashes](SD_INVESTIGATION.md). First handshake failed.
Owner RAM boot reached Linux. MPLL_CON0=2800, CONDC=9010, CONDD=1,
CFG reset sample 04000023, CMD0 first and terminal CMDSTA zero,
SDC_STA 8000 → 8003 → 8003, ret=-110. 1888 KiB available, Err 0.
[Field corrections](MSDC_FINDINGS.md) supersede the earlier FIFO and GPIO
interpretations below. No card response.

## 2026-12-26 — SD-001 integrated candidate (attempt 3: GPIO31–36 pull-ups + gate/pull snapshot)

**State:** `BLOCKED` at `CMD0` (3 materially distinct evidence-backed attempts completed).

- **Session:** `~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-sd-20261226T131348.943679Z`
- **Loader session:** `build/out/mt6261-usb-dev-sd/hardware/linux-ram-20261226-184349`
- **Configuration:** `configs/mt6261_usb_dev_sd_defconfig` (`mt6261_usb_dev_led_defconfig` + `CONFIG_MT6261_MSDC_R2_DIAG=y`, patch `0034`)
- **Artifacts:**
  - `Image`: `1,342,816` B, SHA-256 `5b8d3e7181e778a18d1be34ce12b4a76d7aec32abeb56a8551e33ecf34e6d611`
  - `staged-image.bin`: `1,342,832` B, SHA-256 `2be5631be1ccf582a46bc33f3df3618dec600b8a7bd6f813268c8a54c23aa889`
  - `stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- **Measured physical boot timing:**
  - `jump_da` → Linux gadget `0525:a4a6` enumerated: `12.320 s`
  - Total LavFlash boot → automatic console attach: `25.73 s`
- **Observed MSDC result:**
  ```text
  MT6261-MSDC-R2: CMD0 failed ret=-110 cmdsta=00000000 sdcsta=00008003 msdcsta=00008002 ps=01ff0008 sdcfg=50010200 cfg=0000ff21 clkacb=00000000 iocon=01280000 pad=00022222 clkcond=00000001 vmc=8443 mode3=11111111 mode4=11111111 gate1=0000dff3 dir1=0003eec0 pullen1=00e01000 pullsel1=00201000 pupden1=000fe6c0
  ```
- **Key new hardware evidence:**
  - `gate1=0000dff3` confirms `CLKGATE_CTL1` bit 3 (MSDC clock gate) is **0 (un-gated)**.
  - `pullen1=00e01000` and `pullsel1=00201000` show **bits 0..4 (`0x1f`, `GPIO32–36`) read back 0** even after both `lcd_console.c`'s full stock board table and patch `0034`'s explicit masked writes (`0x1f`)!
  - `sdcsta=00008003` and `msdcsta=00008002` remain busy after `CMD0` timeout with `cmdsta=00000000`.
- **Coexistence / USB / memory observations in same session:**
  - 3/3 exact `txprobe` replies (`64 A + 48 B`), `uname`, `uptime: 50.32 45.88`, `interrupts`: `mt6261-gpt1 5,426`, `mt6261-usb 283`, `Err: 0`.
  - `meminfo`: `MemTotal: 2632 kB`, `MemFree: 2124 kB`, `MemAvailable: 1892 kB`, `Slab: 368 kB` (`SReclaimable: 28`, `SUnreclaim: 340`), `KernelStack: 120 kB`.

## 2026-12-26 — LED-001 integrated candidate physical verification

**State:** `HARDWARE_VERIFIED` (`ledon`/`ledoff` physically toggled the
keypad LED across repeated cycles with full LCD/fbdev/USB coexistence).

- **Session:** `~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-led-20261226T130854.160977Z`
- **Loader session:** `build/out/mt6261-usb-dev-led/hardware/linux-ram-20261226-183854`
- **Configuration:** `configs/mt6261_usb_dev_led_defconfig` (integrated baseline + `CONFIG_NEW_LEDS=y`, `CONFIG_LEDS_CLASS=y`, `CONFIG_LEDS_MT6261_KPLED=y`; `# CONFIG_LEGACY_PTYS is not set`, `CONFIG_UNIX98_PTYS=y`, `# CONFIG_MT6261_DIAG_PULSES is not set`)
- **Artifacts:**
  - `Image`: `1,342,816` B, SHA-256 `5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297`
  - `staged-image.bin`: `1,342,832` B, SHA-256 `fb3593c3129dca4f0bcc85e2eb2a1d2a87aa2fc733d37cf512a041a0ee106a50`
  - `stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- **Measured physical boot timing:**
  - Artifact validation: `0.013 s`
  - Kernel handoff (`jump_da`): `0.018 s`
  - `jump_da` → Linux gadget `0525:a4a6` enumerated: `12.069 s`
  - Total LavFlash boot → automatic console attach: `26.05 s`
- **Observed results:**
  - `ledon` → `Keypad LED on requested.` (physically ON); `ledoff` → `Keypad LED off requested.` (physically OFF); repeated cycle verified.
  - `meminfo`: `MemTotal: 2632 kB`, `MemFree: 2120 kB`, `MemAvailable: 1888 kB`, `Slab: 372 kB` (`SReclaimable: 32 kB`, `SUnreclaim: 340 kB`), `KernelStack: 120 kB` (16 KiB lower `MemAvailable` than baseline `1904 kB`).
  - `uptime`: `31.18 28.06`; `interrupts`: `mt6261-gpt1` `3,340`, `mt6261-usb` `229`, `Err: 0`.
  - `fbt`: `RGB565 frame submitted to /dev/fb0.` (fbdev coexistence verified).
  - Owner confirmation: `"everything works fine, HW verfied"`.

## 2026-12-26 — Integrated LavFlash/LavBoot/fbdev/keypad physical acceptance

**State:** `HARDWARE_VERIFIED` for unified LavFlash RAM boot, byte-progress
streaming, automatic USB serial attachment, physical LavBoot LCD `printk`
output, `/dev/fb0` registration and `fbr`/`fbg`/`fbt` submission, keypad
events, stable memory readings, and advancing uptime/interrupts. LCD `printk`
visual readability/wrapping polish remains a follow-up item (owner reported
"many lines where mixed up and not tidy").

- **Session:** `~/.local/state/lavflash/sessions/ram-mt6261-usb-dev-integrated-20261226T125443.069219Z`
- **Loader session:** `build/out/mt6261-usb-dev-integrated/hardware/linux-ram-20261226-182443`
- **Configuration:** `configs/mt6261_usb_dev_integrated_defconfig` (`# CONFIG_LEGACY_PTYS is not set`, `CONFIG_UNIX98_PTYS=y`, `CONFIG_MT6261_DIAG_PULSES` unset)
- **Artifacts:**
  - `Image`: `1,334,464` B, SHA-256 `3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5`
  - `staged-image.bin`: `1,334,480` B, SHA-256 `cea025351babc3063db4e714a3b018126a1e975a423b56e936f3e655460d7026`
  - `stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- **Measured physical boot timing (`boot-events.jsonl`):**
  - Artifact validation: `0.021 s`
  - BootROM RAM transfer (`1,334,480` B): `4.721 s` (`282,657 B/s` avg)
  - Checksum verification: `0.315 s` (transfer+verify `5.036 s`)
  - SYSRAM stage transfer+verify (`556` B): `0.002 s`
  - Full bundled BootROM txn 1 (setup + send + checksum + readback): `13.080 s`
  - Kernel handoff txn 2 (`jump_da`): `0.017 s`
  - `jump_da` → Linux gadget `0525:a4a6` enumerated: `12.069 s`
  - Total LavFlash boot → automatic console attach: `25.32 s`
- **Observed kernel & userspace output:**
  - `dmesg` reported `g_serial ready`, `input: MT6261 Lava A3 keypad`, `LavBoot: framebuffer fb0 registered, 128x160 RGB565, write/read only (no mmap)` (confirming the `late_initcall(lcd_fb_init)` fix), `Freeing unused kernel memory: 64K`, `LavBoot: kernel_init_freeable complete`, and `LavBoot: attempting first userspace init`.
  - `fbr`, `fbg`, `fbt` each returned `RGB565 frame submitted to /dev/fb0.`.
  - `keys` returned clean `EV_KEY` + `SYN_REPORT` pairs for `0x0160` (`KEY_OK`, 3× press/release) and `0x0002` (`KEY_1`, 2× press/release).
  - Repeated `meminfo` remained identical: `MemTotal: 2636 kB`, `MemFree: 2136 kB`, `MemAvailable: 1904 kB`, `Slab: 360 kB` (`SReclaimable: 28 kB`, `SUnreclaim: 332 kB`), `KernelStack: 120 kB`.
  - `uptime` advanced `56.22 → 115.66 s`; `mt6261-gpt1` advanced `5,791 → 12,603`; `mt6261-usb` advanced `211 → 479`; `Err: 0`.
  - Owner observation: `"the display works fine too, the printk appears on screen but the printk needs some poslishing work as the many lines where mixed up and not tidy."`

## 2026-12-26 — BootROM protocol restored and identity read

The owner entered BootROM and ran the pinned patched `mtk_dump_hold` with a
read-only handshake followed by `read16 0x80000000 16`. The protocol returned
16 bytes successfully. Raw bytes were:

```text
01 cb 00 00 01 00 00 00 61 62 00 00 00 80 00 00
```

Interpreting the four 16-bit values at the legacy command's 4-byte address
stride gives software `CB01:0001` and hardware `6261:8000`. The output also
reported `kernel driver is active, trying to detach`; `dump_mem` completed
with target and read lengths both `0x10`. The retained raw file is
`build/out/live-001/bootrom-identification-full.bin`, SHA-256
`952f4dca3be37deed02ade7b4bdbca5d2eb1b0c260b5dbd9d8e1acb7bfcfefc9`.
The preceding 8-byte read returned the software words only; the corrected
16-byte read is the hardware identity evidence.

This verifies BootROM protocol communication and the ID block for this
session. It does not verify RAM staging or Linux execution. The command used
only handshake and memory-read operations; no target memory/register writes,
reset, flash operation or SD access occurred.

The USB-007 EP1-guard artifacts were then re-audited on the host. Image is
977,504 bytes (SHA-256
`c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`), package
977,520 bytes (`4642b84a58624b92a7b7b60de7969747af3c957f57d1d619b125fd2c77bb8ce1`),
and SYSRAM stage 556 bytes
(`2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`). The
ARM/layout audit passed. The owner then RAM-booted this candidate in
`build/out/mt6261-usb-serial-ep1guard/hardware/linux-ram-20261226-100249/`.
The loader log records the same BROM/HW/SW identity, verified 977,520-byte
package readback, verified 556-byte stage readback, accepted jump response,
and subsequent Linux gadget detection as `0525:a4a6`. `host.log` SHA-256 is
`5c872d3f91a23a83de92b5dcc851739cf4a0bbb869f37226538b2ecd3514d6ea`; the
USB gadget observation confirms Linux-controlled enumeration, while the later
successful diagnostic-terminal session confirms userspace transport.

The owner ran `usb_serial_regression.py` against the existing terminal bridge
with 10 sequential `txprobe` commands and one `meminfo`. All ten responses
were exactly 112 bytes (`A` × 64 followed by `B` × 48), each in two IN
completions of 64 and 48 bytes. The trace auditor found 10/10 exact responses
and one `MemTotal:` header; the harness reported no failure. Elapsed time was
0.191 seconds. The harness stopped the bridge with SIGINT after collection
(`bridge_exit: -2`), which is its cleanup behavior, not a target error. Evidence
is under `build/out/mt6261-usb-serial-ep1guard/hardware/usb-007-regression/`:
terminal output SHA-256
`5ea6285c36ce9802aa9e512d4e38fba0e6a5bd5a4acda2d39614947d30f04616`, transfer
trace `f7a07ce676f10d00c70e3475a8d3b1454b62ee33725754eb03d59c5e5b27047f`,
integrity report `5d794e3b17c80994a4420fa5b33439c34a4f3e90140062b961705e57840370e3`,
and summary `729270085c891031eaa22b66378e520a2b1fff3093722ac6885a4ec76f108dca`.
The real `meminfo` response reported `MemTotal: 3016 kB`, `MemFree: 1872 kB`,
and `MemAvailable: 1720 kB`.

This is hardware evidence for ten sequential fixed-pattern replies through
the guarded default-depth image. It does not establish a fix for arbitrary or
non-repeating payload corruption, concurrent queue behavior, cable-reconnect
recovery, or sustained-load reliability. A varied-response follow-up remains
queued; no persistent write, SD operation, or reset was performed as part of
this USB regression.

The owner then ran a manually driven varied-response session over the same
Linux gadget without rebooting. The saved trace has 182 device-to-host IN
completions, all at or below 64 bytes, and nine prompt records (eight commands
plus the final prompt). The eight replies were: three distinct `uptime`
results (`546.92 360.13`, `550.23 363.50`, `582.04 395.77`); two `interrupts`
reports with GPT1 counts 56,564 then 58,653 and USB counts 217 then 380; one
114-byte `uname`; one 1,015-byte `meminfo`; and the exact 112-byte `txprobe`
response in 64+48-byte completions. The command bodies and packet lengths
were reconstructed from the raw transfer trace; each complete reply appeared
once and the prompt returned after each. An initial carriage return produced
`Unknown command` before the requested sequence, and the host's typed
`meminfo` line included a backspace correction; neither altered the resulting
reply. Evidence hashes: terminal output
`52907bc98c3e86cebfe32e61d7fb7234febcbf5e490445b6c26c58763622f596`, trace
`9c7045597ed9151a9835fac06800bf773db0839e887df1195737494dd36af801`.

This verifies varied response lengths and changing runtime values in this
session. It is not a prolonged soak or concurrent-queue test. The next
no-reboot test is 100 automated sequential `txprobe` requests with the same
trace auditor; USB-007 remains open pending that extended run and separate
reconnect/concurrency evidence.

The attempted 100-probe run did not reach its first command. The bridge
printed its host banner, then timed out after 60 seconds waiting for the
initial device prompt. Its trace contains only the banner and zero USB IN
records; transcript files are empty and no `txprobe` or `meminfo` was sent.
Summary reports `failure: timed out waiting for prompt 1`, zero prompts, zero
IN transfers, and auditor exit 1. Hashes: summary
`e865c80dd9f568aab5106ae6f3780146a9d1e2d11a378f137b40e5d074585e22`, trace
`5e88883bb932ac9f702bb989931774a093d0b4e7f14f14afd89fec00b8f4b210`.
This does not show a payload integrity failure because the transport test did
not start. The current USB state after that host timeout has not yet been
checked; do not infer a device reset from this result.

The owner's subsequent read-only host check still listed Linux gadget
`0525:a4a6`; `0e8d:0003` was absent and the requested 10-minute kernel log
window had no entries. This does not establish userspace responsiveness.
Source review found that `serial_init.S` writes its greeting only when it
first opens `/dev/ttyGS0`, then waits for input; it does not repeat the
greeting on host reconnect. The harness incorrectly required that one-shot
greeting on every connection. It now waits two seconds for the normal prompt,
then sends a harmless `help` synchronization command and waits for the actual
help response and prompt if the greeting is absent. Both greeting-present and
reconnect fake-bridge tests pass. This corrects host test synchronization and
does not claim a kernel or gadget defect.

With that correction, the owner reran the 100-probe test on the still-running
Linux gadget, without reboot. The reconnect `help` sync succeeded; all 100
`txprobe` commands returned their prompt and the trace auditor reported 100/100
exact 112-byte responses (each 64+48 bytes), 483 total IN completions, 102
prompts, one `MemTotal:` header, and no harness failure. Elapsed time was
2.63 seconds. Hashes: transcript
`fcca031043a64213acf7ac7daac396c6c83e7fb43091c30369190b66ba80c05d`, trace
`017102ced47f9e2574f699a58e90bf69e4f603d35db095167fc1cd37745feaa4`, auditor
report `9ae88d598b1bff48e80a0d48c28d69984900f441dafb22984ce2c1d16d76c225`,
summary `42324f61b047fd17c68d62e62be616879e50cb762b55a2224afb62b385d64b48`.
The bridge's `-2` exit is its SIGINT cleanup after capture. This verifies the
sequential guarded-image workload, including reconnect synchronization and
repeated 64+48-byte replies. It does not verify concurrent IN/OUT operation,
physical cable reconnect recovery, or arbitrary device-generated payloads.

## 2026-12-26 — SD-001 read-only CMD0 retry

The owner RAM-booted `mt6261-usb-msdc-r2-clock-fast` and queried `dmesg` over
Linux gadget serial. The kernel reached the bounded CID diagnostic, but CMD0
timed out (`ret=-110`), with first-polled `cmdsta=00000000`; CMD8, ACMD41 and
CMD2 were not issued. Raw result:

```text
CMD0 failed ret=-110 cmdsta=00000000 sdcsta=00008003 msdcsta=00008002 ps=01ff0008 sdcfg=50010200 cfg=0000ff21 clkacb=00000000 iocon=01280000 pad=00022222 clkcond=00000001 vmc=8443 mode3=10000001 mode4=11111111
```

The saved terminal transcript is `/home/armevox/lavos-hardware/sd-001/terminal.txt`,
SHA-256 `2b86655f01b39415048b443ed06762e0d7cfad2b69640c5221ce359f4ac5ab2d`;
the USB trace is `/home/armevox/lavos-hardware/sd-001/usb-trace.txt`, SHA-256
`e3a2f28f31fb2047af575dbe4322647405441ef80c3b799649c4fef9309a25d1`. The
RAM-boot session is
`build/out/mt6261-usb-msdc-r2-clock-fast/hardware/linux-ram-20261226-103343/`.
Artifact audit passed: Image 985,696 bytes, SHA-256
`1372ccb37188a9d26141fdf424364d8c19944230c9adf28f74347ced1e2c12d5`; package
985,712 bytes, SHA-256
`4870ab5aa88a7eee92dd628ffb419c584ca291b5aeb9cfaeb140209a49545611`.

The observed final snapshot agrees with configured values for IOCON, PAD_CTL,
clock condition, and GPIO mode writes. It does not prove electrical card
presence or define undocumented `MSDC_PS`/`MSDC_STA` bits. Legacy `sd.c`
identifies `SDC_STA` bit 0 as busy, so it remained set in this post-timeout
snapshot; `MSDC_STA=0x8002` is retained raw and not decoded here. The attempt
did not access card sectors or perform persistent writes.

Source comparison found the current Linux diagnostic omitted the legacy
post-reset FIFO clear: pinned `firmware/hal/sd.c` asserts `MSDC_CFG` bit 2,
waits 64 volatile iterations, then explicitly clears the bit before clock
setup. Pinned `docs/HARDWARE_NOTES.md` records that FIFOCLR does not self-clear
on this hardware. A new tracked patch 0026 adds exactly that sequence after
controller reset. This is a distinct evidence-backed diagnostic candidate;
the result remains pending until a new RAM boot is observed.

The owner then supplied a direct `dmesg` capture from the active serial
session. It confirms the same clock-fast image reached the diagnostic and
reported the exact CMD0 timeout/snapshot above; no CMD2 evidence is available.
The new isolated build with patch 0026 applied passed `tools/mt6261/audit.py`:
Image 985,696 bytes, SHA-256
`28a7d2086e3f47dd5091a6f4aff15713a8af0c81564dc9aa554c99d27687d214`; staged
package 985,712 bytes, SHA-256
`4fdeaf6b1e9c468b1f98548394bfb4b936ebd40469df63ab02682f2030329478`; SYSRAM
stage 556 bytes, SHA-256
`2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
This candidate has not yet been run on hardware. It remains a RAM-only
read-only card-identification test and never accesses sectors.

## 2026-12-26 — SD-001 FIFO-clear candidate handoff, USB unobserved

The owner RAM-booted the 0026 candidate in session
`build/out/mt6261-usb-msdc-r2-fifo-clear/hardware/linux-ram-20261226-104841/`.
BootROM identified `6261:8000`; RAM readback passed for the 985,712-byte
package and 556-byte SYSRAM stage. `jump_da` returned protocol status 0, which
does not prove stage or kernel execution. The integrated host event wait ran
180 seconds and did not detect Linux gadget `0525:a4a0` or `0525:a4a6`.
Captured udev events show removal of BootROM `0e8d:0003`. The owner’s host
kernel log then showed descriptor and setup failures (`-71`) and failure to
assign a USB address; opening the serial bridge failed because `0525:a4a6`
was absent. No target-side log or independent checkpoint was recovered.

This is not a CMD0 result: it is unknown whether the kernel reached the MSDC
late initcall. The observed USB failures alone cannot distinguish a kernel
hang/exception from Linux UDC protocol failure or a reset. Do not repeat this
candidate unchanged. Retain the session files and first establish the target’s
execution state through any already-visible LED/display indication; otherwise
isolate early Linux initialization and USB attachment before another SD retry.
No flash or SD sector operation was performed.

The owner retried the same RAM-only candidate and then connected the host
terminal. Linux `g_serial` greeted the host and the real kernel log showed the
MSDC diagnostic had executed. It again reported:

```text
MT6261-MSDC-R2: CMD0 failed ret=-110 cmdsta=00000000 sdcsta=00008003 msdcsta=00008002 ps=01ff0008 sdcfg=50010200 cfg=0000ff21 clkacb=00000000 iocon=01280000 pad=00022222 clkcond=00000001 vmc=8443 mode3=10000001 mode4=11111111
```

Thus the patch-0026 FIFO-clear sequence did not change the observed CMD0
result in this run. CMD8, ACMD41 and CMD2 were not sent; no CID/R2 evidence
was collected. The retry transcript is
`~/lavos-hardware/sd-001-fifo-clear/terminal-retry.txt`, SHA-256
`2b86655f01b39415048b443ed06762e0d7cfad2b69640c5221ce359f4ac5ab2d`.
This is a hardware-observed CMD0 failure with the diagnostic initcall
confirmed, not evidence of a general MMC block driver. Card presence and the
cause of the missing CMD0 completion remain uncertain. No sector access or
persistent write occurred. Do not rerun this image unchanged.

## 2026-12-26 — LCD-001 candidate prepared

The isolated `configs/mt6261_emulator_lcd_defconfig` candidate was built after
the SD retry. Host build completed and `tools/mt6261/audit.py` passed: Image
1,002,016 bytes, SHA-256
`c72fbd363bb2ab0ef53e0b7a348f6b927ea6584431b0bd157e4bc465487bc3a0`; staged
package 1,002,032 bytes, SHA-256
`2cd0d0a0b800cc78cb237534e95e9a2a506c554fa82016df34d348324d3493e2`; stage
556 bytes, SHA-256
`2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
The headless LavEmu SIF fixture previously captured a guest-generated full
black frame and bounded RAM-write sequence, but that is not physical panel
evidence. LCD hardware validation is still pending; this image stops at the
existing IRQ gate and is not expected to provide Linux USB serial. No
persistent storage is modified.

The current image was also run through the documented 8,000,000-instruction
headless SIF profile. The guest reached the intentional IRQ gate without a
modeled fault; the synthetic panel recorded `display_on=true`, ID `0x89f0`,
two RAM-write starts, and exactly 20,480 pixels in the final full-screen
window with no overflow. The generated PPM is 61,455 bytes, SHA-256
`1941471555302e96816ac4081c35c002dc90eed77a6bab432101a0171dff69de`; JSON
result SHA-256 is
`57faf2fa73a95466702224f48e7cbef85fb3ac0124d0bb156fc66be32bc85e5f`.
This is emulator evidence only and does not establish physical panel response.

The owner then RAM-booted this candidate. BootROM identified `6261:8000`,
the 1,002,032-byte package and 556-byte stage readbacks passed, and the jump
returned protocol status 0. The owner observed a white display and lit keypad
LED. This is a physical observation of unchanged panel appearance; it does
not prove the kernel reached the LCD initcall, and the solid-fill diagnostic
keeps the LED on as its entry marker. The retained host session is
`build/out/mt6261-emulator-lcd/hardware/linux-ram-20261226-110721/`; host log
SHA-256 `57277a8dd60acb437fd143bf905521bdde790df0fd685562025ffedfc8feddaf`.
The captured udev log shows BootROM interface unbound at handoff and no later
device event. No LCD register readback or serial log was available.

Source comparison after this result found the Linux test currently applies a
masked subset for GPIO45–51. The pinned legacy `firmware/hal/lcd.c` applies
the complete stock board GPIO table (DIR, DINV, DOUT, PULLEN, PULLSEL, PUPDEN,
RESEN and MODE0–MODE6), then changes GPIO45 to mode 1 immediately before
reset. The current code already selects the documented XTAL SIF clock and
changes GPIO45 before reset, so the white result does not establish that this
remaining table difference is the cause. A separately tracked, isolated
full-table diagnostic variant is the next evidence-backed LCD test.

Tracked patch 0027 adds that exact board-table sequence to the isolated LCD
configuration. Its values and register offsets come from the pinned
`firmware/hal/lcd.c` and `docs/HARDWARE_NOTES.md`; no new register semantics
were inferred. The emulator’s strict GPIO fixture initially faulted because
it only modeled the old 45–51 subset. The fixture was expanded to validate the
independently sourced full table, and all eight focused LCD unit tests pass.
The rebuilt Image is 1,002,016 bytes, SHA-256
`f4e2b75edcecda43242d34c463f69f39788acd0760c69140b9794e92e1ae4b1a`; package
1,002,032 bytes, SHA-256
`1412c4a24c2bb0a7e889c4710e321b694392630ded2df8bbfaa6c30cbc8db2c3`.
The actual guest reaches the intentional IRQ gate in the 8,000,000-instruction
SIF profile with the synthetic panel on, ID `0x89f0`, two RAM-write starts,
20,480 pixels and no overflow. Emulator JSON SHA-256
`d52a322d6f87d5aa0240cd6a32d20fe9232356624c6c5d27fea332538378dfb9`; PPM
SHA-256 remains
`1941471555302e96816ac4081c35c002dc90eed77a6bab432101a0171dff69de`.
These remain emulator results; the full-table image has not yet been run on
physical hardware.

The owner subsequently ran the full-table candidate with the RAM loader in
session `build/out/mt6261-emulator-lcd/hardware/linux-ram-20261226-120528/`.
The host log confirms BootROM `6261:8000`, byte-for-byte package and stage
readback, verified handoff configuration, and a returned `jump_da` protocol
response. `execution-state.txt` explicitly remains `unknown after jump`; no
independent Linux checkpoint was collected. The owner observed a white LCD
and lit keypad LED. The LED is held on by the solid-fill diagnostic, so it
does not show whether LCD setup, panel initialization, or pixel transfer
completed. The screen did not visibly change with the full GPIO table. This
does not identify the failure point or establish that the LCD init function
ran. No persistent flash command appears in this RAM-loader session. Image
SHA-256 is
`f4e2b75edcecda43242d34c463f69f39788acd0760c69140b9794e92e1ae4b1a`; host
log SHA-256 is
`8559cde38b6d61f395500c4687b01108917528a327d4f445bbe1a57eb03ca110`.

## 2026-12-26 — Stage 1 LCD-002 host preparation

The USB-007 trace reports confirm 10 plus 100 exact automated fixed-pattern
responses. The eight varied command replies are recorded above. The two
SD transcripts have matching hashes. Both LCD-001 variants left the panel
white. The full-table package readback and SYSRAM readback match the audited
bytes. The next candidate uses patch 0028 and the normal USB-007 IRQ path,
with a late LCD diagnostic and serial report. Physical result pending.

GCC 16.2.0 and binutils 2.47.20260726. The first build failed on a relative
initramfs path. The next failed on the missing BUILD_BUG_ON_ZERO declaration
in ARRAY_SIZE. Absolute paths and explicit array lengths resolved these.
Build logs under `build/out/lcd-diag-build*.log` include legacy Kbuild and
kernel warnings, including packed USB members and array bounds in ARM setup.
The final ARM/layout audit passed. Text/data/BSS 903976/73076/48368 bytes,
linked RAM span 1034096 bytes, entry 0x8000, resident end 0x104770.
Image, stage and package hashes are in [LCD-002](PENDING_HARDWARE_TESTS.md).
The host Git index lock failed with a read-only filesystem error.

### LCD-002 first physical black screen

Session `build/out/mt6261-usb-lcd-diag/hardware/linux-ram-20261226-122428/`
read back the exact package and stage recorded in LCD-002. Host log SHA-256
`32264a8886a04cb7d03c22e29c9f00df1ac56a9d522adc190655f226da63312f`.
Post-handoff inventory at 68.95 seconds showed Linux gadget `0525:a4a6`,
device 76. The owner observed a black screen with backlight on and keypad
LED blinking slowly. This establishes a visible change from both white-screen
runs. The exact panel ID, completed step and acceptance of pixel data await
serial output and a contrasting pattern. Several changes were combined, so
the cause of the earlier white screen remains open.

The full LavEmu guest with the 16-bit PLL profile and pulses disabled
(Image SHA-256 `03093bc12294756e42e2cf9fef2a3fc7fce8a1e9c6e5fc844391ba12e1303254`)
enumerated USB. At the 22M instruction limit it had sent 96 pixels with
display still off. The CLI returned 1, with no guest fault. The synthetic
GPT4 advances in 10 ms jumps every 10,000 instructions, so each byte wait
can consume a full virtual tick. Result `build/out/mt6261-emulator-lcd-serial/guest.json`,
SHA-256 `08047e27a9c37a0b890c9f8ac02b76d926fed6ad09aee53e787bf028426a1856`.

A focused execution of the physical Image's `mt6261_lcd_diag` in LavEmu
with printk stubbed, synthetic ST7735S, IRQs masked and GPT4 advancing
once per instruction returned zero after 1,729,184 instructions. The trace
reported step 13 and 20,480 pixels. The model saw display-on and one complete
frame. Result `build/out/mt6261-usb-lcd-diag/isolated-lcd.json`, SHA-256
`7a794bdd2624da9dc89c5b02ebc04932d33df374796d9f7d671263f303490304`.
This isolates the LCD function from the full guest's time budget.

### LCD-002 physical serial report

The first bridge capture in `~/lavos-hardware/lcd-002.Es9AdJAv/` contained
two carriage returns and no IN data while the kernel was still progressing.
The owner reopened the bridge, received the greeting and ran `dmesg` and
`uptime`. The second capture in `~/lavos-hardware/lcd-002.Chmolfk6/`
contains the following kernel record and uptime.

```text
<6>LCD: Linux late init reached
<6>LCD: step=13 px=20480 id=13c0 retry=13c0 strap=0 panel=89f0 mode=11011111 clk=0000d051 tim=00102210 cs=11004040
226.18 32.29
```

Terminal SHA-256 `0b1efad9074ffcd2154380f0625cb08d059001664178a7c7f528933b46074865`.
USB trace SHA-256 `48ca7a4566348ec5637371a6c0c92a23cd34c741535d09db2400b1bc788ae9d2`.
The kernel also reported the initial console warning and freed 60 KiB.
The CPU completed all diagnostic steps, including 20,480 pixel pairs. The
two ID reads returned 0x13c0. GPIO47 was low, so the driver selected the
ST7735S sequence. The 0x89f0 field records that selection. The hardware
identity and actual pixel response require further testing. The LCD-002
replay fixture now supplies the observed ID and low strap explicitly.

### LCD-003 host and isolated ARM validation

Patch 0029 adds seven serial-controlled frames. The first build needed
`linux/sched.h` for cond_resched. The audit originally rejected any font
in a core image. It now checks the diagnostic and pattern symbols against
their explicit config options. Final ARM and layout audit passed. The
linker warned about the existing RWX load segment. Text/data/BSS
904476/73228/48368 bytes, linked span 1034096 bytes. Hashes and commands
are in [LCD-003](PENDING_HARDWARE_TESTS.md).

An isolated ARM test of the actual LCD-003 initcall and write handler with
the LCD-002 readback stubbed printk, proc registration, mutex and scheduler
services. It rejected an unknown command with EINVAL, then submitted 20480
pixels with red, green, blue and white corners in the expected positions,
a white centre and black background. Combined instruction count 4187879.
Result `build/out/mt6261-usb-lcd-pattern/pattern-probe.json`, SHA-256
`c7aa9e9188f2b48af46f73ee949c30b2bd4da52732d9ebd860675217609ca225`.
Physical pattern and terminal integration are pending.

### LCD-003 physical pattern result

On 2026-12-26, RAM booted `build/out/mt6261-usb-lcd-pattern` in session
`build/out/mt6261-usb-lcd-pattern/hardware/linux-ram-20261226-123427`.
The Linux gadget enumerated as 0525:a4a6 and the existing serial bridge
connected. The captured `dmesg` repeated the LCD-002 completion report:
`step=13 px=20480 id=13c0 retry=13c0 strap=0 panel=89f0 mode=11011111
clk=0000d051 tim=00102210 cs=11004040`.

The owner submitted `pp`, `pr`, `pg`, `pb`, `pw`, `pk`, `pt`, and `pp`;
each returned `Frame submitted.` and the owner reports all rendered correctly
on the physical display. This verifies visible black, red, green, blue, white,
and test/text output through the Linux PIO path. Specific pixel orientation,
edge clipping, and colour fidelity were not separately reported, so those
remain open. User-captured terminal and USB traces are under
`~/lavos-hardware/lcd-003.TlQ2Zyao/`; terminal SHA-256
`1a7c3f477f9ef6c32bdc8459536fe47d07fc44870a5f499a00e229f9c78c991b`, USB
trace SHA-256 `2668d8db59f6061d7f3b802ee86b5d8b9948dff781e7eed18ef6aa64c50f9308`.
Boot session host log SHA-256 is
`f9ff898906cf9f49471f7958c3f592483528d1b4ff99588c9f64cb6b8978bcc2`;
verified staging package SHA-256 is
`5a6b1e455ff230726ea6aafd011a5dea23a68282ae92cc91518f8451d5fb1f17`.
LCD-003 is now `HARDWARE_VERIFIED` for visible PIO frame rendering; it does
not yet establish framebuffer-device integration.

### INPUT-001 first physical scan, partial

On 2026-12-26 the keypad candidate booted from RAM in session
`build/out/mt6261-usb-kpd/hardware/linux-ram-20261226-124035`; the Linux
gadget enumerated as 0525:a4a6. In the captured matrix scan at
`~/lavos-hardware/input-001.nkUBzjDj/terminal.txt` (SHA-256
`e4636af433988588cb7f3b49c3d3b2808bf1dd3dc5c31bbea7fad42680f20af5`),
Linux reported the expected codes for left/right soft, four directions, OK,
call and numeric keys 0–9. The captured first scan did not contain the star
key code 55; hash-slot code 523 did appear. One serialized event row was
duplicated inline in the terminal capture, and `keypad_audit.py` currently
rejects the malformed joined row. Thus the full 20-key scan is not verified.

A separate follow-up capture
`~/lavos-hardware/input-001.XbeEwzAN/terminal.txt` (SHA-256
`37444ca66febdc0e204391d1b58170b06cb7f3dabca90b719d672d1a6d9ed05e`)
shows an OK press/release, three 5 press/release pairs, and simultaneous
Linux codes 2 and 4. The user intended the simultaneous physical keys 1 and
2, whose expected Linux codes are 2 and 3. This is a mismatch requiring an
isolated repeat; whether it is physical ghosting, the key selected, or
transport capture corruption is not yet determined. INPUT-001 remains
`HARDWARE_PENDING`. No emulator mapping change is justified yet.

### INPUT-001 first physical matrix and follow-up scans

On 2026-12-26 the keypad candidate booted from RAM in session
`build/out/mt6261-usb-kpd/hardware/linux-ram-20261226-124035`; the Linux
gadget enumerated as 0525:a4a6. The initial matrix transcript
`~/lavos-hardware/input-001.nkUBzjDj/terminal.txt` (SHA-256
`e4636af433988588cb7f3b49c3d3b2808bf1dd3dc5c31bbea7fad42680f20af5`)
reports expected individual codes for softkeys, directions, OK, call and
digits 0–9, plus code 523 for `#`. A fresh star-only scan in
`~/lavos-hardware/input-001-followup.vKoGEq4c/terminal.txt` (SHA-256
`f9a00e570b59e598acd3df842c00430f58b820e3d719017d7783c5237ee6170c`)
reports code 55 press/release. All twenty individual mappings therefore have
physical Linux event evidence. The strict decoder rejected the first
transcript because one serialized record was duplicated inline; this is a
USB transcript integrity issue, not evidence of a keypad event duplication.

The separate long/repeat test captured an OK press/release and three 5
press/release pairs. Simultaneous physical 1+2 produced Linux codes 2 and 4
(1 and 3) in both the initial and isolated follow-up scans, instead of
expected codes 2 and 3. The latest trace
`~/lavos-hardware/input-001-followup.vKoGEq4c/usb.txt` SHA-256
`59e89e9856ac3e0d4d13e107e102e37a682bb020c11182cbcff67fc2c263f6ca`
contains those event bytes in distinct IN transfers. The cause may involve
matrix rollover/ghosting or driver scan behavior; it is unresolved. Do not
alter the single-key mapping based on this result. INPUT-001 is verified for
individual mapped keys, with multi-key behavior still pending.

### MEM-002 matched no-PTY physical comparison

On 2026-12-26 both isolated RAM images booted into Linux serial gadget
0525:a4a6. SLAB session
`build/out/mt6261-usb-slab-no-pty/hardware/linux-ram-20261226-125800`
used Image SHA-256
`70fe654977ada8ae9a07641a316d9757a4fbaa414326919f0f7df331d4b6f14d`.
SLOB session
`build/out/mt6261-usb-slob-no-pty/hardware/linux-ram-20261226-130319`
used Image SHA-256
`6c7d7ceab663cc9f52a65406f7b88ba472d871630076233db11678a5f9a8be46`.
Runtime values and USB trace hashes are tabulated in `docs/MEMORY_PROFILE.md`.

SLAB reported MemTotal/Free/Available 3024/2596/2340 KiB; SLOB reported
3028/2628/2360 KiB. KernelStack was 104 KiB for both. The no-PTY SLOB run
therefore showed 32 KiB more MemFree and 20 KiB more MemAvailable in this
sample. Both repeated memory snapshots stayed unchanged. GPT1, USB interrupt
counts and uptime advanced in both runs. The USB traces each contain exactly
one `A`×64 + `B`×48 txprobe response. This verifies only the matched no-PTY
scope; it does not resolve the PTY-enabled SLOB initcall boundary or prove
long-duration stability.

### RTC-001 first physical read-only result

On 2026-12-26 the RTC candidate RAM booted into Linux USB gadget 0525:a4a6.
`dmesg` reported `mt6261-rtc ... rtc core: registered mt6261 as rtc0`.
Two `rtc` requests returned only `24hr : yes`, with no `rtc_time` or
`rtc_date`; Linux uptime advanced from 248.48 to 258.92 seconds between
reads. The terminal capture is
`~/lavos-hardware/rtc-001.juGQOEqX/terminal.txt` (SHA-256
`e1404af518b496090410e452aba5b83a311b235e4d812a8cc0e4950ac1442c92`);
USB trace SHA-256
`546ffb9d9086a73c9dae06493ecb54cb0682b21d51b84d02e1e9675d9b4d2901`.

Linux 3.18.140's `/proc/driver/rtc` prints `rtc_time` and `rtc_date` only
when the driver's `read_time` callback succeeds, then prints `24hr : yes`
unconditionally. This output therefore confirms the RTC registered but its
calendar callback failed validation or did not obtain a stable seconds
sample. No raw values are currently logged. No RTC, oscillator or power
register was written. Patch 0030 then added a bounded read-only diagnostic
that reports raw calendar fields and distinguishes invalid values from
seconds-sample instability. The isolated image is 994,112 bytes, SHA-256
`61e3dc52db62a13af964aa5c2dfa4300fda955ac10a84296520fcb018970417f`; its
994,128-byte package SHA-256 is
`d8ee92a5a4e21fa280c17198c44dc7be87425286c18aed59154a8ec8d65f9bed`.
Host build and artifact audit passed. The owner then reported three stable
raw samples: seconds 22, 35 and 48, while minute 44, hour 0, day 23,
weekday 7, month 0 and year 2 remained unchanged; each returned `error=-22`.
The driver logs this warning only after before/after seconds match, so read
access and seconds progression are observed. Legacy source uses month 1–12
and weekday 1–7; weekday 7 maps to Linux Sunday through `% 7`, while month 0
makes the converted `tm_mon` invalid. This is partial hardware evidence, not
a valid calendar or corrected driver. The owner supplied pasted output but
no saved log path, so no raw-file hash is claimed. No RTC or power register
writes were performed.

## 2026-12-24 — unattended host USB state check

At 2026-12-24 13:48:51 UTC, read-only host checks found no enumerated MT6261
device. `lsusb` showed neither the Linux gadget `0525:a4a6` nor BootROM
`0e8d:0003`; the corresponding USB sysfs entries were absent. A process
check found no `usb_serial_terminal` or `lavos_serial_terminal` process.
`journalctl -k -b --since '30 minutes ago'` returned the latest relevant line:
`Dec 24 19:15:36 arch kernel: usb 1-7: USB disconnect, device number 38`.

No USB interface was opened, and no command, reset, image transfer, flash
operation or SD operation was performed. This confirms only that the host
could not see an MT6261 device at that time. It does not establish whether the
phone remained powered, which image it last ran, or why USB disconnected.
The raw host observation is retained in ignored
`build/out/mt6261/hardware/host-usb-state-20261224T134851Z.txt`. A live Linux
identity/runtime snapshot is queued as LIVE-001 in
`PENDING_HARDWARE_TESTS.md`; it requires an already enumerated gadget and no
reboot.

At 2026-12-24 14:12:33 UTC, `lsusb` was checked once more. Only the host root
hubs, unrelated wireless receivers and an AIC 8800D80 were present; neither
the LavOS `0525:a4a6` gadget nor BootROM `0e8d:0003` was visible. No existing
serial terminal bridge process was found (the process search matched only
its own check shell). This was an enumeration-only observation: no target
interface was opened and no device interaction occurred. Raw capture:
`build/out/mt6261/hardware/host-usb-state-20261224T141233Z.txt`.

## 2026-12-24 — Phase 09 read-only layout validator

Added `tools/mt6261/flash_layout_audit.py` to validate explicit NOR layout
manifest claims without opening a device. The host tool checks capacity and
region/placement arithmetic, rejects overlaps and path traversal, and records
candidate hashes. It distinguishes `verified`, `reported`, and `unknown`
source labels and never emits an installation-ready result. Eight synthetic
manifest tests pass. No handset manifest was created: there is still no
verified full NOR read, and historical layout offsets remain reported rather
than measured. This is host validation only and changes no device state.

## 2026-12-24 — USB serial EP1 in-flight guard candidate

The depth-16 duplicate trace and clean q1 traces were compared with the
prepared Linux UDC and g_serial source. `queue_req()` can call
`ep1_kick_in()` when another request is queued. The kick function previously
used the hardware `TXPKTRDY` bit as its only busy check, but the request's
`actual` offset advances in the completion IRQ. In the interval after the
host acknowledges the packet and before that IRQ updates `actual`, the kick
can therefore submit the same offset a second time. Patch 0021 now also
checks the request's `in_flight` flag, which remains set until the completion
handler advances the offset. This source-level mechanism is consistent with
the observed symptom; hardware confirmation is pending and the normal
queue-depth-16 config remains unmodified.

An isolated default-depth serial candidate built as Image size 977,504 bytes,
SHA-256 `c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`.
The 977,520-byte staging package hash is
`4642b84a58624b92a7b7b60de7969747af3c957f57d1d619b125fd2c77bb8ce1`.
The ARM/layout audit passed. No device was present and the candidate was not
booted. The procedure and exact hashes are queued as USB-007.

## Phase 5 USB attach probe — host build only

Commit `ee2562b` selects a native MT6261 PIO UDC over Linux's gadget API.
Patch 0012 adds an opt-in PHY/controller attach probe and moves all
MT6261 feature Kconfig entries outside ARM's platform choice. Clean Kconfig
evaluation had exposed a recursive dependency in the prior placement. The
probe follows the legacy clock-gate, UPLL, PHY and controller-reset sequence,
waits at most 10 ms using GPT4, then enables the documented D+ pull-up. It
deliberately does not service EP0 or enable USB IRQs; host descriptor failure
is expected and is not Linux gadget enumeration.

The separate `configs/mt6261_usb_attach_probe_defconfig` built successfully with
Linux 3.18.140 and the pinned ARM toolchain. `audit.py` accepted the image,
ARMv5TEJ instruction set and handoff layout. Image size is 841,184 B; ELF
text/data/BSS are 762,344/66,764/43,932 B. The staged package is 841,200 B.
The USB attach feature remains disabled in the ordinary minimal config. No
device test was run, so clock, PHY, reset and host-observed attach remain
unverified under Linux. This image cannot enumerate as a Linux gadget.

### Owner hardware observation — USB identity not attributed

The owner then RAM-booted this image in
`build/out/mt6261-usb-probe/hardware/linux-ram-20261224-123548/`. The host
reported a new `0e8d:0003` device, parsed two legacy-style interfaces, bound
the `option` GSM modem driver to `ttyUSB0`, failed the `cdc_acm` probe with
`-16`, and disconnected the device 0.43 seconds later. Artifact staging and
readback passed and `jump_da` returned protocol status 0.

This host enumeration is not evidence of the Linux attach probe: the probe
does not implement EP0, so it cannot return the descriptors that the host
successfully parsed. The VID:PID is also the known BootROM identity. The
owner subsequently recalled that this enumeration probably happened before
`jump_da` returned. That timing and the rapid disconnect after the legacy
`option` driver bound make BootROM/legacy USB the likely source. The session
host log records no post-jump USB event. Attribution remains uncertain because
host dmesg was not timestamp-correlated to the final jump. No Linux-controlled
USB enumeration, data transfer or TTY is verified yet.

## Phase 4 LCD console audit (host-side)

The legacy audit is recorded in [LCD early console](LCD_EARLY_CONSOLE.md).
At the pinned reference commit, the firmware reports working 128x160 RGB565
ST7735S and GC9106 output in both SRAM and flash boot modes. The code uses
polling SIF transfers, but relies on LCD/SLCD clock gates and GPT4 for panel
and byte pacing. Linux 3.18.140 currently calls `init_IRQ()` before its
ordinary `console_init()`; the MT6261 callback parks in that call. The
required Linux path is therefore a native `struct console` registration
before the gate with `CON_PRINTBUFFER`, not a later console initcall.

This is a source audit only. No LCD registers were accessed on Linux and no
LCD hardware test was run in this step. Existing Linux Image, loader and
start_kernel checkpoint remain unchanged. The legacy panel evidence is
inherited and does not establish Linux display operation. The known-good
baseline is tagged locally as `phase3.6-startkernel-4d2ed97`.

### Phase 4A host build — isolated solid-colour diagnostic

Patch 0008 adds a polling LCD path to the MT6261 machine support. The first
configured image enables `CONFIG_MT6261_LCD_TEST_SOLID`: at the existing IRQ
gate it initializes the panel, clears it, turns on the display and backlight,
then fills the panel white. It does not register the printk console yet.
The diagnostic retains the keypad LED as an independent in-progress marker.

`make mt6261-audit JOBS=4` completed successfully from the pinned source and
patch series. The generated image is 824,480 B
(`39ad3efb2ef200961bc05dba3a04355e30b57c2c354576e308eed52e966487c8`); the
package is 824,496 B
(`6d2310d9127ac72eb429fe1c4aef7b389035f706c8e81415a7aabe9ecce57c96`).
GNU size reports text 748,860 B, data 65,556 B, BSS 44,604 B. `audit.py`
accepted the Image, ARM7EJ-S disassembly, handoff layout and unchanged stage.
No physical LCD execution has occurred. These values are host build
measurements, not runtime memory or display-speed measurements.

The updated RAM loader now requires the Phase 4A image and package digests.
Hardware procedure: keep the battery installed, manually enter BootROM,
then run `python3 tools/mt6261/lavos_boot.py boot`. Expect a white 128x160
screen with the keypad LED on. Report whether the panel becomes illuminated,
whether it is white or blank/unchanged, and whether the keypad LED remains
on. Do not infer Linux progress from the jump response. This remains a
RAM-only test; no flash command is involved. Returning from the gate requires
a manual reset and BootROM re-entry.

The owner ran the command on the battery-installed device. RAM staging and
readback passed, final cache/remap reads matched, and `jump_da` returned
status 0. The owner observed a white screen and the keypad light illuminated.
The white screen was initially interpreted as evidence of the RGB565 fill.
Phase 4C produced the same appearance with a black payload, so the white
screen alone cannot distinguish a fill from a lit blank panel. The keypad
light marks entry to the LCD routine. The session
artifacts are under
`build/out/mt6261/hardware/linux-ram-20261224-020153/`. No flash write
occurred. The kernel remained parked at the existing IRQ gate.

### Phase 4B host build — real printk console

After the Phase 4A result, `CONFIG_MT6261_LCD_TEST_SOLID` was disabled. The
Phase 4B image passed `make mt6261-audit`; it initializes the LCD, clears it
black, registers the native `CON_BOOT | CON_PRINTBUFFER` console and replays
buffered kernel messages. Symbol `mt6261_lcd_console_init` is present in
`System.map`. This is host evidence only; hardware console output is still
unverified. The image is 824,544 bytes with SHA-256
`b3d7ed89b6b641a8412b6034d754aa576793f3add5d38545b0a968f731633a51`; the
staged package is 824,560 bytes with SHA-256
`f7b7f7ace9fb39de9c6656c6f9d88e48a3b800e78e107aeb20ae71443faa0932`. ELF
text/data/BSS are 749,344/65,632/44,604 bytes. Relative to the solid-test
image, text increases by 484 bytes and data by 76 bytes. No framebuffer is
allocated. The IRQ gate remains in place, and console registration occurs
from the machine callback at that gate.

The owner ran this image with the battery installed in session
`build/out/mt6261/hardware/linux-ram-20261224-020834/`. Artifact staging,
readback and final cache/remap reads passed; the jump protocol returned
status 0. The owner observed the keypad light turn on and then off, while the
LCD remained white with no visible text. The driver clears the LED after
panel setup and immediately before `register_console()`, so this is
consistent with reaching that call, but does not prove it returned or that
the writer ran. The white screen does not verify printk output. The current
path reports timing success from SIF writes, not panel acknowledgement.

Next isolated experiment: enable the existing solid diagnostic but fill
black after display-on/backlight. This checks whether black pixel writes are
visibly applied independently of printk registration. Do not repeat the
unchanged console image. No persistent flash write occurred.

### Phase 4C host build — post-display black fill

The tracked config now selects `CONFIG_MT6261_LCD_TEST_SOLID=y`; patch 0008's
solid diagnostic writes RGB565 `0x0000` after display-on and backlight, then
parks at the same IRQ gate with the keypad LED on. This tests visible black
pixel transfer without printk registration. `make mt6261-audit JOBS=4`
passed. Image size is 824,480 bytes, SHA-256
`15f194ec507616c63fba7505af366c6de013bb3eab187a4048f11694d2118517`; package
size is 824,496 bytes, SHA-256
`1eecc72b112440514f7b3b26b7f1b5b228a07a53316337a1cf822b7a054dd0f0`. ELF
text/data/BSS are 748,808/65,568/44,604 bytes; linked span 868,036 bytes.
The 556-byte stage and ARM entry audit remain unchanged. This is host build
evidence only. The next hardware run should report whether the screen becomes
visibly black and whether the keypad LED remains on.

In session `build/out/mt6261/hardware/linux-ram-20261224-021445/`, staging
and final cache/remap checks passed and the jump returned status 0. Retained
package and stage readbacks match their original SHA-256 digests. The owner
reported a white screen and a lit keypad. The keypad marks entry to LCD
initialization. Visible pixel transfer and IRQ-gate completion remain
unverified. No persistent flash operation occurred.

### Phase 4D — retain the panel-ID read selector

The Linux panel-ID routine selected read mode, then called a helper that
cleared the selector before fetching the ID bytes. The pinned legacy
`firmware/hal/lcd.c:18-32,172-195` uses pacing alone during those reads.
Patch 0008 now follows that ordering with bounded waits and restores write
mode on completion or timeout. An incorrect ID could select the wrong
initialization sequence. The physical panel ID and the cause of the white
screen are still unverified. The black fill is retained for comparison
with Phase 4C.

`make mt6261-audit JOBS=4` passed. The Image is 824,480 bytes and the
package is 824,496 bytes. Their digests are pinned in `lavos_boot.py`.
ELF text/data/BSS are 748,964/65,572/44,604 bytes. The 556-byte handoff
stage has the same digest as Phase 4C.

In session `build/out/mt6261/hardware/linux-ram-20261224-021826/`, the
package staged to RAM and its readback both match the Phase 4D SHA-256
`a55b2a6b431aef08f34f95cc65495b412ca21b112aa01a46c6a5facc797d6ebb`.
The stage readback also matches. The jump returned status 0. The owner
reported the same white screen and lit keypad as in Phase 4C. The keypad
marker is set before LCD setup, so Phase 4D confirms no later boundary
independently. Panel ID, completion of the black fill, and visible pixel
transfer remain unverified.

Phase 4 pauses after three distinct unsuccessful runs (4B, 4C, 4D).
The next diagnostic needs independent markers for panel detection and
fill completion, plus a way to report the selected panel ID. This would
distinguish early setup failure from completed writes with no panel response.

This log records observations made on a physical MT6261 target. Host-only
build and static audit results belong in
[MT6261 bring-up](MT6261_BRINGUP.md), not in the hardware result column.
Record every attempted range, operation, readback and checkpoint verbatim.
Do not infer a successful boot from an image build or a tool exit status.

## Session 0 — access and transport inventory

**Date:** 2026-12-23  
**Result:** blocked before device interaction  
**Phase 2 source commit:** `af80cec`  
**Last confirmed target checkpoint:** none in this session

### Host observations

- `lsusb` reports `unable to initialize libusb: -99`.
- `/dev/bus/usb`, `/dev/ttyUSB*` and `/dev/ttyACM*` are absent.
- The session runs as `armevox`; it has no USB device node available to open.
- No target command, USB transfer, reset, RAM write or flash operation was
  attempted. Stock firmware and device storage were not accessed.
- Phase 2 previously recorded a 488-byte SYSRAM stage and an 816,288-byte
  raw Image. These are host artifact measurements, not physical results.

### Legacy loader boundary

The pinned legacy `lava_flasher.py` option 2 runs the legacy RAM firmware
(`fw_ram.bin`) through `mediatek_flash` and its simple download agent. The
legacy build documentation describes that BareOS image as linked for
SYSRAM at `0x70008800`. This establishes a candidate tool path for a
future **loader transport investigation**, but does not show that the
existing tool accepts the Linux staging package, initializes PSRAM,
transfers Linux bytes to `0x00200000`, verifies PSRAM readback, or returns
diagnostic bytes from the Linux trace at `0x00003000`. No transport
capability is claimed until source behavior and a bounded device session
confirm each step.

The legacy TUI also has flash backup, program and restore actions. It was
not launched. Do not use its flash actions for this milestone. The legacy
USB monitor describes the post-handoff BareOS EP1 console; its availability
and protocol under the Linux stage are unverified.

### Next gated actions

Resume only when a target and authorized BootROM USB access are visible to
the host. First inspect the existing loader's exact command semantics and
confirm that the chosen invocation is RAM-only. Then run a small bounded
SYSRAM read/write/readback operation in a documented scratch range that
does not overlap the live loader, stage, stack or firmware state. Record
original bytes where readable, write a reversible pattern, verify it, and
restore it before proceeding. Do not probe guessed PSRAM addresses.

After a board-specific PSRAM map and alias behavior are supported by
read-only evidence, test only explicitly bounded PSRAM windows. Validate
the 488-byte stage transfer and SYSRAM status readback before sending the
full Image. Preserve raw transfer logs and status bytes. Only a fresh
stage checkpoint and kernel trace may establish stage execution and
kernel entry; checkpoint 4 in the reserved kernel trace is required to
claim that `start_kernel()` was reached.

At the end of Session 0, no physical evidence had been collected. Device
identity, board variant, BootROM enumeration, available RAM transport,
PSRAM map, SYSRAM behavior and diagnostic readback were unresolved then.

## Session 1 — BootROM and SYSRAM transfer

**Date:** 2026-12-23
**Target mode:** BootROM over USB
**Persistent writes:** none
**Last confirmed execution checkpoint:** BootROM connection/version query

### Confirmed reads and RAM transfer

- Legacy `mtk_dump connect bl_ver` succeeded. BootROM version was `0x05`;
  the tool reported hardware `6261:8000` and software `CB01:0001`.
- A bounded 16-byte `read32` at `0x70008800` succeeded. The resulting
  bytes are retained at `/tmp/mt6261-sysram-70008800.bin`, SHA-256
  `5838cd3e8923d9b392b7daf4576ee7e186d006035f315d5ab2226efd2ea5e205`.
- Before transfer, 488 bytes at the legacy-documented SYSRAM load address
  `0x70008800` were saved to `/tmp/mt6261-sysram-before-stage.bin`, SHA-256
  `c5f2ee45a8e2a6fe085557a4e493f83b11fc1acce543ea07f52635bc40a4b9f1`.
- BootROM `send_da` transferred the audited 488-byte Linux stage to that
  address without executing it. A 488-byte `read32` readback matched the
  host stage byte-for-byte, SHA-256
  `84334fd4601763c1afa00605ae35bb73c4170b59b85534fbd39cd749cca58ce3`.
- The saved 488 bytes were sent back to SYSRAM and then read again. The
  restored readback matched the saved snapshot byte-for-byte and retained
  the same SHA-256. The transfer test therefore restored the SYSRAM bytes
  it replaced.

### Stage preflight and stop condition

Read-only 16-bit reads of the documented preflight registers returned
`EMI_REMAP=0x0000` at `0xA0510000` and `CACHE_CON=0x010d` at `0xA0530000`.
The exact width and addresses come from pinned legacy
`firmware/hal/mt6261.h` and the Linux stage source. The stage requires
`(EMI_REMAP & 3) == 3` and `(CACHE_CON & 3) == 0`; neither condition holds
in the observed BootROM state. The stage was not executed. No PSRAM address
was read or written, and no kernel checkpoint was observed.

This confirms BootROM connection, bounded SYSRAM readback, a non-executed
488-byte transfer and restoration, plus read access to two documented
registers. It does **not** validate the PSRAM map, PSRAM initialization,
Linux package transport, stage execution, kernel entry or `start_kernel()`.
The next required evidence is a documented, reversible RAM bootstrap path
that establishes the stage preconditions and permits bounded PSRAM
readback. Do not change stage logic to bypass these preconditions.

## Session 2 — PSRAM samples, package transfer and inconclusive handoff

**Date:** 2026-12-23
**Target:** BootROM reports `6261:8000`, SW `CB01:0001`
**Persistent writes:** none

### Bounded PSRAM tests

The register sequence was performed within a single `mtk_dump` connection:
write `CACHE_CON=0x010c`, issue the legacy 32-bit cache invalidation at
`0xA0530004`, then write `EMI_REMAP=3`. Same-session reads returned
`CACHE_CON=0x010c` and `EMI_REMAP=3`. Splitting this sequence across host
connections did not preserve the cache-off state; a fresh connection read
`CACHE_CON=0x010d`. All tests below therefore kept setup, operation and
restoration in one command session.

Three existing legacy probe locations (`0x00100000`, `0x00200000`,
`0x00300000`) each accepted a distinct 32-bit pattern and read back the
exact pattern. Each original word was restored and verified. The planned
kernel destination (`0x00008000` through `0x000cf49f`) and staging package
range (`0x00200000` through `0x002c74af`) each passed reversible four-byte
tests at their start, midpoint and final word. All six patterns read back;
all six snapshots were restored byte-for-byte. The session restored and
verified the original controls, `EMI_REMAP=0` and `CACHE_CON=0x010d`.

These are point probes, not an exhaustive destructive or non-destructive
test of every byte. Existing legacy notes report a previous 4 MiB probe on
the Lava A3, but this session did not repeat a full-range test.

### Full RAM package and stage transfer

The 816,304-byte package was transferred to the checked staging range at
`0x00200000` and read back in full through BootROM. Host and device
readback SHA-256 both equal
`363bce59493550710a50d40ae91c1a0b970d0bc46fdad12f02aff58f133028c1`.
The separate 488-byte stage readback at `0x70008800` matched the host
artifact SHA-256 `84334fd4601763c1afa00605ae35bb73c4170b59b85534fbd39cd749cca58ce3`.
Both transfers were RAM-only.

The legacy custom DA was separately verified with a 24-byte ARM function
that wrote marker `0x4c415650` to a snapshotted SYSRAM word, returned to
the DA command loop, and allowed the host to read the marker. The original
word was restored and verified. This confirms execution and readback for
the legacy custom DA path; it does not verify the Linux stage.

### Linux jump attempts and last evidence

Two RAM-only Linux stage jumps were attempted, first through BROM
`jump_da` and then through the documented custom DA. The first attempt was
followed by a successful BROM read request, but the status word did not
contain a defined stage code. After the second attempt, both the BROM
handshake and direct custom DA read returned protocol errors. The target
was then reset back into BootROM. The user reported the display remained
blank after the first attempt.

After reset, BootROM version access worked. A read of the reserved 28-byte
trace at `0x00003000` did not contain the trace magic `0x4c415654`; the
SYSRAM status word also did not contain a defined stage status. The reset
may have erased volatile evidence. Neither observation proves that the
stage ran or that it did not run.

**Last confirmed checkpoint:** exact RAM package and stage readback before
the jump. No valid stage checkpoint, raw kernel entry checkpoint, or
`start_kernel()` checkpoint has been read. No kernel boot is claimed.
The handoff execution and checkpoint recovery path remain unresolved.

## Session 3 — batteryless operation and handoff observability

**Date:** 2026-12-23
**Target:** owner-reported battery-removed, USB-powered BootROM setup
**Persistent writes:** none
**Linux handoff attempted in this session:** no
**Last confirmed Linux checkpoint:** none

### Operating conditions reported by owner

- Battery is removed; USB supplies power during BootROM work.
- Without an established host connection, the phone repeatedly cycles
  through BootROM. Once a host process communicates, the session is reported
  stable.
- The earlier native RAM marker probe returned to the custom DA command
  environment. Earlier Linux handoffs did not return to that environment.

These are owner observations, not electrical measurements. Batteryless
operation is not established as the cause of the Linux handoff failure.
Reset cause, voltage stability, USB PHY/host behavior and watchdog state
remain unmeasured.

### Pinned-source comparison

The checked-out legacy submodule is pinned at
`630d5e3652751ba615e855f7d25c2177e86890c7`. In its
`mediatek_flash/mtk_dump.c`, `connect` writes `0x2200` to the WDT mode
register for MT6260/MT6261 (lines 796–800). After processing commands, the
host program calls `usbio_free()` and `libusb_exit()` (1175–1178), closing
its transport. The command loop does not leave an open session after
normal completion.

The legacy BareOS RAM startup in `firmware/main.c:3682–3703` enables the PMU
26 MHz clock, calls `rtc_latch_power()`, and performs a RAM-build PMU setup
before `usb_serial_init()`. The Linux 488-byte stage performs no equivalent
PMU or RTC initialization; its preflight reads the EMI remap and external
cache controls, validates the package, then branches. This is a meaningful
state difference and a candidate area for source-led investigation. It does
not establish that any setup is required for the jump. No PMU writes were
made, and no legacy register sequence was copied into Linux.

The custom DA used by the returning marker is a distinct environment:
`mediatek_flash/payload/entry.c:168–235` enters a USB command loop and does
not show BareOS PMU/RTC startup. The host `connect` path performs the WDT
write before commands. Legacy `docs/HARDWARE_NOTES.md:124–128` additionally
records a no-battery/USB keep-alive sequence attributed to `fernly/main.c`
(`PMIC_CTRL10=0x8000`, `PMIC_CTRL9=0x0002`). This is historical evidence,
not proof that it applies to this BootROM/DA session. None of these PMU
values were written during this session.

### Communication observations

- A locally built, source-patched `mtk_dump_hold` host utility kept the
  libusb handle open after a returning native marker probe for 15 seconds.
  The marker returned correctly and its original SYSRAM word was restored.
  Passive handle retention alone did not stop observed USB device-number
  changes; enumeration appeared to cycle at roughly 3.5-second intervals.
- A stock `mtk_dump` process then issued 20,000 read-only 32-bit reads from
  the documented SYSRAM word at `0x7000a800`, completing in about 8.96 s.
  All 20,000 commands returned successfully, with no `unexpected` error
  lines. A contemporaneous sysfs observer saw USB device-number transitions
  and absent intervals while the read process ran.
- These observations show that sysfs enumeration transitions and successful
  command completion can coexist. Device-number changes alone cannot
  distinguish a CPU reset, USB re-enumeration, or host/device interface
  behavior. The active-read observation also does not establish a stable
  CPU execution state after a non-returning Linux jump.

The temporary output for the active read experiment was
`/tmp/mt6261-brom-active-session-20000.log` (20,003 lines). The host-side
hold patch/build recipe is now tracked under `tools/mt6261/`; its only source
input is the pinned, public-domain legacy `mediatek_flash` code, and the
modified build copy and executable remain under ignored `build/out/`.

### Handoff classification and next evidence

The earliest execution checkpoint still confirmed is the returning native
RAM marker in the custom DA. No Linux stage status, raw-entry checkpoint, or
`start_kernel()` checkpoint has been recovered. No Linux handoff was
repeated in this session. The old failure remains ambiguous among entry ABI
or CPU state, missing memory/power initialization, watchdog/reset, an early
exception, USB loss and loss of trace evidence.

Before another Linux jump, the next experiment needs an independent way to
retain and retrieve boundary evidence across a USB transition, plus a
controlled characterization of the owner-reported BootROM cycling. Do not
infer reset from USB enumeration. Do not alter PMU or watchdog behavior
without a source-backed, bounded plan and explicit reversible validation.
The stock firmware and persistent flash remain untouched.

## Phase 3.2 preparation — standalone execution probe

**Date:** 2026-12-23
**Physical execution:** not performed
**Persistent writes:** none

The pinned legacy `docs/HARDWARE_NOTES.md:159–168` reports that the RAM
BareOS image boots from SYSRAM at `0x70008800` and provides USB diagnostics.
It does not state that the battery was absent for those runs, so this is
evidence of standalone RAM execution on the board but not evidence under the
current batteryless operating condition. The successful Linux marker
experiment differs because its 24-byte function returned to the custom DA
command loop. The custom DA keeps USB command handling alive; the kernel
handoff does not return. The failed Linux trials also include stage checks,
PSRAM copy, ATAG construction and a kernel branch, so they do not isolate
whether any instruction at the final transfer destination executed.

To isolate that boundary, added `tools/mt6261/standalone_probe.S`. It is
linked for SYSRAM at `0x70008800`, writes `3` with a 16-bit store to the
documented `PMU_KPLED_CON0` (`0xA0700C80`) and loops without USB, stack,
PMU initialization or watchdog access. Legacy `firmware/main.c:3718` uses
the same documented ON value; the register is defined as `REG16` in
`firmware/hal/mt6261.h:153`. The image is 20 bytes, SHA-256
`73593dc242a473d592b794ce5a38d34d59583c0d65be59d160f7af14c4dbaace`.
Host disassembly confirms ARM instructions and the literal register address.
The binary remains under ignored `build/out/`.

Before physical execution, the expected indication was the keypad LED;
absence of light would be ambiguous because the LED/power path may fail
independently. The probe does not return to the DA, and recovery/readback
may require a coordinated reset. The test is RAM-only and does not change
the stock firmware or persistent flash.

### Probe run — standalone SYSRAM entry

**Date:** 2026-12-23
**Owner authorized RAM-only execution:** yes
**Persistent writes:** none

The first attempted command had malformed `send_da` arguments. It printed
`unknown command`; it did not issue `jump_da`, and the owner observed no LED
change. A subsequent attempt returned BootROM status `0x1d0e`, also with no
LED change. No claim is based on either attempt.

After owner-coordinated reset/re-entry to BootROM, the host saved the 20
bytes at `0x70008800` to `/tmp/mt6261-standalone-before.bin` (SHA-256
`f7bdb4e76b6ebd1a43c175d5f7ab2806ec88fdacaeff3d650c545b3f6e280150`). It
then transferred the 20-byte probe and read back all 20 bytes. Readback
matched the built probe exactly (SHA-256
`73593dc242a473d592b794ce5a38d34d59583c0d65be59d160f7af14c4dbaace`). A
separate `mtk_dump connect jump_da 0x70008800` returned after the BootROM
version query, and the owner observed the keypad LED turn on. This confirms
the probe executed through the 16-bit `PMU_KPLED_CON0` store. It is the first
independent evidence of a non-returning native payload reaching an
observable instruction after leaving the DA command context.

The owner reported the LED turned off after about 30 seconds. They clarified
that the device bootloops about once per second whenever it is not being
written or held by a host process. A later read-only `lsusb -d 0e8d:0003`
showed `0e8d:0003`, but this ID is not a reset detector. The host jump
process had already exited; its USB handle was not retained. The LED
transition is consistent with the reported idle bootloop, but no reset
cause or exact timing was independently measured. Sustained standalone
execution is therefore **not** established. Earliest confirmed boundary:
probe entry and its LED MMIO store. The first unverified boundary is
continued execution after that store under an idle/no-host-process condition.

The original SYSRAM snapshot remains in `/tmp`; it was not restored because
the probe did not return and the target state after the LED went out was
uncertain. No further jump or register modification was made. Next work
must account for the reported requirement to maintain an active host
process, and must distinguish a host-session-dependent reset from a
standalone code failure before revisiting Linux. Do not infer reset solely
from USB enumeration.

## Phase 3.3 — passive USB handle across standalone probe

**Date:** 2026-12-24
**Target:** owner reports BootROM re-entered
**Persistent writes:** none
**Kernel rebuild:** none

The probe did not survive the prior idle interval: a read of the 20-byte
SYSRAM location differed from the probe artifact (readback SHA-256
`d662cba1c0f6c235abe0cdf0964df324275e311cea50123122592089cfbc357a`). The
same 20-byte artifact was retransferred and byte-verified before this run;
the existing probe binary was reused without rebuilding Linux or the probe.

The patched host utility was run as
`mtk_dump_hold --hold-after-jump 30 connect jump_da 0x70008800`. Its output
reported the BROM version/chip identity and then “holding libusb session for
30 seconds”. During this interval the utility slept with the libusb handle
open and sent no protocol traffic. The owner observed the keypad LED turn
on briefly, remain on for a noticeable interval, then turn off as the phone
rebooted. The owner did not provide a timed duration. The host process
completed its passive hold; no flash command was issued.

This is direct evidence that a passive open libusb handle did not prevent
the observed LED-off/reboot behavior. It does not test active protocol
traffic after the jump, because the standalone probe loops without servicing
USB commands. It also does not determine whether the reset came from a
watchdog, batteryless power management, BootROM policy, or another cause.
USB enumeration remains insufficient to classify that cause. The standalone
probe still confirms entry through the LED store; sustained execution is
not established under passive handle retention.

The host process’s lifetime is now separated from device execution: the
process held the USB handle, but the target’s visible execution indication
ended. A next active-traffic experiment needs a documented way to transact
while standalone code is running; the current probe cannot do that. Avoid
repeating this passive hold. Review the legacy RAM boot console and its
host polling lifecycle for documented service behavior before proposing a
new probe. Do not change PMU or watchdog registers based on this result.

### Legacy RAM console lifetime comparison

The pinned legacy workflow documents two separate host processes: the
flasher runs `mtk_dump simple_da` to boot `fw_ram.bin`, while `serial_mon.py`
is started separately and attaches to bulk endpoints `0x81`/`0x01` after
handoff (`docs/BUILD_AND_FLASH.md:112–142`). The serial monitor actively
reads EP1 and accepts input; the RAM firmware calls `usb_service()` in its
main/event loops (`firmware/main.c:581–615, 3348–3362, 3718–3735`). This
differs from the 30-second passive handle sleep, which sends no traffic and
from the standalone probe, which does not service USB. The legacy docs do
not confirm that these successful RAM runs used batteryless power, and the
source does not prove the host polling prevents a reset. It only shows that
the legacy working configuration includes an active USB service loop at
both ends. Active post-jump communication with the current probe remains
untested and cannot be supplied by its infinite loop.

## Phase 3.4 — battery-powered BareOS baseline

**Date:** 2026-12-24
**Mode:** owner reports BareOS booted from persistent flash with battery
installed and USB connected
**Persistent writes:** none

Using documented read-only legacy commands, `python3
references/re-mt6261/lava_dbg.py ver` returned:

```text
VER proto=2 fw=lava-a3 hash=630d5e3 built=2026-12-23 caps=MEM,REG,SYS,LOG,SD,I2C,FM,BT,AUD,IO
```

`python3 references/re-mt6261/lava_dbg.py diag` returned:

```text
DIAG PSTG=0 PRUN=0 PCRE=0 CSTG=9 RUN=15 SCH=1 LED=0 TICK=50 BAT=4064mV CHG=1 BBPU=000C CLR=00000000 CPC=00000000 CSPSR=00000000 CSP=00000000
IRQ gpt=4983
USB FADDR=3E CFG=1 TX_ON=1 STALL=0 CON=00000021 PWR=10
USB INCSR=03/00 OUTCSR=00 CNT=0 RST=2 EP0=14 TX=1277 RX=34
USBQ pend=0 ep0st=0 txq=144 rxq=0 fldrop=0/0 rxdrop=0/0
```

These read-only results establish a responsive BareOS baseline with
`RUN=15`, scheduler/tick activity, charger indication and USB endpoint
traffic. The reported battery reading was 4064 mV. This confirms normal
operation with the battery installed; it does not yet establish BootROM or
standalone probe stability under the same condition. The owner approved
entering battery-installed BootROM using the legacy documented procedure
(power off, hold `0` or `*`, then plug in USB). Await physical confirmation
that BootROM is ready before issuing any device command. No flash write,
reboot command or kernel rebuild was issued in this session.

After reviewing the exact physical timing requirement with the owner, no
further device transition was initiated by the host. The owner requested
commands to perform the timed comparison manually. The battery-installed
BootROM procedure and two standalone probe cases (host exits; passive USB
handle remains open) are documented in
[Battery RAM validation](BATTERY_RAM_VALIDATION.md). Results remain pending;
the battery-installed RAM probe result was pending at that point. The
healthy BareOS baseline did not itself answer whether battery power
stabilizes a standalone RAM probe.

### Batteryless standalone control, host exits

After using `lavos_ram_probe.py prepare` and `jump`, the owner reported
this timing with the battery removed: the keypad LED stayed on for
approximately 22 seconds, with no reboot during that interval, then the
device began its BootROM reboot cycle again. The jump host process had
exited. This confirms the probe reached and remained temporarily past its
LED store under batteryless operation; the reboot was delayed rather than
immediate in this run. The duration is owner-timed and approximate, not a
host trace. No reset cause is identified. This is a batteryless control and
does not answer whether battery-installed BootROM execution is more stable.

### Battery-installed standalone probe, host exits

The owner subsequently repeated the already verified `prepare` and `jump`
sequence with the battery installed and the normal host jump process exited.
The owner reports that the keypad LED remained on and the phone had not
rebooted after more than 30 seconds. After a further observation interval of
about 20 seconds, the owner confirmed that it was still holding. The
observed minimum is therefore approximately 50 seconds, not an exact timed
measurement. This is a substantial improvement over the approximately
22-second batteryless interval. Longer-duration stability, the exact reset
mechanism in batteryless mode and independent CPU-state evidence beyond the
LED indication remain open. No flash writes or Linux rebuild occurred.

### Phase 3.5 host workflow prepared

No Linux handoff has been attempted in this phase yet. Added
`tools/mt6261/lavos_boot.py` as a separate RAM-only companion to the
standalone probe controller. It pins the existing artifact hashes, checks
the package structure/CRC, runs the previously hardware-used cache/remap
sequence, transfers and fully reads back the existing package and SYSRAM
stage, clears the stale stage status, reapplies controls in the same
connection as the stage jump, and attempts one bounded status/trace
collection. It does not rebuild the kernel or expose any flash command.

The user performs BootROM entry manually with the battery installed, then
uses one `boot` command; session logs and raw checkpoint reads are kept under
ignored `build/out/mt6261/hardware/`. This host workflow is documented in
`tools/README.md` and `docs/BATTERY_RAM_VALIDATION.md`. No hardware command
was run as part of preparing this tool. The next result must separately
classify stage status, kernel trace checkpoints and readback availability.

### First battery-assisted Linux RAM attempt

The owner ran `python lavos_boot.py boot` while following the battery-
installed BootROM procedure. The tool validated the existing artifacts:
Image 816,288 bytes, package 816,304 bytes and stage 488 bytes. In one
BootROM session it applied the documented cache/remap sequence, transferred
the package and stage, and read back all bytes plus the two control values;
all hashes/values matched. In the next session it cleared the stage status,
reapplied the cache/remap sequence and issued `jump_da 0x70008800`.

The jump command returned to the host. The legacy tool printed
`warning: odd bytes are zeroed by BROM` during the 32/16-bit control-write
sequence; its implementation prints this if a write status differs from
`1`, but it does not report which write or the observed status. The host
workflow did not verify the cleared stage-status word in that second
session. This warning is unresolved and prevents claiming every
pre-handoff control write was accepted.

The tool then attempted one new BootROM connection to read the stage status
and 28-byte kernel trace. It failed with `unexpected response`; no
checkpoint bytes were collected. The owner reported the display remained
blank/unchanged and no visible reboot occurred. Neither the jump return,
blank display, lack of visible reboot nor failed USB readback proves stage
or Linux execution.

**Earliest unverified execution boundary:** entry to the SYSRAM handoff
stage at `0x70008800`. Stage contents and package were verified before the
jump, but no fresh status value (stage status `1`), status `7`, raw kernel
trace checkpoint `1`, or `start_kernel()` checkpoint `4` was recovered.
No kernel modifications or rebuilds were made, and no persistent writes
occurred. Preserve host log:
`build/out/mt6261/hardware/linux-ram-20261224-003206/host.log`.
Do not repeat this exact handoff without resolving the write-status and
post-jump observability gaps.

### Phase 3.6 — boundary 1 staging and BROM write-status blocker

**Date:** 2026-12-24; battery installed per owner report
**Linux rebuild:** none; **persistent writes:** none
**Stage execution:** not verified; jump command was not issued

The owner ran `python lavos_boot.py diagnose 1`. Host artifact validation
passed for the 816,288-byte Image, 816,304-byte package and 580-byte stage.
The initial session applied cache/remap controls, transferred the stage to
`0x70008800`, and fully read it back. Both initial control readbacks matched.
The patched helper would have stopped if the file-backed control writes had
returned a status other than the pinned tool's expected value 1, so those
initial writes received expected status responses.

The source shows the warning `warning: odd bytes are zeroed by BROM` comes
from `send_buf()`: after each file-backed write, the BROM status is expected
to be `1` at both command acceptance and payload completion. A different
status sets one generic flag and produces the warning. The code checks
alignment separately and would exit with `unaligned write` before
transmission, so the warning is not evidence that odd-length alignment was
wrong. The old output cannot identify the address, write command, phase or
actual status. From the captured previous output it is only bounded to the
final session containing stage-status clear, cache control, cache
invalidation and EMI remap. The warning could correspond to any file-backed
write in that sequence. Individual statuses were not retained, and prior
readbacks came from the staging session, so final configuration was not
established.

`mtk_dump_diagnostics.patch` applies only to a working copy of the pinned
submodule source. It makes the first unexpected write status fatal and
prints address/phase/expected/actual status; it logs the numeric `jump_da`
response and labels execution unknown. The legacy submodule is unchanged.
The controller keeps final status read, cache/remap writes, final readback
and jump within one libusb process. Command stdout/stderr, staged inputs and
raw readback bytes are retained under the ignored session directory. It no
longer reconnects automatically after the jump.

On the first boundary-1 hardware run, the final session attempted to clear
`0x7000a800` using `write32`. BootROM returned status 3 in the command phase;
the patched host tool stopped before sending data. No jump command was
issued. The earlier session's stage transfer/readback and cache/remap
readbacks passed. The exact meaning of status 3 is not documented in the
pinned source and is left unresolved. The tool no longer writes that word;
the stage publishes its own status when it reaches a checkpoint and the
host records the pre-existing value as stale.

Ten stage artifacts compiled without rebuilding Linux: normal stage 0 and
diagnostic stages 1–9. Variants park with the documented keypad LED on at
initial assembly entry, SVC mode/stack setup, C entry, cache/remap
validation, package header validation, source CRC, copy completion,
destination CRC and final handoff preparation. The last stage parks before
the actual Linux branch. The build manifest records each stage size and
SHA-256; static ARMv5TE and instruction checks passed. The Linux Image
remains 816,288 bytes with its previously pinned digest.

Loader source review: stage entry is ARM-word aligned at `0x70008800`;
`msr cpsr_c,#0xd3` establishes SVC with IRQ/FIQ masked before stack use;
stack top is `0x7000b000` (eight-byte aligned); code must already enter in a
privileged mode for the CPSR write. C reads remap/cache state, bounds the
header, computes source CRC, copies to `0x8000`, computes destination CRC,
creates the fixed CORE/MEM/NONE ATAG sequence at `0x2000`, and branches
through `bx` to the word-aligned raw Image. The package source and kernel
destination do not overlap for the audited image. The compiler is restricted
to ARMv5TE ARM-state soft-float. These findings are static. The assumed BROM
entry privilege/state, successful stage execution, the 13-million bit-loop
cost of both CRC passes, final register visibility and Linux entry remain
unverified. CRC remains enabled.

### Boundary 1 — initial assembly entry observed

The owner reran `python lavos_boot.py diagnose 1` with the revised tool.
Artifact checks passed. The selected 580-byte stage and initial cache/remap
reads verified. In the final BootROM session, the pre-existing status word
was read as `0x0a884a3c` and explicitly treated as stale. Final cache/remap
readbacks matched; `jump_da` returned protocol status `0x0000`. The owner
reported the keypad LED on after the jump. Stage 1 writes `3` to the
documented `PMU_KPLED_CON0` and loops immediately, so this visible indication
confirms the initial assembly code reached that store. It does not establish
SVC mode setup, stack use, C entry or Linux execution. No automatic
post-jump reconnect was attempted. Raw artifacts remain in
`build/out/mt6261/hardware/stage-boundary-1-20261224-005548/`.

**Next bounded test:** after the owner manually returns the device to
battery-installed BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 2`.
That variant sets SVC mode and the SYSRAM stack before turning on the LED
and parking. Report whether the LED turns on. Do not run later boundaries or
the Linux handoff until this boundary is observed.

### Boundary 2 — SVC and stack-pointer setup observed

The owner ran `python lavos_boot.py diagnose 2`. Artifact validation,
initial cache/remap reads, stage transfer and byte-for-byte readback passed.
The final session read pre-existing status `0x0a086a3c` (stale), verified
final cache/remap values, then received `jump_da` status `0x0000`. The owner
reported the keypad LED on. In this selected binary, the LED store follows
`msr cpsr_c,#0xd3` and `ldr sp,=__stack_top`; this confirms both setup
instructions executed. It does not test an actual stack memory access or C
entry. Artifacts are under
`build/out/mt6261/hardware/stage-boundary-2-20261224-005857/`.

**Next bounded test:** after manually returning to battery-installed
BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 3`. It turns the
LED off after assembly setup, enters `mt6261_load_image()` and turns the LED
on at its first C checkpoint. Report whether it turns on; do not proceed to
boundary 4 until that is observed.

### Boundary 3 — C loader entry observed

The owner ran `python lavos_boot.py diagnose 3`. Artifact validation passed;
the 92-byte selected stage, initial controls and final controls read back
correctly. The stale pre-existing status was `0x0a884abc`, and the jump
response was `0x0000`. The owner reported the LED on. This variant turns the
LED off after the assembly mode/stack-pointer instructions, then calls
`mt6261_load_image()`; the LED turns back on at that function's first C
checkpoint. This confirms control reached the C loader checkpoint. It does
not show a C stack memory access, remap/cache validation or Linux entry.
Artifacts are under
`build/out/mt6261/hardware/stage-boundary-3-20261224-010031/`.

**Next bounded test:** after manually returning to battery-installed
BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 4`. It proceeds
through C entry and both remap/cache checks before turning on the LED.
Report whether it turns on; do not proceed to boundary 5 until that is
observed.

### Boundaries 4 and 5 — loader checks and package header observed

The owner ran `diagnose 4` and reported it worked. The 168-byte stage and
initial/final register readbacks verified; the selected C path then read
`EMI_REMAP` and `CACHE_CON`, passed both programmed-state checks and reached
its LED checkpoint. The jump protocol response was `0x0000`; stale
pre-existing status was `0x0a084b3c`. Session artifacts:
`build/out/mt6261/hardware/stage-boundary-4-20261224-010249/`.

The owner then ran `diagnose 5`. The 816,304-byte staging package, including
its header and Image, was transferred and read back byte-for-byte; the
280-byte stage also matched. The stage reached the package-header/bounds
checkpoint and the owner reports the LED is currently on. Jump response was
`0x0000`; pre-existing status `0x0e884a3c` was treated as stale. This
confirms execution through header validation, not CRC or kernel entry.
Session artifacts:
`build/out/mt6261/hardware/stage-boundary-5-20261224-010312/`.

**Next bounded test:** after manually returning to battery-installed
BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 6`. It verifies
the source CRC before turning on the LED. Allow time for this full-image
pass and report the LED state and approximate wait; do not infer failure
solely from delay.

### Boundary 6 — source CRC completed

The owner ran `diagnose 6`. The package and 384-byte stage readbacks
matched; final cache/remap checks passed and `jump_da` returned `0x0000`.
The owner reports the LED turned on after approximately six seconds. This
confirms the stage completed its source CRC check and reached the checkpoint
without finding a CRC mismatch. The timing is a single approximate
observation for this run, not a general performance result. The stale
pre-existing status was `0x0a082a3c`. Artifacts are under
`build/out/mt6261/hardware/stage-boundary-6-20261224-010457/`.

**Next bounded test:** after manually returning to battery-installed
BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 7`. It copies the
Image to the kernel destination and parks after the copy loop, before the
destination CRC. Report whether the LED turns on; do not proceed to boundary
8 until observed.

### Boundary 7 — kernel copy completed

The owner ran `diagnose 7`. The package and 420-byte stage readbacks
matched; final cache/remap checks passed and `jump_da` returned `0x0000`.
The owner reports the LED turned on after approximately eight seconds. This
confirms the loader completed its byte-copy loop from staging PSRAM to the
kernel destination and reached the checkpoint. It does not yet verify the
destination contents. The timing is one approximate device observation.
The stale pre-existing status was `0x0a884abc`. Artifacts are under
`build/out/mt6261/hardware/stage-boundary-7-20261224-010557/`.

**Next bounded test:** after manually returning to battery-installed
BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 8`. It computes
the destination CRC and turns on the LED after the check passes. Report
whether the LED turns on and the approximate wait.

### Boundary 8 — destination CRC completed

The owner ran `diagnose 8`. The package and 468-byte stage readbacks
matched; final cache/remap checks passed and `jump_da` returned `0x0000`.
The owner reports the LED turned on after approximately eight seconds. This
confirms the CRC over the copied kernel destination matched the package
CRC. Together with boundary 6, this is evidence that both source and
destination CRC checks passed in their respective runs; it is not one
continuous run. Timing is an approximate single-run observation. The stale
pre-existing status was `0x0a886abc`. Artifacts are under
`build/out/mt6261/hardware/stage-boundary-8-20261224-010734/`.

**Next bounded test:** after manually returning to battery-installed
BootROM, run `python3 tools/mt6261/lavos_boot.py diagnose 9`. It validates
the source and destination, writes the ATAG block, and parks just before
branching to Linux. Report whether the LED turns on. If boundary 9 is
confirmed, the next separate experiment can use the normal stage to test
raw kernel entry.

### Boundary 9 — final loader checkpoint observed

The owner ran `diagnose 9`. The package and 576-byte stage readbacks
matched; final cache/remap checks passed and `jump_da` returned `0x0000`.
The owner reports the LED turned on after about seven seconds. The selected
stage reaches this checkpoint after source CRC, kernel copy, destination
CRC and ATAG construction; it parks immediately before the raw kernel
branch. This verifies the loader path through final handoff preparation.
It does not execute the branch instruction or prove Linux entry. The stale
pre-existing status was `0x0a086a3c`. Artifacts are under
`build/out/mt6261/hardware/stage-boundary-9-20261224-010851/`.

The existing kernel trace is in PSRAM at `0x3000`, but BootROM readback has
not worked after prior non-returning handoffs. A visual entry marker was
added and then observed as described below.

### Linux raw-entry LED marker prepared

The boundary-9 result justified a diagnostic-only kernel change: there was
no observable path to the existing PSRAM trace after the branch. Added
tracked patch `0006-arm-add-mt6261-kernel-entry-led-checkpoint.patch`. It
writes the already documented keypad LED ON value only after Linux validates
the entry registers and ATAG terminator in `head-nommu.S`. The normal
SYSRAM stage clears the LED immediately before `bx` to the Image. A later
LED-on state therefore indicates kernel raw entry passed the boot-ABI/ATAG
checks; a jump response or loss of BROM alone remains insufficient.

The repository-required `bc 1.08.2` was installed by the owner after the
environment check found it missing. `make mt6261-audit JOBS=4` applied all
seven tracked patches and passed the ARMv5TE/platform audit. Host results:

| Artifact | Size | SHA-256 |
|---|---:|---|
| MT6261 `vmlinux` text | 744,024 B | — |
| Raw Linux Image | 816,288 B | `c7d43ac5dd332815380fe1e110570e257be8a3b0434d799b21c79b53fea34914` |
| Staging package | 816,304 B | `30cba143d6b6901a7478c71870e6f15886210391435c0f6c6b0be2c9fc07ef8e` |
| Normal SYSRAM stage | 556 B | `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3` |

The kernel text grew by 44 bytes for patch 0007; Image size and linked
`start_kernel` address are unchanged. Audit found the raw-entry and
`mt6261_start_kernel_led_checkpoint` symbols, and ARM instruction and ELF
checks passed. Disassembly shows `start_kernel()` calls the second marker
before processor setup; it writes the LED OFF value to `0xa0700c80`. The
host utility pins these new Image/package hashes.

### First Linux raw-entry marker observed

The owner ran the updated `lavos_boot.py boot` with the battery installed.
The package and 556-byte stage read back exactly; final cache/remap controls
read back correctly; `jump_da` returned `0x0000`. The stale pre-existing
SYSRAM word was `0x0a884b3c` and was not interpreted. About five seconds
later, the owner reports the keypad LED turned on and remained on. The
normal stage clears the LED immediately before branching. In the new Image,
the LED-on store is after `head-nommu.S` validates `r0`, `r1`, `r2` and the
ATAG terminator. This is independent visible evidence that execution entered
Linux and passed those ABI checks. It is the first verified MT6261 raw
kernel entry; it does not prove `start_kernel()`, since processor lookup and
initialization continue after this marker. No automatic BROM reconnect was
attempted and no flash write occurred. Artifacts remain under
`build/out/mt6261/hardware/linux-ram-20261224-012310/`.

### First `start_kernel()` checkpoint observed

The owner ran `lavos_boot.py boot` with battery-installed BootROM. Artifact
validation passed; the 816,304-byte package and 556-byte stage were read
back; final cache/remap controls matched; `jump_da` returned status zero.
The pre-existing SYSRAM status `0x0a884bbc` was stale and not treated as
evidence. About seven seconds after the command, the owner observed the LED
turn on briefly, then turn off. The stage turns it off immediately before
branching; the raw kernel head turns it on only after validating the entry
registers and ATAG terminator; `start_kernel()` turns it off in its first C
checkpoint before processor setup. This on-then-off sequence independently
confirms that execution reached the instrumented `start_kernel()` path.
It does not establish completion of remaining kernel initialization,
reaching the later IRQ gate, or a usable Linux system. The PSRAM trace has
still not been recovered. No flash writes occurred. Session artifacts are
at `build/out/mt6261/hardware/linux-ram-20261224-013306/`.

### Phase 4.2 — grouped initialization and userspace checkpoints prepared

The owner reported that the previous initramfs image again produced the same
brief two-blink sequence followed by keypad LED off. This does not distinguish
the existing GPT markers from the old `kernel_init()` / pre-exec on/off stores,
and does not verify that Linux reached `rest_init()`, dispatched PID 1, or
attempted bFLT execution. No new hardware run is claimed here.

Audited the Linux 3.18.140 `start_kernel()` → `rest_init()` → `kernel_init()`
→ `kernel_init_freeable()` → `run_init_process()` order and active ARM7EJ-S
NOMMU configuration. Added patch `0011` with CPU-loop pulse-coded stages 10–14,
plus a brief userspace-entry flash and a steady LED marker only after the
bFLT program returns from a complete write syscall (`/dev/kmsg`, with a
stdout fallback). Pulse timing is not
interpreted as GPT time. User-mode LED access and syscall behavior have not
been physically verified.

Host build and audit passed with the new diagnostic image:

- Image: 841,184 B, SHA-256
  `6a4014f8c76d5f6d4d35ec5e2f49632266a3179cdc902a976262f7d9b0a49094`.
- Package: 841,200 B, SHA-256
  `551aabd0fbb7dd429ecf4c4657968478d322b91e40aa7d9626999309e4786bac`.
- ELF text/data/BSS: 762,072 / 66,740 / 44,036 B.

The next hardware test must distinguish the 1-pulse pre-`rest_init()` marker,
2-pulse `kernel_init()` entry, 3-pulse return from `kernel_init_freeable()`,
4-pulse pre-exec marker, 5-pulse exec-failure marker, a brief flash at bFLT
entry, and steady LED state after a complete write syscall returns. Keep the battery installed and use the
normal RAM-only command. No persistent flash writes occurred.

### Phase 4.2 — first bFLT userspace syscall observed

Session `build/out/mt6261/hardware/linux-ram-20261224-115955/` contains the
matching 841,200-byte staging package and 556-byte SYSRAM stage. The package
readback matches SHA-256
`551aabd0fbb7dd429ecf4c4657968478d322b91e40aa7d9626999309e4786bac`; cache
and EMI remap readbacks match the values written by the host workflow. The
host log records `jump_da` status `0x0000`; that response is not counted as
execution evidence.

The owner reports initial pulses, then repeated long LED pulses roughly every
5–10 seconds for about 2–3 minutes, followed by the LED remaining lit. In the
pinned image, the pulse groups are bounded CPU-loop markers through
`rest_init()`, the PID 1 kernel thread, `kernel_init_freeable()` and the
pre-exec/failure boundary. The userspace probe gives a brief LED flash on bFLT
entry and holds the LED on only after a full-length `/dev/kmsg` write returns.
The final steady indication is therefore evidence of bFLT userspace entry and
completion of that Linux syscall. The reported slow pulse spacing is
consistent with the deliberately uncalibrated diagnostic loops; it is not a
timer measurement.

This is the first verified userspace execution milestone. Scheduler dispatch
and at least one kernel-to-userspace transition and SVC round trip occurred.
Repeated GPT delivery, continued timekeeping, shell availability and a full
boot remain unverified. The session has no post-handoff kernel-log or trace
readback. No persistent flash write occurred.

### Phase 5.1 — opt-in EP0 UDC host build

Patch `0013-usb-gadget-add-mt6261-ep0-udc.patch` adds a separate experimental
MT6261 PIO UDC configuration. It uses the byte-wide controller map and USB
IRQ 25 documented in the pinned legacy source, and configures Linux Gadget
Zero (`0525:a4a0`) as a test identity. This differs from the BootROM
`0e8d:0003` identity. The UDC source includes PSRAM trace values for UDC
entry, PHY ready, controller ready, pull-up, bus reset, SETUP, response and
configuration.

The host build and ARM image audit pass for `build/out/mt6261-usb-ep0/`:
Image 927,776 bytes; ELF text 845,168, data 71,460 and BSS 47,852 bytes.
This is host-side evidence only. Linux-controlled attachment, EP0 transfers,
successful enumeration and trace recovery have not been observed on hardware.
The `0e8d:0003` event reported before handoff is treated as BootROM activity,
not Linux enumeration. No hardware test or persistent write is recorded for
this build.

The host utility records pre/post sysfs inventory, unprivileged udev kernel
events, a jump timeline and available dmesg output in each session. Its
post-jump observation defaults to 300 seconds and is configurable up to 900
seconds. EP1 PIO request completion, EP2 notifications and CDC ACM remain
unimplemented; this configuration does not provide a shell path.

The first EP0-config RAM run was observed for 300 seconds in session
`build/out/mt6261-usb-ep0/hardware/linux-ram-20261224-130806/`. Artifact and
RAM readbacks passed. Host monitoring recorded one USB interface `unbind` at
monotonic 6438.712, while the jump began at 6447.960. There were no USB events
after the jump. Both pre- and post-run sysfs snapshots retained `0e8d:0003`
with device number 17; `0525:a4a0` did not appear. Host dmesg was unavailable
(`Operation not permitted`). This run provides no evidence of Linux UDC
attachment, EP0 traffic or Linux execution; the only event preceded handoff.

Source review found the initial UDC start path did not explicitly deassert
the USB pull-up before reinitializing the controller. Patch 0013 now forces
pull-up off before PHY settling and controller reset, then reconnects after
configuration so the host can discard the BootROM instance. This correction
is not yet built or hardware-tested. Whether Linux reaches UDC startup
remains unresolved.

### Linux Gadget Zero enumerated on the host

The next run, session
`build/out/mt6261-usb-ep0/hardware/linux-ram-20261224-132212/`, used the
explicit pull-up disconnect correction. Host sysfs and udev events now
provide positive Linux USB evidence. The jump began at monotonic 7293.451.
The host removed BootROM `0e8d:0003` at 7358.250, then added `0525:a4a0` at
7358.619, about 65.2 seconds after the jump. The new device reported product
`Gadget Zero`, manufacturer `Linux 3.18.140 with mt6261-udc`, and EP0 max
packet 64. The final sysfs snapshot reported two configurations and active
configuration value 3, with interface `3.0`.

This confirms Linux-controlled enumeration and successful standard EP0
descriptor/configuration exchanges. It proves execution reached UDC startup
and gadget bind. USB endpoint data transfers, interrupt notifications, CDC
ACM, a Linux TTY and an interactive shell remain unverified. Host dmesg was
inaccessible (`Operation not permitted`); unprivileged udev events and sysfs
identity/configuration are retained. No persistent flash operation occurred.

### Phase 5.2 — EP1 PIO build prepared

Pinned legacy `firmware/hal/usb_serial.c` documents the EP1 direction switch:
`usb_set_mode()` changes indexed EP1 MODE via INCSR2 bit 5 (lines 169–180);
`usb_init_ep1()` programs separate IN and OUT max-packet registers at 64 bytes
and returns to OUT mode (210–242); receive reads COUNT1/COUNT2 and EP1 FIFO,
then acknowledges OUTCSR1 (485–523); transmit switches to IN around FIFO and
INPKTRDY writes and returns to OUT (632–662). Thus both endpoint addresses can
be advertised at endpoint number 1, while driver access to the shared indexed
register view is serialized. This is the legacy behavior, not yet Linux
hardware evidence.

Patch 0014 adds Linux gadget request queues for EP1 bulk IN and OUT with
bounded 64-byte PIO packets, multi-packet request accounting, short OUT
completion, optional IN ZLP handling, oversized RX rejection, and MODE
switching around accesses. EP2 notification and interrupt endpoints remain
unsupported. The separate EP0 configuration built and passed the ARM audit
as `build/out/mt6261-usb-ep1/`: Image 927,776 bytes, text 846,600, data
71,460, BSS 47,852; SHA-256
`8b279f11bd79c5a0b35284481303d6c455ab4cb5925ec1b75719a62387e38b41`.
The host libusb source/sink tool compiled against libusb 1.0.30. It tests
zero-filled, short-terminated OUT sizes 1–4095 (checked by Gadget Zero's
default zero pattern) and reads 4096-byte zero-filled IN requests.

### Phase 5.2 — bidirectional EP1 transfers verified

On the EP1 image in session
`build/out/mt6261-usb-ep1/hardware/linux-ram-20261224-135423/`, the host
opened Linux Gadget Zero (`0525:a4a0`) in configuration 3, interface 0, with
bulk OUT `0x01` and bulk IN `0x81`. The user-provided host test transcript
reports three repetitions of OUT sizes 1, 63, 65, 127, 257, 1025 and 4095
bytes. All 21 OUT transfers were accepted and validated by Gadget Zero's zero
pattern. Each repetition also read 4096 bytes from bulk IN and verified the
zero source payload. Reported elapsed times were 0.024–0.063 seconds per
OUT/IN pair. This is hardware evidence of bidirectional EP1 PIO data transfer,
including multi-packet and short-terminated requests, beyond enumeration.

The first host attempt printed `device 0525:a4a0 not openable`; rerunning the
same utility with elevated host permissions succeeded. That message is a
generic libusb open failure and did not indicate a device-side transfer fault.
The pasted successful transcript is the recorded evidence; a corresponding
`bulk-test.log` was not present in the repository session directory when
checked. No persistent flash operation occurred. CDC ACM, the Linux gadget
TTY and an interactive shell remain unverified.

### Phase 5.3 — generic serial image built, hardware pending

The UDC exposes EP0 and EP1 IN/OUT but not EP2. CDC ACM therefore remains
deferred: although the legacy firmware documents an EP2 interrupt notification
endpoint, neither its Linux interrupt mapping nor a notification transaction
has been proven. A new tracked patch defaults only the MT6261 build of Linux
`g_serial` to generic bulk mode; non-MT6261 builds retain upstream's CDC ACM
default. The dedicated `configs/mt6261_usb_serial_defconfig` disables Gadget
Zero and enables native TTY, `g_serial`, devtmpfs, and procfs.

The kernel host build and ARM audit passed. Raw Image is 977,504 bytes, SHA-256
`d6bc3d9596e6d2219877539cebc82c5f9f0448e5109c1cfb9739f10ba228dc80`. ELF
text/data/BSS are 901,788/72,468/48,336 bytes; linked resident end is
`0x00102730`. Staged package is 977,520 bytes and the SYSRAM stage is the
verified 556-byte stage. The bFLT terminal init is 1,680 bytes with a 2 KiB
stack and no relocations. It mounts devtmpfs and procfs, opens `/dev/ttyGS0`,
and serves live `/proc/version`, `/proc/meminfo`, `/proc/interrupts`,
`/proc/uptime`, and `SYSLOG_ACTION_READ_ALL` output over a repeated command
loop. These are host-side results only. On-device enumeration as `0525:a4a6`,
dynamic tty creation, concurrent input/output, command responses, and actual
memory headroom remain unverified. No persistent flash operation occurred.

The first serial-image run, session
`build/out/mt6261-usb-serial/hardware/linux-ram-20261224-142120/`, completed
RAM staging and readback, then the host monitor detected Linux gadget
`0525:a4a6`. The user's host log identifies Product `Gadget Serial v2.4` and
Manufacturer `Linux 3.18.140 with mt6261-udc`. This is Linux-controlled
enumeration, but not yet TTY or userspace-terminal evidence. The host is
running Arch kernel `7.3.9-arch1-1`, for which `modprobe usbserial` reported
that the module was absent. No `ttyUSB` availability is therefore claimed.
A separate libusb terminal was built to test the same EP1 transport without a
host serial kernel module; it has not yet been run on hardware.

### Phase 5.3 — interactive Linux userspace reached

The user ran the direct libusb terminal against the already enumerated
`0525:a4a6` gadget without a host `usbserial` module. The host tool claimed
interface 0 (OUT `0x01`, IN `0x81`), received the userspace greeting and
prompt, accepted repeated input, and received responses to `help`, `uname`,
`meminfo`, and `uptime`. This verifies a bidirectional interactive path from
the host through Linux gadget bulk endpoints to the running bFLT `/init`.
`help` returned the expected command list; `uname` and memory data came from
`/proc/version` and `/proc/meminfo`.

At the sampled moment `/proc/meminfo` reported `MemTotal=3016 kB`,
`MemFree=1876 kB`, `MemAvailable=1724 kB`, `Slab=1020 kB`, and
`KernelStack=104 kB`. These are measured running-kernel values from one
session, not a steady-state budget; memory changed by roughly a few kilobytes
between reads and should be measured again after more services are enabled.
`/proc/uptime` advanced from `406.99` to `413.92` seconds across successive
requests, verifying timekeeping progress over that interval.

The user subsequently retrieved real kernel output through `dmesg`, including
`g_serial ready`, the initial-console warning, and `Freeing unused kernel
memory: 56K`. `/proc/interrupts` reported GPT1 at 59,282 and USB at 269, with
`Err: 0`; this is a live snapshot, not a sustained interrupt test. The user
also pressed Up, which arrived as literal `^[[A` and was reported as an
unknown command; shell history is not implemented.

The saved raw bridge stdout at
`build/out/mt6261-usb-serial/hardware/linux-ram-20261224-142120/serial-transcript.txt`
confirms that the first `uname` response contained one extra 64-byte prefix
of the `/proc/version` payload before the complete version string. The second
`uname` response was clean. The captured `interrupts` responses were clean and
showed counters advancing: GPT1 80,678 to 81,640 and USB 316 to 389, with
`Err: 0`. This establishes duplicated host-received bytes for one response,
but does not yet locate the fault between `g_serial`, UDC queue/completion
handling, and host transfer handling. A later `/proc/meminfo` response in the
same raw capture also repeated the `SwapCached` and `SReclaimable` records
without an intervening newline. Its reported memory values remained stable at
`MemTotal=3016 kB`, `MemFree=1876 kB`, `MemAvailable=1724 kB`, and
`Slab=1020 kB`. A subsequent optional host payload trace captured the
`Bounce` record twice as two separate 27-byte USB IN completions with identical
payloads (`USB IN #77` and `#78`). Thus that duplicate was already in the
device-to-host transfer stream before terminal rendering. This narrows the
fault to the gadget/userspace/UDC path; it does not yet distinguish among
those layers. A second traced run returned the static `help` response once,
then duplicated the `/proc/version` response as two identical 64-byte IN
completions followed by two identical 48-byte completions. The bytes match
the same response's packet-sized portions. In the first trace,
`SwapCached` and `SReclaimable` each appeared once, while `Bounce` duplicated.
This makes host terminal rendering an unlikely source and points toward
multi-packet/device-stream handling, but does not yet prove whether the
duplicate is produced by `/proc` reads, `g_serial`, or UDC request/FIFO state.
The earlier repeated USB row was not reproduced in the raw capture.
Long-duration interactive stability,
reconnect recovery, and BusyBox remain unverified. No persistent flash
operation occurred.

### 2026-12-24 — read-only host observation of the active Linux gadget

At `2026-12-24T09:42:42Z`, host sysfs reported USB device `1-7` as
`0525:a4a6`, `bcdDevice=0318`, manufacturer `Linux 3.18.140 with mt6261-udc`,
product `Gadget Serial v2.4`, full speed (`12`), configuration `1`, and
authorized. This is distinct from BootROM `0e8d:0003` and is consistent with
an enumerated Linux gadget. The check was read-only; no endpoint or userspace
data request was issued. `lsusb` could not initialize libusb in this
environment (`-99`), and no `/dev/ttyACM*` or `/dev/ttyUSB*` node was present.
This does not establish host TTY binding or live data transport.

The host terminal's stdout path was subsequently audited and changed to loop
until every byte from a completed USB IN transfer is written, retrying
`EINTR` and detecting zero-progress writes. This addresses possible host
output truncation only; it does not explain the repeated payloads already
seen as separate USB IN completions. The updated host tool compiles with
`-Wall -Wextra -Werror`.

### 2026-12-24 — USB-004 attempt blocked before `txprobe`

The user first connected to a pre-existing Linux session and entered
`txprobe`; that session's `/init` returned `Unknown command`, so no probe
payload was sent. The saved test image still contains the `txprobe` command.
The user then ran the queued RAM boot with
`build/out/mt6261-usb-serial/`; session
`build/out/mt6261-usb-serial/hardware/linux-ram-20261224-162720/` records
verified staging and a Linux gadget add at 16:28:39 local time as
`0525:a4a6`, full speed, configuration 1.

Three subsequent host bridge launches exited. The retained retry trace ends
with the bridge banner followed by `USB IN: LIBUSB_ERROR_IO`; the associated
stdout capture is empty. A later `lsusb -d 0525:a4a6` still found device 030.
The user-provided host journal shows Linux enumeration at 16:28:39 and no
later USB disconnect in the displayed interval. This establishes that the
host could still enumerate the Linux gadget while the bridge's IN transfer
failed. It does not establish a `txprobe` response, duplication behavior, or
whether the transfer error originates in host libusb, the endpoint, or the
UDC. USB-004 remains pending; the next diagnostic is a bounded usbmon capture
of one bridge launch while the existing gadget remains enumerated. No reboot
or persistent write is needed for that capture.

### 2026-12-24 — USB-004 payload duplication reproduced

The user then ran `txprobe` once through the generic serial bridge against
the RAM-booted image. The source command performs one Linux `write()` of 112
bytes: 64 `A` bytes followed by 48 `B` bytes. The saved bridge trace at
`build/out/mt6261-usb-serial/hardware/usb-004-transfer-trace-2.txt` records
four device-to-host completions for that response: 64 `A`, 64 `A`, 64 `A`,
then 48 `B`. The separate `help` response in that session appears once.
Thus the captured device-to-host stream contained 192 `A` bytes plus 48 `B`
bytes for a single 112-byte command response. Duplication is present before
terminal rendering and is specific to this multi-packet response in this
sample. The exact responsible layer is not yet proven.

The attempted host usbmon capture could not start because the host lacks
`usbmon` for kernel `7.3.9-arch1-1`; `/sys/kernel/debug/usb/usbmon/1u` was
absent. A later bridge run received the real Linux greeting and prompt, then
the payload. No reboot was needed for the successful payload capture. No
persistent writes occurred.

### 2026-12-24 — one-request USB serial diagnostic build

To distinguish g_serial's multiple queued writes from EP1 packet handling,
an isolated configuration enables `CONFIG_USB_G_SERIAL_SINGLE_REQUEST`. It
limits the generic serial read and write request queue to one request at a
time and is disabled in the stable serial configuration. Host build and
`tools/mt6261/audit.py` passed. Candidate Image:
`build/out/mt6261-usb-serial-q1/arch/arm/boot/Image`, 977,504 bytes,
SHA-256 `e6e19279aa1cbca808beba99ef1707c93b41b66e74ede555f64e8d9e77ba7f69`.
Embedded bFLT `/init` is 2,988 bytes, SHA-256
`d5d43c2ee47a5fb83ea8d80c22b9985f81a7d92c5843fb77173b302b4d306bfa`;
staged package is 977,520 bytes, SHA-256
`b4dbf9606b657e1109525c818766ce077ac5a6d987955ceca443b241cfa5d724`.
At build time the candidate had no hardware result. The following test entry
records the later physical comparison. The stable image/config remain
untouched.

The user booted this q1 candidate in RAM and ran `txprobe` once. The trace at
`build/out/mt6261-usb-serial-q1/hardware/usb-005-transfer-trace-user.txt`
records one 64-byte A completion and one 48-byte B completion, then the
prompt. The help response also arrived once. This contrasts with the normal
queue-depth-16 image's three 64-byte A completions plus one 48-byte B
completion. Limiting g_serial to one outstanding request removed the
duplication in this comparison. This is evidence that request queueing is
involved, but it does not identify the exact race or establish sustained
integrity. The stable configuration has not been changed.

The user then repeated `txprobe` three more times in the same session and
read `/proc/meminfo`. Parsing the complete q1 trace found four exact
64-byte-A/48-byte-B pairs total (the first run plus three repeats), with no
extra full-A IN completion. The multi-record `meminfo` response appeared
once and returned to the prompt. Its sample reported MemTotal 3016 KiB,
MemFree 1876 KiB, MemAvailable 1724 KiB, Slab 1016 KiB,
SReclaimable 228 KiB, SUnreclaim 788 KiB, and KernelStack 104 KiB.
This is hardware evidence that the q1 image passed repeated probe and one
multi-record response in one session; reconnect, prolonged traffic and
arbitrary-payload integrity remain untested.

### 2026-12-24 — USB-006 q1 host-bridge reconnect

Without changing the running q1 Linux image or entering BootROM, the user
closed and reopened `usb_serial_terminal`. The host bridge reopened the
enumerated gadget and returned to the `lavos>` prompt. The saved trace at
`build/out/mt6261-usb-serial-q1/hardware/usb-006-reconnect-trace.txt`
contains three `txprobe` attempts. IN records 13/14/15 show the first reply
as A64+B96, with an extra 48-byte B transfer. Records 29/30 and 40/41 are
the two exact A64+B48 replies. Two `uptime` replies were returned and advanced
from 1241.28 to 1243.76 seconds.
The initial `Unknown command` output corresponds to a leading carriage return
when the bridge opened; subsequent commands worked. This verifies one host
bridge reconnect and three further known-payload responses in the same Linux
boot. This corrects the earlier interpretation of this trace: queue depth one
did not eliminate duplication in this run. `usb_trace_audit.py` replays the
saved transfers and reports two exact responses of three. Physical USB cable
reconnect, arbitrary payloads, long-duration integrity, and the underlying
queue race remain open. No persistent writes occurred.

The same host analyzer found four exact A64+B48 responses in the earlier
USB-005 user trace. Across these two captured files, six of seven attempted
responses were exact. USB-007 tests the source-derived in-flight guard at the
default queue depth; its result is pending. Machine-readable analyzer output
is retained in ignored `usb-005-trace-audit.json` and
`usb-006-trace-audit.json` beside the original traces.

### 2026-12-24 — SD-001 diagnostic host build

An isolated q1 serial image with `CONFIG_MT6261_MSDC_R2_DIAG=y` was built
from the tracked patch series. The first compile found a 5 ms `udelay()` use
that ARM rejected; it was replaced with `mdelay(5)` before the successful
build. The final raw Image is 977,504 bytes, SHA-256
`4ad5a0e9ba06a4b17e557e97639a54d998f75ed634ce47bf513e42ed42e46709`.
The ELF reports text 902,764, data 73,028 and BSS 48,336 bytes. The 977,520
byte staging package SHA-256 is
`24222e254193dbaccb2f7a1dd7f0cbf9cfece3ea6a8646cc9d04cd7f474eec87`.
`tools/mt6261/audit.py` passed, including ARMv5TE instruction checks and
staging layout validation. The diagnostic sends only card identification
commands through CMD2 and logs raw RESP0–RESP3; it does not read or write
sectors. The first hardware result follows below.

The user then booted the first SD-001 diagnostic image and retrieved its
kernel log over the working USB TTY. The diagnostic entered MSDC setup but
reported `CMD0 failed (-110), status=00000000`; it did not reach CMD2, so no
R2 response evidence was collected. Review against the pinned
`firmware/hal/sd.c:61–65` found the diagnostic had not toggled SDC_CFG bit 16
around the MSDC clock-divider write, as legacy `msdc_set_clock()` does. This
is a supported candidate cause, not a confirmed one. The first image remains
in `build/out/mt6261-usb-msdc-r2/` for provenance.

A second isolated image now includes that exact clock-update toggle and has
passed host build and ARM audit. It remains hardware-pending. Image size is
977,504 bytes, SHA-256
`7c203d660dc1dd3cf68dd5f8848a674cb122c0e08ba324ff4aa48cfe4af1080a`;
staging package SHA-256 is
`877402e9a79887977b33951e612a637f375cbb911c8142fa459457c381c13edb`.
This variant still performs identification commands only and does not issue
sector access.

### 2026-12-24 — SD-001 source-timing correction, host-only

Before another card test, the diagnostic setup was compared with the pinned
legacy `sd_init()` at `firmware/hal/sd.c:514–533`. The prior candidate held
the controller reset bit for 100 µs instead of the legacy 1 ms and omitted
the legacy 2 ms settling delay after applying the slow divider. Patch 0020
now uses the source-documented intervals and retains the SDC_CFG bit-16
divider update sequence. This is a source audit finding, not a confirmed
hardware cause for the prior CMD0 timeout.

The rebuilt isolated candidate is
`build/out/mt6261-usb-msdc-r2-clock-v2/arch/arm/boot/Image`, 977,504 bytes,
SHA-256 `fc96d1958857f7e4684d3eb9803c5e1ff46c572b586fd609947e1edd79aa97ed`.
Its staging package is 977,520 bytes, SHA-256
`a001be3b087cf1e03fa1536e5287e2d8189d3f72ea091b973863f659a6ebe33f`.
ELF text/data/BSS are 901,788/73,028/48,336 bytes; the 556-byte stage and
ARM/layout audit pass. The older `clock` artifact is preserved. The new
image has not been run on hardware, and the host currently sees no MT6261
device (see the unattended host USB state check above).

### 2026-12-24 — LED-001 host validation

The isolated keypad LED image built with the userspace `ledon`/`ledoff`
commands, SYSFS, LED class, and the already-tested single-request USB serial
queue. `tools/mt6261/audit.py` passed. The raw Image is 985,856 bytes,
SHA-256
`3faa0ab52561f59ae8937cd7aaa5d9283d14a9c2686283483773a28bb292cbe9`;
ELF text/data/BSS are 903,708/73,220/48,340 bytes. The staged package hash
is `5f198a231d8e543794d7ad4c8089c55419457b514fd6fb98ac8731fdf0e55e49`.
This is host validation only: the LED has not yet been exercised through the
Linux LED class on hardware.

### 2026-12-25 — Remote BootROM enumeration and bounded identification attempt

`python3 tools/mt6261/lavos_boot.py status` reported USB ID `0e8d:0003`.
This status path checks host USB enumeration only; it does not establish a
BootROM protocol session. To avoid `mtk_dump connect`'s watchdog-register
write, the pinned helper was invoked once with only its `handshake` and
read-only `read16 0x80000000 8` commands, a 5-second device wait, and a
15-second process timeout. The output was `kernel driver is active, trying to
detach` followed by `unexpected response`. The helper exited before the
identification read began, and no output file was created. The physical HW
code and SW version were not confirmed in this session; the prior reported
`6261:8000` / `CB01:0001` values remain historical evidence only.

No target memory or register write, RAM staging, jump, reset, flash access,
or SD operation occurred. Libusb detached the host kernel driver from the
interface before the protocol response failure; the target's state afterward
is unknown.

The isolated USB-007 EP1-guard candidate was independently rechecked on the
host: Image 977,504 bytes, SHA-256
`c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`;
staging package 977,520 bytes, SHA-256
`4642b84a58624b92a7b7b60de7969747af3c957f57d1d619b125fd2c77bb8ce1`.
`tools/mt6261/audit.py build/out/mt6261-usb-serial-ep1guard` passed, reporting
text/data/BSS 901,788/73,028/48,336 bytes, kernel entry `0x8000`, and resident
end `0x00102730`. USB-007 was not booted because the required BootROM protocol
session was not established. This is host validation, not device evidence.

The user then ran the queued USB-007 RAM boot command. In session
`build/out/mt6261-usb-serial-ep1guard/hardware/linux-ram-20261225-113814/`,
the initial `mtk_dump_hold ... connect ...` command again returned
`unexpected response`. It produced no `BROM version` line and created no
target readback files. `usb-before.txt` and `usb-after.txt` both listed
`0e8d:0003` at device number 40; this is enumeration only. The staged Image
and 556-byte stage in the session are local host copies, and their hashes
match the audited artifacts. There is no evidence that RAM staging, the SYSRAM
handoff, or Linux execution began. The boot attempt stopped at protocol
handshake, before the `connect` path's watchdog write. No further transaction
was attempted.

The USB-007 post-enumeration test was automated with
`tools/mt6261/usb_serial_regression.py`. It drives ten sequential `txprobe`
requests and one `meminfo`, retains raw terminal bytes and completed USB
transfer records, and runs the existing response auditor. A synthetic PTY
bridge test passed on the host. This does not change USB-007's hardware-pending
state; the harness was not connected to the phone.

### 2026-12-25 — Stock NOR candidate ID reconciliation (source audit)

The pinned stock analysis contains two nearby JEDEC candidates. The six-entry
EXT SFI table lists `C2 20 16` at index 2 (Macronix) and `EF 70 16` at index
3 (Winbond). The recorded EXT selection site at `0x10005392` matches index 3
for the Lava stock image. The MAUI GFH separately records `CMEM_ID_INFO`
including `EF 70 16`, `CMEM_NOR_INFO` size `0x400000`, and erase unit
`0x1000`. Legacy SFI source comments refer to the bootloader-programmed
EF7016 configuration. Thus the C2 bytes are an alternate supported table
candidate, not a competing report of the selected Lava part.

This conclusion is `FIRMWARE_CONFIRMED` for the analyzed stock image and
`LEGACY_IMPLEMENTATION` for the source comments. It is not a new live JEDEC
read or current physical silicon confirmation. The W25Q32JV datasheet remains
a compatible cross-reference, not exact-package identification. No device
commands or writes were performed for this audit. Details and pinned evidence
paths are in [the NOR and flash layout record](hardware/FLASH_LAYOUT.md).

### 2026-12-25 — SFI MAC completion-bit source discrepancy

The BROM Thumb sequence at `0xFFF0076A` writes `0x0C` to `MAC_CTL`, waits for
bit 2 to become one (`LSLS #30`, loop while N=0), then waits for bit 1 to
become zero (`LSLS #31`, loop while N=1). The pinned custom DA
`mediatek_flash/payload/sfi.h` and legacy `firmware/hal/nor.c` instead wait
for bit 1 to become one and bit 0 to become zero. They agree with each other
but disagree with the BROM bit positions. No target test was run to decide
whether this is a controller mode/version distinction or an incorrect legacy
interpretation. LavEmu therefore leaves SFI MAC completion semantics
unmodeled; it will not guess status bits or synthesize successful commands.

## Stage 3 Part B — Physical RAM-Only Acceptance (`P3-001`–`P3-009`, 2026-12-26)

- Config: `configs/mt6261_usb_dev_stage3_defconfig`
- `Image`: `1,591,648` B, SHA-256 `b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754` (`HARDWARE_VERIFIED` RAM-only)
- `stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- `staged-image.bin`: `1,591,664` B, SHA-256 `133539bc9fd6ce462aa1d8d8d563e84ccc77be61d5b21f3225648cc2a6705393` (CRC32 `f58b9f24`)
- Verified live `lavinit` + `lavsh` (non-PIC `uClibc-ng 1.0.50` `bFLT v4`) over USB serial gadget `0525:a4a6`:
  - `help`, `uname` (`Linux version 3.18.140`), `pwd` (`/`), `ls /` (`. .. tmp mnt sys proc dev bin init`), `ls /dev` (`mmcblk0p1`, `mmcblk0`, `fb0`, `psaux`, `input`, `ttyGS0`, `ptmx`, `console`, `tty`, `kmsg`), `dmesg`, `echo STAGE3-PHYSICAL-OK`.
  - Physical memory: `MemTotal 2,400 kB`, `MemFree 1,712 kB`, `MemAvailable 1,508 kB`, `Cached 28 kB`, `MmapCopy 44 kB`, `Slab 456 kB` (`SReclaimable 40`, `SUnreclaim 416`), `KernelStack 152 kB`.
  - Stability: `uptime 181.41 174.29`, `mt6261-gpt1: 18,246`, `mt6261-usb: 564`, `Err: 0`.
  - Display: LavBoot boot logs confirmed visible on physical LCD.
  - Finding: `ledon`/`ledoff` silently failed in `lavsh.c` due to wrong sysfs name `mt6261-kpled` (correct `led_classdev` name is `lavos:keypad`, matching `serial_init.S`). Fixed in `tools/mt6261/userspace/lavsh.c` with explicit error output; re-test queued as `HARDWARE_PENDING`.
  - Storage safety: RAM-only boot; no physical SD writes and no NOR writes performed.

## Stage 0–3 Closure — Physical RAM-Only Acceptance (`minimal-recovery`, 2026-12-27)

- Build dir: `build/out/mt6261-stage0-3-minimal-recovery`
- `Image`: `1,599,840` B, SHA-256 `0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9` (`HARDWARE_VERIFIED` RAM-only)
- `stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`
- `staged-image.bin`: `1,599,856` B, SHA-256 `ac21614dfb8a4dc0d3473d92a9d5411a793c785f2eb2f645bfe64bed8550f316`
- Evidence JSON: [physical-minimal-recovery-0c9059c3.json](evidence/STAGE0_3/physical-minimal-recovery-0c9059c3.json)
- Verified live `lavinit` + `lavsh` over USB serial gadget `0525:a4a6`:
  - `help` (lists `rootfs`, `ledon`, `ledoff`, `exec`, etc.), `uname` (`Linux version 3.18.140`), `dmesg`, `echo STAGE03-PHYS-OK` → `STAGE03-PHYS-OK`.
  - `rootfs` → `root=/ source=unconfirmed f_type=0x858458f6` (expected RAM recovery fallback with no ROMFS SD partition).
  - `ledon` → `LED ON`, `ledoff` → `LED OFF` (sysfs `lavos:keypad` fix verified at command level; visual observation not separately noted in this transcript).
  - Physical memory: `MemTotal 2,400 kB`, `MemFree 1,648 kB`, `MemAvailable 1,468 kB`, `Buffers 0 kB`, `Cached 64 kB`, `Unevictable 0 kB`, `Shmem 0 kB`, `Slab 468 kB` (`52`/`416`), `KernelStack 152 kB`, `MmapCopy 60 kB`.
  - Stability: `uptime 836.29 836.89` (~14 min), `mt6261-gpt1: 84,748`, `mt6261-usb: 1,513`, `Err: 0`.
  - Storage safety: RAM-only boot; no physical SD writes, NOR writes, or bootloader modifications.

## Gate I — First Physical Persistent Cold Boot (`PB-09`/`PB-10`, 2026-12-27)

- **Handset / NOR (`PB-01`/`PB-02`):** `BROM 0x05`, `HW=6261:8000`, `SW=CB01:0001`, Winbond `0xef7016` (`4,194,304` B), `sr1=0x94`, `sr2=0x03`, `sr3=0x60`. Repeat-read backup SHA-256 identical on both passes: `508788397d712b79440673d9df0f7dd58077cab96b1aeedd6333b2b015db74c2` (kept privately outside Git).
- **Initial cold-boot artifact (`PB-05`/`PB-06`):** `build/out/lavos-persistent/lavos-gfh-0x00a000.bin`, `1,601,632` B, SHA-256 `dd63bdc48f9bc6878a69cc58eef29dd125b02014df9fe5f206e655d6d3aefa5a` (`nor_boot_stub.bin` `336` B + `minimal-recovery` `0c9059c3…`).
- **Observed physical result:** **Cold boot worked**, confirming EXT_BL entered `0x1000A5B0` and booted Linux from NOR without host RAM injection.
- **Finding:** Releasing the power button immediately powered the phone off because `nor_boot_stub.S` had not yet latched `RTC_BBPU` (`0xA0710000 |= 0x430C`, `RTC_WRTGR = 1`, poll `CBUSY` bit `0x0040`, matching `references/re-mt6261/firmware/main.c:297`).
- **Fix built & emulator-verified:** Updated `tools/mt6261/nor_boot_stub.S` with the 16-retry `RTC_BBPU` latch (`432` B stub, total `1,601,728` B, SHA-256 `0258908bc734e783008331a88553ad5d9fb1043ea00dd48d98ba6ee95e6538d4`, erase `0x188000`, `438,080` B headroom below `0x1FC000`). Verified under LavEmu: `wdt_after=0x2200`, `bbpu_after=0x430c`, `wrtgr_after=1`, `copied_sha256=0c9059c3…`.
- **LavFlash extended:** Added guarded **`F`** (Persistent NOR flash into `0x00A000..0x1FC000` with explicit `FLASH` confirmation and mandatory post-write readback SHA-256 verification) and **`R`** (Read-only 2-pass verified 4 MiB NOR backup) to `tools/lavflash/core.py` & `tui.py`. `8/8` LavFlash tests pass.

### Gate I — Power-Latched Physical Persistent Boot Verified (`PB-09`–`PB-11`, 2026-12-27)

- **Installed via LavFlash (`F`)** (`flash` cancelled; `FLASH` confirmed; readback verified):
  - `build/out/lavos-persistent/lavos-gfh-0x00a000.bin` (`1,601,728` B, erase `0x188000`, `438,080` B headroom below `0x1FC000`)
  - Readback SHA-256: **`0258908bc734e783008331a88553ad5d9fb1043ea00dd48d98ba6ee95e6538d4`** (exact match)
- **Physical cold boot (`PB-10`/`PB-11`):** Phone stays powered ON after releasing power button (`RTC_BBPU |= 0x430C`), boots Linux `3.18.140` from SPI NOR with zero host RAM injection, enumerates `0525:a4a6`.
- **Console evidence (`C`):** `uname` (`Linux version 3.18.140`), `rootfs` (`f_type=0x858458f6`), `MemTotal 2,400 kB` / `MemFree 1,660 kB` / **`MemAvailable 1,472 kB`** / `Unevictable 0 kB` / `Shmem 0 kB` / `Slab 456 kB` / `KernelStack 152 kB`, `uptime 53.55 46.76`, `mt6261-gpt1: 5,623`, `mt6261-usb: 217`, `Err: 0`, `ledon` → `LED ON`, `ledoff` → `LED OFF`, `echo PERSISTENT-LATCH-OK`.
- **Evidence JSON:** [pb09-pb10-physical-persistent-boot.json](evidence/STAGE0_3/persistent/pb09-pb10-physical-persistent-boot.json).

### `PB-12` & `CL-03` Physical Results (2026-12-27)
- **`PB-12` (Repeated persistent cold boot):** **CONFIRMED** by owner on physical hardware.
- **`CL-03` (USB disconnect & reconnect):** **FAILED** on physical hardware (`0258908b…`).
  - Root-cause audit of `mt6261_udc.c` (`patches/0013` line 300) vs `references/re-mt6261/firmware/hal/usb_serial.c:244–271` identified missing bus-reset re-arm steps: `ep0.q` not flushed, `SOUTPKTRDY` not cleared on EP0 CSR, `INTRTXE`/`INTRRXE`/`INTRUSBE` and `POWER=0x10` (`SWRSTENAB`) not restored on `bus & RESET`.

### `a980ba3d…` Physical Check — LED Confirmed, `CL-03` Still Failing (2026-12-27)
- Flashed via LavFlash (`F`), readback verified: `a980ba3d512acf3deadda502ba1c4309dcbd358a985f245968963b3a84dfe69c`.
- **Visual keypad LED:** **CONFIRMED** (`ledon`/`ledoff` both physically work on `a980ba3d…`).
- **Memory:** `MemTotal 2,400 kB`, `MemFree 1,660 kB`, `MemAvailable 1,472 kB`, `Unevictable 0 kB`, `Shmem 0 kB`, `Slab 456 kB`, `KernelStack 152 kB`.
- **`CL-03` (USB reconnect):** **STILL FAILED** — `0525:a4a6` does not re-appear in `lsusb` after unplug/replug even with `patches/0041`. Next step: inspect host kernel USB log (`sudo dmesg`) on replug to distinguish silent PHY/pullup detach from descriptor/reset error.

### `CL-03` — Physical USB Disconnect & Reconnect Verified (`6d6ee134…`, 2026-12-27)
- Flashed via LavFlash (`F`), readback verified: `6d6ee134f2ae7e46856c1ec0920997a3566adf994476c26dd150ffc42cf4c9dc`.
- **Fixes:** `patches/0041` (bus-reset hardening + early return in `mt6261_udc.c`) + `lavsh.c` `/dev/ttyGS0` reopen on EOF + `lavinit.c` recovery shell respawn loop (`51eb924`).
- **Evidence:** Before unplug `uptime 79.89 74.47` → unplug/replug on battery → `LavOS shell ready. Type help.` → `uptime 95.36 89.83` (continuous, no reboot), `mt6261-gpt1: 10,410`, `mt6261-usb: 117`, `Err: 0`, `echo RECONNECT-OK`.
- **JSON:** [cl03-physical-usb-reconnect.json](evidence/STAGE0_3/persistent/cl03-physical-usb-reconnect.json).

### `CL-02` — Physical LXF1 Transfer Verified (`6d6ee134…`, 2026-12-27)
- Tested over `0525:a4a6` / `/dev/ttyGS0` via `tools/mt6261/run_lxf1_physical_test.py` (`build/out/usb_serial_terminal`):
  - `empty.bin` (`0` B): `2/2` ACKs (`0.020 s`), prompt restored.
  - `lxf1.bin` (`300` B binary w/ embedded `0x00`s): `5/5` ACKs (`0.102 s`, **`2,953.6 B/s`**), prompt restored.
  - `bad.bin` (corrupt commit CRC): `2` ACKs + **`ERROR [4, 5]` (`COMMIT, CHECKSUM`)**, file **deleted / absent** from `/tmp`.
- `ls /tmp`: `lxf1.bin`, `empty.bin` only.
- `uptime 12.78 6.08`, `mt6261-gpt1: 996`, `mt6261-usb: 242`, **`Err: 0`**.
- Memory: `MemAvailable 1,372 → 1,368 KiB` (`-4 KiB`, `Cached 64 → 68 KiB`, `Unevictable 0 KiB`, `Shmem 0 KiB`).
- **JSON:** [cl02-physical-lxf1.json](evidence/STAGE0_3/persistent/cl02-physical-lxf1.json).
