/* SPDX-License-Identifier: GPL-2.0-only */
/* VIRTUAL-ONLY Gate D acceptance probe: LavVM over an 8 MiB sparse backing file
 * (> 2x the entire 4 MiB physical PSRAM) on disposable virtual ext2 storage,
 * using a tiny bounded 4 KiB (8 x 512 B) LRU cache.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <time.h>
#include <unistd.h>

#include "../../../userspace/lavvm/lavvm.h"

#define DATASET_BYTES (8u * 1024u * 1024u)
#define BLOCK_BYTES   512u
#define CACHE_BLOCKS  8u

static int kmsg_fd = -1;

static void klog(const char *msg)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, msg, strlen(msg));
}

static void fill_pattern(uint8_t *buf, size_t len, uint32_t seed)
{
	size_t i;
	for (i = 0; i < len; i++)
		buf[i] = (uint8_t)(((i * 37u) ^ (seed * 73u) ^ 0x5au) & 0xffu);
}

int main(void)
{
	static const uint64_t offsets[] = {
		0ULL,
		512ULL,
		1048576ULL,
		2097152ULL,
		3145728ULL,
		4194304ULL,
		5242880ULL,
		6291456ULL,
		7340032ULL,
		8388096ULL, /* 8 MiB - 512 */
	};
	static const size_t count = sizeof(offsets) / sizeof(offsets[0]);
	uint8_t wbuf[BLOCK_BYTES];
	uint8_t rbuf[BLOCK_BYTES];
	char msg[192];
	struct lavvm *vm = NULL;
	struct lavvm_stats st;
	struct timespec ts = { 0, 100000000L };
	int tries, fd = -1, errs = 0;
	size_t i;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>LAVVM-8M-3E: starting 8 MiB > PSRAM LavVM probe\n");

	for (tries = 0; tries < 30; tries++) {
		fd = open("/dev/mmcblk0p1", O_RDONLY);
		if (fd >= 0) {
			close(fd);
			fd = -1;
			break;
		}
		nanosleep(&ts, NULL);
	}
	if (mount("/dev/mmcblk0p1", "/mnt", "ext2", 0, NULL) != 0) {
		klog("<3>LAVVM-8M-3E: FAIL mount ext2\n");
		errs++;
		goto out;
	}
	fd = open("/mnt/lavvm_8m.bin", O_RDWR | O_CREAT | O_TRUNC, 0644);
	if (fd < 0 || ftruncate(fd, (off_t)DATASET_BYTES) != 0) {
		klog("<3>LAVVM-8M-3E: FAIL create/ftruncate 8 MiB sparse file\n");
		errs++;
		goto unmount;
	}
	vm = lavvm_create(fd, DATASET_BYTES, BLOCK_BYTES, CACHE_BLOCKS);
	if (!vm) {
		klog("<3>LAVVM-8M-3E: FAIL lavvm_create\n");
		errs++;
		goto close_fd;
	}

	/* 1. Write 10 distinct 512 B blocks across 0..8 MiB (> 8 cache slots -> forces evictions & writebacks) */
	for (i = 0; i < count; i++) {
		fill_pattern(wbuf, BLOCK_BYTES, (uint32_t)(i + 1));
		if (lavvm_write(vm, offsets[i], wbuf, BLOCK_BYTES) != 0) {
			errs++;
			klog("<3>LAVVM-8M-3E: FAIL lavvm_write\n");
			break;
		}
	}

	/* 2. Out-of-bounds read must fail */
	if (lavvm_read(vm, DATASET_BYTES - 128ULL, rbuf, 256) == 0) {
		errs++;
		klog("<3>LAVVM-8M-3E: FAIL OOB read succeeded\n");
	} else {
		klog("<6>LAVVM-8M-3E: OOB read rejected OK\n");
	}

	/* 3. Explicit sync */
	if (lavvm_sync(vm) != 0) {
		errs++;
		klog("<3>LAVVM-8M-3E: FAIL lavvm_sync\n");
	}

	/* 4. Read back all 10 blocks in reverse order (forces reloads from ext2) and verify exact bytes */
	for (i = count; i > 0; i--) {
		size_t idx = i - 1;
		fill_pattern(wbuf, BLOCK_BYTES, (uint32_t)(idx + 1));
		memset(rbuf, 0, sizeof(rbuf));
		if (lavvm_read(vm, offsets[idx], rbuf, BLOCK_BYTES) != 0 ||
		    memcmp(rbuf, wbuf, BLOCK_BYTES) != 0) {
			errs++;
			klog("<3>LAVVM-8M-3E: FAIL readback mismatch\n");
			break;
		}
	}

	if (lavvm_get_stats(vm, &st) == 0) {
		snprintf(msg, sizeof(msg),
			 "<6>LAVVM-8M-3E: dataset=%u cache=%zu alloc=%zu evict=%llu wb=%llu rd=%llu wr=%llu\n",
			 DATASET_BYTES, st.block_size * st.cache_blocks,
			 st.allocated_bytes,
			 (unsigned long long)st.evictions,
			 (unsigned long long)st.writebacks,
			 (unsigned long long)st.reads,
			 (unsigned long long)st.writes);
		klog(msg);
		if (st.evictions == 0 || st.writebacks == 0) {
			errs++;
			klog("<3>LAVVM-8M-3E: FAIL expected evictions/writebacks\n");
		}
	} else {
		errs++;
	}

	lavvm_destroy(vm);
close_fd:
	if (fd >= 0)
		close(fd);
	sync();
unmount:
	if (umount("/mnt") != 0) {
		errs++;
		klog("<3>LAVVM-8M-3E: FAIL umount\n");
	}
out:
	klog(errs == 0 ? "<6>LAVVM-8M-3E: PASS\n" : "<3>LAVVM-8M-3E: FAIL\n");
	for (;;)
		nanosleep(&ts, NULL);
	return errs;
}
