/* SPDX-License-Identifier: GPL-2.0-only */
/* Clean ARMv5TEJ NOMMU bFLT v4 startup shim for uClibc-ng 1.0.50.
 * Avoids crti.o/crtn.o section-concatenation hazards under --gc-sections.
 */
.syntax unified
.arm
.section .text._start, "ax"
.global _start
.global _init
.global _fini

_start:
	mov	fp, #0
	mov	lr, #0
	pop	{r1}			@ r1 = argc
	ldr	r2, [sp]		@ r2 = argv (Linux binfmt_flat pushes argv pointer, not argv[0])
	push	{r2}			@ stack_end (arg7)
	push	{r0}			@ rtld_fini (arg6)
	ldr	ip, =_fini		@ fini (arg5)
	push	{ip}
	ldr	r0, =main		@ main (arg1)
	ldr	r3, =_init		@ init (arg4)
	b	__uClibc_main

_init:
	bx	lr

_fini:
	bx	lr
