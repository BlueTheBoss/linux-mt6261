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

int main(void)
{
    char temp[] = "/tmp/lavstore-test-XXXXXX";
    char bad[256];
    char path[256];
    char copy_path[256];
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

    /* Replacing an existing file keeps the new content readable after the
     * implementation has synced both file data and its directory entry. */
    memset(payload, 'Z', sizeof(payload));
    assert(lavstore_write_atomic(path, payload, sizeof(payload)) == 0);
    f = fopen(path, "rb");
    assert(f != NULL);
    assert(fread(readback, 1, sizeof(readback), f) == sizeof(readback));
    fclose(f);
    assert(memcmp(payload, readback, sizeof(payload)) == 0);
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
