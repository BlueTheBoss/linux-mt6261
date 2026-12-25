# NOR execute-in-place feasibility

## Result

MT6261 NOR is reported as memory-mapped at `0x10000000`, so instruction
fetch from NOR is physically plausible. Linux's current raw Image is not
configured for XIP. A first host build with `CONFIG_XIP_KERNEL=y` and
`CONFIG_XIP_PHYS_ADDR=0x1000A000` failed the platform linker assertions that
require the RAM Image entry/text at `0x00008000`. This proves the existing
linker contract rejects the XIP configuration; it does not prove that a
separately designed XIP kernel is impossible.

No NOR was read or written. No XIP kernel or application has run on hardware.

## Evidence

| Finding | Source | Limit |
|---|---|---|
| The legacy research identifies a 4 MiB NOR with XIP base `0x10000000`. | Pinned `references/re-mt6261/docs/STOCK_RE.md` §2 and `docs/HARDWARE_NOTES.md`; readiness summary in `docs/PERSISTENT_BOOT_READINESS.md`. | The installed chip, mapping and current contents have not been re-read from this handset during the XIP review. |
| The legacy flash linker places `.text` in NOR and copies `.data` to SRAM; `.psram_text` is copied into PSRAM for periods when NOR is busy. | Pinned `references/re-mt6261/firmware/boot/flash.ld:6-53`. | BareOS layout and startup are not Linux boot support. NOR writes are excluded here. |
| Linux ARM 3.18.140 has a kernel `CONFIG_XIP_KERNEL` option and produces `xipImage`; it links text to `CONFIG_XIP_PHYS_ADDR` and retains writable sections in RAM. | `build/prepared/linux-3.18.140/arch/arm/Kconfig:2014-2042`, `arch/arm/kernel/vmlinux.lds.S:84,218-237`, `arch/arm/boot/Makefile:28-45`. | This generic configuration does not supply an MT6261 cold-boot stage, safe flash slot, or the correct current linker contract. |
| The current MT6261 patch series asserts the raw Image entry and text remain at the RAM address. | `patches/0005-arm-add-mt6261-raw-image-bring-up-platform.patch:157-158`. | The assertion is appropriate to the verified RAM workflow. Removing it for XIP would require a separate linker and boot-entry audit. |
| With XIP enabled at `0x1000A000`, Kbuild reached final linking and failed both `MT6261 raw Image entry moved` and `MT6261 raw Image text moved`. | Host attempt in `build/out/mt6261-xip-probe/`, Linux 3.18.140, `arm-none-eabi-gcc` 16.2.0. | Host link failure only; no artifact passed audit and no physical experiment occurred. |
| Generic NOMMU `binfmt_flat` maps non-RAM/non-gzip FLAT text from its file with `vm_mmap`, while allocating data, BSS and stack separately in RAM. | `build/prepared/linux-3.18.140/fs/binfmt_flat.c:542-590`. | The comment says “ROM mapping … (we hope)”; the actual backing file must provide a direct mapping for XIP. |
| NOMMU `do_mmap_private()` uses a direct file mapping only when the backing device advertises `BDI_CAP_MAP_DIRECT` and its `mmap` succeeds; otherwise it allocates pages and copies file bytes. | `build/prepared/linux-3.18.140/mm/nommu.c:1147-1239`. | Current SD block/filesystem and NOR file mappings are not implemented or validated. |
| Linux ext2's `EXT2_FS_XIP` option depends on `MMU`; the kernel's `FS_XIP` selection follows it. | `build/prepared/linux-3.18.140/fs/ext2/Kconfig` and `fs/Kconfig:17-21`. | This rules out that standard ext2 XIP route on the current NOMMU config, not every possible direct-mapped file backend. |

## Kernel XIP implications

A Linux XIP kernel would need to be linked to a verified NOR execution
address, have its writable sections copied to the verified PSRAM/SYSRAM
layout, and enter with the same ARM7EJ-S mode, vectors, memory remap and
boot-argument contract as the current kernel. The existing linker contract
and raw RAM boot stage do not do this. The generic option's default physical
address (`0x00080000`) is a PSRAM address and must not be used as a NOR
address. The reported firmware slot is currently occupied and its exact
handset contents and write boundary are not verified. No image should be
packaged or installed from the probe config.

The attempted XIP build has no valid `xipImage` deliverable because final
linking failed. The working RAM Image and its boot configuration remain
unchanged.

## Application XIP implications

LavEmu can now map an exact-size host NOR snapshot into its read-only guest
XIP window and execute actual ARM code there. This validates the emulator's
static memory mapping only; it does not provide a Linux file backend or change
the following target-kernel limitation.

The bFLT loader has a path that asks the file-backed mapping to provide text
directly and separately allocates mutable data/BSS/stack. That path is not
automatically XIP: NOMMU falls back to a private RAM copy if the backing
device cannot offer direct mapping. The available ext2 XIP support is MMU
only in this kernel. SD-backed application files therefore remain ordinary
RAM-loaded executables unless LavOS later supplies and validates a
memory-mapped NOR file backend and a suitable relocation-free bFLT format.

The legacy NOR `0x10000000` window and BareOS linker demonstrate hardware and
BareOS usage, not that Linux can map a filesystem file there. The current
project has no Linux NOR MTD mapping, no verified free NOR range and no
persistent application image.

## Decision and next steps

- Keep kernel and application XIP disabled in the working configurations.
- Keep the existing raw RAM loader as the only verified Linux boot route.
- Revisit kernel XIP only after cold-boot PSRAM setup, the NOR map and a
  separate XIP linker/entry design are source-validated and host-audited.
- Revisit application XIP after SD support and memory-mapped NOR file
  semantics are established. Compare direct execution with the current
  bounded-RAM bFLT loading path.
- Any future physical validation requires its own RAM-only test artifact and
  cannot use an unapproved persistent write.

**State:** source audit complete; XIP is not implemented and remains blocked
by linker/boot contract and storage mapping requirements.
