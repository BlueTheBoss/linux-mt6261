ENTRY(_start)
SECTIONS
{
	. = 0x00200000;
	.text : { KEEP(*(.text.start)) *(.text*) *(.rodata*) }
	.data : { *(.data*) }
	.result 0x00200ff0 : { KEEP(*(.result)) }
	.bss : { *(.bss*) *(COMMON) }
	/DISCARD/ : { *(.ARM.exidx*) *(.comment*) *(.note*) }
}
