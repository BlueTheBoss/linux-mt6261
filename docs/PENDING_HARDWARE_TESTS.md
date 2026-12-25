# Pending hardware tests

All commands below use fish syntax. Run them from the repository root,
`/home/armevox/linux-mt6261`. Keep the battery installed. Tests marked RAM-only
do not modify persistent storage.

## BROM-002 — Remote read-only BootROM identification

- **Phase:** prerequisite for USB-007 and other RAM-only tests.
- **State:** `BLOCKED` after two attempts returned an unexpected response at
  the protocol handshake boundary. Do not repeat unchanged.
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
- **Next action:** wait for a distinct owner-provided BootROM-ready session or
  new evidence about the protocol response. Do not force a reset or rerun the
  same handshake.

## USB-007 latest prerequisite result

The EP1-guard Image and staging package were rehashed and the existing ARM,
layout and package audit passed on 2026-12-25. Image SHA-256 is
`c2e4ed60466d53839bb3f4d895b7e0d6cf883c17e5b2d15cb10133aed8bfa8e2`; package
SHA-256 is `4642b84a58624b92a7b7b60de7969747af3c957f57d1d619b125fd2c77bb8ce1`.
The user subsequently ran the exact queued boot command, but `connect` failed
during the same handshake before any device RAM write. No stage or Linux
image was transferred. The test remains `HARDWARE_PENDING`.

## USB-009 — EP0 endpoint-index fix on physical Linux gadget

- **Phase:** 5, validate the EP0 correction discovered during LavEmu guest
  execution.
- **State:** `HARDWARE_PENDING`; phone is unavailable and no physical result
  is claimed.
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
- **State:** `BLOCKED` for this session (the only current USB identity reported
  is `0e8d:0003`; the read-only BootROM handshake failed, so there is no
  verified Linux gadget or Linux terminal to query).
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
- **Current host evidence:** `lavos_boot.py status` reported `0e8d:0003`,
  which proves enumeration only. BROM-002 records the failed protocol
  handshake. No Linux gadget, runtime query, or test-image boot is verified.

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
- **State:** `HARDWARE_PENDING` (source-based candidate is built and audited;
  no device run has been made).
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
  controller ACK/FIFO behavior are not hardware-derived, so USB-007 remains
  required. See `docs/emulation/KERNEL_BOOT.md` for both image and result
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
- **Boot requirement:** a battery-installed RAM boot of this candidate is
  required; do not use the unattended device or any persistent-write mode.
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-serial-ep1guard --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host command after `0525:a4a6` enumerates:**

  ```fish
  sudo python3 tools/mt6261/usb_serial_regression.py --bridge build/out/mt6261-usb-serial/host-tools/usb_serial_terminal --output-dir build/out/mt6261-usb-serial-ep1guard/hardware/usb-007-regression --count 10 --timeout 60
  ```

- **Procedure:** after the RAM boot utility sees Linux gadget `0525:a4a6`, run
  the command above. The harness waits for the greeting and prompt, sends ten
  sequential `txprobe` commands and one `meminfo`, saves raw terminal bytes,
  decoded text, USB transfer records and auditor JSON, then exits the bridge.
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
- **Image size:** 1,002,912 bytes. The embedded bFLT `/init` is 2,444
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
  sudo ./build/out/mt6261-usb-kpd/host-tools/usb_serial_terminal --trace 2> build/out/mt6261-usb-kpd/hardware/keypad-usb-trace.txt | tee build/out/mt6261-usb-kpd/hardware/keypad-terminal.txt
  ```

- **Input sequence:** after the `lavos>` prompt, type `keys`. It prints one
  line of hexadecimal bytes for each Linux `struct input_event`, then returns
  to the prompt after ten seconds with no event. Press and release each of
  these matrix keys once during a scan: digits 0–9, `*`, `#`, four directions,
  OK, both soft keys and call/send. Keep each press/release pair distinct.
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

## LED-001 — Linux keypad LED class on/off

- **Phase:** 7, indicators.
- **State:** `HARDWARE_PENDING` (host build, ARM audit and synthetic-model
  actual-guest LED-class path passed; physical result is still pending).
- **Purpose:** verify that the Linux LED class driver maps `ledon` and
  `ledoff` writes to the documented keypad LED register.
- **Dependencies:** battery-installed RAM boot and Linux gadget serial.
- **Configuration:** `configs/mt6261_usb_serial_led_defconfig`.
- **Artifact:** `build/out/mt6261-usb-led/arch/arm/boot/Image`.
- **Image SHA-256:**
  `c1e2c1758d7119defe5239d7f43aa504c4b8e17fccb377cd0ae6bad0037b3afe`.
- **Image size:** 985,856 bytes; ELF text/data/BSS 903,708/73,228/48,340
  bytes. Staging package is 985,872 bytes, SHA-256
  `ec091e3338fb03c3d97ba9fbb096bb42e2ba93c34ac53f0fdb9754e47ac247b0`.
- **SYSRAM stage:** 556 bytes, SHA-256
  `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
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

## LCD-001 — Isolated Linux LCD black-fill diagnostic

- **Phase:** 7, display.
- **State:** `HARDWARE_PENDING`; the same target Image passed its headless
  synthetic SIF fixture, but the physical panel/GPIO path is unresolved.
- **Purpose:** after reviewing the legacy GPIO setup gap, check whether the
  isolated Linux early LCD initialization changes the physical 128×160 panel
  from its prior white state to the driver's black fill.
- **Dependencies:** battery-installed BootROM entry and RAM loader. This
  image intentionally stops at the existing IRQ gate after the LCD test.
- **Configuration:** `configs/mt6261_emulator_lcd_defconfig`.
- **Image:** `build/out/mt6261-emulator-lcd/arch/arm/boot/Image`, 1,002,016
  bytes, SHA-256
  `5b5fae27f485f64945eb4d4edcb219d8d2a0979bddaf8df5c62d8ee95266800c`.
- **Staging package:** generated by `tools/mt6261/audit.py` under the same
  build directory; the audit must pass before boot.
- **Working directory:** `/home/armevox/linux-mt6261` (fish-compatible).
- **Commands:**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-emulator-lcd --observe-seconds 180 boot
  ```

- **Expected observation:** Linux test path writes the documented keypad LED
  init marker and attempts panel reset, ID read, initialization and black
  pixels. Report the visible screen and keypad LED independently. Do not treat
  the LED or a successful jump response as proof that the panel accepted
  commands.
- **Timeout:** 180 seconds to stage and hand off; observe the display for 30
  seconds after the handoff.
- **Failure conditions:** no independent screen change, unexpected reset,
  stuck or unresponsive device, or host-side staging/audit failure.
- **Recovery:** RAM-only; no flash or SD writes. Use the established physical
  BootROM recovery workflow only when present. Do not attempt remote resets.
- **Emulator evidence:** the guest reached the intentional IRQ gate at
  8,000,000 instructions with a synthetic ST7735S fixture, display-on set,
  two observed RAM-write start sequences, exactly 20,480 pixels in the final
  full-screen window and no overflow. The candidate also performs masked
  GPIO45–51 setup while preserving all other pin fields. This validates only
  software/model agreement; see `docs/emulation/LCD_MODEL.md`.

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
  sudo ./build/out/mt6261-usb-rtc/host-tools/usb_serial_terminal | tee build/out/mt6261-usb-rtc/rtc-terminal.txt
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

## MEM-002 — SLOB and reduced printk-buffer runtime comparison

- **Phase:** 8, memory footprint.
- **State:** `HARDWARE_PENDING`.
- **Purpose:** measure runtime memory and serial stability for the isolated
  SLOB/8 KiB log-buffer candidate against the existing SLAB serial control.
- **Emulator follow-up:** the opt-in initcall trace localized a SLOB guest
  stall to `pty_init`. Separate no-PTY SLOB and SLAB emulator profiles both
  reached `/init` and returned procfs data; see `docs/MEMORY_PROFILE.md`.
  These are not replacements for the physical artifacts and do not change
  this test's required configurations.
- **Dependencies:** the verified RAM loader and USB serial userspace. The
  control and candidate images are independently built and statically
  audited.
- **Candidate configuration:** `configs/mt6261_usb_serial_small_defconfig`
  (`CONFIG_SLOB=y`, `CONFIG_LOG_BUF_SHIFT=13`).
- **Control configuration:** `configs/mt6261_usb_serial_defconfig`.
- **Candidate artifact:** `build/out/mt6261-usb-small/arch/arm/boot/Image`.
- **Candidate SHA-256:**
  `498ff93ee294aeb181ff0be52cecddba8e9642e39e51b0eb3e60f91f19d13f64`.
- **Candidate size:** 969,184 bytes; bFLT `/init` 2,512 bytes,
  SHA-256
  `ff134aa2337234c5a12cf1729410f98893e61bb9450fa766c7f392ee30c10f1f`.
- **RAM/persistent:** RAM-only; no NOR or SD writes.
- **Working directory:** `/home/armevox/linux-mt6261` (repository root).
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-small --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host terminal command:**

  ```fish
  sudo ./build/out/mt6261-usb-small/host-tools/usb_serial_terminal | tee build/out/mt6261-usb-small/hardware/mem-002-terminal.txt
  ```

- **Input:** run `meminfo`, `interrupts`, and `uptime` twice. Run
  `txprobe`, then `meminfo` again. Preserve the full transcript.
- **Expected observations:** `0525:a4a6` enumerates, the prompt remains
  responsive, uptime/IRQ counts progress, and real memory fields are
  returned. Compare MemTotal, MemFree, MemAvailable, Slab,
  SReclaimable, SUnreclaim, and KernelStack with the single-sample control
  baseline in `docs/MEMORY_PROFILE.md`. Check that `txprobe` output is
  complete; duplication remains an independent known issue.
- **Timeout:** 180 seconds for gadget appearance; allow 60 seconds for the
  command sequence after connecting.
- **Failure conditions:** gadget missing, kernel reset/hang, commands stop
  responding, memory output is malformed, uptime/IRQ counters stop
  advancing, or obvious corruption occurs.
- **Recovery:** Ctrl-C stops the host bridge. The control image remains
  available at `build/out/mt6261-usb-control/`; use the established
  battery-installed RAM workflow to boot it if a second run is needed. No
  persistent writes occur.
- **Evidence:** record the exact transcript and elapsed time. This test
  does not authorize replacing the stable configuration.

## SD-001 — Read-only CMD2/R2 raw response capture

- **Phase:** 6, MSDC bring-up.
- **State:** `HARDWARE_PENDING` (first image reached the diagnostic and CMD0
  timed out. The current candidate preserves the first CMDSTA sample and
  snapshots read-only controller/pad/clock state on failure. It is built and
  audited; no retry has been run).
- **Purpose:** capture the four raw MSDC response registers after card
  identification and CMD2, without guessing their CID word ordering.
- **Dependencies:** battery-installed RAM boot; a microSD card inserted. This
  diagnostic sends CMD0, CMD8, CMD55/ACMD41 and CMD2 only. It does not issue
  sector reads, writes, erase, format, or partition commands.
- **Configuration:** `configs/mt6261_usb_serial_msdc_r2_clock_fast_defconfig`;
  retains the q1 USB serial diagnostic queue setting, performs the legacy
  `SDC_CFG` bit-16 clock-update toggle around the slow divider write, and
  disables long CPU-loop LED checkpoint delays. Trace markers remain enabled.
- **Artifact:** `build/out/mt6261-usb-msdc-r2-clock-fast/arch/arm/boot/Image`.
- **Image SHA-256:**
  `1372ccb37188a9d26141fdf424364d8c19944230c9adf28f74347ced1e2c12d5`.
- **Image size:** 985,696 bytes. Staging package is 985,712 bytes with
  SHA-256 `4870ab5aa88a7eee92dd628ffb419c584ca291b5aeb9cfaeb140209a49545611`.
- **RAM/persistent:** RAM-only; no persistent writes. BootROM entry is
  required to boot the new diagnostic image. Keep the card inserted and do
  not format or otherwise alter it.
- **Working directory:** `/home/armevox/linux-mt6261` (repository root).
- **Boot command (fish-compatible):**

  ```fish
  python3 tools/mt6261/lavos_boot.py --build-dir build/out/mt6261-usb-msdc-r2-clock-fast --observe-seconds 180 --wait-for-gadget boot
  ```

- **Host terminal command after Linux gadget appears:**

  ```fish
  sudo ./build/out/mt6261-usb-serial/host-tools/usb_serial_terminal | tee build/out/mt6261-usb-msdc-r2-clock-fast/msdc-r2-terminal.txt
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
`tools/mt6261/audit.py`; it is still untested on physical hardware. On CMD0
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
of the initial CMD0 timeout.

## Additional queued hardware and host tasks

The detailed hardware procedures above take precedence for LIVE-001, SD-001,
INPUT-001, RTC-001, MEM-002 and LED-001. Other implementation tasks remain
queued.

| Test ID | Phase | Purpose | Dependencies | State | Persistent writes |
|---|---|---|---|---|---|
| BROM-002 | 5/6/7 | Read-only protocol identification | A new BootROM-ready session or protocol evidence | `BLOCKED` | No |
| LIVE-001 | 5.3/5.4/8 | Read-only snapshot from existing Linux session | Linux gadget `0525:a4a6` and working bridge | `BLOCKED` | No |
| USB-006 | 5.4 | Host bridge reconnect and repeated q1 response validation | USB-005 single-request diagnostic comparison | `HARDWARE_VERIFIED` | No |
| USB-007 | 5.4 | Verify EP1 in-flight guard at default g_serial queue depth | Patch 0021 candidate, host build/audit passed | `HARDWARE_PENDING` | No |
| USB-008 | E05 / 5.1 | Compare legacy-width 16-bit UPLL access in an isolated RAM image | Patch 0023, emulator build/audit passed; physical width acceptance unknown | `HARDWARE_PENDING` | No |
| USB-009 | E05 | Validate EP0 endpoint-index correction on physical Linux gadget | Patch 0024, emulator guest enumeration passed | `HARDWARE_PENDING` | No |
| USB-010 | E05 / 5.2–5.3 | Verify EP1 help/txprobe payload integrity | USB-009 physical enumeration | `HARDWARE_PENDING` | No |
| SD-001 | 6 | Raw CMD2 response after documented reset/clock timing | First CMD0 timeout; v2 timing candidate host-audited | `HARDWARE_PENDING` | No |
| MEM-002 | 8 | SLOB/control runtime memory comparison | Existing isolated artifact pair | `HARDWARE_PENDING` | No |
| INPUT-001 | 7 | Keypad press/release and debounce validation | Existing isolated keypad artifact | `HARDWARE_PENDING` | No |
| RTC-001 | 7 | RTC read/progression validation | Existing read-only RTC artifact | `HARDWARE_PENDING` | No |
| LED-001 | 7 | Keypad LED class on/off | Existing isolated LED artifact | `HARDWARE_PENDING` | No |
| USER-001 | 5.5 | Minimal BusyBox/bFLT shell and initial console | Acquire/pin/build the candidate ARM no-MMU FLAT toolchain and pass its ABI gates in `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md` | `TODO` | No |
| XFER-001 | 5.6 | Binary transfer with sequence, length and checksum validation | Portable C parser/dispatcher, host POSIX writer, two-pass bounded Python frame sender, ACK matcher and ARMv4T response vectors are host/component validated. Still needs target NOMMU toolchain, Linux raw TTY/file receiver and a running-image transfer harness. Physical EP1 reliability remains independently unresolved. | `TODO` | No |
| SD-002 | 6 | Read-only SD block read and MMC-core integration | SD-001 raw response and card-init evidence | `TODO` | No |
| LCD-001 | 7 | Physical panel ID and colour-pattern validation | New isolated LCD image, panel fixture and GPIO initialization review | `HARDWARE_PENDING` | No |
| MEM-001 | 8 | Runtime memory profile after shell/storage services | Userspace and diagnostics | `TODO` | No |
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
