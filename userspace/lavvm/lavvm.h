/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef LAVVM_H
#define LAVVM_H

#include <stddef.h>
#include <stdint.h>

/* Opaque, single-threaded, file-backed cache. The caller owns backing_fd. */
struct lavvm;

struct lavvm_stats {
	size_t block_size;
	size_t cache_blocks;
	/* Requested bytes for context, slots and cache payload; excludes allocator overhead. */
	size_t allocated_bytes;
	size_t resident_blocks;
	size_t dirty_blocks;
	uint64_t reads;
	uint64_t writes;
	uint64_t evictions;
	uint64_t writebacks;
};

/*
 * Create a fixed-size logical buffer over an already-sized seekable file.
 * cache_blocks * block_size is the maximum RAM used for cached data.
 * backing_fd remains owned by the caller and must stay open until destroy.
 * Returns NULL and sets errno on failure.
 */
struct lavvm *lavvm_create(int backing_fd, uint64_t logical_size,
			   size_t block_size, size_t cache_blocks);

/* Explicit offset-based reads and writes. Return 0 or -1 with errno set. */
int lavvm_read(struct lavvm *vm, uint64_t offset, void *buffer, size_t length);
int lavvm_write(struct lavvm *vm, uint64_t offset, const void *buffer,
		size_t length);

/* Write dirty blocks and call fsync; dirty data remains cached on failure. */
int lavvm_sync(struct lavvm *vm);
int lavvm_get_stats(const struct lavvm *vm, struct lavvm_stats *stats);
void lavvm_destroy(struct lavvm *vm);

#endif
