/* SPDX-License-Identifier: GPL-2.0-only */
OUTPUT_FORMAT("elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(_start)

MEMORY
{
    FLASH (rx) : ORIGIN = 0x1000A5B0, LENGTH = 0x00000200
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
ASSERT(_start == 0x1000A5B0, "xip_boot_stub must link at 0x1000A5B0");
ASSERT(SIZEOF(.text) <= 0x200, "xip_boot_stub exceeds 0x200-byte reservation");
