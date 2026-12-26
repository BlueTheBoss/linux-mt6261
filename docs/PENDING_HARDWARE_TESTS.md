# Pending hardware tests

All commands below use fish syntax. Run them from the repository root,
`/home/armevox/linux-mt6261`. Keep the battery installed. Tests marked RAM-only
do not modify persistent storage.

## Stage 0–3 reconciliation note (2026-12-26)

This file retains historical per-test procedures and failures. Current state
must be read with the later dated evidence in
[HARDWARE_BRINGUP_LOG.md](HARDWARE_BRINGUP_LOG.md) and the canonical
[Stage 0–3 backlog](STAGE0_3_BACKLOG.md). Specifically:

- The corrected keypad LED `lavos:keypad` path was physically toggled on the
  hash-identified `mt6261-usb-dev-led` Image; the older “re-test pending” line
  in the Stage 3 record is superseded for that behavior.
- SD-002 later verified read-only SDHC command and sector reads. Earlier
  SD-001 `CMD0` failures remain historical, but do not describe the later
  verified card/session.
- The native uClibc-ng, BusyBox and bFLT build path is now present and
  emulator-validated for selected commands. `USER-001` below reflects that
  evidence; physical BusyBox/hush/libc acceptance remains separate.
- USB-009/010 remain physical pending. Existing USB-007 sequential physical
  probes do not cover concurrent traffic or cable reconnection.
- ROMFS mounted at `/mnt`, host virtual CMD24 tests and component LXF1/LavVM
  guest probes are not primary-root, guest-write, raw-USB-transfer or
  larger-than-RAM LavVM acceptance respectively.

## Developer tooling insertion — integrated candidate

This section records the original Stage 1 ordering. LED-001 was subsequently
verified on its identified artifact as documented above; the remaining tests
must be read against the dated bring-up log and unified backlog.

- **Tests:** TOOL-001/002/003, BOOT-001/002, FB-001/002 and INT-001.
- **State:** `HARDWARE_VERIFIED` (2026-12-26 physical RAM boot; LCD printk line-wrapping polish remains an open follow-up).
- **Configuration:** `configs/mt6261_usb_dev_integrated_defconfig`.
- **Build directory:** `build/out/mt6261-usb-dev-integrated`.
- **Artifacts:** Image 1,334,464 bytes, SHA-256
  `3c0a5c1f79091411007bec47c29ede2921fec678fedc18e1743b05cbde3033c5`;
  package 1,334,480 bytes, SHA-256
  `cea025351babc3063db4e714a3b018126a1e975a423b56e936f3e655460d7026`;
  SYSRAM stage 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Purpose:** check LavFlash selection and RAM boot, Linux gadget attachment,
  early LCD printk, fbdev rendering, keypad co-existence and measured boot
  intervals in one run.
- **Procedure:** from the repository root run `python3 tools/lavflash.py`,
  open Images, explicitly select `mt6261-usb-dev-integrated`, then invoke RAM
  Boot. The physical phone must already be in battery-installed BootROM. LavFlash
  must report the BootROM handshake/ID before transfer. Do not interpret the
  jump response alone as Linux execution.
- **Expected:** validated package readbacks, handoff event, Linux gadget
  `0525:a4a6`, serial greeting, LCD `LAVOS`/real printk output, and an
  interactive `lavos>` prompt. On the serial console issue `fbr`, `fbg`,
  `fbb`, `fbw`, `fbk`, and `fbt`; observe solid red, green, blue, white, black,
  then a four-quadrant test pattern with white border. Also issue `uptime`,
  `meminfo`, and `keys`. These framebuffer commands write actual RGB565 rows
  to `/dev/fb0`; they do not capture an independent optical screenshot.
- **Timeout:** allow 300 seconds after handoff for the Linux gadget. Stop if
  artifact validation/readback fails, the tool reports an unexpected USB
  identity, the LCD path stalls, or the device repeatedly disconnects.
- **Evidence:** keep LavFlash's unique user-owned session directory, its
  `boot-events.jsonl`, host and raw serial logs, LCD observations, every
  displayed command result, and host `lsusb -d 0525:a4a6` output. Do not
  overwrite prior session evidence.
- **Recovery / storage:** RAM-only. Do not attempt NOR writes, SD writes,
  forced reset or unverified recovery if the gadget fails to appear.

LavFlash streams confirmed 1 KiB payload-send progress at 64 KiB intervals and
completion from `mtk_dump_hold`, alongside monotonic JSONL timings for
validation, bundled USB commands, handoff response, gadget enumeration, console
attach, and first userspace greeting. The frame decoder has host tests, but
there is no guest capture command yet, so DISP screenshot tests are not ready
and live streaming is explicitly out of scope for this test.

## BROM-002 — Remote read-only BootROM identification

- **Phase:** prerequisite for USB-007 and other RAM-only tests.
- **State:** `HARDWARE_VERIFIED` on 2026-12-26 after the owner ran a bounded
  read-only handshake and read the complete 16-byte identification block.
  The earlier failures below remain in the evidence history.
- **Purpose:** distinguish BootROM USB enumeration from an active BootROM
  protocol session and read the hardware/software identification words.
- **Attempt:** on 2026-12-25, `lavos_boot.py status` detected `0e8d:0003`.
  First, the pinned `mtk_dump_hold` helper ran `handshake` followed by
  `read16 0x80000000 8`, with a 5-second enumeration wait and 15-second process
  timeout. It printed `kernel driver is active, trying to detach` and then
  `unexpected response`; it exited before creating the identification output
  file. The user then ran the USB-007 `lavos_boot.py boot` command. Its
  `connect` step returned the same response before printing a BROM version,
  performing readbacks, or uploading either RAM artifact. Session:
  `build/out/mt6261-usb-serial-ep1guard/hardware/linux-ram-20261225-113814/`.
  Neither attempt read the hardware code.
- **Writes/recovery:** no target memory, register, RAM, flash or reset command
  was issued. The host kernel driver was detached from the USB interface by
  libusb. Device state after the failed protocol transaction is unknown.
- **Follow-up:** the audited USB-007 RAM boot succeeded below.

## USB-007 latest result and follow-up

The EP1-guard Image and staging package were rehashed and the existing ARM,
layout and package audit passed on 2026-12-25. Image SHA-256 is
`c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`; package
SHA-256 is `4642b84a58624b92a7b7b60de7969747af3c957f57d1d619b125fd2c77bb8ce1`.
The owner RAM-booted the image on 2026-12-26. Linux gadget enumeration as
`0525:a4a6` was observed. The existing regression harness then sent ten
sequential `txprobe` requests and one `meminfo`; its trace auditor reported ten
exact 112-byte responses in 64+48-byte USB IN completions, with no harness
failure. Raw files and hashes are recorded in the hardware bring-up log.
The owner then queried uptime, interrupts, uname, meminfo and txprobe through
the same gadget. Raw IN completions show each varied-length reply once,
advancing uptime and IRQ values, a 1,015-byte meminfo response, and one exact
64+48-byte txprobe response. This verifies varied response content in that
session. The first 100-probe harness attempt timed out waiting for the initial
prompt and recorded zero IN transfers. Source review showed the userspace
greeting is one-shot; the harness now uses a `help` synchronization command
after two silent seconds. Both startup modes pass fake-bridge tests. The
corrected 100-probe run then passed 100/100 exact responses and its meminfo
check in 2.63 seconds. USB-007 is verified for this sequential workload;
physical cable reconnect and concurrent-queue evidence remain separate gaps.

## USB-009 — EP0 endpoint-index fix on physical Linux gadget

- **Phase:** 5, validate the EP0 correction discovered during LavEmu guest
  execution.
- **State:** `HARDWARE_PENDING`; no physical result for this test is recorded.
- **Purpose:** RAM-boot the isolated emulator configuration on the phone and
  check Linux-controlled `0525:a4a6` enumeration, including GET_DESCRIPTOR,
  SET_ADDRESS, SET_CONFIGURATION and GET_CONFIGURATION. The emulator result
  demonstrates only guest behavior under the model; this test checks silicon.
- **Build configuration:** `configs/mt6261_emulator_defconfig`.
- **Artifacts:**
  - Image: `build/out/mt6261-emulator/arch/arm/boot/Image`, 977,504 bytes,
    SHA-256 `63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81`.
  - Package: `build/out/mt6261-emulator/handoff/staged-image.bin`, 977,520
    bytes, SHA-256 `e825e2251174db2a3c4751c19a6d0719b63ae8b40ad447d9098016a20948f5a5`.
  - SYSRAM stage: `build/out/mt6261-emulator/handoff/stage.bin`, 556 bytes,
    SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  - Kernel ARM/layout audit passed. Staging uses the existing RAM-only loader.
- **Working directory:** `/home/armevox/linux-mt6261`.
- **Boot requirement:** owner enters battery-installed BootROM; no flash write.
- **Exact command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-emulator --observe-seconds 300 --wait-for-gadget boot
  ```

- **Expected observations:** BootROM `6261:8000` identified, artifact readback
  passes, then a new Linux gadget `0525:a4a6` appears. Host kernel logs should
  show the Linux serial gadget rather than only BootROM `0e8d:0003`. If
  available, run the existing libusb terminal and request `help` to prove
  EP1 transport separately.
- **Timeout:** 300 seconds after the handoff observation window begins.
- **Failure conditions:** artifact validation/readback fails, no Linux gadget
  appears, or enumeration fails to complete. Do not infer kernel execution
  from jump status or USB add/remove alone.
- **Recovery:** existing RAM-only workflow; no automatic reconnect is issued.
  If the target leaves BootROM but the gadget does not appear, retain session
  logs and wait for an owner-directed recovery procedure.
- **Persistent storage:** no NOR/flash writes; no SD access is part of this
  test.

## USB-010 — EP1 serial command integrity on physical Linux gadget

- **Phase:** 5.2/5.3, verify the one-command guest TTY path and follow the
  earlier verified bulk transfer campaign.
- **State:** `HARDWARE_PENDING`; LavEmu completed one guest `help` exchange,
  but physical endpoint transfer and the known duplicate/loss symptom remain
  unverified.
- **Dependencies:** USB-009 physical boot/enumeration, then a host terminal
  able to open `0525:a4a6`.
- **Build configuration:** `configs/mt6261_emulator_defconfig`; same isolated
  image as USB-009, with the EP0 index correction.
- **Artifact:** Image SHA-256
  `63a6aae9906535d7bfe681a224c4f4721535907193cdc13ceaf3e5814bf69d81`;
  package SHA-256
  `e825e2251174db2a3c4751c19a6d0719b63ae8b40ad447d9098016a20948f5a5`.
- **Working directory:** `/home/armevox/linux-mt6261` (fish-compatible).
- **Boot requirement:** battery-installed BootROM, RAM-only. Do not write NOR.
- **Commands:**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-emulator --observe-seconds 300 --wait-for-gadget boot
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> build/out/mt6261/hardware/usb-010-transfer-trace.txt | tee build/out/mt6261/hardware/usb-010-terminal-output.txt
  ```

- **Procedure:** wait for the greeting, then issue `help`, `txprobe`, and
  `txprobe` again. Save stdout and the trace. Compare each txprobe response
  against 64 `A` bytes followed by 48 `B` bytes; retain transfer counts and
  ordering. Do not treat enumeration as proof of transport.
- **Expected observation:** full help output and exact, nonduplicated 112-byte
  response for both probes, with the prompt restored between commands.
- **Timeout:** 300 seconds for gadget enumeration; 60 seconds per command.
- **Failure conditions:** missing/extra bytes, duplicate packets, lost prompt,
  disconnect, or command timeout. Keep raw traces; do not rerun unchanged.
- **Recovery:** no persistent state is changed. Use only the documented RAM
  recovery path after the owner is present; no remote reset is authorized.
- **Persistent storage:** none; RAM-only.

## LIVE-001 — Read-only identity and runtime snapshot of existing Linux

- **Phase:** 5.3/5.4/8, live development interface and memory baseline.
- **State:** `HARDWARE_VERIFIED` for read-only identity and runtime queries on
  the 2026-12-26 USB-007 RAM-booted Linux session. The separate reconnect and
  extended stability portions remain outside this test.
- **Purpose:** inspect the Linux image already running on the phone without
  rebooting it, entering BootROM, or selecting a new image.
- **Dependencies:** Linux gadget `0525:a4a6` is visible to the host. No card
  access, register access, or persistent operation is required.
- **Working directory:** `/home/armevox/linux-mt6261`.
- **Boot requirement:** none. Do not reset or re-enter BootROM for this test.
- **Host commands (fish-compatible):**

  ```fish
  lsusb -d 0525:a4a6
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> build/out/mt6261/hardware/live-001-usb-trace.txt | tee build/out/mt6261/hardware/live-001-terminal.txt
  ```

- **Input:** once the existing prompt appears, enter `help`, `uname`,
  `uptime`, `meminfo`, `interrupts`, and `dmesg`, one at a time. Run `rtc`
  only if `help` lists it. Do not enter `ledon`, `ledoff`, `keys`, or any
  undocumented command during unattended diagnostics.
- **Expected observations:** the existing `0525:a4a6` Linux gadget responds
  without a new enumeration or reset. Save the greeting, `help` output,
  kernel version, uptime, memory fields, IRQ counters and diagnostic lines.
  `dmesg` may identify opt-in drivers such as `MT6261-MSDC-R2`; it must not
  be assumed that the image hash or full config can be derived from `uname`.
- **Timeout:** 30 seconds for an already-running gadget to be visible; 60
  seconds for the bounded command set.
- **Failure conditions:** no `0525:a4a6`, any USB disconnect, or command
  response failure. Do not attempt recovery or a RAM boot while the owner is
  away.
- **Current evidence:** the USB-007 session enumerated Linux gadget `0525:a4a6`
  and the terminal regression obtained a real `meminfo` response (`MemTotal`
  3016 kB, `MemFree` 1872 kB, `MemAvailable` 1720 kB) after ten exact probe
  responses. See the dated record and raw output under the USB-007 session.

## USB-004 — Distinguishable 112-byte serial transmit probe

- **Phase:** 5.4, serial transport reliability.
- **State:** `HARDWARE_VERIFIED` (integrity failure reproduced; transport fix pending).
- **Purpose:** determine whether a single known userspace write is duplicated
  in the device-to-host data stream, independently of `/proc` reads.
- **Dependencies:** `USB-001` Linux gadget enumeration and `USB-003` interactive
  generic gadget serial; both already verified in prior hardware sessions.
- **Configuration:** `configs/mt6261_usb_serial_defconfig`.
- **Artifact:** `build/out/mt6261-usb-serial/arch/arm/boot/Image`.
- **Image SHA-256:**
  `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
- **Image size:** 977,504 bytes.
- **bFLT init SHA-256:**
  `a75f633d9b4f4c74bf25610df830a7b7e0406639ae95f6b247c2f06dbb798da7`.
- **RAM/persistent:** RAM-only; no persistent storage writes.
- **Boot command:**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-serial --observe-seconds 180 --wait-for-gadget boot
  ```

- **After the gadget is detected, host terminal command:**

  ```fish
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> build/out/mt6261-usb-serial/hardware/usb-004-transfer-trace.txt | tee build/out/mt6261-usb-serial/hardware/usb-004-terminal-output.txt
  ```

- **Input:** type `txprobe` once and press Enter. The command writes exactly
  112 bytes in one userspace `write`: 64 `A` bytes followed by 48 `B` bytes.
  The host TTY may echo the typed command; use the `USB IN` hex trace to assess
  response payloads.
- **Expected observations:** gadget `0525:a4a6`; a normal command prompt; the
  response contains the A run and B run in order. In the host trace, identify
  whether the 64-byte A segment or 48-byte B segment appears more than once.
- **Timeout:** 180 seconds for gadget appearance; then 30 seconds for command
  response.
- **Failure conditions:** gadget absent after timeout; command does not return;
  data missing, reordered or duplicated; USB disconnect/reset during the
  response.
- **Recovery:** Ctrl-C exits only the host tool. Do not issue BootROM commands
  while Linux is being observed. If the device later needs recovery, use the
  established battery-installed RAM BootROM procedure; no flash recovery is
  needed.
- **Evidence to retain:** both output files and timestamps. No host kernel
  module installation is required.

### Latest attempt (2026-12-24)

The pre-existing userspace returned `Unknown command` for `txprobe`. After a
RAM boot of the queued image, Linux gadget `0525:a4a6` appeared. One bridge
launch returned `LIBUSB_ERROR_IO` before a payload, but a subsequent launch
received the Linux greeting and prompt. The user ran `txprobe` once: the host
trace recorded 64 A bytes three times followed by 48 B bytes once, while the
separate `help` response appeared once. Host usbmon is unavailable because
the module is missing for kernel `7.3.9-arch1-1` and the debugfs node is
absent. The duplicate stream is hardware-verified; its source and correction
remain open. The saved outputs are listed in the hardware bring-up log.

Next, isolate single-packet TX from request chaining using a bounded
diagnostic variant. The current `txprobe` result is sufficient to establish
the failure and does not need another identical run.

## USB-005 — one-request-at-a-time serial diagnostic

- **Phase:** 5.4, USB serial integrity.
- **State:** `HARDWARE_VERIFIED` (single 112-byte response correct in one run; extended validation pending).
- **Purpose:** isolate g_serial's multiple outstanding EP1 requests from the
  UDC's per-packet FIFO/completion handling.
- **Dependencies:** USB-004 payload trace; verified RAM loader and gadget
  serial. USBMON is not required.
- **Configuration:** `configs/mt6261_usb_serial_q1_defconfig`, with
  `CONFIG_USB_G_SERIAL_SINGLE_REQUEST=y` (diagnostic only).
- **Artifact:** `build/out/mt6261-usb-serial-q1/arch/arm/boot/Image`.
- **Image SHA-256:**
  `e6e19279aa1cbca808beba99ef1707c93b41b66e74ede555f64e8d9e77ba7f69`.
- **Image size:** 977,504 bytes. Embedded bFLT `/init`: 2,988 bytes,
  SHA-256 `d5d43c2ee47a5fb83ea8d80c22b9985f81a7d92c5843fb77173b302b4d306bfa`.
- **RAM/persistent:** RAM-only; no NOR or SD writes.
- **Boot requirement:** battery-installed BootROM entry, then boot this
  separate candidate. The currently running stable image cannot change
  configuration without a reboot.
- **Boot command (fish-compatible, repository root):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-serial-q1 --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host command after Linux gadget `0525:a4a6` appears:**

  ```fish
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> build/out/mt6261-usb-serial-q1/hardware/usb-005-transfer-trace.txt | tee build/out/mt6261-usb-serial-q1/hardware/usb-005-terminal-output.txt
  ```

- **Input:** at `lavos>`, enter `txprobe` once. Expected source is 64 A
  bytes plus 48 B bytes. The q1 init also lists optional `rtc`, `ledon`,
  `ledoff`, and `keys` commands; these are unrelated to this test.
- **Expected observations:** one 64-byte A completion followed by one
  48-byte B completion would indicate that limiting in-flight requests
  removes the symptom and points toward queue interaction. Repeated A
  completions would point lower in EP1 packet handling. Neither outcome
  alone proves a final fix; preserve the trace and prompt response.
- **Timeout:** 180 seconds for gadget detection; 30 seconds after `txprobe`.
- **Recovery:** Ctrl-C exits only the host terminal. No flash/SD writes.

### USB-005 observed result

The q1 RAM candidate produced exactly one 64-byte A IN completion followed
by one 48-byte B IN completion for `txprobe`; the following prompt and the
separate help response were each received once. This contrasts with the
normal configuration's three A completions. Queue-depth limitation removes
the symptom in this run. Extended repeated/multi-output testing remains
needed before considering a default change. The user then ran three more
probes and one `meminfo` command. Parsing the complete trace found four exact
64-A/48-B pairs total and no duplicated `meminfo` fields. The user's retained trace is
`build/out/mt6261-usb-serial-q1/hardware/usb-005-transfer-trace-user.txt`.

## USB-006 — q1 host bridge reconnect and repeated response check

- **Phase:** 5.4, serial transport integrity.
- **State:** `HARDWARE_VERIFIED` (host bridge reconnect succeeded without a
  device reboot; integrity was mixed: two exact responses of three).
- **Purpose:** check whether closing and reopening the host libusb terminal
  leaves the running q1 gadget TTY responsive and whether known multi-packet
  replies remain exact after that reconnect.
- **Dependencies:** q1 RAM image currently running and Linux gadget
  `0525:a4a6` enumerated.
- **Configuration/artifact:** `configs/mt6261_usb_serial_q1_defconfig`,
  `build/out/mt6261-usb-serial-q1/arch/arm/boot/Image`, SHA-256
  `e6e19279aa1cbca808beba99ef1707c93b41b66e74ede555f64e8d9e77ba7f69`.
- **RAM/persistent:** no reboot or BootROM entry; stop/reopen only the host
  bridge. No NOR or SD writes.
- **Working directory:** `/home/armevox/linux-mt6261`.
- **Procedure:** press Ctrl-C in the current `usb_serial_terminal` process,
  then run the command below and wait for the prompt. At `lavos>` run
  `txprobe` three times and `uptime` twice, waiting for each response.
- **Host command (fish-compatible):**

  ```fish
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> build/out/mt6261-usb-serial-q1/hardware/usb-006-reconnect-trace.txt | tee build/out/mt6261-usb-serial-q1/hardware/usb-006-reconnect-terminal.txt
  ```

- **Expected observations:** host bridge opens the existing `0525:a4a6`
  gadget; prompt returns; each `txprobe` produces exactly 64 `A` bytes then
  48 `B` bytes, once; both uptime responses are present and increasing.
- **Timeout:** 30 seconds to reopen, 60 seconds for commands.
- **Failure conditions:** device disconnect/reset, bridge I/O error, missing
  prompt/response, duplicated or missing A/B packet, or non-advancing uptime.
- **Recovery:** Ctrl-C exits only the bridge. If the gadget itself disappears,
  report the host log before attempting a coordinated RAM reboot.
- **Evidence:** preserve the two output files and report reconnect result and
  whether all five command responses were complete. This test does not validate
  arbitrary binary transfers or long-duration operation.

### USB-006 observed result

The user closed and reopened the host bridge without rebooting Linux. It
returned to the prompt. Reanalysis with the host trace auditor found three
`txprobe` responses: the first returned A64+B96 (one extra 48-byte B transfer),
and the next two returned exact A64+B48. Two uptime replies advanced from
1241.28 to 1243.76 seconds. A leading carriage return produced one initial
`Unknown command`; later terminal backspace editing made an echo-only parser
under-count commands, which is why the current auditor normalizes the echoed
command line. Physical cable reconnect, arbitrary payloads, and soak testing
remain unverified.

## USB-007 — EP1 in-flight completion race candidate

- **Phase:** 5.4, serial transport reliability.
- **State:** `HARDWARE_VERIFIED` for RAM boot and sequential integrity at the
  default g_serial queue depth. 110 automated fixed-pattern replies and
  varied live Linux responses passed. Concurrent IN/OUT and physical cable
  reconnect recovery remain unverified.
- **Purpose:** test whether the default 16-request g_serial queue stops
  duplicating an IN packet after the UDC refuses to kick an EP1 request while
  its software `in_flight` flag remains set.
- **Evidence and hypothesis:** USB-004 showed the first 64-byte A chunk in
  three completed IN transfers with the default queue. USB-005/006 showed
  exact responses using queue depth one. In the audited UDC, `ep1_in_done()`
  advances `actual` only in the completion IRQ, while `queue_req()` can call
  `ep1_kick_in()` for a newly queued request. Before the guard, that function
  checks hardware `TXPKTRDY` but not `q->in_flight`; an acknowledged packet
  whose completion IRQ has not yet updated `actual` can therefore be
  resubmitted from the same offset. Patch 0021 guards that state. This is a
  concrete source-level race candidate matching the symptom, not yet a
  hardware-confirmed root cause or correction.
- **Emulator comparison:** under the same synthetic 512-instruction delayed
  completion-IRQ profile, a matched unguarded kernel build duplicated the
  `help` response in two acknowledged IN packets and failed transcript
  integrity; the guarded build completed four commands/20 ACKs. This verifies
  only that the LavEmu scenario exercises the software guard. Its timing and
  controller ACK/FIFO behavior are synthetic. See `docs/emulation/KERNEL_BOOT.md` for both image and result
  hashes.
- **Configuration:** `configs/mt6261_usb_serial_defconfig`; default
  `USB_G_SERIAL_SINGLE_REQUEST` is unset, so generic g_serial uses its normal
  queue depth 16.
- **Artifact:**
  `build/out/mt6261-usb-serial-ep1guard/arch/arm/boot/Image`.
- **SHA-256:**
  `c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`.
- **Size:** 977,504 bytes; ELF text/data/BSS 901,788/73,028/48,336 bytes.
  Staging package is 977,520 bytes, SHA-256
  `4642b84a58624b92a7b7b60de7969747af3c957f57d1d619b125fd2c77bb8ce1`.
- **Working directory:** `/home/armevox/linux-mt6261`.
- **Boot requirement:** the battery-installed RAM boot of this candidate is
  complete for the current guarded-image run. Reuse the current Linux session
  for the varied-response follow-up if it remains available; do not perform a
  persistent-write operation.
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-serial-ep1guard --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host command after `0525:a4a6` enumerates:**

  ```fish
  sudo python3 tools/mt6261/usb_serial_regression.py --bridge build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --output-dir build/out/mt6261-usb-serial-ep1guard/hardware/usb-007-regression --count 10 --timeout 60
  ```

- **Procedure:** after the RAM boot utility sees Linux gadget `0525:a4a6`, run
  the command above. The harness waits two seconds for the one-time startup
  greeting; if absent on host reconnect, it sends `help` and waits for the
  actual help response and prompt. It then sends the requested count of
  sequential `txprobe` commands and one `meminfo`, saves raw terminal bytes,
  decoded text, USB completion records and auditor JSON, then exits the bridge.
  It requires host permission to open the gadget; `sudo` applies to this
  bounded USB session only.
- **Expected result:** each probe has exactly one 64-byte A IN completion
  followed by one 48-byte B completion. The prompt and `meminfo` response
  should appear once. Exit code zero means all ten responses matched and
  exactly one `MemTotal:` header was captured.
- **Manual audit:** if the harness exits nonzero, preserve its files and
  inspect the raw data. Re-run the analyzer without issuing another device
  command:

  ```fish
  python3 tools/mt6261/usb_trace_audit.py --expect-count 10 build/out/mt6261-usb-serial-ep1guard/hardware/usb-007-regression/transfer-trace.txt
  ```

- **Varied-response result:** completed without reboot on 2026-12-26. Eight
  commands returned once; uptime and interrupt values advanced, `meminfo`
  spanned many bounded packets, and `txprobe` remained exactly 64+48 bytes.
  Raw evidence and hashes are recorded in `HARDWARE_BRINGUP_LOG.md` under
  2026-12-26.
- **Extended result:** the 100-run command completed on 2026-12-26 using the
  same Linux session. Auditor exit was zero, 100/100 replies were exact, and
  one meminfo header was captured in 2.63 seconds. The evidence hashes are in
  `HARDWARE_BRINGUP_LOG.md`. This is sequential stress only.

- **Previously used extended command:**

  ```fish
  sudo python3 tools/mt6261/usb_serial_regression.py --bridge build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --output-dir build/out/mt6261-usb-serial-ep1guard/hardware/usb-007-extended --count 100 --timeout 60
  ```

  Expected: 100 exact A64+B48 replies, 100 returned prompts, one meminfo
  header, and auditor exit 0. This is sequential stress only; it does not prove
  concurrent IN/OUT queue safety or reconnect recovery.

- **Timeout:** up to 180 seconds for gadget enumeration, then 60 seconds for
  each command response.
- **Failure conditions:** any duplicate/missing/reordered payload, stuck
  command, USB disconnect, kernel reset, or failure to enumerate.
- **Recovery:** Ctrl-C exits the host bridge. No flash or SD write occurs.
  If the gadget disconnects, preserve the host log; do not repeatedly reboot
  unchanged candidates.
- **Fallback:** the already hardware-verified q1 image remains available at
  `build/out/mt6261-usb-serial-q1/`; retain it regardless of this candidate's
  result.

## INPUT-001 — Polled MT6261 keypad events

- **Phase:** 7, native keypad input.
- **State:** `HARDWARE_PENDING`.
- **Emulator evidence:** the SLAB guest memory profile passed using the
  emulator RTC configuration. Two matched SLOB emulator images passed static
  audit but did not reach USB enumeration in 24M guest instructions; one
  retained the control printk-buffer size. A 32M traced run of that variant
  recorded timer and IRQ activity but no stage-12 or userspace progress. PC
  samples do not prove an allocator deadlock. No SLOB runtime values were
  obtained. Further emulator attempts are parked pending focused allocator or
  initcall instrumentation. See `docs/MEMORY_PROFILE.md`. This does not
  replace the physical comparison below.
- **Purpose:** verify Linux KPD matrix reads, source-derived KCOL/KROW pin
  setup, key mapping, press/release reporting and debounce on the Lava A3.
- **Prior emulator evidence:** the isolated
  `configs/mt6261_emulator_keypad_defconfig` image ran the real Linux keypad
  driver against a synthetic active-low matrix. A scripted word-4/bit-3
  transition produced guest `KEY_UP` press and release records through
  `/dev/input/event0`, and the serial command returned to its prompt. This
  does not reduce the physical test requirement.
- **Dependencies:** verified Linux USB serial baseline; new optional keypad
  patch and isolated `keys` bFLT command. No SD/LCD dependency.
- **Configuration:** `configs/mt6261_usb_serial_kpd_defconfig`.
- **Artifact:** `build/out/mt6261-usb-kpd/arch/arm/boot/Image`.
- **Image SHA-256:**
  `407f6bc4b3f38590e27025e19604b4c8302e0e0bf6b05e2187dd79d928a8eb8f`.
- **Image size:** 1,002,912 bytes. Package 1,002,928 bytes, SHA-256
  `d879762c9971ce263763d9c8ffc19be538c061abe932249c35d8805af46c7a74`.
  Stage 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`. The embedded bFLT `/init` is 2,444
  bytes, SHA-256
  `0a001fc508d2c0d47e1a74234da86d6ee6fa1439058c0fc11c87b75db80d3bc5`.
- **RAM/persistent:** RAM-only; does not write NOR or SD.
- **Working directory:** `/home/armevox/linux-mt6261` (repository root).
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-kpd --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host serial command:**

  ```fish
  mkdir -p ~/lavos-hardware
  set kpdlog (mktemp -d ~/lavos-hardware/input-001.XXXXXXXX)
  echo $kpdlog
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> $kpdlog/usb.txt | tee $kpdlog/terminal.txt
  ```

- **Input sequence:** after the `lavos>` prompt, type `keys`. It prints one
  line of hexadecimal bytes for each Linux `struct input_event`, then returns
  to the prompt after ten seconds with no event. Press and release once in
  this order: left soft, right soft, up, down, left, right, OK, call, 0–9,
  star, hash. The separate power/end key is outside the matrix. After the
  prompt, run `keys` again for a long OK press, three distinct presses of 5,
  then a simultaneous 1 and 2 press/release. Report the physical order.
  After Ctrl-C, decode the transcript in fish.

  ```fish
  python3 tools/mt6261/keypad_audit.py $kpdlog/terminal.txt | tee $kpdlog/events.json
  ```

  The decoder checks the first scan against the 80 expected records and
  retains all scans for inspection. It was checked on a real guest UP pair
  and a synthetic 20-key sequence with missing-prompt and wrong-code cases.
- **Expected observation:** `EV_KEY` type 1 events with value 1 on press and
  0 on release; each configured key should have a consistent, distinct code.
  Each printed record is native little-endian `timeval`, type, code and value
  (16 bytes on this ARM ABI). The host transcript may show serial duplication;
  inspect event lines and USB completion traces before attributing duplicates
  to the keypad driver.
- **Timeout:** up to 180 seconds for Linux gadget `0525:a4a6`; allow up to
  three minutes to exercise the matrix. The scan ends after ten seconds idle.
- **Failure conditions:** no Linux gadget; `keys` reports `/dev/input/event0`
  unavailable; no events; a key does not produce a stable press/release pair;
  unexpected repeated events; device reset/disconnect.
- **Recovery:** Ctrl-C stops only the host bridge. Do not send BootROM
  commands while Linux is running. If a new attempt is needed, use the
  established battery-installed RAM BootROM entry and boot the known-good
  serial configuration. There are no persistent writes to undo.
- **Evidence:** save both files above and report keys that fail or repeat.
  This test is not evidence of LCD, interrupt-driven keypad or power-key
  behavior.

  **Physical result, 2026-12-26:** RAM boot session
  `build/out/mt6261-usb-kpd/hardware/linux-ram-20261226-124035` enumerated
  Linux 0525:a4a6. The scan in
  `~/lavos-hardware/input-001.nkUBzjDj/terminal.txt` reports the expected
  codes for both softkeys, directions, OK, call and 0–9, and code 523 for
  `#`. Isolated follow-up capture
  `~/lavos-hardware/input-001-followup.vKoGEq4c/terminal.txt` (SHA-256
  `f9a00e570b59e598acd3df842c00430f58b820e3d719017d7783c5237ee6170c`)
  confirmed `*` press/release as code 55. Thus all twenty individual key
  mappings and press/release pairs have been observed. One record in the
  first transcript is duplicated inline, so the current `keypad_audit.py`
  rejects that transport-corrupted transcript rather than certifying the
  scan. The separate capture
  `~/lavos-hardware/input-001.XbeEwzAN/terminal.txt` reports long OK and
  three 5 press/release pairs, but simultaneous physical 1+2 was reported as
  Linux codes 2+4 instead of expected 2+3. This simultaneous 1+2 result was
  reproduced in an isolated follow-up; it is a rollover/scan anomaly, not a
  single-key mapping failure. Root cause and simultaneous matrix-key support
  remain open. Do not change the keymap based on this multi-key result.

## LED-001 — Linux keypad LED class on/off

- **Phase:** 7, indicators.
- **State:** `HARDWARE_VERIFIED` (2026-12-26 physical RAM boot on integrated
  `mt6261-usb-dev-led`; repeated `ledon`/`ledoff` verified alongside LavBoot,
  `/dev/fb0`, and USB serial).
- **Purpose:** verify that the Linux LED class driver maps `ledon` and
  `ledoff` writes to the documented keypad LED register on the fast integrated
  development baseline (LavBoot LCD printk, `/dev/fb0`, USB serial + EP1
  guard, keypad, `# CONFIG_LEGACY_PTYS is not set`, `CONFIG_UNIX98_PTYS=y`,
  no diagnostic pulse loops).
- **Dependencies:** battery-installed RAM boot via LavFlash.
- **Configuration:** `configs/mt6261_usb_dev_led_defconfig` (adds only
  `CONFIG_SYSFS=y`, `CONFIG_NEW_LEDS=y`, `CONFIG_LEDS_CLASS=y`, and
  `CONFIG_LEDS_MT6261_KPLED=y` over `mt6261_usb_dev_integrated_defconfig`;
  fallback baseline `build/out/mt6261-usb-dev-integrated` preserved untouched).
- **Artifact:** `build/out/mt6261-usb-dev-led/arch/arm/boot/Image`.
- **Image SHA-256:**
  `5dbaa08b6c6136e521b62c73c23baf7a4a545d0512efb8fda2c668987c735297`.
- **Image size:** 1,342,816 bytes; ELF text/data/BSS 1,253,548 / 78,380 /
  89,592 bytes; linked RAM span 1,432,408 bytes (`0x00165b58`). Staging package
  is 1,342,832 bytes, SHA-256
  `fb3593c3129dca4f0bcc85e2eb2a1d2a87aa2fc733d37cf512a041a0ee106a50` (CRC32
  `716c1480`).
- **SYSRAM stage:** 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Historical standalone fallback:** `configs/mt6261_usb_serial_led_defconfig`
  (`build/out/mt6261-usb-led`, Image `c1e2c175…`) is superseded for routine
  testing because it lacks LavBoot and uses the slow diagnostic pulse profile.
- **RAM/persistent:** RAM-only. BootROM entry required for the new image.
  No flash or SD writes.
- **Working directory:** `/home/armevox/linux-mt6261`.
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-led --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host terminal command:**

  ```fish
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal | tee build/out/mt6261-usb-led/led-terminal.txt
  ```

- **Input:** at `lavos>`, run `ledon`, observe the keypad LED, then run
  `ledoff` and observe it again. Do not use direct physical register writes.
- **Expected observations:** the first command reports its sysfs action and
  the keypad LED turns on; the second reports its action and the LED turns
  off. The prompt remains responsive.
- **Timeout:** 180 seconds for gadget; 30 seconds for both commands.
- **Failure conditions:** driver reports unavailable, sysfs write fails,
  LED does not follow the two commands, or USB/userspace becomes unresponsive.
- **Recovery:** Ctrl-C exits only the host bridge; RAM boot can be repeated.
  No persistent operation occurs.
- **Evidence:** preserve the transcript and report the two visible LED states.
- **Emulator evidence:** the actual LED-config Linux image is run with a
  separately identified synthetic PMU reset value; the guest receives
  `ledon`/`ledoff`, and the regression checks the final PMU writes are 3 then
  0. This does not count as physical validation. The initramfs now creates
  `/sys`, which is required for the guest to mount SYSFS and reach the LED
  class control file.
  The emulator guest image uses `configs/mt6261_emulator_led_defconfig`, is
  1,003,072 bytes, and has SHA-256
  `9625d05e4a219523d856e02a0fbd7fab838b80c7bd117dc81b1c594236522767`.
  The actual guest completed enumeration and all three scripted commands at
  18,097,596 instructions with no transcript-integrity errors; result JSON
  SHA-256 `7527a2a87649925a58ce1dfd4b289054ce39b38deec4465e24b84bf4998d286a`.

## LCD-003 — Interactive RGB565 frames

- **State** `HARDWARE_VERIFIED` for visible PIO frame rendering. Patch 0029 adds a
  restricted procfs diagnostic and opt-in bFLT commands. Configuration
  `configs/mt6261_usb_lcd_pattern_defconfig`, normal serial queue with long
  LED delays disabled. Build `build/out/mt6261-usb-lcd-pattern`.
- **Image** 985,728 bytes, SHA-256
  `f06dce63d0630b213fd1879eb91a31694b4efec3e398920f9d5217f8bf084aea`.
  Package 985,744 bytes, SHA-256
  `5a6b1e455ff230726ea6aafd011a5dea23a68282ae92cc91518f8451d5fb1f17`.
  Stage 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  Init 3,256 bytes, SHA-256
  `8fd6098c0c10926a15571d1757e91b89f806b19b8b92a563c69236d0687cba51`.
- **Boot**. Close the previous bridge with Ctrl-C. Enter battery-installed
  BootROM and stage the RAM image from the repository root. Stop on a loader
  error, reset or absence of `0525:a4a6` after 180 seconds.

  ```fish
  cd /home/armevox/linux-mt6261
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-lcd-pattern --observe-seconds 180 --wait-for-gadget boot
  ```

- **Capture**. Use a separate directory per attempt.

  ```fish
  mkdir -p ~/lavos-hardware
  set lcdlog (mktemp -d ~/lavos-hardware/lcd-003.XXXXXXXX)
  echo $lcdlog
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> $lcdlog/usb.txt | tee $lcdlog/terminal.txt
  ```

- In the bridge enter `dmesg` and `pp` first. Expect a white cross and
  border on black with red, green, blue and white corners in reading order.
  Record the actual orientation and any clipping. Then use `pr`, `pg`,
  `pb`, `pw`, `pk`, `pt`, `pp` and `uptime` one at a time. The fills
  are red, green, blue, white, black. Text reads LCD 128x160 at the logical
  top left. Compare both pattern passes and retain the terminal, trace and
  screen observations. Stop on failed request, unexpected blank display,
  disconnect or missing response after 30 seconds. A submitted frame means
  the CPU finished its writes. Ctrl-C stops the bridge. Recovery uses the
  known USB-007 RAM boot. No persistent writes.

  **Physical result, 2026-12-26:** session
  `build/out/mt6261-usb-lcd-pattern/hardware/linux-ram-20261226-123427`.
  Linux enumerated as 0525:a4a6. Serial `dmesg` reported step 13, 20,480
  submitted pixels, ID/retry 0x13c0 and strap 0. Commands `pp pr pg pb pw pk
  pt pp` each returned `Frame submitted.`; owner confirmed all frames rendered
  on the LCD. Terminal capture
  `~/lavos-hardware/lcd-003.TlQ2Zyao/terminal.txt` SHA-256
  `1a7c3f477f9ef6c32bdc8459536fe47d07fc44870a5f499a00e229f9c78c991b`;
  trace SHA-256
  `2668d8db59f6061d7f3b802ee86b5d8b9948dff781e7eed18ef6aa64c50f9308`.
  Orientation, edge clipping and colour fidelity still need a more specific
  observation. No framebuffer device was tested.

## LCD-002 — USB serial report of LCD initialization and black fill

- **State** `HARDWARE_VERIFIED` for visible black screen and gadget enumeration. Serial report confirmed step 13 and two 0x13c0 reads with a low strap. Panel identity and visible pixel acceptance remain `HARDWARE_PENDING`. Patch 0028 uses the
  normal Linux IRQ and USB path, with the full GPIO table from 0027 and a
  bounded late initcall. The test uses GPT4 already running as clocksource.
- **Configuration** `configs/mt6261_usb_lcd_diag_defconfig`. Working directory
  `/home/armevox/linux-mt6261`. Battery installed, enter BootROM for this
  RAM-only boot. No persistent writes.
- **Image** `build/out/mt6261-usb-lcd-diag/arch/arm/boot/Image`, 985,728 bytes,
  SHA-256 `abb0e962c8b1dd8a8f1e96dd92c30b8f9eca000bf987a3dc621693278189a97c`.
  Package 985,744 bytes, SHA-256
  `c0dbd4018a0528f42e7c6411ad736ec6758aaecd2d2839889130909dcc3aa2b3`.
  Stage 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Boot**. Wait up to 180 seconds for `0525:a4a6`. Stop on loader errors,
  missing gadget, reset or disconnect. Save the session path and screen state.

  ```fish
  cd /home/armevox/linux-mt6261
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-lcd-diag --observe-seconds 180 --wait-for-gadget boot
  ```

- **After enumeration**. Capture a new trace and terminal log for each run.

  ```fish
  mkdir -p ~/lavos-hardware
  set lcdlog (mktemp -d ~/lavos-hardware/lcd-002.XXXXXXXX)
  echo $lcdlog
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> $lcdlog/usb.txt | tee $lcdlog/terminal.txt
  ```

- At `lavos>` type `dmesg` first, then `uptime`. Allow 30 seconds per reply.
  Report the entire LCD line, screen colour, keypad LED state and log path.
  If the greeting is absent, type `dmesg` once. Stop on timeout or missing
  report. Ctrl-C closes the bridge. Preserve the running session for follow-up.
  Recovery uses the established battery-installed BootROM RAM loader.
- Expected software result `step=13 px=20480`. A black panel is the visual
  goal. A white panel with step 13 means the CPU finished its writes while
  the panel response remains unresolved. See [checkpoint meanings](LCD_EARLY_CONSOLE.md).

## LCD-001 — Historical isolated Linux LCD black-fill diagnostic

- **Phase:** 7, display.
- **State:** `BLOCKED` for physical rendering. Historical run below. Use LCD-002 for the next test.
- **Purpose:** after reviewing the legacy GPIO setup gap, check whether the
  isolated Linux early LCD initialization changes the physical 128×160 panel
  from its prior white state to the driver's black fill.
- **Dependencies:** battery-installed BootROM entry and RAM loader. This
  image intentionally stops at the existing IRQ gate after the LCD test.
- **Configuration:** `configs/mt6261_emulator_lcd_defconfig`.
- **Image:** `build/out/mt6261-emulator-lcd/arch/arm/boot/Image`, 1,002,016
  bytes, SHA-256
  `f4e2b75edcecda43242d34c463f69f39788acd0760c69140b9794e92e1ae4b1a`.
- **Staging package:** generated by `tools/mt6261/audit.py` under the same
  build directory; 1,002,032 bytes, SHA-256
  `1412c4a24c2bb0a7e889c4710e321b694392630ded2df8bbfaa6c30cbc8db2c3`.
  The ARM/layout audit passed. SYSRAM stage is 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Working directory:** `/home/armevox/linux-mt6261` (fish-compatible).
- **Commands:**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-emulator-lcd --observe-seconds 30 boot
  ```

- **Expected observation:** Linux test path writes the documented keypad LED
  init marker and attempts panel reset, ID read, initialization and black
  pixels. Report the visible screen and keypad LED independently. Do not treat
  the LED or a successful jump response as proof that the panel accepted
  commands.
- **Timeout:** 30 seconds of host USB observation after handoff; the display
  test is early and the image intentionally stops at the existing IRQ gate,
  so a Linux serial gadget is not expected. Observe the panel for 30 seconds.
- **Failure conditions:** no independent screen change, unexpected reset,
  stuck or unresponsive device, or host-side staging/audit failure.
- **Recovery:** RAM-only; no flash or SD writes. Use the established physical
  BootROM recovery workflow only when present. Do not attempt remote resets.
- **Emulator evidence:** this exact Image reached the intentional IRQ gate at
  8,000,000 instructions with a synthetic ST7735S fixture, display-on set,
  synthetic ID `0x89f0`, two observed RAM-write starts, exactly 20,480 pixels
  in the final full-screen window and no overflow. PPM SHA-256
  `1941471555302e96816ac4081c35c002dc90eed77a6bab432101a0171dff69de`;
  JSON SHA-256
  `d52a322d6f87d5aa0240cd6a32d20fe9232356624c6c5d27fea332538378dfb9`.
  This candidate applies the complete source-documented legacy board GPIO
  table (patch 0027), rather than only masked GPIO45–51 fields. Eight focused
  emulator LCD unit tests and the actual guest SIF regression pass. This
  validates software/model agreement only; see `docs/emulation/LCD_MODEL.md`.
- **Physical observations so far:** both the masked-GPIO candidate and the
  full-table candidate left the panel white; the owner saw the keypad LED lit
  on each run. The full-table run is session
  `build/out/mt6261-emulator-lcd/hardware/linux-ram-20261226-120528/`.
  Its host log verifies RAM staging and a returned jump protocol response,
  while `execution-state.txt` remains unknown. The solid-fill variant
  deliberately leaves the LED lit, so this is not evidence that setup or
  rendering completed. No physical LCD register readback was collected.
  Further testing needs an independent execution checkpoint before drawing
  conclusions about panel commands or pixels.

## RTC-001 — Read-only MT6261 calendar access

- **Phase:** 7, RTC.
- **State:** `HARDWARE_PENDING`.
- **Purpose:** determine whether the source-derived RTC register map can be
  read under Linux and whether the calendar advances during a live session.
- **Dependencies:** verified Linux gadget serial; optional read-only RTC
  driver and `rtc` command.
- **Configuration:** `configs/mt6261_usb_serial_rtc_defconfig`.
- **Artifact:** `build/out/mt6261-usb-rtc/arch/arm/boot/Image`.
- **Image SHA-256:**
  `92937e7907683a385972eec7036c8e24fd136eeebf0c8c74d5f0649d201eca49`.
- **Image size:** 994,112 bytes. Embedded bFLT `/init`: 2,512 bytes,
  SHA-256
  `ff134aa2337234c5a12cf1729410f98893e61bb9450fa766c7f392ee30c10f1f`.
- **RAM/persistent:** RAM-only; no NOR or SD writes.
- **Working directory:** `/home/armevox/linux-mt6261` (repository root).
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-rtc --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host terminal command:**

  ```fish
  mkdir -p ~/lavos-hardware
  set rtclog (mktemp -d ~/lavos-hardware/rtc-001.XXXXXXXX)
  echo $rtclog
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> $rtclog/usb.txt | tee $rtclog/terminal.txt
  ```

- **Input:** at the `lavos>` prompt run `rtc`, wait at least five seconds,
  then run `rtc` again. Also run `uptime` between reads to distinguish RTC
  calendar progress from the Linux GPT timebase.
- **Expected observations:** gadget `0525:a4a6`; `/proc/driver/rtc` fields
  are returned by the real kernel RTC interface. Values should be in valid
  ranges and seconds should advance. The prompt remains available after the
  command.
- **Timeout:** 180 seconds for gadget appearance; 30 seconds for each
  command response.
- **Failure conditions:** gadget absent, `/proc/driver/rtc` missing, read
  errors/invalid calendar values, or no progression across repeated reads.
  Report raw output. Do not perform RTC or PMU writes.
- **Recovery:** Ctrl-C exits only the host bridge. For another attempt use
  the existing battery-installed RAM workflow. No persistent writes occur.
- **Evidence:** retain the terminal transcript and timestamps. This test
  does not verify time retention across reset or power loss.
- **Emulator:** isolated `configs/mt6261_emulator_rtc_defconfig` image
  (1,011,328 bytes, SHA-256
  `2554dca7f612ba8bf0c2b24bc33a3f6daa73b435655f14e71e5db5166d95ce81`)
  exercises two read-only `/proc/driver/rtc` reads using a fixed synthetic
  2024-02-29 12:34:56 fixture. This guest run passed at 18,155,288
  instructions with two command responses, 24 ordered 16-bit reads and no
  serial integrity errors. Result SHA-256
  `912b776407e0742772f76d36544a2eaf45fa60da5ade91ca9f94b9d0b565cf33`.
  This validates software integration only and does not reduce the physical
  test's pending status.
- **Emulator:** isolated `configs/mt6261_emulator_rtc_defconfig` image
  (1,011,328 bytes, SHA-256
  `2554dca7f612ba8bf0c2b24bc33a3f6daa73b435655f14e71e5db5166d95ce81`)
  exercises two read-only `/proc/driver/rtc` reads using a fixed synthetic
  2024-02-29 12:34:56 fixture. It validates the guest software path only and
  does not reduce the physical test's pending status.

### RTC-001 raw-sample diagnostic follow-up

The first physical run registered `rtc0` but returned only `24hr : yes` on
both reads. Patch 0030 adds read-only raw calendar reporting when validation
fails or the seconds field does not stabilize. It writes no RTC, clock,
oscillator, PMU or power registers.

- **Candidate configuration:** `configs/mt6261_usb_serial_rtc_defconfig`.
- **Artifact:** `build/out/mt6261-usb-rtc-diag/arch/arm/boot/Image`,
  994,112 bytes, SHA-256
  `61e3dc52db62a13af964aa5c2dfa4300fda955ac10a84296520fcb018970417f`.
- **Staging package:** 994,128 bytes, SHA-256
  `d8ee92a5a4e21fa280c17198c44dc7be87425286c18aed59154a8ec8d65f9bed`.
- **SYSRAM stage:** 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Validation:** incremental kernel build, stage/package generation and ARM
  image audit passed; physical result is recorded immediately below.
- **Boot requirement:** battery-installed BootROM entry and a new RAM boot.
  No persistent write occurs. Stop if the loader reports an artifact or
  readback mismatch.
- **Working directory:** `/home/armevox/linux-mt6261`.

```fish
python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-rtc-diag --observe-seconds 180 --wait-for-gadget boot
mkdir -p ~/lavos-hardware
set rtclog (mktemp -d ~/lavos-hardware/rtc-001-raw.XXXXXXXX)
echo $rtclog
sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> $rtclog/usb.txt | tee $rtclog/terminal.txt
```

At the serial prompt run `rtc`, then `dmesg`; wait five seconds, run `rtc`
and `dmesg` again. Expected diagnostic: a kernel warning with raw calendar
fields and either an `rtc_valid_tm` error or bounded seconds instability.
Capture the full terminal output and directory. This is read-only. Exit the
host bridge with Ctrl-C before a new RAM boot.

**Observed result (2026-12-26):** the owner reported three stable samples
with raw seconds 22, 35 and 48; other fields were minute 44, hour 0, day 23,
weekday 7, month 0 and year 2. Each returned `error=-22`. Read access and
seconds progression are hardware-observed. Month 0 is invalid under the
legacy-derived 1–12 encoding; weekday 7 is valid under legacy's 1–7 encoding
and maps to Linux Sunday. RTC-001 remains pending for a valid calendar and
root cause. The output was pasted without a saved log path, so no raw-file
hash is claimed.

## MEM-002 — Matched SLAB and SLOB, both PTYs disabled

- **State** `HARDWARE_VERIFIED` for matched no-PTY boot/runtime snapshots;
  PTY-enabled allocator behavior remains unverified. Use the two builds below
  instead of the earlier smaller-log comparison. Each uses 16 KiB printk,
  default g_serial depth, the USB-007 PLL width and identical bFLT init
  SHA-256 `d5d43c2ee47a5fb83ea8d80c22b9985f81a7d92c5843fb77173b302b4d306bfa`.
  The resolved configurations differ only in allocator selections, dependent
  symbols and initramfs path. Both pass ARM and layout audit.
- **SLAB** `configs/mt6261_usb_serial_slab_no_pty_defconfig`,
  `build/out/mt6261-usb-slab-no-pty`. Image 968,960 bytes,
  SHA-256 `70fe654977ada8ae9a07641a316d9757a4fbaa414326919f0f7df331d4b6f14d`.
  Package 968,976 bytes, SHA-256
  `904340a3a14ac9de1ec79d7ce69715d2ac8faf700ec2ccd5eb1a7754685edb99`.
- **SLOB** `configs/mt6261_usb_serial_slob_no_pty_defconfig`,
  `build/out/mt6261-usb-slob-no-pty`. Image 968,832 bytes,
  SHA-256 `6c7d7ceab663cc9f52a65406f7b88ba472d871630076233db11678a5f9a8be46`.
  Package 968,848 bytes, SHA-256
  `21bc45f0aba2c37ca0d1db70410d938599841635783e15717b587b27e2c72524`.
- **Stage** 556 bytes for both, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Procedure**. Run SLAB first. After its transcript is saved, repeat the
  procedure for SLOB. Each requires a fresh battery-installed BootROM
  session and RAM boot from the repository root. Stop if the loader fails,
  gadget `0525:a4a6` is missing at 180 seconds, or the device resets.

  ```fish
  cd /home/armevox/linux-mt6261
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-slab-no-pty --observe-seconds 180 --wait-for-gadget boot
  ```

  For SLOB use this boot command.

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-slob-no-pty --observe-seconds 180 --wait-for-gadget boot
  ```

  After each boot, open a new trace and transcript.

  ```fish
  mkdir -p ~/lavos-hardware
  set memlog (mktemp -d ~/lavos-hardware/mem-002.XXXXXXXX)
  echo $memlog
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --trace 2> $memlog/usb.txt | tee $memlog/terminal.txt
  ```

- Enter `meminfo`, `interrupts`, `uptime`, `txprobe`, then repeat the first
  three commands after ten seconds. Allow 60 seconds after the greeting.
  Check progression and one exact 112-byte reply. Save the raw logs, elapsed
  time and session path. Stop on timeout, corruption or stalled counters.
  Ctrl-C disconnects the bridge. Recovery uses the USB-007 RAM image. No
  persistent writes. The corresponding virtual measurements used RTC and
  keypad, so compare trends only. See [memory audit](MEMORY_PROFILE.md).

  **Physical result, 2026-12-26:** both images enumerated and returned to the
  serial prompt. SLAB session
  `build/out/mt6261-usb-slab-no-pty/hardware/linux-ram-20261226-125800`:
  MemTotal/Free/Available 3024/2596/2340 KiB, Slab/Reclaimable/Unreclaimable
  304/20/284 KiB, KernelStack 104 KiB. GPT1 IRQs 25947→28424, USB IRQs
  148→312, uptime 258.82→282.71 s. SLOB session
  `build/out/mt6261-usb-slob-no-pty/hardware/linux-ram-20261226-130319`:
  3028/2628/2360 KiB, Slab 0 KiB, KernelStack 104 KiB; GPT1 IRQs
  127016→129829, USB IRQs 148→308, uptime 1252.19→1277.84 s. Both repeated
  meminfo snapshots were stable. Raw USB IN traces each contain one exact
  A64+B48 txprobe response. Full hashes and interpretation are in
  `docs/MEMORY_PROFILE.md`. This does not test PTY-enabled SLOB.

## SD-001 — Read-only CMD2/R2 raw response capture

**HARDWARE_VERIFIED** for command completion and SDHC identification.
[Dedicated investigation](SD_INVESTIGATION.md) supersedes the archived
commands below. B left CONDD=0 and saw CMDRDY. C captured CID/CSD,
established RESP3 first, obtained RCA aaaa and reached ready TRAN.
SD-002 separately verified native read-only mmcblk0, partition detection
and three fresh 512-byte reads on the same SDHC card. No mount or writes.

### Stage 1 archive · do not repeat

- **Phase:** 6, MSDC bring-up.
- **State:** `BLOCKED` at CMD0 for R2 capture; the FIFO-clear candidate was
  successfully RAM-booted on retry and `g_serial` plus the MSDC diagnostic
  executed. CMD0 again timed out (`ret=-110`, `cmdsta=00000000`), so CMD2 was
  not sent and R2 ordering remains unknown. A first run of this image had no
  gadget enumeration and host descriptor errors `-71`; the second run
  enumerated normally. Do not repeat the candidate unchanged.
- **Purpose:** capture the four raw MSDC response registers after card
  identification and CMD2, without guessing their CID word ordering.
- **Dependencies:** battery-installed RAM boot; a microSD card inserted. This
  diagnostic sends CMD0, CMD8, CMD55/ACMD41 and CMD2 only. It does not issue
  sector reads, writes, erase, format, or partition commands.
- **Configuration:** `configs/mt6261_usb_serial_msdc_r2_clock_fast_defconfig`
  plus tracked patch 0026 (CFG bit 2, subsequently identified as NOCRC, assert, bounded 64-iteration
  wait, explicit clear after controller reset);
  retains the q1 USB serial diagnostic queue setting, performs the legacy
  `SDC_CFG` bit-16 clock-update toggle around the slow divider write, and
  disables long CPU-loop LED checkpoint delays. Trace markers remain enabled.
- **Artifact:** `build/out/mt6261-usb-msdc-r2-fifo-clear/arch/arm/boot/Image`.
- **Image SHA-256:**
  `28a7d2086e3f47dd5091a6f4aff15713a8af0c81564dc9aa554c99d27687d214`.
- **Image size:** 985,696 bytes. Staging package is 985,712 bytes with
  SHA-256 `4fdeaf6b1e9c468b1f98548394bfb4b936ebd40469df63ab02682f2030329478`.
  The 556-byte SYSRAM stage SHA-256 is
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **RAM/persistent:** RAM-only; no persistent writes. BootROM entry is
  required to boot the new diagnostic image. Keep the card inserted and do
  not format or otherwise alter it.
- **Attempt:** `build/out/mt6261-usb-msdc-r2-fifo-clear/hardware/linux-ram-20261226-104841/`.
  BootROM identified HW `6261:8000`; package (985,712 bytes) and stage (556
  bytes) readback passed; jump command returned protocol status 0. The
  automated wait did not observe gadget `0525:a4a0` or `0525:a4a6` within 180
  seconds. Host udev evidence shows BootROM `0e8d:0003` removed; the owner’s
  host kernel log then reported descriptor/setup failures `-71` and no valid
  Linux gadget. Terminal open failed because `0525:a4a6` was absent. These
  observations do not prove Linux entry or execution of the SD diagnostic.
- **Retry result:** the owner subsequently connected `usb_serial_terminal`,
  received the Linux serial greeting, and queried `dmesg`. The diagnostic
  started and reported the same CMD0 timeout and register snapshot as the
  clock-fast image; CMD8/ACMD41/CMD2 were not reached. The saved transcript is
  `~/lavos-hardware/sd-001-fifo-clear/terminal-retry.txt`, SHA-256
  `2b86655f01b39415048b443ed06762e0d7cfad2b69640c5221ce359f4ac5ab2d`.
  Linux execution and this CMD0 failure are hardware observed; card presence
  and exact root cause remain unknown.
- **Working directory:** `/home/armevox/linux-mt6261` (repository root).
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-msdc-r2-fifo-clear --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host terminal command after Linux gadget appears:**

  ```fish
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal | tee ~/lavos-hardware/sd-001-fifo-clear/terminal.txt
  ```

- **Input:** at `lavos>`, run `dmesg` once. The diagnostic runs automatically
  during late kernel initialization and logs a bounded result.
- **Expected observations:** successful card initialization ends with one
  line containing `MT6261-MSDC-R2: CMD2 ready` and raw `RESP0` through
  `RESP3` values. Do not interpret ordering until the captured values are
  compared with an independent CID reference. A CMD8/ACMD41 error means CMD2
  was not reached; retain the error line.
- **Timeout:** 180 seconds for Linux gadget enumeration, then 30 seconds for
  the `dmesg` response. Card initialization is bounded.
- **Failure conditions:** no gadget, Linux hang/reset, no MSDC diagnostic
  line, or command failure. A failed CMD8 is not proof of a hardware defect
  if the card is absent or not SD v2 compatible.
- **Recovery:** Ctrl-C exits only the host bridge. To retry after booting a
  different image, use the established battery-installed RAM procedure. No
  persistent write or recovery operation is needed.
- **Evidence:** save the full terminal transcript and report the exact
  `MT6261-MSDC-R2` lines. No sector data should be accessed.

The older `mt6261-usb-msdc-r2-clock-v2` and 977,504-byte fast-checkpoint
Images are superseded for this test. Static inspection after a reproducible
rebuild found the patch hunk count had omitted the final `late_initcall()`
line, so that artifact did not link the diagnostic. The current 985,696-byte
candidate has the initcall symbol in `vmlinux` and passed
`tools/mt6261/audit.py`. The physical retry confirmed the same CMD0 timeout. On CMD0
failure it logs the preserved command-status sample and bounded read-only
register snapshots; those values must be recorded as observations, not
interpreted as confirmed register semantics.

### SD-001 first attempt

On the first diagnostic image, the kernel reached the MSDC initcall but CMD0
timed out after 100 ms; the printed CMDSTA value was zero. CMD2 was not
issued. The first corrected candidate added the `SDC_CFG` bit-16 off/on
toggle around the divider update used by legacy `msdc_set_clock()`
(`firmware/hal/sd.c:61–65`), but held reset for only 100 µs and omitted the
post-divider delay. The queued v2 image matches legacy `sd_init()`'s 1 ms
reset hold and 2 ms delay before its 74-clock startup pulse
(`sd.c:514–533`). These source-supported corrections do not prove the cause
of the initial CMD0 timeout. The 2026-12-26 physical retry with the 985,696-byte
`clock-fast` image still timed out at CMD0; see the hardware bring-up log for
raw status and snapshot. A separate patch 0026 adds the source-documented
post-reset FIFO clear before another build/test. No CMD2 or card-sector access
occurred in that physical run.

## Additional queued hardware and host tasks

The detailed hardware procedures above take precedence for LIVE-001, SD-001,
INPUT-001, RTC-001, MEM-002 and LED-001. Other implementation tasks remain
queued.

The developer-tooling insertion is in progress. The Stage 1 hardware queue
remains paused at LED-001 until LavFlash/LavBoot integration is ready. The
following checks are host validation for the current LavFlash foundation;
they do not require or alter the physical device:

| Test ID | Purpose | Exact command (repository root) | State |
|---|---|---|---|
| TOOL-001 | Discover and validate existing build artifacts | `python3 tools/lavflash.py --list-images` | `HOST_VALIDATED` (four core unit cases and current artifacts inspected) |
| TOOL-002 | Check USB enumeration labeling | `python3 tools/lavflash.py --device-status` | `HOST_VALIDATED` (explicitly reports enumeration only) |
| TOOL-003 | TUI starts and exits cleanly | `python3 tools/lavflash.py` then `q` | `HOST_VALIDATED` by pseudo-terminal smoke test |

The interactive boot, automatic serial attach, session evidence and physical
workflow remain `HARDWARE_PENDING` until the integrated tooling candidate is
ready. No persistent installation action is exposed.

| Test ID | Phase | Purpose | Dependencies | State | Persistent writes |
|---|---|---|---|---|---|
| BROM-002 | 5/6/7 | Read-only protocol identification | Owner-entered BootROM | `HARDWARE_VERIFIED` (2026-12-26; 16-byte ID read) | No |
| LIVE-001 | 5.3/5.4/8 | Read-only identity and memory snapshot from Linux | USB-007 RAM boot and working bridge | `HARDWARE_VERIFIED` (runtime snapshot; reconnect/stability not included) | No |
| USB-006 | 5.4 | Host bridge reconnect and repeated q1 response validation | USB-005 single-request diagnostic comparison | `HARDWARE_VERIFIED` | No |
| USB-007 | 5.4 | Verify EP1 in-flight guard at default g_serial queue depth | Patch 0021 candidate; 100/100 exact sequential replies and varied live responses passed; concurrency/reconnect remain separate gaps | `HARDWARE_VERIFIED` (sequential scope) | No |
| USB-008 | E05 / 5.1 | Compare legacy-width 16-bit UPLL access in an isolated RAM image | Patch 0023, emulator build/audit passed; physical width acceptance unknown | `HARDWARE_PENDING` | No |
| USB-009 | E05 | Validate EP0 endpoint-index correction on physical Linux gadget | Patch 0024, emulator guest enumeration passed | `HARDWARE_PENDING` | No |
| USB-010 | E05 / 5.2–5.3 | Verify EP1 help/txprobe payload integrity | USB-009 physical enumeration | `HARDWARE_PENDING` | No |
| LCD-001 | 7 | GPIO table and black fill | Both variants stayed white | `BLOCKED` | No |
| LCD-002 | 7 | Serial progress and raw panel ID | Backlit black screen, step 13 and two 0x13c0 reads | `HARDWARE_VERIFIED` (CPU writes and readback) | No |
| SD-001 | 6 | CMD0, R2 and card selection | [Dedicated campaign](SD_INVESTIGATION.md), B and C | `HARDWARE_VERIFIED` | No |
| MEM-002 | 8 | Matched no-PTY SLAB/SLOB runtime comparison | Both isolated images booted; metrics and progressing GPT1/USB/uptime captured; PTY-enabled behavior remains separate | `HARDWARE_VERIFIED` (no-PTY scope) | No |
| INPUT-001 | 7 | Keypad press/release and debounce validation | All 20 individual mappings have press/release evidence; repeated simultaneous physical 1+2 produced Linux codes 2+4; cause/support unresolved | `HARDWARE_PENDING` (single-key mapping verified) | No |
| RTC-001 | 7 | RTC read/progression and valid calendar | Stable raw reads and advancing seconds observed; month remains zero and calendar validation returns `-EINVAL` | `HARDWARE_PENDING` (partial read/progression verified) | No |
| LED-001 | 7 | Keypad LED class on/off | Integrated `mt6261-usb-dev-led` verified (`ledon`/`ledoff` ×2, `fbt`, `Err: 0`, 12.069 s boot) | `HARDWARE_VERIFIED` (2026-12-26) | No |
| USER-001 | 5.5 | Minimal BusyBox/bFLT shell and initial console | uClibc-ng 1.0.50/BusyBox 1.36.1 build path and selected actual guest applets are validated; see `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md`. Physical BusyBox, interactive hush and dedicated libc fixture remain pending. | `EMULATOR_VALIDATED` (selected guest applets only) | No |
| XFER-001 | 5.6 | Binary transfer with sequence, length and checksum validation | Portable C parser/dispatcher, host POSIX writer, two-pass bounded Python frame sender, ACK matcher and ARMv4T response vectors are host/component validated. Still needs target NOMMU toolchain, Linux raw TTY/file receiver and a running-image transfer harness. Physical EP1 reliability remains independently unresolved. | `TODO` | No |
| SD-002 | 6 | Read-only SD block read and MMC-core integration | [Three fresh Linux reads](SD_INVESTIGATION.md), LBAs 0, 62333951, 0 | `HARDWARE_VERIFIED` (one SDHC card) | No |
| LCD-003 | 7 | Colour patterns and orientation | Patch 0029 | `HARDWARE_VERIFIED` (visible frames; exact orientation/fidelity open) | No |
| MEM-001 | 8 | Runtime memory profile after shell/storage services | Stage 3 physical shell baseline is recorded for Image `b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754`; complete matched service checkpoints remain in the unified backlog. | `HARDWARE_VERIFIED` (baseline snapshot only) | No |
| BOOT-001 | 9 | Persistent cold boot and recovery | Readiness report and separate explicit owner approval | `BLOCKED` | Yes, only if separately authorized |

## USB-008 — Legacy-width UPLL access candidate

- **Purpose:** test the isolated UDC build that accesses `UPLL_CON0` as a
  16-bit register, matching the pinned legacy header and firmware use. The
  previous kernel image used 32-bit access and enumerated historically; this
  is an A/B candidate, not a claimed correction.
- **Dependencies:** battery-installed device in BootROM, working RAM loader,
  and a free host USB interface.
- **Configuration:** `configs/mt6261_emulator_defconfig`; includes
  `CONFIG_MT6261_UDC_UPLL_16BIT=y` and disables long visual pulse loops.
- **Artifact:** `build/out/mt6261-emulator/arch/arm/boot/Image`, 977,504 bytes,
  SHA-256 `e92c054861165cb28cbfcffe6977868a9736f4a473ba9a44a90d37e709886bc6`.
  `handoff/staged-image.bin` is 977,520 bytes, SHA-256
  `b1e7f498c5c1272e0e9f28f43eab36b41782fe5141dbc60a291f8892031b7bfb`;
  `handoff/stage.bin` is 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
- **Working directory:** `/home/armevox/linux-mt6261` (fish-compatible).
- **Commands:**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-emulator --observe-seconds 180 --wait-for-gadget boot
  lsusb -d 0525:a4a6
  ```

- **Expected observation:** Linux gadget `0525:a4a6` appears within 180
  seconds, distinct from BootROM `0e8d:0003`; record whether it enumerates and
  any host descriptor errors. Enumeration alone does not validate gadget data
  transfers or prove the exact register width.
- **Timeout:** 180 seconds after handoff.
- **Failure conditions:** no Linux gadget, host descriptor/control errors,
  device reset, or a failure before the UDC-enter trace.
- **Recovery:** no persistent changes are made. Stop the host command after
  timeout; only use the already documented RAM recovery workflow after the
  device is physically available. Do not force a remote reset.
- **Persistent storage:** none; RAM-only.
