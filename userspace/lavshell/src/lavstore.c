/* SPDX-License-Identifier: GPL-2.0-only
 * lavstore.c - Shared storage-tier resolution, atomic writes, and streaming copy.
 */
#include "lavstore.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/vfs.h>
#include <unistd.h>

static int is_valid_segment(const char *s)
{
    if (!s || !s[0]) return 0;
    if (strcmp(s, ".") == 0 || strcmp(s, "..") == 0) return 0;
    if (strchr(s, '/') != NULL) return 0;
    return 1;
}

static int probe_separate_mount(const char *path, int *out_rw)
{
    struct statvfs root_vfs, vfs;
    struct statfs fs;
    if (statvfs(path, &vfs) != 0 || vfs.f_frsize == 0 ||
        statfs(path, &fs) != 0 || statvfs("/", &root_vfs) != 0)
        return 0;
    /* A distinct mount can still be volatile. Recognize only the block
     * filesystems selected for LavOS data; unknown types remain nonpersistent. */
    if ((unsigned long)fs.f_type != 0x0000ef53UL && /* ext2/3/4 */
        (unsigned long)fs.f_type != 0x00004d44UL)   /* FAT/MSDOS */
        return 0;
    if (vfs.f_fsid == root_vfs.f_fsid)
        return 0;
    if (out_rw)
        *out_rw = (vfs.f_flag & ST_RDONLY) ? 0 : 1;
    return 1;
}

void lavstore_probe(lavstore_info_t *out)
{
    const char *env;
    int rw = 0;

    if (!out) return;
    memset(out, 0, sizeof(*out));

    env = getenv("LAVOS_DATA_DIR");
    if (env && env[0]) {
        struct statvfs vfs;
        /* Do not silently truncate a configured mount path into a different
         * directory. A path outside the fixed root buffer is invalid here. */
        if (strlen(env) >= sizeof(out->root) || statvfs(env, &vfs) != 0) {
            snprintf(out->root, sizeof(out->root), "/tmp/lavos_data");
            out->tier = LAVSTORE_TIER_RAM_VOLATILE;
            out->persistent = 0;
            out->writable = 1;
            return;
        }
        snprintf(out->root, sizeof(out->root), "%.63s", env);
        out->tier = LAVSTORE_TIER_DATA;
        out->writable = (vfs.f_flag & ST_RDONLY) ? 0 : 1;
        out->persistent = out->writable && probe_separate_mount(env, &rw) && rw;
        return;
    }

    if (probe_separate_mount("/mnt/sd", &rw) && rw) {
        snprintf(out->root, sizeof(out->root), "/mnt/sd/lavos");
        out->tier = LAVSTORE_TIER_SD;
        out->persistent = 1;
        out->writable = 1;
        return;
    }

    if (probe_separate_mount("/data", &rw) && rw) {
        snprintf(out->root, sizeof(out->root), "/data");
        out->tier = LAVSTORE_TIER_DATA;
        out->persistent = 1;
        out->writable = 1;
        return;
    }

    snprintf(out->root, sizeof(out->root), "/tmp/lavos_data");
    out->tier = LAVSTORE_TIER_RAM_VOLATILE;
    out->persistent = 0;
    out->writable = 1;
}

const char *lavstore_tier_label(const lavstore_info_t *info)
{
    if (!info) return "--";
    if (!info->writable) return "RO";
    if (info->tier == LAVSTORE_TIER_DATA && !info->persistent)
        return "VOLATILE";
    switch (info->tier) {
    case LAVSTORE_TIER_SD:   return "SD RW";
    case LAVSTORE_TIER_DATA: return "DATA RW";
    default:                 return "RAM tmp";
    }
}

static int ensure_dir(const char *path)
{
    struct stat st;
    if (mkdir(path, 0755) == 0)
        return 0;
    if (errno != EEXIST)
        return -errno;
    if (stat(path, &st) != 0)
        return -errno;
    if (!S_ISDIR(st.st_mode))
        return -ENOTDIR;
    return 0;
}

/* Persist a completed rename across a sudden loss of power. Syncing the
 * temporary file alone does not make the directory entry durable. */
static int sync_parent_directory(const char *path)
{
	char parent[192];
	const char *slash;
	size_t len;
	int fd, rc, saved_errno;

	if (!path || !path[0]) return -EINVAL;
	slash = strrchr(path, '/');
	if (!slash) {
		strcpy(parent, ".");
	} else if (slash == path) {
		strcpy(parent, "/");
	} else {
		len = (size_t)(slash - path);
		if (len >= sizeof(parent)) return -ENAMETOOLONG;
		memcpy(parent, path, len);
		parent[len] = '\0';
	}

	fd = open(parent, O_RDONLY);
	if (fd < 0) return -errno;
	rc = fsync(fd);
	saved_errno = errno;
	if (close(fd) != 0 && rc == 0) {
		rc = -1;
		saved_errno = errno;
	}
	return rc == 0 ? 0 : -(saved_errno ? saved_errno : EIO);
}

int lavstore_dir(const char *subdir, char *out, size_t cap)
{
    lavstore_info_t info;
    int n;
    if (!out || cap == 0) return -EINVAL;
    lavstore_probe(&info);
    {
        int rc = ensure_dir(info.root);
        if (rc != 0) return rc;
    }
    if (!subdir || !subdir[0]) {
        n = snprintf(out, cap, "%s", info.root);
    } else {
        if (!is_valid_segment(subdir)) return -EINVAL;
        n = snprintf(out, cap, "%s/%s", info.root, subdir);
    }
    if (n < 0 || (size_t)n >= cap) return -ENAMETOOLONG;
    if (subdir && subdir[0]) {
        int rc = ensure_dir(out);
        if (rc != 0) return rc;
    }
    return 0;
}

int lavstore_path(const char *subdir, const char *name, char *out, size_t cap)
{
    char dir[128];
    int rc, n;
    if (!out || cap == 0 || !is_valid_segment(name)) return -EINVAL;
    rc = lavstore_dir(subdir, dir, sizeof(dir));
    if (rc != 0) return rc;
    n = snprintf(out, cap, "%s/%s", dir, name);
    if (n < 0 || (size_t)n >= cap) return -ENAMETOOLONG;
    return 0;
}

int lavstore_write_atomic(const char *path, const void *data, size_t len)
{
    char tmp[192];
    const uint8_t *p = (const uint8_t *)data;
    size_t off = 0;
    int tlen, fd;

    if (!path || !path[0]) return -EINVAL;
    tlen = snprintf(tmp, sizeof(tmp), "%s.tmp", path);
    if (tlen < 0 || (size_t)tlen >= sizeof(tmp))
        return -ENAMETOOLONG;

    fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        return -errno;

    while (off < len) {
        ssize_t w = write(fd, p + off, len - off);
        if (w < 0) {
            if (errno == EINTR) continue;
            int err = errno ? errno : EIO;
            close(fd);
            unlink(tmp);
            return -err;
        }
        if (w == 0) {
            close(fd);
            unlink(tmp);
            return -EIO;
        }
        off += (size_t)w;
    }

    if (fsync(fd) != 0) {
        int err = errno ? errno : EIO;
        close(fd);
        unlink(tmp);
        return -err;
    }
    if (close(fd) != 0) {
        int err = errno ? errno : EIO;
        unlink(tmp);
        return -err;
    }
    if (rename(tmp, path) != 0) {
        int err = errno ? errno : EIO;
        unlink(tmp);
        return -err;
    }
	return sync_parent_directory(path);
}

int lavstore_copy_stream(const char *src_path, const char *dst_path, uint32_t *out_bytes)
{
    char tmp[192];
    uint8_t buf[512];
    int sfd, dfd, tlen;
    uint32_t total = 0;

    if (!src_path || !dst_path || !src_path[0] || !dst_path[0])
        return -EINVAL;
    tlen = snprintf(tmp, sizeof(tmp), "%s.tmp", dst_path);
    if (tlen < 0 || (size_t)tlen >= sizeof(tmp))
        return -ENAMETOOLONG;

    sfd = open(src_path, O_RDONLY);
    if (sfd < 0)
        return -errno;
    dfd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (dfd < 0) {
        int err = errno ? errno : EIO;
        close(sfd);
        return -err;
    }

    for (;;) {
        ssize_t n = read(sfd, buf, sizeof(buf));
        if (n < 0) {
            if (errno == EINTR) continue;
            int err = errno ? errno : EIO;
            close(sfd); close(dfd); unlink(tmp);
            return -err;
        }
        if (n == 0) break;
        ssize_t off = 0;
        while (off < n) {
            ssize_t w = write(dfd, buf + off, (size_t)(n - off));
            if (w < 0) {
                if (errno == EINTR) continue;
                int err = errno ? errno : EIO;
                close(sfd); close(dfd); unlink(tmp);
                return -err;
            }
            if (w == 0) {
                close(sfd); close(dfd); unlink(tmp);
                return -EIO;
            }
            off += w;
        }
        total += (uint32_t)n;
    }

    close(sfd);
    if (fsync(dfd) != 0) {
        int err = errno ? errno : EIO;
        close(dfd); unlink(tmp);
        return -err;
    }
    if (close(dfd) != 0) {
        int err = errno ? errno : EIO;
        unlink(tmp);
        return -err;
    }
    if (rename(tmp, dst_path) != 0) {
        int err = errno ? errno : EIO;
        unlink(tmp);
        return -err;
    }
	{
		int rc = sync_parent_directory(dst_path);
		if (rc != 0) return rc;
	}
    if (out_bytes)
        *out_bytes = total;
    return 0;
}
