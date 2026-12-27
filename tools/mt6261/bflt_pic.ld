/* SPDX-License-Identifier: GPL-2.0-only */
/* Linker layout for Linux NOMMU bFLT GOTPIC with GOT at start_data/r10. */
ENTRY(_start)

SECTIONS
{
	. = DEFINED(__xip_base) ? __xip_base : 0x00000000;

	.text : ALIGN(4) {
		_stext = .;
		*(.text._start)
		*(.text .text.*)
		*(.init .init.*)
		*(.fini .fini.*)
		*(.rodata .rodata.*)
		*(.ARM.extab* .gnu.linkonce.armextab.*)
		__exidx_start = 0;
		__exidx_end = 0;
		. = ALIGN(4);
		_etext = .;
	}

	.got : ALIGN(4) {
		_sgot = .;
		*(.got .got.* .got.plt)
		LONG(0xffffffff)
		_egot = .;
	}

	.data : ALIGN(4) {
		_sdata = .;
		PROVIDE_HIDDEN(__preinit_array_start = .);
		KEEP(*(.preinit_array .preinit_array.*))
		PROVIDE_HIDDEN(__preinit_array_end = .);
		PROVIDE_HIDDEN(__init_array_start = .);
		KEEP(*(.init_array .init_array.*))
		PROVIDE_HIDDEN(__init_array_end = .);
		PROVIDE_HIDDEN(__fini_array_start = .);
		KEEP(*(.fini_array .fini_array.*))
		PROVIDE_HIDDEN(__fini_array_end = .);
		*(.data .data.*)
		*(.sdata .sdata.*)
		. = ALIGN(4);
		_edata = .;
	}

	.bss : ALIGN(4) {
		_sbss = .;
		*(.bss .bss.*)
		*(COMMON)
		. = ALIGN(4);
		_ebss = .;
	}

	/DISCARD/ : {
		*(.note*)
		*(.comment)
		*(.ARM.attributes)
		*(.ARM.exidx* .gnu.linkonce.armexidx.*)
		*(.eh_frame*)
	}
}
