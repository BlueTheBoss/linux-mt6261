/* SPDX-License-Identifier: GPL-2.0-or-later */
#define _POSIX_C_SOURCE 200809L
#include "lavvm.h"

#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void test_full_overwrite(void)
{
	char path[] = "/tmp/lavvm-overwrite-XXXXXX";
	unsigned char source[1024], actual[1024];
	struct lavvm_stats stats;
	struct lavvm *vm;
	int fd = mkstemp(path);
	size_t i;

	assert(fd >= 0 && unlink(path) == 0);
	memset(actual, 0x55, sizeof(actual));
	assert(write(fd, actual, sizeof(actual)) == (ssize_t)sizeof(actual));
	for (i = 0; i < sizeof(source); i++)
		source[i] = (unsigned char)(i * 17u);
	/* The final block contains only 35 logical bytes. */
	vm = lavvm_create(fd, 995, 64, 2);
	assert(vm);
	assert(lavvm_write(vm, 0, source, 995) == 0);
	assert(lavvm_sync(vm) == 0);
	assert(lavvm_get_stats(vm, &stats) == 0);
	assert(stats.resident_blocks == 2 && stats.evictions == 14);
	assert(stats.writebacks == 16 && stats.dirty_blocks == 0);
	assert(pread(fd, actual, sizeof(actual), 0) == (ssize_t)sizeof(actual));
	assert(memcmp(actual, source, 995) == 0);
	for (i = 995; i < sizeof(actual); i++)
		assert(actual[i] == 0x55);
	printf("Full overwrite: reads=%llu writebacks=%llu allocated_bytes=%zu\n",
	       (unsigned long long)stats.reads,
	       (unsigned long long)stats.writebacks, stats.allocated_bytes);
	assert(stats.reads == 0);

	/* A partial overwrite on a miss still needs the surrounding bytes. */
	assert(lavvm_write(vm, 5, "X", 1) == 0);
	assert(lavvm_get_stats(vm, &stats) == 0 && stats.reads == 1);
	assert(lavvm_sync(vm) == 0);
	source[5] = 'X';
	assert(pread(fd, actual, 995, 0) == 995);
	assert(memcmp(actual, source, 995) == 0);
	lavvm_destroy(vm);
	assert(close(fd) == 0);
}

static void test_cache_size_matrix(void)
{
	static const size_t cache_sizes[] = { 1, 2, 4, 8, 16 };
	const size_t block_size = 512;
	const size_t block_count = 128;
	const uint64_t logical_size = block_size * block_count;
	unsigned char block[512], actual[512];
	size_t previous_allocated = 0;
	size_t profile;

	for (profile = 0; profile < sizeof(cache_sizes) / sizeof(cache_sizes[0]);
	     profile++) {
		char path[] = "/tmp/lavvm-matrix-XXXXXX";
	struct lavvm_stats stats;
	struct lavvm *vm;
	int fd = mkstemp(path);
		size_t i, j;
		size_t slots = cache_sizes[profile];

		assert(fd >= 0 && unlink(path) == 0);
		assert(ftruncate(fd, (off_t)logical_size) == 0);
		vm = lavvm_create(fd, logical_size, block_size, slots);
		assert(vm);
		for (i = 0; i < block_count; i++) {
			for (j = 0; j < block_size; j++)
				block[j] = (unsigned char)((i * 29u + j * 7u) & 0xffu);
			assert(lavvm_write(vm, (uint64_t)i * block_size,
					   block, block_size) == 0);
		}
		assert(lavvm_sync(vm) == 0);
		assert(lavvm_get_stats(vm, &stats) == 0);
		assert(stats.reads == 0 && stats.writebacks == block_count);
		for (i = block_count; i > 0; i--) {
			size_t index = i - 1;
			for (j = 0; j < block_size; j++)
				block[j] = (unsigned char)((index * 29u + j * 7u) & 0xffu);
			assert(lavvm_read(vm, (uint64_t)index * block_size,
					  actual, block_size) == 0);
			assert(memcmp(actual, block, block_size) == 0);
		}
		assert(lavvm_get_stats(vm, &stats) == 0);
		assert(stats.cache_blocks == slots && stats.resident_blocks == slots);
		assert(stats.reads == block_count - slots);
		assert(stats.writebacks == block_count && stats.dirty_blocks == 0);
		assert(stats.allocated_bytes > previous_allocated);
		previous_allocated = stats.allocated_bytes;
		printf("Cache matrix: slots=%zu data_bytes=%zu allocated_bytes=%zu "
		       "reads=%llu writebacks=%llu evictions=%llu\n",
		       slots, slots * block_size, stats.allocated_bytes,
		       (unsigned long long)stats.reads,
		       (unsigned long long)stats.writebacks,
		       (unsigned long long)stats.evictions);
		lavvm_destroy(vm);
		assert(close(fd) == 0);
	}
}

int main(void)
{
	char path[] = "/tmp/lavvm-test-XXXXXX";
	char append_path[] = "/tmp/lavvm-append-test-XXXXXX";
	char partial_path[] = "/tmp/lavvm-partial-test-XXXXXX";
	char ro_path[] = "/tmp/lavvm-ro-test-XXXXXX";
	unsigned char initial[1024], got[200], expected[200], patch[100];
	struct lavvm_stats stats;
	struct lavvm *vm;
	struct lavvm *ro_vm;
	struct lavvm *partial_vm;
	struct stat st;
	int fd = mkstemp(path);
	int append_fd;
	int partial_fd;
	int ro_fd;
	size_t i;
	assert(fd >= 0);
	assert(unlink(path) == 0);
	for (i = 0; i < sizeof(initial); i++)
		initial[i] = (unsigned char)(i * 37u + 11u);
	assert(write(fd, initial, sizeof(initial)) == (ssize_t)sizeof(initial));
	append_fd = mkstemp(append_path);
	assert(append_fd >= 0);
	assert(write(append_fd, initial, 64) == 64);
	assert(fcntl(append_fd, F_SETFL,
		     fcntl(append_fd, F_GETFL) | O_APPEND) == 0);
	errno = 0;
	assert(lavvm_create(append_fd, 64, 64, 1) == NULL && errno == EINVAL);
	assert(fstat(append_fd, &st) == 0 && st.st_size == 64);
	assert(close(append_fd) == 0);
	assert(unlink(append_path) == 0);
	vm = lavvm_create(fd, sizeof(initial), 64, 2);
	assert(vm);

	assert(lavvm_read(vm, 13, got, sizeof(got)) == 0);
	assert(memcmp(got, initial + 13, sizeof(got)) == 0);
	assert(lavvm_write(vm, 0, "dirty", 5) == 0);
	assert(lavvm_read(vm, 256, got, 1) == 0);
	assert(lavvm_read(vm, 512, got, 1) == 0);
	assert(lavvm_get_stats(vm, &stats) == 0);
	assert(stats.dirty_blocks == 1);
	for (i = 0; i < sizeof(patch); i++)
		patch[i] = (unsigned char)(0xE0u ^ i);
	memcpy(expected, initial, sizeof(expected));
	memcpy(expected, "dirty", 5);
	memcpy(expected + 55, patch, sizeof(patch));
	assert(lavvm_write(vm, 55, patch, sizeof(patch)) == 0);
	assert(lavvm_get_stats(vm, &stats) == 0);
	assert(stats.cache_blocks == 2 && stats.resident_blocks == 2);
	assert(stats.allocated_bytes >= stats.block_size * stats.cache_blocks);
	assert(stats.dirty_blocks > 0 && stats.evictions > 0);
	assert(lavvm_read(vm, 55, got, sizeof(patch)) == 0);
	assert(memcmp(got, patch, sizeof(patch)) == 0);
	assert(lavvm_sync(vm) == 0);
	assert(lseek(fd, 0, SEEK_SET) == 0);
	assert(read(fd, got, sizeof(got)) == (ssize_t)sizeof(got));
	assert(memcmp(got, expected, sizeof(got)) == 0);
	assert(lseek(fd, 55, SEEK_SET) == 55);
	assert(read(fd, got, sizeof(patch)) == (ssize_t)sizeof(patch));
	assert(memcmp(got, patch, sizeof(patch)) == 0);
	errno = 0;
	assert(lavvm_read(vm, 1020, got, 8) == -1 && errno == EINVAL);
	assert(lavvm_read(vm, 0, NULL, 1) == -1 && errno == EINVAL);
	lavvm_destroy(vm);
	assert(close(fd) == 0);
	fd = mkstemp(ro_path);
	assert(fd >= 0);
	assert(write(fd, initial, 64) == 64);
	assert(close(fd) == 0);
	ro_fd = open(ro_path, O_RDONLY);
	assert(ro_fd >= 0);
	ro_vm = lavvm_create(ro_fd, 64, 64, 1);
	assert(ro_vm);
	assert(lavvm_write(ro_vm, 0, "retry", 5) == 0);
	errno = 0;
	assert(lavvm_sync(ro_vm) == -1 && errno == EBADF);
	assert(lavvm_get_stats(ro_vm, &stats) == 0 && stats.dirty_blocks == 1);
	lavvm_destroy(ro_vm);
	assert(close(ro_fd) == 0);
	assert(unlink(ro_path) == 0);
	partial_fd = mkstemp(partial_path);
	assert(partial_fd >= 0);
	for (i = 0; i < sizeof(initial); i++)
		initial[i] = (unsigned char)(0x80u + (i * 13u));
	assert(write(partial_fd, initial, 128) == 128);
	partial_vm = lavvm_create(partial_fd, 128, 64, 1);
	assert(partial_vm);
	assert(lavvm_read(partial_vm, 0, got, 64) == 0);
	assert(memcmp(got, initial, 64) == 0);
	assert(ftruncate(partial_fd, 80) == 0);
	errno = 0;
	assert(lavvm_read(partial_vm, 64, got, 64) == -1 && errno == EIO);
	/* The failed short fill must not leave corrupted old contents cache-valid. */
	assert(lavvm_read(partial_vm, 0, got, 64) == 0);
	assert(memcmp(got, initial, 64) == 0);
	assert(lavvm_get_stats(partial_vm, &stats) == 0 && stats.resident_blocks == 1);
	lavvm_destroy(partial_vm);
	errno = 0;
	assert(lavvm_create(partial_fd, 128, 1, SIZE_MAX) == NULL &&
	       errno == EINVAL);
	assert(close(partial_fd) == 0);
	assert(unlink(partial_path) == 0);
	test_full_overwrite();
	test_cache_size_matrix();
	puts("LavVM host tests passed: bounded allocation accounting, cache, partial reads, eviction, sync, bounds, short-read recovery, cache-size matrix");
	return 0;
}
