# Autonomous development progress

Updated: 2026-12-24

## Current state

- **Current phase:** 7, keypad and read-only RTC additions are host-validated;
  physical validation is queued. Continue independent Phase 8/9 host-only
  work while device tests await hardware access.
- **Current task:** Phase 08 memory candidate is host-validated; runtime
  comparison remains pending. Continue independent Phase 09 recovery-format
  review. External cache stays disabled; do not alter the stable serial
  configuration.
- **Phase 6 dependency:** SD/MMC remains `BLOCKED`; legacy source declares
  RESP0–RESP3 but does not read long R2 responses, so the exact MT6261
  CID/CSD word order is unverified. Do not guess it.
- **Serial reliability side task:** `txprobe` is built but remains
  `HARDWARE_PENDING`; implementation continues independently.
- **Latest relevant commits:** `667d164` read-only RTC support,
  `fa819c2` persistent readiness reconciliation,
  `bcbedf5` cache feasibility audit, `789a6f5` isolated keypad implementation,
  `ee566a4` MMC response-ordering blocker,
  `2c7420b` bounded transfer frame codec, `ca7794c` LavVM writeback failure
  coverage, `8da628e` read-only GFH auditor. Current uncommitted Phase 07
  work tracks kernel patch `0016-input-add-mt6261-polled-keypad.patch` and
  adds an evdev diagnostic command to the isolated serial init.
- **Preserved hardware baseline:** Linux 3.18.140 ARMv5TEJ/NOMMU, verified
  RAM boot, first userspace, USB EP0 enumeration, EP1 bulk transport, and
  generic gadget serial remain separate from the pending diagnostic image.
- **Pinned legacy submodule:** unchanged.
- **Flash writes:** none.

## Implementation and validation ledger

| ID | Task | State | Evidence / next action |
|---|---|---|---|
| 5.3-a | Interactive bFLT command loop over generic gadget serial | `HARDWARE_VERIFIED` | User received greeting and repeated `help`, `uname`, `meminfo`, `interrupts`, `uptime`, `dmesg`; `/proc/uptime` advanced and IRQ counters progressed. |
| 5.4-a | Host USB IN/OUT payload tracing | `HOST_VALIDATED` | `tools/mt6261/usb_serial_terminal.c` `--trace` logs completed transfers; stdout now handles short writes and `EINTR`. Host GCC build passes `-Wall -Wextra -Werror`; this does not account for duplicate IN completions. |
| 5.4-b | Locate duplicate payload | `HARDWARE_PENDING` | Source audit in `docs/SERIAL_DUPLICATION_AUDIT.md` traces userspace, `g_serial`, UDC request completion and EP1 FIFO. No proven source-only duplicate or safe speculative fix; `txprobe` trace is required. |
| 5.4-c | Test `txprobe` on device and identify layer | `HARDWARE_PENDING` | Boot `mt6261_usb_serial_defconfig` image and capture `--trace`; see pending test `USB-004`. |
| 5.5-a | Audit NOMMU userspace toolchain and bFLT path | `BLOCKED` | Only bare-metal `arm-none-eabi-*` tools are installed; no Linux target compiler, elf2flt or NOMMU libc is available. DNS prevents fetching Buildroot/source archives in this host environment. Preserve the current assembly init; revisit when a source mirror or compatible toolchain is available. |
| 5.5-b | Build minimal BusyBox bFLT shell and resolve initial console | `BLOCKED` | A real shell needs the unavailable NOMMU userspace toolchain. The console warning is explained in `docs/USB_CONSOLE_ROADMAP.md`: initramfs lacks an early console node and generic gadget TTY is not a printk console. The userspace command loop still works. |
| 5.6-a | Binary-safe host/device file transfer | `HOST_VALIDATED` | `docs/USB_TRANSFER_PROTOCOL.md` specifies bounded CRC32 frames and idempotent sequence handling. Stdlib codec/tests are in `tools/mt6261/lavos_xfer_protocol.py`; device receiver/file writer remains `TODO`, dependent on raw tty and userspace/toolchain work. |
| 6-a | MSDC/MMC SD driver and read-only card validation | `BLOCKED` | Source audit in `docs/MSDC_AUDIT.md` verified register addresses, command sequence and polling bits, but the legacy source never establishes R2 response word ordering. Search of the pinned legacy tree found no other references. Driver implementation is deferred until an exact MT6261 source or hardware-readback method is available. No card writes or formatting. |
| 6-b | SD rootfs and controlled write configuration | `TODO` | Depends on read-only card and block integrity evidence. |
| 7-a | LCD/framebuffer and supporting drivers | `TODO` | LCD investigation remains intentionally separate and unresolved. Stable serial config still disables LCD. |
| 7-b | Polled MT6261 keypad and Linux evdev | `HOST_VALIDATED` | Tracked patch 0016, isolated serial+keypad config, ARM audit, and `keys` evdev reader are implemented. Image is 1,002,912 bytes; physical key events remain `HARDWARE_PENDING` in `INPUT-001`. |
| 7-c | Read-only MT6261 RTC class driver | `HOST_VALIDATED` | Patch 0017 and isolated serial+RTC config build and pass ARM audit; no RTC writes and HCTOSYS/SYSTOHC disabled. Physical register validity and progression remain `HARDWARE_PENDING` in `RTC-001`. |
| 8-a | Memory profiling/reduced config | `HOST_VALIDATED` | `docs/MEMORY_PROFILE.md` records a matched serial-control/SLOB candidate build. Candidate Image is 8,320 B smaller and BSS 8,288 B smaller; actual runtime memory, allocator behavior and serial reliability remain `HARDWARE_PENDING` in `MEM-002`. |
| 8-b | LavVM file-backed buffer library | `HOST_VALIDATED` | `userspace/lavvm/` implements explicit offset reads/writes, fixed clean-first LRU cache, dirty writeback and explicit sync. Tests check eviction, partial blocks, sync, bounds and dirty-data retention after writeback failure; `make -C userspace/lavvm check` and ASan/UBSan pass with leak detection disabled because LeakSanitizer is unsupported here. No device integration or hardware claim. |
| 8-c | External AHB cache feasibility | `BLOCKED` | Read-only audit in `docs/CACHE_FEASIBILITY.md` found no Linux-safe maintenance path or verified controller completion/coherency contract. Keep cache disabled; do not test raw controller writes. |
| 9-a | Flash layout, persistent image and recovery tooling | `HOST_VALIDATED` | Source-based readiness/update proposal is in `docs/PERSISTENT_BOOT_READINESS.md` and `docs/UPDATE_AND_RECOVERY.md`. Read-only `gfh_audit.py` now bounds GFH header, payload, entry word and 32-bit loaded range; seven synthetic tests pass. It is not a full layout validator. Current raw Image lacks GFH/cold RAM setup; no installer/write backend exists. |
| 9-b | Cold persistent boot and rollback | `BLOCKED` | No Linux boot stage, handset-specific verified backup, proven recovery test or separate persistent-write authorization. |

## Current build record

- Config: `configs/mt6261_usb_serial_defconfig`.
- Output: `build/out/mt6261-usb-serial/`.
- Toolchain: `arm-none-eabi-gcc (Arch Repository) 16.2.0`; GNU assembler
  2.47.20260726.
- `Image`: 977,504 bytes; SHA-256
  `d2634e70d839f90691a480fa0d69893303060d0c4500a4c39a21ba39d5e7803a`.
- bFLT `/init`: 1,836 bytes; SHA-256
  `a75f633d9b4f4c74bf25610df830a7b7e0406639ae95f6b247c2f06dbb798da7`.
- Kernel ELF: text 901,788; data 72,492; BSS 48,336 bytes.
- Kernel linked RAM span: 1,025,840 bytes; runtime `MemTotal` measured on
  device: 3,016 KiB. These values describe separate image and runtime views.
- Host `make build` and `tools/mt6261/audit.py` passed. Build emitted old
  Linux 3.18/GCC 16 warnings, including RWX `vmlinux` LOAD segment; no new
  warning was assessed as a hardware result.
- The new `txprobe` image has not been booted on hardware.
- Isolated keypad config `configs/mt6261_usb_serial_kpd_defconfig` builds a
  1,002,912-byte raw Image (SHA-256
  `407f6bc4b3f38590e27025e19604b4c8302e0e0bf6b05e2187dd79d928a8eb8f`),
  with ELF text/data/BSS 924,684/73,668/48,376 bytes. The embedded bFLT
  `/init` is 2,444 bytes (SHA-256
  `0a001fc508d2c0d47e1a74234da86d6ee6fa1439058c0fc11c87b75db80d3bc5`).
  The project ARMv5TE/CP15 audit passed. These are host results only; no
  keypad event has been seen on hardware.
- Isolated RTC config `configs/mt6261_usb_serial_rtc_defconfig` builds a
  994,112-byte raw Image (SHA-256
  `92937e7907683a385972eec7036c8e24fd136eeebf0c8c74d5f0649d201eca49`),
  with ELF text/data/BSS 913,524/73,100/48,436 bytes. The embedded bFLT
  `/init` is 2,512 bytes (SHA-256
  `ff134aa2337234c5a12cf1729410f98893e61bb9450fa766c7f392ee30c10f1f`).
  Host build and ARM audit passed. RTC behavior is unverified on hardware.
- Matched serial control `build/out/mt6261-usb-control/` embeds the same
  current `/init` as the isolated candidate. Its Image is 977,504 bytes,
  SHA-256 `1a09908418eebb70e5d0324edf1662a6a052d9b4a06633798c125543f6bb77af`;
  ELF text/data/BSS 901,788/72,836/48,336 bytes. Isolated
  `configs/mt6261_usb_serial_small_defconfig` output is 969,184 bytes,
  SHA-256 `498ff93ee294aeb181ff0be52cecddba8e9642e39e51b0eb3e60f91f19d13f64`;
  ELF text/data/BSS 890,184/72,556/40,048 bytes. Both images passed the
  project ARM audit. The candidate has SLOB and an 8 KiB printk buffer; no
  runtime or hardware result is claimed.

## Verified hardware baseline

- Device: Lava A3, MT6261, battery-installed RAM development.
- EP0 enumeration and EP1 bidirectional bulk transfer verified in prior
  sessions; generic gadget serial enumerated as `0525:a4a6`.
- Read-only host sysfs check at `2026-12-24T09:42:42Z` found Linux Gadget
  Serial `0525:a4a6` at full speed/configuration 1. Host libusb initialization
  was unavailable and no TTY node existed, so no live shell query was made.
- Interactive userspace commands returned actual Linux `/proc` and kernel log
  data. Measured `MemFree=1876 KiB`, `MemAvailable=1724 KiB`, `Slab=1020 KiB`,
  and `KernelStack=104 KiB` in one session.
- Duplicate text is confirmed in saved host output. Host traces show repeated
  payloads in separate completed bulk IN transfers; source layer remains
  unresolved.
- No shell history; arrow keys are passed as literal escape bytes.

## Current actionable work

Keep USB-004, INPUT-001, RTC-001 and MEM-002 pending. MMC is blocked by
unverified R2 word ordering; do not implement speculative response parsing. BusyBox and the
device transfer receiver are blocked by the missing NOMMU toolchain / raw TTY
support. External cache enablement is blocked; see `docs/CACHE_FEASIBILITY.md`.
Continue Phase 09 read-only image/recovery review. There is no verified Linux
cold-boot stage, installer or flash-write operation.
