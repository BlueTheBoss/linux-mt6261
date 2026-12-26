/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3E target LavVM runtime probe for ARMv5TEJ NOMMU.
 * Uses a 16 KiB RAM-backed file with only a 1 KiB RAM cache (4 x 256 B blocks)
 * to verify eviction, writeback, sync, bounds checking, and exact readback.
 */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "../../../userspace/lavvm/lavvm.h"

static int kmsg_fd = -1;

static void klog(const char *msg)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, msg, strlen(msg));
}

int main(void)
{
	struct lavvm *vm;
	struct lavvm_stats st;
	unsigned char wr[256];
	unsigned char rd[256];
	char msg[128];
	int fd;
	int i;
	int ok = 0;
	struct timespec ts = { 0, 200000000L };

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mkdir("/tmp", 0755);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>LAVVM-3E: starting target runtime probe\n");

	fd = open("/tmp/lavvm_backing.bin", O_RDWR | O_CREAT | O_TRUNC, 0600);
	if (fd >= 0 && ftruncate(fd, 16384) == 0) {
		vm = lavvm_create(fd, 16384, 256, 4);
		if (vm) {
			ok = 1;
			for (i = 0; i < 6; i++) {
				memset(wr, 0x30 + i, sizeof(wr));
				if (lavvm_write(vm, (uint64_t)i * 256, wr, sizeof(wr)) != 0)
					ok = 0;
			}
			/* Out-of-bounds read must fail */
			if (ok && lavvm_read(vm, 16384, rd, 1) == 0)
				ok = 0;
			if (ok && lavvm_sync(vm) != 0)
				ok = 0;
			for (i = 0; ok && i < 6; i++) {
				memset(wr, 0x30 + i, sizeof(wr));
				if (lavvm_read(vm, (uint64_t)i * 256, rd, sizeof(rd)) != 0 ||
				    memcmp(wr, rd, sizeof(rd)) != 0)
					ok = 0;
			}
			if (ok && lavvm_get_stats(vm, &st) == 0) {
				snprintf(msg, sizeof(msg),
					 "<6>LAVVM-3E: cache=%uB evictions=%llu writebacks=%llu reads=%llu writes=%llu\n",
					 (unsigned)st.allocated_bytes,
					 (unsigned long long)st.evictions,
					 (unsigned long long)st.writebacks,
					 (unsigned long long)st.reads,
					 (unsigned long long)st.writes);
				klog(msg);
				if (st.evictions == 0 || st.writebacks == 0)
					ok = 0;
			}
			lavvm_destroy(vm);
		}
		close(fd);
		unlink("/tmp/lavvm_backing.bin");
	}
	klog(ok ? "<6>LAVVM-3E: PASS\n" : "<3>LAVVM-3E: FAIL\n");
	return ok ? 0 : 1;
}
