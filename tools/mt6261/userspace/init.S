/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm
.text
.global _start
_start:
	ldr	r3, =0xa0700c80		@ documented MT6261 keypad LED
	mov	r2, #3
	strh	r2, [r3]
	adr	r0, kmsg
	mov	r1, #1			@ O_WRONLY
	mov	r2, #0
	mov	r7, #5			@ __NR_open
	svc	#0
	cmp	r0, #0
	movlt	r0, #1			@ stdout fallback when a console exists
	adr	r1, message
	mov	r2, #message_end - message
	mov	r7, #4			@ __NR_write
	svc	#0

1:	mov	r7, #29			@ __NR_pause
	svc	#0
	b	1b

kmsg:	.asciz "/dev/kmsg"
message:
	.ascii "<5>LavOS: ARM EABI /init is running\n"
message_end:
	.balign 4
