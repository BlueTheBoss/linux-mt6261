/* SPDX-License-Identifier: GPL-2.0-only */
#include <asm/mt6261-boot.h>

	.syntax unified
	.arm
	.section .text.entry, "ax"
	.global _start
	.type _start, %function
_start:
	/* Entry must already be privileged and in ARM state. */
	msr	cpsr_c, #0xd3
	ldr	sp, =__stack_top
	bl	mt6261_load_image
1:	b	1b
	.size _start, . - _start

	.global mt6261_enter_image
	.type mt6261_enter_image, %function
mt6261_enter_image:
	mov	r0, #0
	ldr	r1, =MT6261_MACH_ID
	ldr	r2, =MT6261_ATAGS
	ldr	ip, =MT6261_IMAGE_BASE
	bx	ip
	.size mt6261_enter_image, . - mt6261_enter_image
	.ltorg
	.section .note.GNU-stack,"",%progbits
