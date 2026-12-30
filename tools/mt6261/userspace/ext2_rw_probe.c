/* SPDX-License-Identifier: GPL-2.0-only */
/* VIRTUAL-ONLY Gate C acceptance probe for Linux guest ext2 read-write over
 * opt-in CONFIG_MMC_MT6261_VIRT_RW (CMD24 single-block PIO).
 *
 * Mounts /dev/mmcblk0p1 RW, verifies seed files, creates/modifies/renames/
 * deletes files and a subdirectory, syncs, unmounts, remounts RO, re-verifies,
 * and unmounts cleanly. Never compiled into ordinary physical LavFlash builds.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int kmsg_fd = -1;

static void klog(const char *msg)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, msg, strlen(msg));
}

static int read_all_str(const char *path, char *buf, size_t cap)
{
	int fd = open(path, O_RDONLY);
	ssize_t n;
	if (fd < 0)
		return -1;
	n = read(fd, buf, cap - 1);
	close(fd);
	if (n < 0)
		return -1;
	buf[n] = '\0';
	return (int)n;
}

static int write_all_str(const char *path, const char *s)
{
	int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	size_t len = strlen(s);
	ssize_t n;
	if (fd < 0)
		return -1;
	n = write(fd, s, len);
	if (n == (ssize_t)len)
		(void)fsync(fd);
	close(fd);
	return n == (ssize_t)len ? 0 : -1;
}

static int check(int cond, const char *ok, const char *fail)
{
	klog(cond ? ok : fail);
	return cond ? 0 : 1;
}

int main(void)
{
	char buf[128] = { 0 };
	int tries, errs = 0;
	struct timespec ts = { 0, 100000000L };

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>EXT2-RW-3D: starting virtual-only guest ext2 RW probe\n");

	for (tries = 0; tries < 30; tries++) {
		int fd = open("/dev/mmcblk0p1", O_RDONLY);
		if (fd >= 0) {
			close(fd);
			break;
		}
		nanosleep(&ts, NULL);
	}

	if (mount("/dev/mmcblk0p1", "/mnt", "ext2", 0, NULL) != 0) {
		snprintf(buf, sizeof(buf), "<3>EXT2-RW-3D: mount RW failed errno=%d\n", errno);
		klog(buf);
		errs++;
		goto out;
	}
	if (read_all_str("/mnt/hello.txt", buf, sizeof(buf)) > 0 &&
	    strcmp(buf, "lavos-ext2-modified-ok\n") == 0) {
		int persisted =
			read_all_str("/mnt/renamed.txt", buf, sizeof(buf)) > 0 &&
			strcmp(buf, "lavos-ext2-write-ok\n") == 0;
		persisted = persisted &&
			read_all_str("/mnt/sub/nested.txt", buf, sizeof(buf)) > 0 &&
			strcmp(buf, "lavos-nested-ok\n") == 0;
		persisted = persisted && access("/mnt/keep.bin", F_OK) != 0 &&
			access("/mnt/created.txt", F_OK) != 0;
		errs += check(persisted,
			      "<6>EXT2-RW-3D: second cold boot persisted files and unlink OK\n",
			      "<3>EXT2-RW-3D: FAIL second cold boot persisted state\n");
		errs += check(umount("/mnt") == 0,
			      "<6>EXT2-RW-3D: second cold boot umount OK\n",
			      "<3>EXT2-RW-3D: FAIL second cold boot umount\n");
		goto out;
	}
	if (strcmp(buf, "lavos-ext2-seed-ok\n") != 0) {
		klog("<3>EXT2-RW-3D: FAIL unexpected preexisting card state\n");
		errs++;
		goto out;
	}
	errs += check(1,
		      "<6>EXT2-RW-3D: seed hello.txt OK\n",
		      "<3>EXT2-RW-3D: FAIL seed hello.txt\n");
	errs += check(write_all_str("/mnt/created.txt", "lavos-ext2-write-ok\n") == 0,
		      "<6>EXT2-RW-3D: create OK\n",
		      "<3>EXT2-RW-3D: FAIL create\n");
	errs += check(write_all_str("/mnt/hello.txt", "lavos-ext2-modified-ok\n") == 0,
		      "<6>EXT2-RW-3D: modify OK\n",
		      "<3>EXT2-RW-3D: FAIL modify\n");
	errs += check(rename("/mnt/created.txt", "/mnt/renamed.txt") == 0,
		      "<6>EXT2-RW-3D: rename OK\n",
		      "<3>EXT2-RW-3D: FAIL rename\n");
	errs += check(mkdir("/mnt/sub", 0755) == 0 &&
		      write_all_str("/mnt/sub/nested.txt", "lavos-nested-ok\n") == 0,
		      "<6>EXT2-RW-3D: mkdir+nested write OK\n",
		      "<3>EXT2-RW-3D: FAIL mkdir+nested write\n");
	errs += check(unlink("/mnt/keep.bin") == 0,
		      "<6>EXT2-RW-3D: unlink OK\n",
		      "<3>EXT2-RW-3D: FAIL unlink\n");

	sync();
	errs += check(umount("/mnt") == 0,
		      "<6>EXT2-RW-3D: umount RW OK\n",
		      "<3>EXT2-RW-3D: FAIL umount RW\n");

	if (mount("/dev/mmcblk0p1", "/mnt", "ext2", MS_RDONLY, NULL) != 0) {
		klog("<3>EXT2-RW-3D: FAIL remount RO\n");
		errs++;
		goto out;
	}
	errs += check(read_all_str("/mnt/hello.txt", buf, sizeof(buf)) > 0 &&
		      strcmp(buf, "lavos-ext2-modified-ok\n") == 0,
		      "<6>EXT2-RW-3D: persisted hello.txt OK\n",
		      "<3>EXT2-RW-3D: FAIL persisted hello.txt\n");
	errs += check(read_all_str("/mnt/renamed.txt", buf, sizeof(buf)) > 0 &&
		      strcmp(buf, "lavos-ext2-write-ok\n") == 0,
		      "<6>EXT2-RW-3D: persisted renamed.txt OK\n",
		      "<3>EXT2-RW-3D: FAIL persisted renamed.txt\n");
	errs += check(read_all_str("/mnt/sub/nested.txt", buf, sizeof(buf)) > 0 &&
		      strcmp(buf, "lavos-nested-ok\n") == 0,
		      "<6>EXT2-RW-3D: persisted sub/nested.txt OK\n",
		      "<3>EXT2-RW-3D: FAIL persisted sub/nested.txt\n");
	errs += check(access("/mnt/keep.bin", F_OK) != 0 &&
		      access("/mnt/created.txt", F_OK) != 0,
		      "<6>EXT2-RW-3D: persisted unlink/rename absence OK\n",
		      "<3>EXT2-RW-3D: FAIL stale file remains\n");
	errs += check(umount("/mnt") == 0,
		      "<6>EXT2-RW-3D: final umount OK\n",
		      "<3>EXT2-RW-3D: FAIL final umount\n");

out:
	klog(errs == 0 ? "<6>EXT2-RW-3D: PASS\n" : "<3>EXT2-RW-3D: FAIL\n");
	for (;;)
		nanosleep(&ts, NULL);
	return errs;
}
