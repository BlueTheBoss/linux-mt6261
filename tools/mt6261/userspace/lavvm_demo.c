/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3E target LavVM demonstration binary for ARMv5TEJ NOMMU.
 * Uses a 16 KiB backing file with only a 1 KiB RAM cache (4 x 256 B blocks)
 * to exercise eviction, writeback, sync, and exact readback on the target ABI.
 */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "../../../userspace/lavvm/lavvm.h"

int main(void)
{
	struct lavvm *vm;
	struct lavvm_stats st;
	unsigned char wr[256];
	unsigned char rd[256];
	int fd;
	int i;
	int ok = 0;

	fd = open("/tmp/lavvm_backing.bin", O_RDWR | O_CREAT | O_TRUNC, 0600);
	if (fd < 0)
		return 1;
	if (ftruncate(fd, 16384) != 0) {
		close(fd);
		return 2;
	}
	vm = lavvm_create(fd, 16384, 256, 4);
	if (!vm) {
		close(fd);
		return 3;
	}
	/* Touch 6 distinct blocks to force eviction over a 4-block cache. */
	ok = 1;
	for (i = 0; i < 6; i++) {
		memset(wr, 0x30 + i, sizeof(wr));
		if (lavvm_write(vm, (uint64_t)i * 256, wr, sizeof(wr)) != 0)
			ok = 0;
	}
	if (ok && lavvm_sync(vm) != 0)
		ok = 0;
	for (i = 0; ok && i < 6; i++) {
		memset(wr, 0x30 + i, sizeof(wr));
		if (lavvm_read(vm, (uint64_t)i * 256, rd, sizeof(rd)) != 0 ||
		    memcmp(wr, rd, sizeof(rd)) != 0)
			ok = 0;
	}
	if (ok && lavvm_get_stats(vm, &st) == 0) {
		if (st.evictions == 0 || st.writebacks == 0)
			ok = 0;
	}
	lavvm_destroy(vm);
	close(fd);
	unlink("/tmp/lavvm_backing.bin");
	return ok ? 0 : 4;
}
