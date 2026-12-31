# ARM7EJ-S compatibility on Linux 3.18.140

Linux references below refer to pinned upstream commit
`6b1ae527b1fdee86e81da0cb26ced75731c6c0fa`; project kernel changes are
maintained in the ordered patch series. ARM identifies ARM7EJ-S as a core
without CP15. The MT6261 SoC has separate external AHB cache and MPU blocks;
they do not provide a conventional MMU. See
[Arm Application Note 99, section 2](https://documentation-service.arm.com/static/5ed1094dca06a95ce53f8a9d?token=#page=6),
[ARM7EJ-S instruction set](https://support.arm.com/documentation/ddi0214/b/introduction/arm7ej-s-processor-instruction-set-summary),
[hardware evidence](HARDWARE_EVIDENCE.md), and
[MT6261 bring-up](MT6261_BRINGUP.md).

## Implemented port and remaining evidence

| Area | Current implementation | Remaining verification |
|---|---|---|
| CPU model and ID dispatch | Patch 0004 adds an ARM7EJ-S NOMMU processor record using the ARM7TDMI v4T exception/cache hooks, with core CP15 features disabled. The MT6261 path uses a project-local software processor ID and avoids the generic extended-ID CP15 probe. CPU and machine identities are separate. | The software ID is a dispatch token, not a measured silicon ID. Static source and ELF checks do not prove every CPU exception or ID-dependent path on ARM7EJ-S silicon. |
| Machine and memory layout | Patch 0005 adds the MT6261 machine descriptor, raw Image layout, boot parameters, low-memory reservation and CIRQ/GPT integration. `configs/mt6261_minimal_defconfig` selects the ARMv5TE, ARM-state, soft-float NOMMU path. The 56-patch series is prepared from the pinned source by `make prepare-kernel`. | The provisional 4 MiB usable-RAM map and legacy SYSRAM range still need complete independent physical characterization. Loader-provided remap/cache state is an explicit contract and must match each boot method. |
| Instruction set | Kernel and native C bFLT code target ARMv5TE, ARM state, soft-float. The linked-code checker audits exact ELF/bFLT pairs and excludes mapped literal/data ranges. Hidden EHABI personality stubs now prevent the unused generic libgcc unwinder from entering C-only LavShell and BusyBox artifacts. Current RAM and PIC/GOTPIC LavShell, standard BusyBox, PIC/GOTPIC BusyBox, and HWA native payloads pass the fail-closed audit with zero unsupported findings. | Static scans do not prove every runtime path or exception behavior. The C-only contract does not validate C++ exception unwinding. ARM7EJ-S exception and banked-register behavior is not established by the ARM926-based LavEmu backend. |
| Decompressor | The MT6261 boot path builds and enters a raw `Image`; it does not rely on the upstream compressed ARM wrapper. The AT91X40 `zImage` remains a host reference artifact only. | Do not infer MT6261 zImage compatibility from the reference build. A compressed target path would need a separate no-CP15 wrapper and load/relocation audit. |
| Cache and barriers | Core CP15 cache/MMU operations stay disabled. The first uncached Linux path uses compiler barriers. Patch 0047 adds optional SoC AHB cache/MPU support, and a later F-next physical candidate records cold boot with AHB cache enabled. | OPT-02 remains open for matched cache performance, DMA coherency, invalidation/write-posting behavior and full peripheral interaction. The static MPU is not per-process isolation. |
| Exceptions and interrupts | Linux uses the upstream ARM7TDMI-style late data-abort and legacy prefetch-abort paths, copied vector/stub pages, and MT6261 CIRQ/GPT integration. Physical kernel operation has been recorded for identified configurations. | ARM7EJ-S abort writeback/LR details, Thumb fault cases, undefined/SWI return, unusual IRQ nesting and exhaustive error paths remain unproven. Ordinary boot does not close these exception cases. |
| NOMMU userspace | Linux `mm/nommu.c` and `fs/binfmt_flat.c` support the native bFLT path. Rebuilt LavShell and BusyBox pairs pass exact emitted-code checks; actual Linux guest tests pass direct applets, PTY use, and Hush commands. An isolated GOTPIC BusyBox passed two `echo | grep` pipelines with all six BusyBox executions sharing one NOR text mapping and 32 KiB private mappings. | The earlier RAM-copy `SIGSEGV` was `-ENOMEM` while loading a second 256 KiB BusyBox from an initramfs that already embedded BusyBox. Keeping BusyBox on SD ROMFS removed that specific failure; a three-instance RAM-copy pipeline still exceeds contiguous NOMMU memory. The GOTPIC pipeline is an isolated virtual-NOR experiment, not product-rootfs integration or physical acceptance. Full applet coverage, allocator headroom, exec stack overhead, and long-duration physical stability remain open. |

The fresh-series host checkpoint in
[`kernel-patch-isa-audit-e1e7570.json`](evidence/product/kernel-patch-isa-audit-e1e7570.json)
reapplied all 56 patches to a fresh export and produced a deterministic Image
byte-identical to the current GUI development artifact. The linked ELF reports
ARMv5TE, ARM state and Thumb-1; the project audit and reviewed later-ISA scan
passed. This strengthens the reproducible-build and emitted-code evidence but
does not close the exception-fidelity or physical acceptance items above.

The native userspace ISA resolution is tracked in
[`pe02-native-bflt-isa-resolution.json`](evidence/product/pe02-native-bflt-isa-resolution.json).
Five strict checker fixtures pass. The exact ELF-to-bFLT audits report zero
unsupported findings for RAM and PIC/GOTPIC LavShell, standard and PIC/GOTPIC
BusyBox, and all HWA C payloads. uClibc-ng documents the three ARM EHABI
personality routines as unused dummy stubs; project-local hidden stubs satisfy
those references before libc so the generic libgcc unwinder is not linked.
This resolves the earlier 46-instruction finding for the supported C-only
builds. Runtime shell behavior remains a separate acceptance concern: Hush
single-child commands and redirection pass in the minimal-recovery guest
profile. A three-process RAM-copy pipeline exceeds available contiguous NOMMU
RAM; an isolated GOTPIC BusyBox guest passed two `echo | grep` pipelines, but
the product rootfs and physical XIP paths are not accepted.

## Audit boundaries

The upstream ARM7TDMI implementation is a starting point, not evidence that
all ARM7EJ-S behavior is identical. `arch/arm/mm/proc-arm7tdmi.S` supplies
cacheless hooks; `arch/arm/kernel/head-nommu.S` provides the no-CP15 startup
path. The MT6261 patches select these paths without enabling `CPU_CP15`,
`CPU_CP15_MPU`, or `ARM_MPU`. Do not treat the external AHB controller as a
CP15 cache or a conventional memory-management unit.

For target builds, the relevant static check is:

```fish
make mt6261-audit JOBS=4
```

The audit records ELF sections, entry and memory bounds, disassembly, and
instruction/CP15 findings for the built Image. Record the exact config, source
revision, patch series, compiler, artifact hash and audit output with each
candidate. Host compilation, ELF inspection and LavEmu execution do not
substitute for physical exception, timing, cache-coherency or full-RAM tests.

## Compatibility conclusion

Linux 3.18.140 has an implemented ARM7EJ-S/MT6261 port and a demonstrated
physical boot/userspace foundation for identified profiles. It is not yet
accurate to describe the CPU/machine port itself as future work. Phase 02
remains incomplete because the full exception-path audit, all-profile linked
code review, complete RAM characterization, and relevant long-duration
physical acceptance are still open. The old NOMMU kernel also provides no
conventional process memory protection and should not be represented as a
modern secure general-purpose Linux system.
