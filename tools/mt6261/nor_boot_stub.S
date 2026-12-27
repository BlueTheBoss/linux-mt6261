/* SPDX-License-Identifier: GPL-2.0-only
 * Minimal cold-boot stub for MT6261 PRIMARY_MAUI GFH slot (0x1000A5B0).
 *
 * Contract:
 *   - Entered in ARM state at 0x1000A5B0 by EXT_BL.
 *   - Runs entirely from NOR XIP (0x1000A5B0..), disjoint from PSRAM (0x00xxxxxx).
 *   - Disables WDT, disables/invalidates AHB cache/MPU, sets EMI_REMAP=3.
 *   - Copies the appended raw Linux Image (padded to 4-byte multiple) to 0x00008000.
 *   - Writes ATAG_CORE + ATAG_MEM(0x003FB000) + ATAG_NONE at 0x00002000.
 *   - Jumps to 0x00008000 with r0=0, r1=0x4c415631 ("LAV1"), r2=0x00002000.
 *
 * Build-time trailer patched at symbol `boot_meta` (last 16 bytes of stub):
 *   +0x00: magic   = 0x4c41564e ("LAVN")
 *   +0x04: img_len = raw Linux Image byte length (rounded up to multiple of 4 for copy)
 *   +0x08: img_crc = CRC32 of raw Image (informational / host-verified)
 *   +0x0c: flags   = 0
 * Image payload begins immediately at `boot_meta + 16`.
 */
.section .text.boot
.syntax unified
.arch armv5te
.arm

.global _start
.global boot_meta

_start:
    b       reset_handler       /* 0x00 reset */
    b       fault_hang          /* 0x04 undef */
    b       fault_hang          /* 0x08 swi */
    b       fault_hang          /* 0x0c pabt */
    b       fault_hang          /* 0x10 dabt */
    b       fault_hang          /* 0x14 reserved */
    b       fault_hang          /* 0x18 irq */
    b       fault_hang          /* 0x1c fiq */

reset_handler:
    /* Force SVC mode with IRQ and FIQ masked (0xD3). */
    msr     cpsr_c, #0xD3

    /* Disable MT6261 Watchdog (0xA0030000): (mode | 0x2200) & ~1. */
    ldr     r0, =0xA0030000
    ldr     r1, [r0]
    orr     r1, r1, #0x2200
    bic     r1, r1, #1
    str     r1, [r0]

    /* Latch baseband power hold via RTC_BBPU (0xA0710000) so the phone stays
     * powered on after releasing the power key (references/re-mt6261 main.c:297).
     *   RTC_BBPU  = 0xA0710000: |= 0x430C (key 0x4300 | BBPU bit2 | AUTO bit3)
     *   RTC_WRTGR = 0xA0710074: = 1
     *   CBUSY     = RTC_BBPU bit6 (0x0040), bounded poll. */
    ldr     r0, =0xA0710000
    ldr     r4, =0x430C
    mov     r2, #16
bbpu_retry:
    ldrh    r1, [r0]
    orr     r1, r1, r4
    strh    r1, [r0]
    mov     r1, #1
    strh    r1, [r0, #0x74]
    ldr     r3, =50000
bbpu_wait:
    ldrh    r1, [r0]
    tst     r1, #0x0040
    beq     bbpu_check
    subs    r3, r3, #1
    bne     bbpu_wait
bbpu_check:
    ldrh    r1, [r0]
    tst     r1, #0x0004
    bne     bbpu_done
    subs    r2, r2, #1
    bne     bbpu_retry
bbpu_done:

    /* Disable and invalidate AHB cache/MPU (0xA0530000). */
    ldr     r0, =0xA0530000
    ldrh    r1, [r0]
    bic     r1, r1, #3
    strh    r1, [r0]
    mov     r1, #3
    str     r1, [r0, #4]

    /* Map bank 0 (0x00000000..0x003FFFFF) to PSRAM (EMI_REMAP = 3). */
    ldr     r0, =0xA0510000
    ldrh    r1, [r0]
    bic     r1, r1, #3
    orr     r1, r1, #3
    strh    r1, [r0]

    /* Read metadata header immediately preceding the Linux Image. */
    adr     r4, boot_meta
    ldr     r5, [r4, #0]        /* magic */
    ldr     r6, =0x4c41564e     /* "LAVN" */
    cmp     r5, r6
    bne     fault_hang

    ldr     r2, [r4, #4]        /* img_len (bytes) */
    cmp     r2, #4
    blo     fault_hang
    ldr     r6, =0x001F0000     /* bounded below staging window */
    cmp     r2, r6
    bhi     fault_hang

    /* Copy Linux Image from (boot_meta + 16) -> 0x00008000 (word-aligned). */
    add     r0, r4, #16         /* src */
    ldr     r1, =0x00008000     /* dst */
    add     r2, r2, #3
    bic     r2, r2, #3          /* round up to 4 bytes */
    add     r3, r0, r2          /* src_end */
copy_loop:
    cmp     r0, r3
    ldrlo   r5, [r0], #4
    strlo   r5, [r1], #4
    blo     copy_loop

    /* Build minimal ATAG list at 0x00002000:
     *   ATAG_CORE (5, 0x54410001, flags=1, pagesize=4096, rootdev=0)
     *   ATAG_MEM  (4, 0x54410002, size=0x003FB000, start=0)
     *   ATAG_NONE (0, 0)
     */
    ldr     r4, =0x00002000
    mov     r5, #5
    str     r5, [r4, #0]
    ldr     r5, =0x54410001
    str     r5, [r4, #4]
    mov     r5, #1
    str     r5, [r4, #8]
    mov     r5, #4096
    str     r5, [r4, #12]
    mov     r5, #0
    str     r5, [r4, #16]
    mov     r5, #4
    str     r5, [r4, #20]
    ldr     r5, =0x54410002
    str     r5, [r4, #24]
    ldr     r5, =0x003FB000
    str     r5, [r4, #28]
    mov     r5, #0
    str     r5, [r4, #32]
    str     r5, [r4, #36]
    str     r5, [r4, #40]

    /* Jump to Linux raw Image entry at 0x00008000. */
    mov     r0, #0
    ldr     r1, =0x4c415631     /* MACHINE_ID ("LAV1") */
    ldr     r2, =0x00002000     /* ATAGS_BASE */
    ldr     r3, =0x00008000     /* IMAGE_BASE */
    bx      r3

fault_hang:
    b       fault_hang

.ltorg
.align 4
boot_meta:
    .word   0x4c41564e          /* +0x00 magic "LAVN" */
    .word   0                   /* +0x04 img_len (patched at wrap time) */
    .word   0                   /* +0x08 img_crc (patched at wrap time) */
    .word   0                   /* +0x0c flags */
