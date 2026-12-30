/* SPDX-License-Identifier: GPL-2.0-only */
/* Virtual-only native Linux guest probe for LavStore reboot persistence. */
#include "lavstore.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <time.h>
#include <unistd.h>

static int kmsg_fd = -1;

static void klog(const char *message)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, message, strlen(message));
}

static int read_file(const char *path, char *buffer, size_t capacity)
{
	int fd = open(path, O_RDONLY);
	ssize_t count;
	if (fd < 0 || capacity < 2)
		return -1;
	count = read(fd, buffer, capacity - 1);
	close(fd);
	if (count < 0)
		return -1;
	buffer[count] = '\0';
	return (int)count;
}

static int check(int condition, const char *ok, const char *fail)
{
	klog(condition ? ok : fail);
	return condition ? 0 : 1;
}

int main(void)
{
	static const char settings[] = "theme=paper\nclock_24h=1\nkey_repeat_ms=375\n";
	static const char note[] = "LavStore survived a virtual Linux reboot.\n";
	char settings_path[128], note_path[128], copy_path[128];
	char buffer[128];
	char line[128];
	lavstore_info_t info;
	uint32_t copied = 0;
	struct timespec delay = { 0, 100000000L };
	int errors = 0;
	int tries;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>LAVSTORE-EXT2: starting virtual-only LavStore probe\n");
	for (tries = 0; tries < 30; tries++) {
		int fd = open("/dev/mmcblk0p1", O_RDONLY | O_NONBLOCK);
		if (fd >= 0) {
			close(fd);
			break;
		}
		nanosleep(&delay, NULL);
	}
	if (mount("/dev/mmcblk0p1", "/mnt", "ext2", 0, NULL) != 0) {
		snprintf(line, sizeof(line),
			 "<3>LAVSTORE-EXT2: mount failed errno=%d\n", errno);
		klog(line);
		errors++;
		goto out;
	}
	(void)setenv("LAVOS_DATA_DIR", "/mnt", 1);
	lavstore_probe(&info);
	errors += check(info.persistent && info.writable &&
			info.tier == LAVSTORE_TIER_DATA,
			"<6>LAVSTORE-EXT2: persistent ext2 tier identified\n",
			"<3>LAVSTORE-EXT2: ext2 tier was not marked persistent\n");
	if (lavstore_path(NULL, "settings.kv", settings_path,
			  sizeof(settings_path)) != 0 ||
	    lavstore_path("notes", "one.txt", note_path,
			  sizeof(note_path)) != 0 ||
	    lavstore_path("notes", "copy.txt", copy_path,
			  sizeof(copy_path)) != 0) {
		klog("<3>LAVSTORE-EXT2: path creation failed\n");
		errors++;
		goto unmount;
	}
	if (access(settings_path, F_OK) != 0) {
		int rc = lavstore_write_atomic(settings_path, settings,
					       sizeof(settings) - 1);
		errors += check(rc == 0,
				"<6>LAVSTORE-EXT2: settings atomic write OK\n",
				"<3>LAVSTORE-EXT2: settings atomic write failed\n");
		rc = lavstore_write_atomic(note_path, note, sizeof(note) - 1);
		errors += check(rc == 0,
				"<6>LAVSTORE-EXT2: note atomic write OK\n",
				"<3>LAVSTORE-EXT2: note atomic write failed\n");
		rc = lavstore_copy_stream(note_path, copy_path, &copied);
		errors += check(rc == 0 && copied == sizeof(note) - 1,
				"<6>LAVSTORE-EXT2: bounded streaming copy OK\n",
				"<3>LAVSTORE-EXT2: streaming copy failed\n");
	} else {
		int valid = read_file(settings_path, buffer, sizeof(buffer)) > 0 &&
			    strcmp(buffer, settings) == 0;
		valid = valid && read_file(note_path, buffer, sizeof(buffer)) > 0 &&
			strcmp(buffer, note) == 0;
		valid = valid && read_file(copy_path, buffer, sizeof(buffer)) > 0 &&
			strcmp(buffer, note) == 0;
		errors += check(valid,
				"<6>LAVSTORE-EXT2: reboot settings and notes persisted\n",
				"<3>LAVSTORE-EXT2: reboot persistence mismatch\n");
	}
	sync();
unmount:
	errors += check(umount("/mnt") == 0,
			"<6>LAVSTORE-EXT2: clean unmount OK\n",
			"<3>LAVSTORE-EXT2: unmount failed\n");
out:
	klog(errors == 0 ? "<6>LAVSTORE-EXT2: PASS\n" :
	     "<3>LAVSTORE-EXT2: FAIL\n");
	for (;;)
		nanosleep(&delay, NULL);
	return errors;
}
