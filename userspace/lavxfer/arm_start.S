	.syntax unified
	.arch armv4t
	.arm
	.section .text.start, "ax", %progbits
	.global _start
	.type _start, %function
_start:
	ldr sp, =0x003ff000
	bl lavxfer_probe_main
	ldr r1, =lavxfer_result
	ldr r2, =0x4c580000
	orr r0, r0, r2
	str r0, [r1]
1:
	b 1b
	.size _start, .-_start
