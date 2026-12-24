# Pending hardware tests

All commands below use fish syntax. Run them from the repository root,
`/home/armevox/linux-mt6261`. Keep the battery installed. Tests marked RAM-only
do not modify persistent storage.

## USB-004 — Distinguishable 112-byte serial transmit probe

- **Phase:** 5.4, serial transport reliability.
- **State:** `HARDWARE_PENDING`.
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

## INPUT-001 — Polled MT6261 keypad events

- **Phase:** 7, native keypad input.
- **State:** `HARDWARE_PENDING`.
- **Purpose:** verify Linux KPD matrix reads, source-derived KCOL/KROW pin
  setup, key mapping, press/release reporting and debounce on the Lava A3.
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

## MEM-002 — SLOB and reduced printk-buffer runtime comparison

- **Phase:** 8, memory footprint.
- **State:** `HARDWARE_PENDING`.
- **Purpose:** measure runtime memory and serial stability for the isolated
  SLOB/8 KiB log-buffer candidate against the existing SLAB serial control.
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

## Later tests not yet build-ready

These tests are tracked but do not yet have validated artifacts; exact hashes
and commands will be added after implementation and host audit.

| Test ID | Phase | Purpose | Dependencies | State | Persistent writes |
|---|---|---|---|---|---|
| USB-005 | 5.4 | Repeated sequence/checksum transport and reconnect validation | USB-004 source boundary diagnosis | `TODO` | No |
| USER-001 | 5.5 | Minimal BusyBox/bFLT shell and initial console | NOMMU toolchain audit | `TODO` | No |
| XFER-001 | 5.6 | Binary transfer with sequence, length and checksum validation | Reliable or error-detecting USB serial | `TODO` | No |
| SD-001 | 6 | Read-only SD/SDHC discovery and block reads | MSDC audit complete; Linux driver and disposable-card fixture pending | `TODO` | No |
| LCD-001 | 7 | Isolated panel ID and colour-pattern validation | LCD evidence review | `TODO` | No |
| MEM-001 | 8 | Runtime memory profile after shell/storage services | Userspace and diagnostics | `TODO` | No |
| BOOT-001 | 9 | Persistent cold boot and recovery | Readiness report and separate explicit owner approval | `BLOCKED` | Yes, only if separately authorized |
