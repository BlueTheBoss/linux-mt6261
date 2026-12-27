/* SPDX-License-Identifier: GPL-2.0-only */
/* bFLT GOTPIC startup. The Linux ARM NOMMU ABI seeds r10 with start_data. */
.syntax unified
.arm
.section .text._start, "ax"
.global _start
.global _init
.global _fini

_start:
	mov	fp, #0
	mov	lr, #0
	pop	{r1}			@ argc
	ldr	r2, [sp]		@ argv
	push	{r2}			@ stack_end (arg7)
	push	{r0}			@ rtld_fini (arg6)
	ldr	ip, .Lgot_fini
	ldr	ip, [r10, ip]
	push	{ip}			@ fini (arg5)
	ldr	r0, .Lgot_main
	ldr	r0, [r10, r0]		@ main (arg1)
	ldr	r3, .Lgot_init
	ldr	r3, [r10, r3]		@ init (arg4)
	b	__uClibc_main

_init:
	bx	lr

_fini:
	bx	lr

.align 2
.Lgot_fini:
	.word _fini(GOT)
.Lgot_main:
	.word main(GOT)
.Lgot_init:
	.word _init(GOT)
