# Persistent boot readiness assessment

Status: **not ready for installation**. This document is a source audit and
readiness report. No flash was read or written during this task, and the
current raw Linux Image is not a flashable firmware image.

## Evidence and provenance

The legacy source is pinned at
`references/re-mt6261` commit
`630d5e3652751ba615e855f7d25c2177e86890c7`. Its notes describe a 4 MiB
Winbond `EF7016` NOR and a stock boot chain. Those reports are tied to Lava A3
variant A and must be revalidated against the actual target before any
installation plan can be treated as safe. Do not copy or commit the legacy
repository's private stock dumps; its README says they contain device-unique
NVRAM and identifiers.

## Reported layout, not an installation authorization

The legacy `docs/HARDWARE_NOTES.md:335–359` and `docs/STOCK_RE.md:47–84` record:

| Flash offset | Reported content | Assessment |
|---|---|---|
| `0x000000–0x00A000` | Boot header, BL1 and EXT bootloader GFH images | Protected boot chain. Do not alter. |
| `0x00A000–0x1FC000` | Existing primary unsigned MAUI GFH image/custom slot | Reported custom firmware slot. A free slot for Linux is not established. |
| `0x1FC000–0x200000` | Legacy settings pool | Existing data; preserve. |
| `0x200000–0x2B5000` | Legacy notes report a PSL-protected NOR range | Do not plan writes; actual protection and ownership are not re-probed. |
| `0x2B5000–0x300000` | FTL/FAT12/NVRAM/calibration and device-specific records | Protected personal/device data. Do not alter. |
| `0x300000–0x400000` | Not consistently characterized in the reviewed summaries | Unknown/protected until a verified full layout is available. |

These boundaries are inherited research, not permission to write. The legacy
README also gives a broad `0x00A000–0x2B5000` writable range; this is not a
Linux allocation map and must not be used as a partition plan.

The legacy repository also records a read-only BareOS status sample from
2026-12-24: firmware `lava-a3`, hash `630d5e3`, capabilities
`MEM,REG,SYS,LOG,SD,I2C,FM,BT,AUD,IO`; its `diag` response reported
`CSTG=9 RUN=15 SCH=1 TICK=50`, battery 4064 mV, charger present, and USB
traffic. This was a healthy BareOS session only. It did not inspect the
current NOR contents or prove restore from a failed replacement image.

## Current Linux package compatibility

The currently verified Phase 5.3 serial Linux raw Image is 977,504 bytes and
is linked for the RAM bring-up address. It has no GFH boot header, does not
initialize PSRAM from a cold reset, and expects the verified SYSRAM handoff to
establish remapping, copy the image and pass ATAGs. The separate Phase 07
keypad Image is 1,002,912 bytes and has the same RAM-only contract. A raw
Image cannot be copied to NOR and expected to boot directly.

The legacy chain demonstrates a vendor GFH route: BL1 loads a signed EXT
bootloader from NOR, then EXT validates and enters a primary MAUI GFH image.
The notes identify the primary image as unsigned and give an entry at
`0x1000A5B0`. That is evidence for the old firmware contract only; it does
not prove the chain will accept a Linux loader or that its RAM/exception ABI
matches Linux. A Linux-capable first stage would need to perform safe early
RAM setup, establish the required vector/cache state, load or relocate the
kernel, provide machine ID/ATAGs and transfer control using the verified
Linux entry contract. Its NOR placement and cold-boot startup have not been
implemented or tested.

The current slot is also shared with existing firmware/settings policy. The
legacy files mention previous custom firmware occupying it and the settings
pool immediately after it. Do not infer available capacity from the nominal
slot end without a read-only backup and an owner-approved replacement plan.

## Recovery and validation gaps

Before any future installation request, all of the following must be true:

1. A read-only full 4 MiB backup from this exact handset is captured and
   independently hash-verified. It must remain private and outside Git.
2. Device identity, NOR JEDEC ID, physical geometry, lock state and all
   protected regions are re-read and recorded.
3. The new boot image format, entry, lengths, checksums and every destination
   range are validated by host tools against measured layout limits.
4. A verified recovery method is demonstrated from a RAM session. The legacy
   flasher's restore path is source evidence, not proof that this handset can
   recover after the proposed boot changes.
5. A cold battery-powered boot test plan, serial recovery route, and explicit
   rollback image are prepared.
6. The owner separately authorizes a persistent write after reviewing the
   concrete image, ranges, backup hash and recovery procedure.

None of these gates authorize this repository to run a flash write now.
No installer or flash-write backend is included. The read-only
`tools/mt6261/gfh_audit.py` can validate basic candidate GFH structure and
address arithmetic, but it is not a flash-layout validator and cannot prove
bootloader acceptance. The next work is a boot-stage design and a layout
validator based on a separately verified handset backup, followed by RAM-only
execution of the same candidate stage before any installation proposal.

## Implementation state

The host-side GFH auditor checks a candidate file's FILE_INFO signature,
declared header and file lengths, payload and entry-word bounds, and 32-bit
load-range arithmetic. Seven synthetic cases pass. `tools/mt6261/flash_layout_audit.py`
adds read-only validation of explicitly supplied NOR geometry, named regions
and file placements. It checks range arithmetic, overlap and containment and
reports input hashes. It refuses path traversal outside the manifest
directory. The `--require-verified-evidence` option rejects regions marked
`reported` or `unknown`.

The v1 JSON manifest supplies `device.capacity_bytes` plus an evidence state
and citation, a `regions` array with explicit offset/length/evidence for each
named range, and optional `placements` with a candidate path, absolute NOR
offset and containing region. The tool reports uncovered bytes instead of
silently assigning them. Do not populate it from the historical table above
and label those ranges verified.

The layout tool does not read the phone, fill unknown regions, infer a safe
slot from legacy notes, authenticate GFH signatures, or establish bootloader
acceptance. Its `installation_ready` output is deliberately always false:
structural consistency of claims is not an installation authorization. No
handset manifest is checked in because the exact device NOR has not been
read and independently verified. The separate `virtual_nor_install.py` tool
applies placements only to disposable regular-file fixtures through a COW
sidecar, requires an empty overlay and erased destination bytes, checks the
manifest digest against the exact payload bytes it will program, and verifies
readback. Its synthetic test also changes the payload between audit and
install-read, confirming rejection before an overlay is created. It has no
USB/device backend and is not a physical write planner.
The SD A/B design proposal in `docs/UPDATE_AND_RECOVERY.md` is
also blocked on an independently validated SD block driver and durable update
semantics.

`tools/mt6261/gfh_scan.py` inventories structurally plausible FILE_INFO
candidates in a regular container using bounded reads and emitting header
metadata only. Its scan of the pinned stock dump found four candidates; one
has an invalid entry offset and remains non-bootable/unknown. This aids layout
review but does not change any readiness gate, authenticate signatures, or
establish bootloader acceptance.

The checked-in `docs/hardware/fixtures/legacy-reported-nor-map.json` is a
machine-readable encoding of the old reported table for structural regression
tests only. It is not a manifest for the current handset. The layout auditor
reports incomplete evidence and refuses `--require-verified-evidence`; zero
unmapped bytes describes table coverage only, not verified physical content.
