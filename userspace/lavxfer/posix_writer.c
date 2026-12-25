#define _POSIX_C_SOURCE 200809L

#include "posix_writer.h"

#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

static void hex32(char *out, uint32_t value)
{
	static const char digits[] = "0123456789abcdef";
	int i;

	for (i = 7; i >= 0; --i) {
		out[i] = digits[value & 0xfu];
		value >>= 4;
	}
}

static int valid_name(const char *name)
{
	const unsigned char *p = (const unsigned char *)name;
	size_t length;

	if (!name || !*name || !strcmp(name, ".") || !strcmp(name, ".."))
		return 0;
	length = strlen(name);
	if (length > NAME_MAX || strchr(name, '/'))
		return 0;
	for (; *p; ++p)
		if (*p < 0x20 || *p == 0x7f)
			return 0;
	return 1;
}

static int writer_start(void *context, uint32_t expected_length,
			uint32_t expected_crc32)
{
	struct lavxfer_posix_writer *writer = context;
	uint32_t attempt;
	pid_t pid = getpid();

	(void)expected_length;
	(void)expected_crc32;
	if (!writer || writer->active || writer->file_fd >= 0)
		return -1;
	for (attempt = 0; attempt < 32; ++attempt) {
		char *p = writer->temporary_name;
		memcpy(p, ".lxf1-", 6);
		hex32(p + 6, (uint32_t)pid);
		p[14] = '-';
		/* Address-derived suffix avoids shared mutable state between writers;
		 * O_EXCL and the bounded attempt variation handle collisions/stale files.
		 */
		hex32(p + 15, (uint32_t)(uintptr_t)writer + attempt);
		memcpy(p + 23, ".tmp", 5);
		writer->file_fd = openat(writer->directory_fd, p,
					 O_WRONLY | O_CREAT | O_EXCL, 0600);
		if (writer->file_fd >= 0) {
			writer->active = 1;
			return 0;
		}
		if (errno != EEXIST)
			break;
	}
	writer->temporary_name[0] = '\0';
	return -1;
}

static int writer_append(void *context, const uint8_t *data, uint32_t length)
{
	struct lavxfer_posix_writer *writer = context;
	uint32_t offset = 0;

	if (!writer || !writer->active || (!data && length))
		return -1;
	while (offset < length) {
		ssize_t written = write(writer->file_fd, data + offset,
					(size_t)(length - offset));
		if (written < 0 && errno == EINTR)
			continue;
		if (written <= 0)
			return -1;
		offset += (uint32_t)written;
	}
	return 0;
}

static int writer_commit(void *context)
{
	struct lavxfer_posix_writer *writer = context;
	int saved_errno;

	if (!writer || !writer->active || writer->file_fd < 0)
		return -1;
	if (fsync(writer->file_fd))
		return -1;
	if (close(writer->file_fd)) {
		writer->file_fd = -1;
		return -1;
	}
	writer->file_fd = -1;
	if (linkat(writer->directory_fd, writer->temporary_name,
		   writer->directory_fd, writer->final_name, 0))
		return -1;
	if (unlinkat(writer->directory_fd, writer->temporary_name, 0)) {
		saved_errno = errno;
		(void)unlinkat(writer->directory_fd, writer->final_name, 0);
		errno = saved_errno;
		return -1;
	}
	writer->temporary_name[0] = '\0';
	if (fsync(writer->directory_fd)) {
		(void)unlinkat(writer->directory_fd, writer->final_name, 0);
		(void)fsync(writer->directory_fd);
		return -1;
	}
	writer->active = 0;
	return 0;
}

static void writer_abort(void *context)
{
	struct lavxfer_posix_writer *writer = context;

	if (!writer)
		return;
	if (writer->file_fd >= 0) {
		(void)close(writer->file_fd);
		writer->file_fd = -1;
	}
	if (writer->temporary_name[0]) {
		(void)unlinkat(writer->directory_fd, writer->temporary_name, 0);
		writer->temporary_name[0] = '\0';
	}
	writer->active = 0;
}

static const struct lavxfer_file_ops posix_ops = {
	.start = writer_start,
	.append = writer_append,
	.commit = writer_commit,
	.abort = writer_abort,
};

int lavxfer_posix_writer_init(struct lavxfer_posix_writer *writer,
			      int directory_fd, const char *final_name)
{
	size_t length;

	if (!writer || directory_fd < 0 || !valid_name(final_name))
		return -1;
	length = strlen(final_name);
	memset(writer, 0, sizeof(*writer));
	writer->directory_fd = directory_fd;
	writer->file_fd = -1;
	memcpy(writer->final_name, final_name, length + 1);
	return 0;
}

const struct lavxfer_file_ops *lavxfer_posix_writer_ops(void)
{
	return &posix_ops;
}
