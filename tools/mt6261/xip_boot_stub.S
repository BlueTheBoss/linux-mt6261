/* SPDX-License-Identifier: GPL-2.0-only
 * Minimal cold-boot XIP stub for MT6261 PRIMARY_MAUI GFH slot (0x1000A5B0).
 *
 * Configuration B: runtime AHB cache remains DISABLED.
 *   - Entered in ARM state at 0x1000A5B0 by EXT_BL.
 *   - Disables WDT (0xA0030000).
 *   - Latches RTC_BBPU (0xA0710000 |= 0x430C, RTC_WRTGR=1) for battery hold.
 *   - Disables and invalidates AHB cache/MPU (0xA0530000, CACHE_OP=3).
 *   - Sets EMI_REMAP=3 (0xA0510000) so bank 0 maps to PSRAM.
 *   - Writes ATAGS at 0x00002000 (ATAG_CORE, ATAG_MEM=0x003FB000, ATAG_NONE).
 *   - Jumps directly to xipImage at 0x1000A7B0 (0x1000A5B0 + 0x200) WITHOUT
 *     copying kernel .text/.rodata into PSRAM.
 */
.section .text.boot
.syntax unified
.arch armv5te
.arm

.global _start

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
    msr     cpsr_c, #0xD3

    /* Disable MT6261 Watchdog (0xA0030000). */
    ldr     r0, =0xA0030000
    ldr     r1, [r0]
    orr     r1, r1, #0x2200
    bic     r1, r1, #1
    str     r1, [r0]

    /* Latch baseband power hold via RTC_BBPU (0xA0710000). */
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

    /* Disable and invalidate AHB cache/MPU (0xA0530000) — Config B keeps cache OFF. */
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

    /* Write minimal ATAG list at 0x00002000. */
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

    /* Direct jump into XIP kernel text in NOR (0x1000A7B0). */
    mov     r0, #0
    ldr     r1, =0x4c415631     /* MACHINE_ID ("LAV1") */
    ldr     r2, =0x00002000     /* ATAGS_BASE */
    ldr     r3, =0x1000A7B0     /* XIP_PHYS_ADDR */
    bx      r3

fault_hang:
    b       fault_hang

.ltorg
