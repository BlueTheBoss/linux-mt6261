/* SPDX-License-Identifier: GPL-2.0-only
 * lavstore.h - Shared storage-tier resolution, atomic writes, and streaming copy.
 */
#ifndef LAVSTORE_H
#define LAVSTORE_H

#include <stddef.h>
#include <stdint.h>

typedef enum {
    LAVSTORE_TIER_RAM_VOLATILE = 0,
    LAVSTORE_TIER_DATA         = 1,
    LAVSTORE_TIER_SD           = 2,
} lavstore_tier_t;

typedef struct {
    lavstore_tier_t tier;
    uint8_t persistent;  /* 1 only when backed by a separate RW mount (/mnt/sd or /data) */
    uint8_t writable;    /* 1 when target root is writable */
    char root[64];
} lavstore_info_t;

/* Resolve active data root. Only writable, separate ext/FAT mounts set
 * persistent; unknown and volatile filesystems stay nonpersistent. */
void lavstore_probe(lavstore_info_t *out);

/* Human-readable short label for UI ("SD RW", "DATA RW", "RAM tmp"). */
const char *lavstore_tier_label(const lavstore_info_t *info);

/* Build <root>[/<subdir>]/<name>, ensuring parent dirs exist. Rejects traversal. */
int lavstore_path(const char *subdir, const char *name, char *out, size_t cap);

/* Build directory path <root>[/<subdir>], creating it if missing. */
int lavstore_dir(const char *subdir, char *out, size_t cap);

/* Atomic write via <path>.tmp + fsync + close + rename + parent sync.
 * Returns 0 or -errno. A parent-sync error may be reported after rename. */
int lavstore_write_atomic(const char *path, const void *data, size_t len);

/* Streaming copy with bounded 512 B buffer and atomic replace. Returns 0 or -errno. */
int lavstore_copy_stream(const char *src_path, const char *dst_path, uint32_t *out_bytes);

#endif /* LAVSTORE_H */
