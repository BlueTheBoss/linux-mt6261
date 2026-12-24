# Autonomous development progress

Updated: 2026-12-24

## Current state

- **Current phase:** 6, SD/MMC infrastructure after host-only LavVM work.
- **Current task:** locate exact MT6261 R2/CID/CSD response word ordering
  needed before implementing Linux MMC card identification.
- **State:** `BLOCKED`; legacy source declares RESP0–RESP3 but does not read
  the long response words. No Linux MSDC driver or device test exists. Do not
  guess the order or enable SD in the known-working USB config.
- **Serial reliability side task:** `txprobe` is built but remains
  `HARDWARE_PENDING`; implementation continues independently.
- **Latest relevant commits:** `ee566a4` MMC response-ordering blocker,
  `2c7420b` bounded transfer frame codec, `ca7794c` LavVM writeback failure
  coverage, `8da628e` read-only GFH auditor.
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
| 5.4-b | Locate duplicate payload | `IN_PROGRESS` | Separate duplicate IN completions observed. Static `help` is clean; `/proc/version` chunks duplicate. Added `txprobe` diagnostic that performs one 112-byte write with distinguishable 64-byte A and 48-byte B sections. |
| 5.4-c | Test `txprobe` on device and identify layer | `HARDWARE_PENDING` | Boot `mt6261_usb_serial_defconfig` image and capture `--trace`; see pending test `USB-004`. |
| 5.5-a | Audit NOMMU userspace toolchain and bFLT path | `BLOCKED` | Only bare-metal `arm-none-eabi-*` tools are installed; no Linux target compiler, elf2flt or NOMMU libc is available. DNS prevents fetching Buildroot/source archives in this host environment. Preserve the current assembly init; revisit when a source mirror or compatible toolchain is available. |
| 5.5-b | Build minimal BusyBox bFLT shell and resolve initial console | `TODO` | Depends on toolchain audit. Do not replace diagnostic init until host and hardware evidence exists. |
| 5.6-a | Binary-safe host/device file transfer | `HOST_VALIDATED` | `docs/USB_TRANSFER_PROTOCOL.md` specifies bounded CRC32 frames and idempotent sequence handling. Stdlib codec/tests are in `tools/mt6261/lavos_xfer_protocol.py`; device receiver/file writer remains `TODO`, dependent on raw tty and userspace/toolchain work. |
| 6-a | MSDC/MMC SD driver and read-only card validation | `BLOCKED` | Source audit in `docs/MSDC_AUDIT.md` verified register addresses, command sequence and polling bits, but the legacy source never establishes R2 response word ordering. Search of the pinned legacy tree found no other references. Driver implementation is deferred until an exact MT6261 source or hardware-readback method is available. No card writes or formatting. |
| 6-b | SD rootfs and controlled write configuration | `TODO` | Depends on read-only card and block integrity evidence. |
| 7-a | LCD/framebuffer, keypad and supporting drivers | `IN_PROGRESS` | Keypad/indicator source dependency audit in `docs/PHASE07_INPUT_AUDIT.md`. No new Linux driver or physical test; isolate key pinmux before implementation. LCD remains disabled in stable config. |
| 8-a | Memory profiling/reduced config | `TODO` | Current measured baseline is recorded below. |
| 8-b | LavVM file-backed buffer library | `HOST_VALIDATED` | `userspace/lavvm/` implements explicit offset reads/writes, fixed clean-first LRU cache, dirty writeback and explicit sync. Tests check eviction, partial blocks, sync, bounds and dirty-data retention after writeback failure; `make -C userspace/lavvm check` and ASan/UBSan pass with leak detection disabled because LeakSanitizer is unsupported here. No device integration or hardware claim. |
| 8-c | Cache/XIP/boot-time investigations | `TODO` | Require documented evidence; cache-disabled configuration remains the baseline. |
| 9-a | Flash layout, persistent image and recovery tooling | `HOST_VALIDATED` | Source-based readiness/update proposal is in `docs/PERSISTENT_BOOT_READINESS.md` and `docs/UPDATE_AND_RECOVERY.md`. Read-only `gfh_audit.py` passes synthetic tests but is not a layout validator. Current raw Image lacks GFH/cold RAM setup; no installer/write backend exists. |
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

Keep USB-004 pending. MMC is blocked by unverified R2 word ordering; do not
implement speculative response parsing. BusyBox and the device transfer
receiver are blocked by the missing NOMMU toolchain / raw TTY support. Continue
with source-auditable, isolated Phase 07 work and host-only Phase 08 profiling.
Phase 09 readiness is in `docs/PERSISTENT_BOOT_READINESS.md`; no boot stage,
installer or write operation is ready.
