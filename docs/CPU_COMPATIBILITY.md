# ARM7EJ-S compatibility on Linux 3.18.140

Linux paths and lines below refer to commit
`6b1ae527b1fdee86e81da0cb26ced75731c6c0fa`. The ARM7TDMI NOMMU path is
a starting point for a dedicated CPU and machine port. ARM's core
identification note explicitly lists ARM7EJ-S without core CP15. The legacy
MPU report covers the SoC's external bus controllers and does not establish
the behavior of every instruction on a board. See
[Arm Application Note 99, section 2](https://documentation-service.arm.com/static/5ed1094dca06a95ce53f8a9d?token=#page=6),
[ARM7EJ-S instruction set](https://support.arm.com/documentation/ddi0214/b/introduction/arm7ej-s-processor-instruction-set-summary)
and [hardware evidence](HARDWARE_EVIDENCE.md).

| Area | Linux 3.18.140 reference behavior | Required MT6261 work |
|---|---|---|
| CPU model | `arch/arm/mm/Kconfig:8–19` selects v4T, late data abort, legacy prefetch abort and v4 cache, without CPU_CP15. `arch/arm/mm/proc-arm7tdmi.S:24–62,81–107` provides no-op init/cache-area/switch-mm hooks, reset branch and masked proc_info entries, including AT91. | Add a narrow ARM7EJ-S configuration and proc_info entry. Choose a documented software ID when CP15 is absent. Keep CPU_CP15, CPU_CP15_MPU and ARM_MPU disabled initially. Separate CPU identity and machine identity. |
| CPU ID dispatch | `arch/arm/kernel/head-nommu.S:45–85,131–160` starts ARM/SVC with IRQ/FIQ disabled. It uses CONFIG_PROCESSOR_ID without CP15. `arch/arm/kernel/setup.c:226–265` decodes the ID and can read CP15 MMFR0 for revised-format IDs even in the reference ELF. The configured AT91 ID 0x14000040 takes an earlier branch. | Ensure software identity cannot enter an extended CP15 probe. Audit `cputype.h:84–140`, setup/cache identification and barrier helpers under the final configuration. Make the architecture explicit on the no-CP15 path if required. |
| Instruction set | `arch/arm/Makefile:65–76,129–130` sets v4T and soft-float flags for ARM7TDMI. The reference kernel ELF reports v4T and soft-float EABI. The wrapper declares ARMv7-A at `arch/arm/boot/compressed/head.S:14` for shared CPU routines and advertises v7 and VFPv2 in ELF attributes. | Start with an ARM-state, soft-float Image. v4T is an instruction subset of v5TEJ. An explicit v5TE build would need a CPU_32v5 selection (or comparable configuration), correct HWCAP/ELF naming and full disassembly review. No Thumb-2, VFP, exclusive instructions or v6/v7 barriers on executed paths. ELF flags alone cannot prove this. |
| Decompressor | `head.S:789–803,820–962` selects cache methods by ID. AT91 has no exact entry and reaches the no-op catch-all. The shared wrapper retains CP15 cache/MPU/MMU routines. A synthetic ID that matches the revised mask at 947 can invoke v7 handlers. | Prefer raw Image initially. For zImage, explicitly select audited no-CP15 cache paths and check relocation, load address, wrapper ISA and optional debug stubs. Audit the entry path and call graph rather than counting opcodes alone. |
| Cache and barriers | `arch/arm/mm/cache-v4.S` supplies return-only maintenance for cacheless v4. `arch/arm/include/asm/barrier.h:16–55` contains CP15 barrier variants gated by architecture/config. `arch/arm/include/asm/cp15.h:101–115` supplies no-CP15 control stubs. | Keep external cache disabled for first execution. Validate write posting, executable copy visibility and later DMA ownership before choosing SoC cache hooks. Never substitute CP15 operations for AHB cache or MPU programming. |
| Exceptions | `arch/arm/mm/abort-lv4t.S`, `pabort-legacy.S` and `arch/arm/kernel/entry-armv.S` provide ARM7TDMI fault and IRQ flows. `arch/arm/kernel/traps.c:864–900` copies vectors plus stubs at a page offset and flushes the copy. `arch/arm/mm/nommu.c:280–322` reserves the first vectors page. | Compare ARM7EJ-S abort writeback and LR semantics including Thumb faults. Reserve both vector and stub pages with a zero-based RAM map. Verify low vector scoping, software traps, IRQ return and any fault-reporting path before enabling interrupts. |
| Machine and linker | `arch/arm/mach-at91/Kconfig:68–76` ties AT91X40 to NOMMU and ARM7TDMI. `board-eb01.c:35–52` sets AT91 IRQ/time hooks, and `at91x40_time.c:45–109` uses an Atmel timer. `arch/arm/kernel/vmlinux.lds.S` and `arch/arm/include/asm/memory.h:94–110` couple physical RAM, text offset, vector sections and entry. | Provide a MediaTek-specific machine descriptor, CIRQ and GPT hooks, boot parameters and reserved regions. Set raw link/load address together. A compressed build must decompress to that same address. AT91 MMIO, clock, reset and machine ID have no MT6261 role. |
| NOMMU userspace | `mm/nommu.c`, `Documentation/nommu-mmap.txt:12–100` and `fs/binfmt_flat.c` describe direct/copy mappings and flat loading. A selected BFLT loader is not a usable init by itself. | First confirm allocator headroom and a small contiguous init image, then select a NOMMU userspace toolchain. Record flat relocations, stacks and process memory separately. |

The reference build proves host compilation only. The immediate source work
for an MT6261 build is a CPU table entry and no-CP15 selection, then a machine
descriptor, low-vector reservations, raw Image link layout and a diagnostic
handoff. Clock events and IRQ enable follow those checks. The current patch
series described here was the Phase 1 build series. Phase 2 implements the
CPU and machine changes in [MT6261 bring-up](MT6261_BRINGUP.md).
