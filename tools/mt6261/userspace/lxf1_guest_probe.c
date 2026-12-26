/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3 Part A actual Linux guest runtime probe for LXF1 transfer core.
 * Exercises lavxfer.c + file_txn.c + posix_writer.c inside Linux 3.18.140
 * NOMMU over RAM-backed /tmp destination (never touches physical SD).
 */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "../../../userspace/lavxfer/lavxfer.h"
#include "../../../userspace/lavxfer/file_txn.h"
#include "../../../userspace/lavxfer/posix_writer.h"

static int kmsg_fd = -1;

static void klog(const char *msg)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, msg, strlen(msg));
}

static int check(int cond, const char *ok, const char *fail)
{
	klog(cond ? ok : fail);
	return cond ? 0 : 1;
}

static uint32_t crc32_simple(const uint8_t *data, size_t len)
{
	uint32_t crc = 0xffffffffu;
	size_t i;
	int b;
	for (i = 0; i < len; i++) {
		crc ^= data[i];
		for (b = 0; b < 8; b++)
			crc = (crc >> 1) ^ (0xedb88320u & (-(int32_t)(crc & 1u)));
	}
	return ~crc;
}

static int verify_file(const char *path, const uint8_t *exp, size_t len)
{
	uint8_t buf[128];
	size_t got = 0;
	int fd = open(path, O_RDONLY);
	if (fd < 0)
		return 0;
	while (got < len) {
		size_t want = len - got;
		if (want > sizeof(buf))
			want = sizeof(buf);
		ssize_t n = read(fd, buf, want);
		if (n <= 0 || memcmp(buf, exp + got, (size_t)n) != 0) {
			close(fd);
			return 0;
		}
		got += (size_t)n;
	}
	if (read(fd, buf, 1) != 0) {
		close(fd);
		return 0;
	}
	close(fd);
	return 1;
}

int main(void)
{
	int errs = 0;
	int dir_fd;
	struct lavxfer_file_txn txn;
	struct lavxfer_posix_writer writer;
	uint8_t bin_payload[300];
	uint8_t empty_buf[1] = { 0 };
	size_t i;

	(void)mkdir("/tmp", 0755);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>LXF1-3C: starting target runtime probe\n");

	dir_fd = open("/tmp", O_RDONLY | O_DIRECTORY);
	if (dir_fd < 0) {
		klog("<3>LXF1-3C: FAIL open /tmp\n");
		return 1;
	}

	for (i = 0; i < sizeof(bin_payload); i++)
		bin_payload[i] = (i % 31 == 0) ? 0x00 : (uint8_t)((i * 37u + 13u) & 0xffu);

	/* 1. Empty file transaction */
	if (lavxfer_posix_writer_init(&writer, dir_fd, "lxf1_empty.bin") == 0) {
		uint32_t crc = crc32_simple(empty_buf, 0);
		int rc = lavxfer_file_txn_begin(&txn, lavxfer_posix_writer_ops(), &writer,
						1, 0, 1024, 0, crc);
		if (rc == 0)
			rc = lavxfer_file_txn_commit(&txn, 0, crc);
		errs += check(rc == 0 && verify_file("/tmp/lxf1_empty.bin", empty_buf, 0),
			      "<6>LXF1-3C: empty file commit OK\n",
			      "<3>LXF1-3C: FAIL empty file\n");
		unlink("/tmp/lxf1_empty.bin");
	} else {
		errs += check(0, "", "<3>LXF1-3C: FAIL writer init empty\n");
	}

	/* 2. Multi-chunk binary payload with embedded zeros */
	if (lavxfer_posix_writer_init(&writer, dir_fd, "lxf1_bin.bin") == 0) {
		uint32_t crc = crc32_simple(bin_payload, sizeof(bin_payload));
		int rc = lavxfer_file_txn_begin(&txn, lavxfer_posix_writer_ops(), &writer,
						2, 1, 1024, sizeof(bin_payload), crc);
		if (rc == 0)
			rc = lavxfer_file_txn_data(&txn, 2, 1, bin_payload, 100);
		if (rc == 0)
			rc = lavxfer_file_txn_data(&txn, 2, 2, bin_payload + 100, 100);
		if (rc == 0)
			rc = lavxfer_file_txn_data(&txn, 2, 3, bin_payload + 200, 100);
		if (rc == 0)
			rc = lavxfer_file_txn_commit(&txn, sizeof(bin_payload), crc);
		errs += check(rc == 0 && verify_file("/tmp/lxf1_bin.bin", bin_payload, sizeof(bin_payload)),
			      "<6>LXF1-3C: multi-chunk binary w/ zeros OK\n",
			      "<3>LXF1-3C: FAIL multi-chunk binary\n");
		unlink("/tmp/lxf1_bin.bin");
	} else {
		errs += check(0, "", "<3>LXF1-3C: FAIL writer init bin\n");
	}

	/* 3. Bad CRC commit must be rejected and destination must not exist */
	if (lavxfer_posix_writer_init(&writer, dir_fd, "lxf1_bad.bin") == 0) {
		uint32_t good_crc = crc32_simple(bin_payload, 32);
		int rc = lavxfer_file_txn_begin(&txn, lavxfer_posix_writer_ops(), &writer,
						3, 1, 1024, 32, good_crc);
		if (rc == 0)
			rc = lavxfer_file_txn_data(&txn, 3, 1, bin_payload, 32);
		if (rc == 0)
			rc = lavxfer_file_txn_commit(&txn, 32, good_crc ^ 0xffffffffu);
		errs += check(rc != 0 && access("/tmp/lxf1_bad.bin", F_OK) != 0,
			      "<6>LXF1-3C: bad CRC rejected & cleaned OK\n",
			      "<3>LXF1-3C: FAIL bad CRC rejection\n");
	}

	/* 4. Duplicate sequence packet must be rejected */
	if (lavxfer_posix_writer_init(&writer, dir_fd, "lxf1_dup.bin") == 0) {
		uint32_t crc = crc32_simple(bin_payload, 64);
		int rc = lavxfer_file_txn_begin(&txn, lavxfer_posix_writer_ops(), &writer,
						4, 1, 1024, 64, crc);
		if (rc == 0)
			rc = lavxfer_file_txn_data(&txn, 4, 1, bin_payload, 32);
		if (rc == 0)
			rc = lavxfer_file_txn_data(&txn, 4, 1, bin_payload, 32);
		lavxfer_file_txn_abort(&txn);
		errs += check(rc != 0 && access("/tmp/lxf1_dup.bin", F_OK) != 0,
			      "<6>LXF1-3C: duplicate seq rejected & cleaned OK\n",
			      "<3>LXF1-3C: FAIL duplicate seq rejection\n");
	}

	close(dir_fd);
	klog(errs == 0 ? "<6>LXF1-3C: PASS\n" : "<3>LXF1-3C: FAIL\n");
	return errs;
}
