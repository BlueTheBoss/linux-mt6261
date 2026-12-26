/* Linker script for LavOS ARMv5TEJ NOMMU bFLT v4 executables.
 * Linked at virtual base 0x0 with --emit-relocs so elf2bflt.py emits
 * exact big-endian flat relocation offsets for fs/binfmt_flat.c.
 */
ENTRY(_start)

SECTIONS
{
	. = 0x00000000;

	.text : ALIGN(4) {
		_stext = .;
		*(.text._start)
		*(.text .text.*)
		*(.init .init.*)
		*(.fini .fini.*)
		*(.rodata .rodata.*)
		*(.ARM.extab* .gnu.linkonce.armextab.*)
		. = ALIGN(4);
		_etext = .;
	}

	.data : ALIGN(4) {
		_sdata = .;
		*(.data .data.*)
		PROVIDE_HIDDEN(__preinit_array_start = .);
		*(.preinit_array .preinit_array.*)
		PROVIDE_HIDDEN(__preinit_array_end = .);
		PROVIDE_HIDDEN(__init_array_start = .);
		*(.init_array .init_array.*)
		PROVIDE_HIDDEN(__init_array_end = .);
		PROVIDE_HIDDEN(__fini_array_start = .);
		*(.fini_array .fini_array.*)
		PROVIDE_HIDDEN(__fini_array_end = .);
		. = ALIGN(4);
		_edata = .;
	}

	.ARM.exidx : ALIGN(4) {
		PROVIDE_HIDDEN(__exidx_start = .);
		*(.ARM.exidx* .gnu.linkonce.armexidx.*)
		PROVIDE_HIDDEN(__exidx_end = .);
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
		*(.eh_frame*)
	}
}
