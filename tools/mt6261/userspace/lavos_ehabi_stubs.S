/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * uClibc-ng's ARM signal restorer carries EHABI unwind metadata and documents
 * __aeabi_unwind_cpp_pr0/pr1/pr2 as dummy personalities that are never called.
 * These symbols satisfy that metadata in LavOS's C-only NOMMU programs without
 * pulling libgcc's generic VFP/WMMX unwinder into an ARM7EJ-S image.
 */
	.syntax unified
	.arm
	.text
	.align 2
	.macro lavos_ehabi_stub name
	.global \name
	.hidden \name
	.type \name, %function
\name:
	bx lr
	.size \name, .-\name
	.endm

	lavos_ehabi_stub __aeabi_unwind_cpp_pr0
	lavos_ehabi_stub __aeabi_unwind_cpp_pr1
	lavos_ehabi_stub __aeabi_unwind_cpp_pr2
