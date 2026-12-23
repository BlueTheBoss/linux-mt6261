/* SPDX-License-Identifier: GPL-2.0-only */
#include <asm/mt6261-boot.h>

	.syntax unified
	.arm
	.section .text.entry, "ax"
	.global _start
	.type _start, %function
_start:
	/* Entry must already be privileged and in ARM state. */
#if LAVOS_DIAG_STOP == 1
	ldr	r2, =0x7000A800
	mov	r3, #1
	str	r3, [r2]
	ldr	r0, =0xA0700C80	/* documented PMU_KPLED_CON0 REG16 */
	mov	r1, #3
	strh	r1, [r0]
1:
	b	1b
#endif
	msr	cpsr_c, #0xd3
	ldr	sp, =__stack_top
#if LAVOS_DIAG_STOP == 2
	ldr	r2, =0x7000A800
	mov	r3, #2
	str	r3, [r2]
	ldr	r0, =0xA0700C80
	mov	r1, #3
	strh	r1, [r0]
2:
	b	2b
#elif LAVOS_DIAG_STOP > 2
	ldr	r0, =0xA0700C80
	mov	r1, #0
	strh	r1, [r0]
#endif
	bl	mt6261_load_image
3:	b	3b
	.size _start, . - _start

	.global mt6261_enter_image
	.type mt6261_enter_image, %function
mt6261_enter_image:
	/* Clear the documented LED before the kernel's raw-entry marker. */
	mov	r0, #0
	ldr	r3, =0xA0700C80
	strh	r0, [r3]
	ldr	r1, =MT6261_MACH_ID
	ldr	r2, =MT6261_ATAGS
	ldr	ip, =MT6261_IMAGE_BASE
	bx	ip
	.size mt6261_enter_image, . - mt6261_enter_image
	.ltorg
	.section .note.GNU-stack,"",%progbits
