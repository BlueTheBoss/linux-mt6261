/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#include "lavvm.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

struct lavvm_slot {
	uint64_t block;
	uint64_t used;
	unsigned char *data;
	unsigned valid : 1;
	unsigned dirty : 1;
};

struct lavvm {
	int fd;
	uint64_t size;
	uint64_t clock;
	size_t block_size;
	size_t count;
	struct lavvm_slot *slots;
	unsigned char *storage;
	struct lavvm_stats stats;
};

static int full_pread(int fd, void *buf, size_t len, uint64_t off)
{
	size_t done = 0;

	while (done < len) {
		ssize_t n = pread(fd, (unsigned char *)buf + done, len - done,
				 (off_t)(off + done));
		if (n < 0) {
			if (errno == EINTR)
				continue;
			return -1;
		}
		if (n == 0) {
			errno = EIO;
			return -1;
		}
		done += (size_t)n;
	}
	return 0;
}

static int full_pwrite(int fd, const void *buf, size_t len, uint64_t off)
{
	size_t done = 0;

	while (done < len) {
		ssize_t n = pwrite(fd, (const unsigned char *)buf + done,
				  len - done, (off_t)(off + done));
		if (n < 0) {
			if (errno == EINTR)
				continue;
			return -1;
		}
		if (n == 0) {
			errno = EIO;
			return -1;
		}
		done += (size_t)n;
	}
	return 0;
}

static size_t block_length(const struct lavvm *vm, uint64_t block)
{
	uint64_t start = block * (uint64_t)vm->block_size;
	uint64_t remain = vm->size - start;
	return remain < vm->block_size ? (size_t)remain : vm->block_size;
}

static int write_slot(struct lavvm *vm, struct lavvm_slot *slot)
{
	uint64_t off;
	if (!slot->valid || !slot->dirty)
		return 0;
	off = slot->block * (uint64_t)vm->block_size;
	if (full_pwrite(vm->fd, slot->data, block_length(vm, slot->block), off))
		return -1;
	vm->stats.writebacks++;
	return 0;
}

static int flush_slot(struct lavvm *vm, struct lavvm_slot *slot)
{
	if (write_slot(vm, slot))
		return -1;
	slot->dirty = 0;
	return 0;
}

static struct lavvm_slot *find_slot(struct lavvm *vm, uint64_t block)
{
	size_t i;
	for (i = 0; i < vm->count; i++)
		if (vm->slots[i].valid && vm->slots[i].block == block)
			return &vm->slots[i];
	return NULL;
}

static void touch(struct lavvm *vm, struct lavvm_slot *slot)
{
	/* Rebase timestamps before the monotonic use counter wraps. */
	if (vm->clock == UINT64_MAX) {
		size_t i;
		uint64_t oldest = UINT64_MAX;
		for (i = 0; i < vm->count; i++)
			if (vm->slots[i].valid && vm->slots[i].used < oldest)
				oldest = vm->slots[i].used;
		if (oldest == UINT64_MAX)
			oldest = vm->clock;
		for (i = 0; i < vm->count; i++)
			if (vm->slots[i].valid)
				vm->slots[i].used -= oldest;
		vm->clock -= oldest;
	}
	slot->used = ++vm->clock;
}

static struct lavvm_slot *get_slot(struct lavvm *vm, uint64_t block,
				   int full_overwrite)
{
	struct lavvm_slot *slot = find_slot(vm, block);
	int was_valid = 0;
	size_t i;
	if (slot) {
		touch(vm, slot);
		return slot;
	}
	for (i = 0; i < vm->count; i++)
		if (!vm->slots[i].valid) {
			slot = &vm->slots[i];
			break;
		}
	if (!slot) {
		size_t oldest = 0;
		int found_clean = 0;
		for (i = 0; i < vm->count; i++) {
			if (vm->slots[i].dirty)
				continue;
			if (!found_clean || vm->slots[i].used < vm->slots[oldest].used) {
				oldest = i;
				found_clean = 1;
			}
		}
		if (!found_clean)
			for (i = 1; i < vm->count; i++)
				if (vm->slots[i].used < vm->slots[oldest].used)
					oldest = i;
		slot = &vm->slots[oldest];
		if (flush_slot(vm, slot))
			return NULL;
		vm->stats.evictions++;
	}
	/* A short read may overwrite part of this slot before failing. Do not
	 * leave the previous block marked valid with a partially replaced buffer. */
	if (slot->valid) {
		was_valid = 1;
		slot->valid = 0;
	}
	/* The caller replaces every logical byte before the next cache access. */
	if (!full_overwrite) {
		if (full_pread(vm->fd, slot->data, block_length(vm, block),
			       block * (uint64_t)vm->block_size)) {
			if (was_valid)
				vm->stats.resident_blocks--;
			return NULL;
		}
		vm->stats.reads++;
	}
	slot->block = block;
	slot->valid = 1;
	slot->dirty = 0;
	if (!was_valid)
		vm->stats.resident_blocks++;
	touch(vm, slot);
	return slot;
}

struct lavvm *lavvm_create(int fd, uint64_t size, size_t block_size,
			   size_t cache_blocks)
{
	struct lavvm *vm;
	struct stat st;
	int fd_flags;
	size_t i;
	if (fd < 0 || !size || !block_size || !cache_blocks ||
	    block_size > SIZE_MAX / cache_blocks ||
	    cache_blocks > (SIZE_MAX - sizeof(*vm)) / sizeof(*vm->slots) ||
	    size > (uint64_t)INT64_MAX) {
		errno = EINVAL;
		return NULL;
	}
	if (block_size * cache_blocks >
	    SIZE_MAX - sizeof(*vm) - sizeof(*vm->slots) * cache_blocks) {
		errno = EINVAL;
		return NULL;
	}
	fd_flags = fcntl(fd, F_GETFL);
	if (fd_flags < 0)
		return NULL;
	/* Linux pwrite() appends when O_APPEND is set, ignoring our block offset. */
	if (fd_flags & O_APPEND) {
		errno = EINVAL;
		return NULL;
	}
	if (fstat(fd, &st))
		return NULL;
	if (!S_ISREG(st.st_mode) || st.st_size < 0 ||
	    (uint64_t)st.st_size < size) {
		errno = EINVAL;
		return NULL;
	}
	vm = calloc(1, sizeof(*vm));
	if (!vm)
		return NULL;
	vm->slots = calloc(cache_blocks, sizeof(*vm->slots));
	vm->storage = malloc(block_size * cache_blocks);
	if (!vm->slots || !vm->storage) {
		free(vm->storage);
		free(vm->slots);
		free(vm);
		return NULL;
	}
	vm->fd = fd;
	vm->size = size;
	vm->block_size = block_size;
	vm->count = cache_blocks;
	vm->stats.block_size = block_size;
	vm->stats.cache_blocks = cache_blocks;
	vm->stats.allocated_bytes = sizeof(*vm) +
		sizeof(*vm->slots) * cache_blocks + block_size * cache_blocks;
	for (i = 0; i < cache_blocks; i++)
		vm->slots[i].data = vm->storage + i * block_size;
	return vm;
}

static int transfer(struct lavvm *vm, uint64_t offset, void *buffer,
		    size_t length, int write)
{
	size_t done = 0;
	if (!vm || (!buffer && length) || offset > vm->size ||
	    (uint64_t)length > vm->size - offset) {
		errno = EINVAL;
		return -1;
	}
	while (done < length) {
		uint64_t pos = offset + done;
		uint64_t block = pos / vm->block_size;
		size_t within = (size_t)(pos % vm->block_size);
		size_t n = vm->block_size - within;
		struct lavvm_slot *slot;
		if (n > length - done)
			n = length - done;
		slot = get_slot(vm, block, write && within == 0 &&
				n == block_length(vm, block));
		if (!slot)
			return -1;
		if (write) {
			memcpy(slot->data + within, (const unsigned char *)buffer + done, n);
			slot->dirty = 1;
		} else {
			memcpy((unsigned char *)buffer + done, slot->data + within, n);
		}
		done += n;
	}
	if (write)
		vm->stats.writes++;
	return 0;
}

int lavvm_read(struct lavvm *vm, uint64_t offset, void *buffer, size_t length)
{
	return transfer(vm, offset, buffer, length, 0);
}

int lavvm_write(struct lavvm *vm, uint64_t offset, const void *buffer,
		size_t length)
{
	return transfer(vm, offset, (void *)buffer, length, 1);
}

int lavvm_sync(struct lavvm *vm)
{
	size_t i;
	if (!vm) {
		errno = EINVAL;
		return -1;
	}
	for (i = 0; i < vm->count; i++)
		if (write_slot(vm, &vm->slots[i]))
			return -1;
	if (fsync(vm->fd))
		return -1;
	for (i = 0; i < vm->count; i++)
		vm->slots[i].dirty = 0;
	return 0;
}

int lavvm_get_stats(const struct lavvm *vm, struct lavvm_stats *stats)
{
	size_t i;
	if (!vm || !stats) {
		errno = EINVAL;
		return -1;
	}
	*stats = vm->stats;
	stats->dirty_blocks = 0;
	for (i = 0; i < vm->count; i++)
		if (vm->slots[i].valid && vm->slots[i].dirty)
			stats->dirty_blocks++;
	return 0;
}

void lavvm_destroy(struct lavvm *vm)
{
	if (vm) {
		/* Deliberately no implicit writeback: durability requires lavvm_sync. */
		free(vm->storage);
		free(vm->slots);
		free(vm);
	}
}
