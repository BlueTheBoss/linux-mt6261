# Boot sequence and LavEmu entry contracts

## Historical stock chain (source analysis)

The pinned `docs/STOCK_RE.md` reports this Lava A3 chain from firmware
disassembly: BootROM at its reported high alias parses stock SF/BRLYT headers,
verifies and copies BL1 to SYSRAM, BL1 transfers to EXT bootloader in NOR XIP,
EXT validates a primary MAUI GFH and branches to the MAUI entry. MAUI then
sets up low vectors, per-mode stacks and RAM state. This is
`FIRMWARE_CONFIRMED` source-analysis evidence for the pinned variant, not a
new execution observation. The stock image is not copied into LavEmu.

## Verified Linux RAM path

The Linux path is separate: host BootROM communication uploads a volatile
SYSRAM stage and an integrity-checked package. The stage validates the
package, copies the raw kernel Image to its link/entry address, verifies the
destination, then branches with the established ARM boot argument/ATAG
contract. Historical hardware logs verified SYSRAM stage, PSRAM staging,
raw entry and the instrumented `start_kernel()` boundary. Later Linux userland
and gadget observations are recorded in their own sessions.

The newest remote attempt enumerated as `0e8d:0003` but did not answer the
BootROM protocol handshake. No current HW ID was returned. It must not be
treated as a successful loader run.

## Emulator paths

- **Direct Image:** begin at the audited raw entry with the recorded register
  and ATAG setup. This skips BootROM, stage and PSRAM transfer; tests must say
  `direct-image`.
- **SYSRAM loader:** map SYSRAM and PSRAM, load the existing package and stage,
  execute actual stage instructions, and capture its status/trace. This tests
  the loader behavior but not BootROM's USB transport.
- **Virtual NOR:** later model stock/virtual boot headers and custom boot stage
  only on a disposable virtual NOR file. A raw Linux Image is not assumed to
  be NOR-bootable.

## Evidence references

`docs/BOOT_ARCHITECTURE.md`, `docs/HARDWARE_BRINGUP_LOG.md`,
`docs/CPU_COMPATIBILITY.md`, pinned legacy `firmware/boot/start.S`,
`ram.ld`, `flash.ld`, and `docs/STOCK_RE.md` at submodule commit
`630d5e3652751ba615e855f7d25c2177e86890c7`.
