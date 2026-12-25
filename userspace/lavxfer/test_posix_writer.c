#define _XOPEN_SOURCE 700

#include "posix_writer.h"

#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static uint32_t crc32_ieee(const uint8_t *data, uint32_t length)
{
	uint32_t crc = 0xffffffffu;
	uint32_t i;
	unsigned int bit;

	for (i = 0; i < length; ++i) {
		crc ^= data[i];
		for (bit = 0; bit < 8; ++bit)
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
	}
	return crc ^ 0xffffffffu;
}

static void read_file(int directory_fd, const char *name, uint8_t *bytes,
		      size_t length)
{
	int fd = openat(directory_fd, name, O_RDONLY);
	size_t offset = 0;
	assert(fd >= 0);
	while (offset < length) {
		ssize_t count = read(fd, bytes + offset, length - offset);
		assert(count > 0);
		offset += (size_t)count;
	}
	assert(close(fd) == 0);
}

static void test_commit_publishes_exact_binary_file(void)
{
	static const uint8_t payload[] = { 0, 0xff, 'L', '\n', '\r', 0x80 };
	char directory[] = "/tmp/lavxfer-test-XXXXXX";
	struct lavxfer_posix_writer writer;
	struct lavxfer_file_txn txn;
	uint8_t readback[sizeof(payload)];
	int directory_fd;
	uint32_t crc = crc32_ieee(payload, sizeof(payload));

	assert(mkdtemp(directory) != NULL);
	directory_fd = open(directory, O_RDONLY | O_DIRECTORY);
	assert(directory_fd >= 0);
	assert(lavxfer_posix_writer_init(&writer, directory_fd, "payload.bin") == 0);
	assert(lavxfer_file_txn_begin(&txn, lavxfer_posix_writer_ops(), &writer,
				       0x1234, 0, 64, sizeof(payload), crc) == 0);
	assert(lavxfer_file_txn_append(&txn, payload, 2) == 0);
	assert(lavxfer_file_txn_append(&txn, payload + 2,
				       sizeof(payload) - 2) == 0);
	assert(lavxfer_file_txn_commit(&txn, sizeof(payload), crc) == 0);
	read_file(directory_fd, "payload.bin", readback, sizeof(readback));
	assert(!memcmp(readback, payload, sizeof(payload)));
	assert(unlinkat(directory_fd, "payload.bin", 0) == 0);
	assert(close(directory_fd) == 0);
	assert(rmdir(directory) == 0);
}

static void test_existing_destination_is_preserved_and_temp_removed(void)
{
	static const uint8_t old_data[] = "old";
	static const uint8_t new_data[] = "new payload";
	char directory[] = "/tmp/lavxfer-test-XXXXXX";
	struct lavxfer_posix_writer writer;
	struct lavxfer_file_txn txn;
	uint8_t readback[sizeof(old_data) - 1];
	int directory_fd, fd;

	assert(mkdtemp(directory) != NULL);
	directory_fd = open(directory, O_RDONLY | O_DIRECTORY);
	assert(directory_fd >= 0);
	fd = openat(directory_fd, "payload.bin", O_WRONLY | O_CREAT | O_EXCL, 0600);
	assert(fd >= 0);
	assert(write(fd, old_data, sizeof(old_data) - 1) == sizeof(old_data) - 1);
	assert(close(fd) == 0);
	assert(lavxfer_posix_writer_init(&writer, directory_fd, "payload.bin") == 0);
	assert(lavxfer_file_txn_begin(&txn, lavxfer_posix_writer_ops(), &writer,
				       1, 0, 64, sizeof(new_data) - 1,
				       crc32_ieee(new_data, sizeof(new_data) - 1)) == 0);
	assert(lavxfer_file_txn_append(&txn, new_data, sizeof(new_data) - 1) == 0);
	assert(lavxfer_file_txn_commit(&txn, sizeof(new_data) - 1,
				       crc32_ieee(new_data, sizeof(new_data) - 1)) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(writer.temporary_name[0] == '\0' && !writer.active);
	read_file(directory_fd, "payload.bin", readback, sizeof(readback));
	assert(!memcmp(readback, old_data, sizeof(readback)));
	assert(unlinkat(directory_fd, "payload.bin", 0) == 0);
	assert(close(directory_fd) == 0);
	assert(rmdir(directory) == 0);
}

static void test_rejects_paths_and_wrong_metadata_before_publication(void)
{
	char directory[] = "/tmp/lavxfer-test-XXXXXX";
	struct lavxfer_posix_writer writer;
	struct lavxfer_file_txn txn;
	uint8_t metadata[8] = {0, 0, 0, 0, 0, 0, 0, 0};
	int directory_fd;

	assert(mkdtemp(directory) != NULL);
	directory_fd = open(directory, O_RDONLY | O_DIRECTORY);
	assert(directory_fd >= 0);
	assert(lavxfer_posix_writer_init(&writer, directory_fd, "../escape") == -1);
	assert(lavxfer_posix_writer_init(&writer, directory_fd, "safe.bin") == 0);
	assert(lavxfer_file_txn_begin_metadata(&txn, lavxfer_posix_writer_ops(),
						&writer, 1, 0, 64, metadata,
						sizeof(metadata)) == 0);
	metadata[3] = 1;
	assert(lavxfer_file_txn_commit_metadata(&txn, 1, 0, metadata,
						 sizeof(metadata)) == -1);
	assert(txn.state == LAVXFER_TXN_FAILED);
	assert(faccessat(directory_fd, "safe.bin", F_OK, 0) == -1 && errno == ENOENT);
	assert(writer.temporary_name[0] == '\0' && !writer.active);
	assert(close(directory_fd) == 0);
	assert(rmdir(directory) == 0);
}

int main(void)
{
	test_commit_publishes_exact_binary_file();
	test_existing_destination_is_preserved_and_temp_removed();
	test_rejects_paths_and_wrong_metadata_before_publication();
	puts("lavxfer POSIX writer: 3 tests passed");
	return 0;
}
