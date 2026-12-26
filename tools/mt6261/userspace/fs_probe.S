/* SPDX-License-Identifier: GPL-2.0-only */
/* Minimal ARMv5TE PIC bFLT userspace filesystem acceptance probe for Stage 3A.
 * Exercises real Linux syscalls: mount, getdents64, open, read, lseek, close,
 * umount2 against /dev/mmcblk0p1, writing structured evidence to /dev/kmsg.
 */
.syntax unified
.arm
.text
.global _start

.equ __NR_exit,      1
.equ __NR_read,      3
.equ __NR_write,     4
.equ __NR_open,      5
.equ __NR_close,     6
.equ __NR_lseek,     19
.equ __NR_mount,     21
.equ __NR_umount2,   52
.equ __NR_nanosleep, 162
.equ __NR_getdents64, 217

.equ O_RDONLY,       0
.equ O_WRONLY,       1
.equ MS_RDONLY,      1
.equ SEEK_SET,       0

_start:
	@ Mount devtmpfs on /dev and proc on /proc.
	adrl	r0, devtmpfs_name
	adrl	r1, dev_dir
	adrl	r2, devtmpfs_name
	mov	r3, #0
	mov	r4, #0
	mov	r7, #__NR_mount
	svc	#0

	adrl	r0, proc_name
	adrl	r1, proc_dir
	adrl	r2, proc_name
	mov	r3, #0
	mov	r4, #0
	mov	r7, #__NR_mount
	svc	#0

	@ Open /dev/kmsg for structured evidence output.
	adrl	r0, kmsg_path
	mov	r1, #O_WRONLY
	mov	r7, #__NR_open
	svc	#0
	mov	r8, r0			@ r8 = kmsg fd (or <0)

	adrl	r1, msg_start
	mov	r2, #msg_start_end - msg_start
	bl	kmsg_write

	@ Wait briefly (bounded retries) for /dev/mmcblk0p1 to appear.
	mov	r9, #50
wait_blk:
	adrl	r0, blk_path
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	bge	blk_ready
	subs	r9, r9, #1
	beq	fail_no_blk
	adrl	r0, sleep_ts
	mov	r1, #0
	mov	r7, #__NR_nanosleep
	svc	#0
	b	wait_blk

blk_ready:
	mov	r7, #__NR_close
	svc	#0

	@ Log MemFree before mount.
	adrl	r1, msg_mem_before
	mov	r2, #msg_mem_before_end - msg_mem_before
	bl	kmsg_write
	bl	dump_meminfo_head

	@ mount("/dev/mmcblk0p1", "/mnt", FS_TYPE, MS_RDONLY, NULL)
	adrl	r0, blk_path
	adrl	r1, mnt_dir
	adrl	r2, fs_type_str
	mov	r3, #MS_RDONLY
	mov	r4, #0
	mov	r7, #__NR_mount
	svc	#0
	cmp	r0, #0
	bne	fail_mount

	adrl	r1, msg_mounted
	mov	r2, #msg_mounted_end - msg_mounted
	bl	kmsg_write

	@ Log MemFree while mounted.
	adrl	r1, msg_mem_mounted
	mov	r2, #msg_mem_mounted_end - msg_mem_mounted
	bl	kmsg_write
	bl	dump_meminfo_head

	@ Enumerate /mnt via getdents64.
	adrl	r0, mnt_dir
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	blt	fail_opendir
	mov	r4, r0
	mov	r0, r4
	adrl	r1, io_buf
	mov	r2, #512
	mov	r7, #__NR_getdents64
	svc	#0
	mov	r5, r0			@ bytes returned
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
	cmp	r5, #0
	ble	fail_opendir
	adrl	r1, msg_dir_ok
	mov	r2, #msg_dir_ok_end - msg_dir_ok
	bl	kmsg_write

	@ Test 1: empty.txt must read 0 bytes (EOF).
	adrl	r0, file_empty
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	blt	fail_empty
	mov	r4, r0
	mov	r0, r4
	adrl	r1, io_buf
	mov	r2, #16
	mov	r7, #__NR_read
	svc	#0
	mov	r5, r0
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
	cmp	r5, #0
	bne	fail_empty
	adrl	r1, msg_empty_ok
	mov	r2, #msg_empty_ok_end - msg_empty_ok
	bl	kmsg_write

	@ Test 2: hello.txt exact byte match.
	adrl	r0, file_hello
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	blt	fail_hello
	mov	r4, r0
	mov	r0, r4
	adrl	r1, io_buf
	mov	r2, #64
	mov	r7, #__NR_read
	svc	#0
	mov	r5, r0
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
	cmp	r5, #expected_hello_end - expected_hello
	bne	fail_hello
	adrl	r1, io_buf
	adrl	r2, expected_hello
	mov	r3, #expected_hello_end - expected_hello
	bl	mem_equal
	cmp	r0, #1
	bne	fail_hello
	adrl	r1, msg_hello_ok
	mov	r2, #msg_hello_ok_end - msg_hello_ok
	bl	kmsg_write

	@ Test 3: data/sector_span.bin (1024 B) byte-for-byte + lseek(513) check.
	adrl	r0, file_sector
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	blt	fail_sector
	mov	r4, r0
	mov	r9, #0			@ offset 0..1023
	mov	r10, #29		@ multiplier
	mov	r11, #7			@ addend
	mov	r6, #1024		@ expected length
	bl	verify_pattern_stream
	cmp	r0, #0
	bne	fail_sector_close
	@ lseek back to offset 513 and check byte ((513*29+7)&0xff).
	mov	r0, r4
	ldr	r1, =513
	mov	r2, #SEEK_SET
	mov	r7, #__NR_lseek
	svc	#0
	ldr	r3, =513
	cmp	r0, r3
	bne	fail_sector_close
	mov	r0, r4
	adrl	r1, io_buf
	mov	r2, #1
	mov	r7, #__NR_read
	svc	#0
	cmp	r0, #1
	bne	fail_sector_close
	adrl	r1, io_buf
	ldrb	r2, [r1]
	ldr	r3, =((513 * 29 + 7) & 0xff)
	cmp	r2, r3
	bne	fail_sector_close
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
	adrl	r1, msg_sector_ok
	mov	r2, #msg_sector_ok_end - msg_sector_ok
	bl	kmsg_write

	@ Test 4: data/sub/block_span.bin (9000 B) byte-for-byte + EOF check.
	adrl	r0, file_block
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	blt	fail_block
	mov	r4, r0
	mov	r9, #0
	mov	r10, #53
	mov	r11, #17
	ldr	r6, =9000
	bl	verify_pattern_stream
	cmp	r0, #0
	bne	fail_block_close
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
	adrl	r1, msg_block_ok
	mov	r2, #msg_block_ok_end - msg_block_ok
	bl	kmsg_write

	@ Test 5: missing file must fail with negative errno.
	adrl	r0, file_missing
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	bge	fail_enoent
	adrl	r1, msg_enoent_ok
	mov	r2, #msg_enoent_ok_end - msg_enoent_ok
	bl	kmsg_write

	@ Unmount /mnt cleanly.
	adrl	r0, mnt_dir
	mov	r1, #0
	mov	r7, #__NR_umount2
	svc	#0
	cmp	r0, #0
	bne	fail_umount

	adrl	r1, msg_mem_after
	mov	r2, #msg_mem_after_end - msg_mem_after
	bl	kmsg_write
	bl	dump_meminfo_head

	adrl	r1, msg_pass
	mov	r2, #msg_pass_end - msg_pass
	bl	kmsg_write
	b	halt_loop

fail_sector_close:
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
fail_sector:
	adrl	r1, msg_fail_sector
	mov	r2, #msg_fail_sector_end - msg_fail_sector
	bl	kmsg_write
	b	halt_loop

fail_block_close:
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
fail_block:
	adrl	r1, msg_fail_block
	mov	r2, #msg_fail_block_end - msg_fail_block
	bl	kmsg_write
	b	halt_loop

fail_no_blk:
	adrl	r1, msg_fail_blk
	mov	r2, #msg_fail_blk_end - msg_fail_blk
	bl	kmsg_write
	b	halt_loop
fail_mount:
	adrl	r1, msg_fail_mount
	mov	r2, #msg_fail_mount_end - msg_fail_mount
	bl	kmsg_write
	b	halt_loop
fail_opendir:
	adrl	r1, msg_fail_dir
	mov	r2, #msg_fail_dir_end - msg_fail_dir
	bl	kmsg_write
	b	halt_loop
fail_empty:
	adrl	r1, msg_fail_empty
	mov	r2, #msg_fail_empty_end - msg_fail_empty
	bl	kmsg_write
	b	halt_loop
fail_hello:
	adrl	r1, msg_fail_hello
	mov	r2, #msg_fail_hello_end - msg_fail_hello
	bl	kmsg_write
	b	halt_loop
fail_enoent:
	adrl	r1, msg_fail_enoent
	mov	r2, #msg_fail_enoent_end - msg_fail_enoent
	bl	kmsg_write
	b	halt_loop
fail_umount:
	adrl	r1, msg_fail_umount
	mov	r2, #msg_fail_umount_end - msg_fail_umount
	bl	kmsg_write

halt_loop:
	adrl	r0, sleep_ts
	mov	r1, #0
	mov	r7, #__NR_nanosleep
	svc	#0
	b	halt_loop

@ Read fd r4 until EOF, verifying byte[i] == ((i * r10 + r11) & 0xff),
@ and total length == r6. Returns r0=0 on match, r0=1 on mismatch.
verify_pattern_stream:
	push	{r4-r11, lr}
vps_read:
	mov	r0, r4
	adrl	r1, io_buf
	mov	r2, #512
	mov	r7, #__NR_read
	svc	#0
	cmp	r0, #0
	blt	vps_bad
	beq	vps_eof
	mov	r5, r0
	adrl	r1, io_buf
vps_byte:
	mul	r2, r9, r10
	add	r2, r2, r11
	and	r2, r2, #0xff
	ldrb	r3, [r1], #1
	cmp	r2, r3
	bne	vps_bad
	add	r9, r9, #1
	subs	r5, r5, #1
	bne	vps_byte
	b	vps_read
vps_eof:
	cmp	r9, r6
	moveq	r0, #0
	movne	r0, #1
	pop	{r4-r11, pc}
vps_bad:
	mov	r0, #1
	pop	{r4-r11, pc}

mem_equal:
	push	{r4-r5, lr}
me_loop:
	cmp	r3, #0
	beq	me_ok
	ldrb	r4, [r1], #1
	ldrb	r5, [r2], #1
	cmp	r4, r5
	bne	me_bad
	sub	r3, r3, #1
	b	me_loop
me_ok:
	mov	r0, #1
	pop	{r4-r5, pc}
me_bad:
	mov	r0, #0
	pop	{r4-r5, pc}

dump_meminfo_head:
	push	{r4-r5, lr}
	adrl	r0, meminfo_path
	mov	r1, #O_RDONLY
	mov	r7, #__NR_open
	svc	#0
	cmp	r0, #0
	blt	dmh_done
	mov	r4, r0
	mov	r0, r4
	adrl	r1, io_buf
	mov	r2, #84
	mov	r7, #__NR_read
	svc	#0
	mov	r5, r0
	mov	r0, r4
	mov	r7, #__NR_close
	svc	#0
	cmp	r5, #0
	ble	dmh_done
	adrl	r1, io_buf
	mov	r2, r5
	bl	kmsg_write
dmh_done:
	pop	{r4-r5, pc}

kmsg_write:
	push	{r0, r7, lr}
	cmp	r8, #0
	blt	kw_done
	mov	r0, r8
	mov	r7, #__NR_write
	svc	#0
kw_done:
	pop	{r0, r7, pc}

.align 2
sleep_ts:
	.word 0, 200000000		@ 200 ms

devtmpfs_name:	.asciz "devtmpfs"
dev_dir:	.asciz "/dev"
proc_name:	.asciz "proc"
proc_dir:	.asciz "/proc"
mnt_dir:	.asciz "/mnt"
kmsg_path:	.asciz "/dev/kmsg"
meminfo_path:	.asciz "/proc/meminfo"
blk_path:	.asciz "/dev/mmcblk0p1"
fs_type_str:
	.ifdef FS_EXT2
	.asciz "ext2"
	.else
	.ifdef FS_VFAT
	.asciz "vfat"
	.else
	.asciz "romfs"
	.endif
	.endif

file_empty:	.asciz "/mnt/empty.txt"
file_hello:	.asciz "/mnt/hello.txt"
file_sector:	.asciz "/mnt/data/sector_span.bin"
file_block:	.asciz "/mnt/data/sub/block_span.bin"
file_missing:	.asciz "/mnt/does_not_exist"

expected_hello:
	.ascii "LavOS Stage 3A filesystem verification\n"
expected_hello_end:

msg_start:		.ascii "<6>FS-PROBE-3A: starting\n"
msg_start_end:
msg_mem_before:		.ascii "<6>FS-PROBE-3A: mem_before:\n"
msg_mem_before_end:
msg_mounted:		.ascii "<6>FS-PROBE-3A: mount ro OK\n"
msg_mounted_end:
msg_mem_mounted:	.ascii "<6>FS-PROBE-3A: mem_mounted:\n"
msg_mem_mounted_end:
msg_dir_ok:		.ascii "<6>FS-PROBE-3A: getdents64 OK\n"
msg_dir_ok_end:
msg_empty_ok:		.ascii "<6>FS-PROBE-3A: empty.txt EOF OK\n"
msg_empty_ok_end:
msg_hello_ok:		.ascii "<6>FS-PROBE-3A: hello.txt exact match OK\n"
msg_hello_ok_end:
msg_sector_ok:		.ascii "<6>FS-PROBE-3A: sector_span.bin 1024B + lseek(513) OK\n"
msg_sector_ok_end:
msg_block_ok:		.ascii "<6>FS-PROBE-3A: block_span.bin 9000B exact match OK\n"
msg_block_ok_end:
msg_enoent_ok:		.ascii "<6>FS-PROBE-3A: missing file ENOENT OK\n"
msg_enoent_ok_end:
msg_mem_after:		.ascii "<6>FS-PROBE-3A: mem_after_umount:\n"
msg_mem_after_end:
msg_pass:		.ascii "<6>FS-PROBE-3A: PASS\n"
msg_pass_end:

msg_fail_blk:		.ascii "<3>FS-PROBE-3A: FAIL no /dev/mmcblk0p1\n"
msg_fail_blk_end:
msg_fail_mount:		.ascii "<3>FS-PROBE-3A: FAIL mount\n"
msg_fail_mount_end:
msg_fail_dir:		.ascii "<3>FS-PROBE-3A: FAIL getdents64\n"
msg_fail_dir_end:
msg_fail_empty:		.ascii "<3>FS-PROBE-3A: FAIL empty.txt\n"
msg_fail_empty_end:
msg_fail_hello:		.ascii "<3>FS-PROBE-3A: FAIL hello.txt\n"
msg_fail_hello_end:
msg_fail_sector:	.ascii "<3>FS-PROBE-3A: FAIL sector_span.bin\n"
msg_fail_sector_end:
msg_fail_block:		.ascii "<3>FS-PROBE-3A: FAIL block_span.bin\n"
msg_fail_block_end:
msg_fail_enoent:	.ascii "<3>FS-PROBE-3A: FAIL enoent\n"
msg_fail_enoent_end:
msg_fail_umount:	.ascii "<3>FS-PROBE-3A: FAIL umount2\n"
msg_fail_umount_end:

.align 2
io_buf:
	.space 512
