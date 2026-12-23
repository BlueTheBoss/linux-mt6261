/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_FORMAT("elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(_start)
MEMORY {
	SYSRAM (rwx) : ORIGIN = 0x70008800, LENGTH = 0x2800
}
SECTIONS {
	.text : {
		KEEP(*(.text.entry))
		*(.text .text.*)
		*(.rodata .rodata.*)
	} > SYSRAM
	.data : { *(.data .data.*) } > SYSRAM
	.bss (NOLOAD) : { *(.bss .bss.* COMMON) } > SYSRAM
	__stage_end = .;
	__stage_status = 0x7000a800;
	__stack_top = ORIGIN(SYSRAM) + LENGTH(SYSRAM);
	/DISCARD/ : { *(.comment .ARM.exidx* .ARM.extab*) }
}
ASSERT(SIZEOF(.data) == 0, "stage needs data initialization")
ASSERT(SIZEOF(.bss) == 0, "stage needs BSS initialization")
ASSERT(__stage_end <= __stage_status, "stage overlaps status and stack")
