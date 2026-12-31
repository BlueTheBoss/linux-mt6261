/* SPDX-License-Identifier: GPL-2.0-only */
#define _POSIX_C_SOURCE 200809L
#include "lavstore.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>

static int fail_next_fsync;
static int fail_next_rename;
static int fail_after_partial_write;
static int fail_next_write;
static unsigned fsync_failure_countdown;

int __real_fsync(int fd);
int __real_rename(const char *oldpath, const char *newpath);
ssize_t __real_write(int fd, const void *buf, size_t count);

ssize_t __wrap_write(int fd, const void *buf, size_t count)
{
	if (fail_after_partial_write) {
		ssize_t written;
		fail_after_partial_write = 0;
		written = __real_write(fd, buf, count > 64 ? 64 : count);
		if (written > 0)
			fail_next_write = 1;
		return written;
	}
	if (fail_next_write) {
		fail_next_write = 0;
		errno = EIO;
		return -1;
	}
	return __real_write(fd, buf, count);
}

int __wrap_fsync(int fd)
{
	if (fail_next_fsync) {
		fail_next_fsync = 0;
		errno = EIO;
		return -1;
	}
	if (fsync_failure_countdown && --fsync_failure_countdown == 0) {
		errno = EIO;
		return -1;
	}
	return __real_fsync(fd);
}

int __wrap_rename(const char *oldpath, const char *newpath)
{
	if (fail_next_rename) {
		fail_next_rename = 0;
		errno = EIO;
		return -1;
	}
	return __real_rename(oldpath, newpath);
}

int main(void)
{
    char temp[] = "/tmp/lavstore-test-XXXXXX";
    char bad[256];
    char path[256];
    char copy_path[256];
    char tmp_path[256];
    char payload[1200];
    char readback[1200];
    lavstore_info_t info;
    FILE *f;
    uint32_t copied = 0;
    size_t i;

    assert(mkdtemp(temp) != NULL);

    /* A missing override must never be reported as persistent or writable data. */
    assert(snprintf(bad, sizeof(bad), "%s/missing", temp) > 0);
    assert(setenv("LAVOS_DATA_DIR", bad, 1) == 0);
    lavstore_probe(&info);
    assert(info.tier == LAVSTORE_TIER_RAM_VOLATILE);
    assert(info.persistent == 0 && info.writable == 1);
    assert(strcmp(info.root, "/tmp/lavos_data") == 0);

    /* A valid filesystem path that does not fit the root field is invalid;
     * never truncate it and accidentally target a different directory. */
    memset(bad, '/', sizeof(bad) - 1);
    bad[sizeof(bad) - 1] = '\0';
    assert(setenv("LAVOS_DATA_DIR", bad, 1) == 0);
    lavstore_probe(&info);
    assert(info.tier == LAVSTORE_TIER_RAM_VOLATILE);
    assert(info.persistent == 0 && info.writable == 1);
    assert(strcmp(info.root, "/tmp/lavos_data") == 0);

    /* A usable host fixture creates its configured root and requested subdir. */
    assert(setenv("LAVOS_DATA_DIR", temp, 1) == 0);
    lavstore_probe(&info);
    {
        struct statfs fs;
        if (statfs(temp, &fs) == 0 &&
            (unsigned long)fs.f_type != 0x0000ef53UL &&
            (unsigned long)fs.f_type != 0x00004d44UL) {
            assert(info.persistent == 0);
            assert(strcmp(lavstore_tier_label(&info), "VOLATILE") == 0);
        }
    }
    assert(lavstore_path("..", "a.txt", path, sizeof(path)) == -EINVAL);
    assert(lavstore_path("notes", "../x", path, sizeof(path)) == -EINVAL);
    assert(lavstore_path("notes", "a/b", path, sizeof(path)) == -EINVAL);
    assert(lavstore_path("notes", ".", path, sizeof(path)) == -EINVAL);
    assert(lavstore_path("notes", "entry.kv", path, sizeof(path)) == 0);
    assert(strstr(path, "/notes/entry.kv") != NULL);
    assert(lavstore_path("../escape", "entry.kv", path, sizeof(path)) == -EINVAL);
    assert(lavstore_path("notes", "copy.kv", copy_path, sizeof(copy_path)) == 0);
    for (i = 0; i < sizeof(payload); i++)
        payload[i] = (char)('A' + (i % 26));
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == 0);
    assert(lavstore_copy_stream(path, copy_path, &copied) == 0);
    assert(copied == sizeof(payload));
    f = fopen(copy_path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    assert(memcmp(payload, readback, sizeof(payload)) == 0);

    /* Inject temp-file sync and rename failures. Both must leave the old
     * destination untouched and clean the temporary sibling. */
    assert(snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", path) > 0);
    memset(payload, 'Q', sizeof(payload));
    fail_next_fsync = 1;
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == -EIO);
    assert(access(tmp_path, F_OK) != 0);
    f = fopen(path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    for (i = 0; i < sizeof(readback); i++)
        assert(readback[i] == (char)('A' + (i % 26)));

    fail_next_rename = 1;
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == -EIO);
    assert(access(tmp_path, F_OK) != 0);
    f = fopen(path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    for (i = 0; i < sizeof(readback); i++)
        assert(readback[i] == (char)('A' + (i % 26)));

    /* A short write followed by an I/O error must discard the partial temp
     * file and preserve the old destination. */
    memset(payload, 'R', sizeof(payload));
    fail_after_partial_write = 1;
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == -EIO);
    assert(access(tmp_path, F_OK) != 0);
    f = fopen(path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    for (i = 0; i < sizeof(readback); i++)
        assert(readback[i] == (char)('A' + (i % 26)));

    assert(snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", copy_path) > 0);
    fail_next_fsync = 1;
    assert(lavstore_copy_stream(path, copy_path, &copied) == -EIO);
    assert(access(tmp_path, F_OK) != 0);
    f = fopen(copy_path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    for (i = 0; i < sizeof(readback); i++)
        assert(readback[i] == (char)('A' + (i % 26)));

    /* Replacing an existing file keeps the new content readable after the
     * implementation has synced both file data and its directory entry. */
    memset(payload, 'Z', sizeof(payload));
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == 0);
    f = fopen(path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    assert(memcmp(payload, readback, sizeof(payload)) == 0);

    /* If the directory sync fails after rename, report uncertain durability
     * while accurately leaving the replacement visible. */
    memset(payload, 'P', sizeof(payload));
    fsync_failure_countdown = 2;
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == -EIO);
    assert(access(tmp_path, F_OK) != 0);
    f = fopen(path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    assert(memcmp(payload, readback, sizeof(payload)) == 0);

    memset(payload, 'Z', sizeof(payload));
    assert(lavstore_copy_stream(path, copy_path, &copied) == 0);
    assert(copied == sizeof(payload));

    /* An existing non-directory root is an error, not a successful path. */
    assert(snprintf(bad, sizeof(bad), "%s/not-a-directory", temp) > 0);
    f = fopen(bad, "w");
    assert(f != NULL);
    fclose(f);
    assert(setenv("LAVOS_DATA_DIR", bad, 1) == 0);
    assert(lavstore_dir("notes", path, sizeof(path)) == -ENOTDIR);

    unlink(bad);
    unlink(copy_path);
    unlink(path);
    snprintf(bad, sizeof(bad), "%s/notes", temp);
    rmdir(bad);
    rmdir(temp);
    puts("lavstore cases passed");
    return 0;
}
