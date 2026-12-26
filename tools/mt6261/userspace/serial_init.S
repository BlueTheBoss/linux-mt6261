/* SPDX-License-Identifier: GPL-2.0-only */
.syntax unified
.arm
.text
.global _start
_start:
	@ Initramfs does not auto-mount devtmpfs; create dynamic tty nodes here.
	adrl	r0, devtmpfs_name
	adrl	r1, dev_dir
	adrl	r2, devtmpfs_type
	mov	r3, #0
	mov	r4, #0
	mov	r7, #21			@ __NR_mount
	svc	#0
	adrl	r0, sysfs_name
	adrl	r1, sys_dir
	adrl	r2, sysfs_name
	mov	r3, #0
	mov	r4, #0
	mov	r7, #21
	svc	#0
	adrl	r0, proc_name
	adrl	r1, proc_dir
	adrl	r2, proc_name
	mov	r3, #0
	mov	r4, #0
	mov	r7, #21
	svc	#0

open_tty:
	adrl	r0, tty_path
	mov	r1, #2			@ O_RDWR
	mov	r7, #5			@ __NR_open
	svc	#0
	cmp	r0, #0
	blt	wait_for_tty
	mov	r8, r0			@ tty fd
	mov	r0, r8
	adrl	r1, greeting
	mov	r2, #greeting_end - greeting
	mov	r7, #4			@ __NR_write
	svc	#0
	mov	r0, r8
	adrl	r1, prompt
	mov	r2, #prompt_end - prompt
	mov	r7, #4
	svc	#0

command_loop:
	mov	r0, r8
	adrl	r1, input_buffer
	mov	r2, #128
	mov	r7, #3			@ __NR_read
	svc	#0
	cmp	r0, #1
	blt	command_loop
	mov	r9, r0			@ bytes in canonical input line
	adrl	r6, input_buffer
	ldrb	r1, [r6]
	.ifdef LCD_PATTERN
	cmp	r1, #'p'
	beq	show_pattern
	.endif
	cmp	r1, #'h'
	beq	show_help
	cmp	r1, #'m'
	beq	show_meminfo
	cmp	r1, #'i'
	beq	show_interrupts
	cmp	r1, #'d'
	beq	show_dmesg
	cmp	r1, #'t'
	beq	show_tx_probe
	.ifdef LCD_FRAMEBUFFER
	cmp	r1, #'f'
	beq	check_fb_command
	.endif
	cmp	r1, #'k'
	beq	check_k_command
	cmp	r1, #'r'
	beq	check_r_command
	cmp	r1, #'l'
	beq	check_l_command
	cmp	r1, #'u'
	beq	check_u_command
	b	unknown_command

	.ifdef LCD_FRAMEBUFFER
check_fb_command:
	cmp	r9, #4
	bne	unknown_command
	ldrb	r5, [r6, #2]
	cmp	r5, #'r'
	beq	show_fb_frame
	cmp	r5, #'g'
	beq	show_fb_frame
	cmp	r5, #'b'
	beq	show_fb_frame
	cmp	r5, #'k'
	beq	show_fb_frame
	cmp	r5, #'w'
	beq	show_fb_frame
	cmp	r5, #'t'
	bne	unknown_command
show_fb_frame:
	adrl	r0, fb_path
	mov	r1, #1			@ O_WRONLY
	mov	r7, #5			@ __NR_open
	svc	#0
	cmp	r0, #0
	blt	fb_unavailable
	mov	r4, r0			@ framebuffer fd
	mov	r6, #0			@ row
fb_row:
	mov	r7, #0			@ column
	adrl	r1, fb_row_buffer
fb_pixel:
	cmp	r5, #'r'
	moveq	r2, #0xf800
	beq	fb_store_pixel
	cmp	r5, #'g'
	moveq	r2, #0x07e0
	beq	fb_store_pixel
	cmp	r5, #'b'
	moveq	r2, #0x001f
	beq	fb_store_pixel
	cmp	r5, #'w'
	beq	fb_white
	cmp	r5, #'t'
	moveq	r2, #0
	cmp	r5, #'k'
	moveq	r2, #0
	cmp	r5, #'t'
	bne	fb_store_pixel
	cmp	r6, #0
	beq	fb_border
	cmp	r6, #159
	beq	fb_border
	cmp	r7, #0
	beq	fb_border
	cmp	r7, #127
	bne	fb_not_border
fb_border:
	mvn	r2, #0
	b	fb_store_pixel
fb_not_border:
	cmp	r6, #80
	bhs	fb_lower
	cmp	r7, #64
	blo	fb_upper_left
	mov	r2, #0x07e0
	b	fb_store_pixel
fb_upper_left:
	mov	r2, #0xf800
	b	fb_store_pixel
fb_lower:
	cmp	r7, #64
	blo	fb_lower_left
	b	fb_white
fb_lower_left:
	mov	r2, #0x001f
	b	fb_store_pixel
fb_white:
	mvn	r2, #0
fb_store_pixel:
	strh	r2, [r1], #2
	add	r7, r7, #1
	cmp	r7, #128
	bne	fb_pixel
	mov	r0, r4
	adrl	r1, fb_row_buffer
	mov	r2, #256
	mov	r7, #4			@ __NR_write
	svc	#0
	cmp	r0, #256
	bne	fb_write_error
	add	r6, r6, #1
	cmp	r6, #160
	bne	fb_row
	mov	r0, r4
	mov	r7, #6			@ __NR_close
	svc	#0
	adrl	r0, fb_ok_text
	mov	r2, #fb_ok_end - fb_ok_text
	bl	write_tty
	b	show_prompt
fb_write_error:
	mov	r0, r4
	mov	r7, #6
	svc	#0
	adrl	r0, fb_error_text
	mov	r2, #fb_error_end - fb_error_text
	bl	write_tty
	b	show_prompt
fb_unavailable:
	adrl	r0, fb_unavailable_text
	mov	r2, #fb_unavailable_end - fb_unavailable_text
	bl	write_tty
	b	show_prompt
	.endif

	.ifdef LCD_PATTERN
show_pattern:
	@ Exactly one pattern byte followed by the canonical newline.
	cmp	r9, #3
	bne	unknown_command
	ldrb	r1, [r6, #2]
	cmp	r1, #10
	bne	unknown_command
	adrl	r0, pattern_path
	mov	r1, #1
	mov	r7, #5
	svc	#0
	cmp	r0, #0
	blt	pattern_error
	mov	r10, r0
	add	r1, r6, #1
	mov	r2, #1
	mov	r7, #4
	svc	#0
	mov	r9, r0
	mov	r0, r10
	mov	r7, #6
	svc	#0
	cmp	r9, #1
	bne	pattern_error
	adrl	r0, pattern_ok
	mov	r2, #pattern_ok_end - pattern_ok
	bl	write_tty
	b	show_prompt
pattern_error:
	adrl	r0, pattern_failed
	mov	r2, #pattern_failed_end - pattern_failed
	bl	write_tty
	b	show_prompt
	.endif

check_u_command:
	cmp	r9, #2
	blt	unknown_command
	ldrb	r1, [r6, #1]
	cmp	r1, #'n'
	beq	show_version
	cmp	r1, #'p'
	beq	show_uptime
	b	unknown_command

check_k_command:
	cmp	r9, #2
	blt	unknown_command
	ldrb	r1, [r6, #1]
	cmp	r1, #'e'
	bne	unknown_command
	b	show_keys

check_r_command:
	cmp	r9, #2
	blt	unknown_command
	ldrb	r1, [r6, #1]
	cmp	r1, #'t'
	bne	unknown_command
	b	show_rtc

check_l_command:
	cmp	r9, #6
	blt	unknown_command
	ldrb	r1, [r6, #1]
	cmp	r1, #'e'
	bne	unknown_command
	ldrb	r1, [r6, #2]
	cmp	r1, #'d'
	bne	unknown_command
	ldrb	r1, [r6, #3]
	cmp	r1, #'o'
	bne	unknown_command
	ldrb	r1, [r6, #4]
	cmp	r1, #'n'
	beq	show_led_on
	cmp	r1, #'f'
	bne	unknown_command
	ldrb	r1, [r6, #5]
	cmp	r1, #'f'
	bne	unknown_command
	b	show_led_off

show_help:
	mov	r0, r8
	adrl	r1, help_text
	mov	r2, #help_end - help_text
	mov	r7, #4
	svc	#0
	b	show_prompt

@ Emit one known 112-byte write (64 A bytes, then 48 B bytes) to test
@ whether the device/UDC duplicates bulk-IN payloads across packet boundaries.
show_tx_probe:
	mov	r0, r8
	adrl	r1, tx_probe_text
	mov	r2, #tx_probe_end - tx_probe_text
	mov	r7, #4
	svc	#0
	b	show_prompt

@ Read /dev/input/event0 for up to ten seconds of idle time. Each Linux
@ input_event is printed byte-for-byte as hex so no syscall struct layout is
@ assumed by this tiny NOMMU diagnostic program.
show_keys:
	adrl	r0, keyscan_start_text
	mov	r2, #keyscan_start_end - keyscan_start_text
	bl	write_tty
	adrl	r0, event_path
	mov	r1, #0x800		@ O_RDONLY | O_NONBLOCK
	mov	r7, #5
	svc	#0
	cmp	r0, #0
	blt	keyscan_unavailable
	mov	r10, r0
	adrl	r1, key_pollfd
	str	r10, [r1]
	mov	r11, #0		@ consecutive one-second idle polls
keyscan_poll:
	adrl	r0, key_pollfd
	mov	r1, #1
	mov	r2, #1000
	mov	r7, #168		@ __NR_poll
	svc	#0
	cmp	r0, #0
	bgt	keyscan_read
	add	r11, r11, #1
	cmp	r11, #10
	bge	keyscan_close
	b	keyscan_poll
keyscan_read:
	mov	r11, #0
	mov	r0, r10
	adrl	r1, key_event
	mov	r2, #16
	mov	r7, #3
	svc	#0
	cmp	r0, #16
	bne	keyscan_poll
	adrl	r4, key_event
	adrl	r5, hex_digits
	adrl	r6, key_hex_line
	mov	r7, #0
keyscan_hex:
	ldrb	r0, [r4, r7]
	mov	r1, r0, lsr #4
	ldrb	r1, [r5, r1]
	strb	r1, [r6], #1
	and	r1, r0, #15
	ldrb	r1, [r5, r1]
	strb	r1, [r6], #1
	mov	r1, #' '
	strb	r1, [r6], #1
	add	r7, r7, #1
	cmp	r7, #16
	bne	keyscan_hex
	mov	r1, #13
	strb	r1, [r6], #1
	mov	r1, #10
	strb	r1, [r6]
	mov	r0, r8
	adrl	r1, key_hex_line
	mov	r2, #key_hex_line_end - key_hex_line
	mov	r7, #4
	svc	#0
	b	keyscan_poll
keyscan_unavailable:
	adrl	r0, keyscan_unavailable_text
	mov	r2, #keyscan_unavailable_end - keyscan_unavailable_text
	bl	write_tty
	b	show_prompt
keyscan_close:
	mov	r0, r10
	mov	r7, #6
	svc	#0
	b	show_prompt

write_tty:
	mov	r1, r0
	mov	r0, r8
	mov	r7, #4
	svc	#0
	bx	lr

show_version:
	adrl	r0, version_path
	bl	dump_file
	b	show_prompt
show_meminfo:
	adrl	r0, meminfo_path
	bl	dump_file
	b	show_prompt
show_interrupts:
	adrl	r0, interrupts_path
	bl	dump_file
	b	show_prompt
show_uptime:
	adrl	r0, uptime_path
	bl	dump_file
	b	show_prompt
show_rtc:
	adrl	r0, rtc_path
	bl	dump_file
	b	show_prompt
show_led_on:
	adrl	r0, led_path
	mov	r1, #1			@ O_WRONLY
	mov	r7, #5			@ __NR_open
	svc	#0
	cmp	r0, #0
	blt	led_unavailable
	mov	r10, r0
	mov	r0, r10
	adrl	r1, led_on_value
	mov	r2, #1
	mov	r7, #4			@ __NR_write
	svc	#0
	mov	r0, r10
	mov	r7, #6			@ __NR_close
	svc	#0
	adrl	r0, led_on_text
	mov	r2, #led_on_end - led_on_text
	bl	write_tty
	b	show_prompt
show_led_off:
	adrl	r0, led_path
	mov	r1, #1
	mov	r7, #5
	svc	#0
	cmp	r0, #0
	blt	led_unavailable
	mov	r10, r0
	mov	r0, r10
	adrl	r1, led_off_value
	mov	r2, #1
	mov	r7, #4
	svc	#0
	mov	r0, r10
	mov	r7, #6
	svc	#0
	adrl	r0, led_off_text
	mov	r2, #led_off_end - led_off_text
	bl	write_tty
	b	show_prompt
led_unavailable:
	adrl	r0, led_unavailable_text
	mov	r2, #led_unavailable_end - led_unavailable_text
	bl	write_tty
	b	show_prompt

show_dmesg:
	mov	r0, #3			@ SYSLOG_ACTION_READ_ALL
	adrl	r1, io_buffer
	mov	r2, #512
	mov	r7, #103		@ __NR_syslog
	svc	#0
	cmp	r0, #0
	ble	dmesg_empty
	mov	r2, r0
	mov	r0, r8
	adrl	r1, io_buffer
	mov	r7, #4
	svc	#0
	b	show_prompt
dmesg_empty:
	mov	r0, r8
	adrl	r1, dmesg_empty_text
	mov	r2, #dmesg_empty_end - dmesg_empty_text
	mov	r7, #4
	svc	#0
	b	show_prompt

unknown_command:
	mov	r0, r8
	adrl	r1, unknown_text
	mov	r2, #unknown_end - unknown_text
	mov	r7, #4
	svc	#0
show_prompt:
	mov	r0, r8
	adrl	r1, prompt
	mov	r2, #prompt_end - prompt
	mov	r7, #4
	svc	#0
	b	command_loop

wait_for_tty:
	mov	r7, #158		@ __NR_sched_yield
	svc	#0
	b	open_tty

@ r0 points to a /proc path; copy the actual file contents to the gadget TTY.
dump_file:
	push	{r4-r6, lr}
	mov	r5, r0
	mov	r7, #5			@ __NR_open, O_RDONLY
	mov	r1, #0
	mov	r0, r5
	svc	#0
	cmp	r0, #0
	blt	file_unavailable
	mov	r6, r0
dump_read:
	mov	r0, r6
	adrl	r1, io_buffer
	mov	r2, #128
	mov	r7, #3			@ __NR_read
	svc	#0
	cmp	r0, #0
	ble	dump_close
	mov	r2, r0
	mov	r0, r8
	adrl	r1, io_buffer
	mov	r7, #4			@ __NR_write
	svc	#0
	b	dump_read
dump_close:
	mov	r0, r6
	mov	r7, #6			@ __NR_close
	svc	#0
	pop	{r4-r6, pc}
file_unavailable:
	mov	r0, r8
	adrl	r1, unavailable_text
	mov	r2, #unavailable_end - unavailable_text
	mov	r7, #4
	svc	#0
	pop	{r4-r6, pc}

devtmpfs_name: .asciz "devtmpfs"
devtmpfs_type: .asciz "devtmpfs"
sysfs_name: .asciz "sysfs"
proc_name: .asciz "proc"
dev_dir: .asciz "/dev"
sys_dir: .asciz "/sys"
proc_dir: .asciz "/proc"
tty_path: .asciz "/dev/ttyGS0"
version_path: .asciz "/proc/version"
meminfo_path: .asciz "/proc/meminfo"
interrupts_path: .asciz "/proc/interrupts"
uptime_path: .asciz "/proc/uptime"
rtc_path: .asciz "/proc/driver/rtc"
led_path: .asciz "/sys/class/leds/lavos:keypad/brightness"
led_on_value: .ascii "1"
led_off_value: .ascii "0"
led_on_text: .ascii "Keypad LED on requested.\r\n"
led_on_end:
led_off_text: .ascii "Keypad LED off requested.\r\n"
led_off_end:
led_unavailable_text: .ascii "Keypad LED interface unavailable.\r\n"
led_unavailable_end:
greeting: .ascii "LavOS Linux serial ready. Type help.\r\n"
greeting_end:
prompt: .ascii "lavos> "
prompt_end:
help_text: .ascii "Commands: help uname meminfo interrupts uptime dmesg rtc ledon ledoff txprobe keys\r\n"
	.ifdef LCD_FRAMEBUFFER
	.ascii "Framebuffer: fbr fbg fbb fbk fbw fbt (full RGB565 frame)\r\n"
	.endif
	.ifdef LCD_PATTERN
	.ascii "LCD: pk black, pw white, pr red, pg green, pb blue, pp corners, pt text\r\n"
	.endif
help_end:
	.ifdef LCD_PATTERN
pattern_path: .asciz "/proc/lavos_lcd"
pattern_ok: .ascii "Frame submitted.\r\n"
pattern_ok_end:
pattern_failed: .ascii "LCD request failed.\r\n"
pattern_failed_end:
	.endif
tx_probe_text:
	.ascii "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
	.ascii "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB"
tx_probe_end:
unknown_text: .ascii "Unknown command; type help.\r\n"
unknown_end:
unavailable_text: .ascii "Requested Linux interface unavailable.\r\n"
unavailable_end:
dmesg_empty_text: .ascii "Kernel log read returned no bytes.\r\n"
dmesg_empty_end:
	.ifdef LCD_FRAMEBUFFER
fb_path: .asciz "/dev/fb0"
fb_ok_text: .ascii "RGB565 frame submitted to /dev/fb0.\r\n"
fb_ok_end:
fb_error_text: .ascii "Framebuffer row write failed.\r\n"
fb_error_end:
fb_unavailable_text: .ascii "Cannot open /dev/fb0; framebuffer unavailable.\r\n"
fb_unavailable_end:
	.balign 4
fb_row_buffer: .space 256
	.endif

keyscan_start_text: .ascii "Key event bytes (16-byte Linux input_event), 10s idle ends scan:\r\n"
keyscan_start_end:
keyscan_unavailable_text: .ascii "Cannot open /dev/input/event0; enable MT6261 keypad and evdev.\r\n"
keyscan_unavailable_end:
event_path: .asciz "/dev/input/event0"
hex_digits: .ascii "0123456789abcdef"
	.balign 4
key_pollfd: .word 0, 1, 0
key_event: .space 16
key_hex_line: .space 50
key_hex_line_end:
	.balign 4
input_buffer: .space 128
io_buffer: .space 512
