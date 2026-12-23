# Persistent Linux installation readiness

## Decision

**Not ready for persistent installation. No flash write has been performed.**
The owner is willing to replace BareOS for development, but that is not
approval to write flash. A separate explicit approval is required after a
recovery image and exact write plan are reviewed.

## Verified evidence

- The pinned legacy BareOS source documents a normal flash image wrapped in
  an unsigned MAUI GFH header. `firmware/boot/mk_gfh.py` copies and validates
  the `0x5b0`-byte header at NOR offset `0x00a000`; its FILE_INFO load base
  is `0x1000a000`, and the firmware entry is linked at `0x1000a5b0`.
- The documented writable custom image slot is NOR
  `0x00a000..0x1fc000`, a maximum of `0x1f2000` (2,039,808) bytes. The
  settings pool begins at `0x1fc000`; the region above it is protected or
  contains device data. Do not use any broader reported linker range as
  permission to write.
- The current Linux artifact is a raw, 816,288-byte `Image`, linked for a
  RAM boot at `0x00008000`, with low vectors, ATAGs and reserved RAM trace.
  It is smaller than the nominal BareOS image slot, but it has no GFH
  container, does not use the BareOS flash entry address, and its machine
  boot contract assumes initialized/remapped PSRAM and a SYSRAM loader.
  Size fit alone does not make it flashable or bootable from NOR.
- The documented BareOS startup performs early CPU/cache setup, SRAM data
  and BSS initialization, power/RTC handling, and later remaps PSRAM. The
  Linux image/stage does not yet provide a validated persistent startup
  path compatible with the stock BL1/GFH contract. A Linux-specific
  first-stage or a deliberately designed GFH/XIP layout would be required;
  the exact choice is unresolved.
- The legacy tools document RAM boot through BootROM (`lava_flasher.py`
  option 2) and persistent flash/restore commands. The project has not
  independently verified the currently installed image backup, restore
  reliability, or recovery from a failed Linux image. The owner reports
  BareOS can be reflashed; this is not yet an exercised recovery guarantee.

## Current battery-powered baseline

On 2026-12-24, while the owner reported BareOS up with the battery installed,
read-only `lava_dbg.py ver` returned:

```text
VER proto=2 fw=lava-a3 hash=630d5e3 built=2026-12-23 caps=MEM,REG,SYS,LOG,SD,I2C,FM,BT,AUD,IO
```

Read-only `lava_dbg.py diag` returned `CSTG=9 RUN=15 SCH=1 TICK=50`,
`BAT=4064mV CHG=1`, `BBPU=000C`, `USB FADDR=3E CFG=1`, and nonzero USB TX/RX
counters. This is an observed healthy BareOS/USB baseline with charger
present. It does not establish the state of battery-powered BootROM or
Linux.

The owner subsequently reports successful entry to battery-installed
BootROM using the documented key/USB procedure. After the verified probe was
prepared and jumped, the owner observed its keypad LED on and no reboot
after more than 30 seconds, then confirmed it remained on after a further
approximately 20 seconds. This establishes a battery-installed standalone
indication of about 50 seconds minimum, with the host jump process exited.
The duration is approximate, not instrumented. It is not a long-duration
stability result or proof of Linux execution.

## Requirements before a write can be considered

1. Keep an independently verified, full-size stock/BareOS recovery image
   outside this repository, with hash and provenance. Confirm the exact
   available BROM recovery path using only documented commands.
2. Verify the actual board’s NOR identity, erase geometry, slot boundaries,
   lock behavior and current image metadata without writes.
3. Produce a Linux boot artifact whose address, GFH/container, entry ABI,
   memory initialization, exception vectors and cache/watchdog/power state
   are explicitly designed for the selected persistent path.
4. Validate the artifact in battery-installed RAM/BootROM mode first,
   including observable kernel entry and recovery behavior.
5. Present the owner with the exact target range, byte count, image hash,
   erase/program steps, expected reset behavior and verified recovery
   procedure. Obtain explicit approval before any persistent operation.

## Unresolved risks

- Whether the battery-installed probe remains stable substantially longer
  than approximately 50 seconds; current evidence is owner-observed LED
  state and no visible reboot over that interval.
- Whether MT6261 can execute this raw NOMMU Image from NOR or must copy it
  to PSRAM after PSRAM/EMI initialization.
- How stock BL1 selects and validates the GFH entry, and whether an unsigned
  project GFH is accepted on the actual unit.
- Whether the current kernel’s 816,288-byte raw size includes all required
  runtime initialization and whether the 2 MiB nominal slot leaves room for
  a loader/container and future configuration.
- Whether a verified BareOS recovery dump exists and whether BROM recovery
  can restore a failed image without relying on the running firmware.

No persistent boot attempt is authorized by this readiness assessment.
