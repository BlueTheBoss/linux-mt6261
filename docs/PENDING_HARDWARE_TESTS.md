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
| INPUT-001 | 7 | Key press/release and debounce validation | Keypad driver build | `TODO` | No |
| MEM-001 | 8 | Runtime memory profile after shell/storage services | Userspace and diagnostics | `TODO` | No |
| BOOT-001 | 9 | Persistent cold boot and recovery | Readiness report and separate explicit owner approval | `BLOCKED` | Yes, only if separately authorized |
