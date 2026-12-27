/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_FORMAT("elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(_start)

MEMORY
{
    FLASH (rx) : ORIGIN = 0x1000A5B0, LENGTH = 0x00001000
}

SECTIONS
{
    .text : {
        KEEP(*(.text.boot))
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > FLASH

    /DISCARD/ : {
        *(.ARM.exidx* .ARM.extab* .comment .note.*)
    }
}
ASSERT(_start == 0x1000A5B0, "nor_boot_stub must link at 0x1000A5B0");
