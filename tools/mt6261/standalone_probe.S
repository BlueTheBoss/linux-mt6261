/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Minimal standalone execution probe for the documented MT6261 keypad LED.
 * Load at 0x70008800 via the RAM-only BootROM path. It writes the documented
 * 16-bit ON value once, then remains in SYSRAM forever. There is deliberately
 * no Linux ABI, stack use, PMU setup, watchdog change, or USB dependency.
 */
	.syntax unified
	.arm
	.section .text, "ax"
	.global _start
	.type _start, %function
_start:
	ldr	r0, =0xA0700C80	/* PMU_KPLED_CON0, documented REG16 */
	mov	r1, #3		/* legacy verified keypad LED ON value */
	strh	r1, [r0]
1:
	b	1b
	.size _start, . - _start
	.ltorg
	.section .note.GNU-stack,"",%progbits
