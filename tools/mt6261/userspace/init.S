/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm
.text
.global _start
_start:
	ldr	r3, =0xa0700c80		@ userspace-entry indication
	mov	r2, #3
	strh	r2, [r3]
	ldr	r4, =0x00400000
1:	subs	r4, r4, #1
	bne	1b
	mov	r2, #0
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
	svc	#0				@ return value is bytes written or a negative errno
	cmp	r0, #(message_end - message)
	bne	2f				@ only mark a complete write
	ldr	r3, =0xa0700c80		@ post-write userspace checkpoint
	mov	r2, #3
	strh	r2, [r3]

2:	mov	r7, #29			@ __NR_pause
	svc	#0
	b	2b

kmsg:	.asciz "/dev/kmsg"
message:
	.ascii "<5>LavOS: ARM EABI /init is running\n"
message_end:
	.balign 4
