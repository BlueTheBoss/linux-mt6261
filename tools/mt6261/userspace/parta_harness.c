/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3 Part A consolidated guest acceptance harness.
 * Runs as PID 1, mounts SD ROMFS at /mnt, and executes via vfork()+execve():
 *   1. /mnt/bin/busybox (hush script, applet dispatch, ls, cat, error case)
 *   2. /mnt/bin/lxf1_probe (LXF1 target runtime)
 *   3. /mnt/bin/lavvm_demo (LavVM target runtime)
 * Logs /proc/meminfo snapshots at each boundary to /dev/kmsg.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int kmsg_fd = -1;

static void klog(const char *msg)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, msg, strlen(msg));
}

static void log_mem(const char *tag)
{
	char buf[128];
	int fd = open("/proc/meminfo", O_RDONLY);
	klog(tag);
	if (fd >= 0) {
		ssize_t n = read(fd, buf, sizeof(buf) - 1);
		close(fd);
		if (n > 0) {
			buf[n] = '\0';
			klog(buf);
		}
	}
}

static int run_cmd(char *const argv[])
{
	char *envp[] = { "PATH=/mnt/bin:/bin", "HOME=/", "TMPDIR=/tmp", NULL };
	pid_t pid;
	int status = 0;

	pid = vfork();
	if (pid == 0) {
		if (kmsg_fd >= 0) {
			dup2(kmsg_fd, 1);
			dup2(kmsg_fd, 2);
		}
		execve(argv[0], argv, envp);
		{
			char eb[96];
			int en = errno;
			int n = snprintf(eb, sizeof(eb), "<3>PARTA: execve(%s) errno=%d\n", argv[0], en);
			if (n > 0 && kmsg_fd >= 0)
				(void)write(kmsg_fd, eb, (size_t)n);
		}
		_exit(127);
	}
	if (pid < 0)
		return -1;
	while (waitpid(pid, &status, 0) < 0) {
		if (errno != EINTR)
			return -1;
	}
	if (WIFEXITED(status))
		return WEXITSTATUS(status);
	if (WIFSIGNALED(status))
		return -(WTERMSIG(status));
	return -1;
}

int main(void)
{
	int tries, errs = 0, rc;
	struct timespec ts = { 0, 100000000L };
	char msg[96];

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	(void)mkdir("/tmp", 0755);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>PARTA: starting consolidated Stage 3 guest acceptance\n");
	log_mem("<6>PARTA: mem_boot:\n");

	for (tries = 0; tries < 20; tries++) {
		int fd = open("/dev/mmcblk0p1", O_RDONLY);
		if (fd >= 0) {
			close(fd);
			break;
		}
		nanosleep(&ts, NULL);
	}
	if (mount("/dev/mmcblk0p1", "/mnt", "romfs", MS_RDONLY, NULL) != 0) {
		klog("<3>PARTA: FAIL mount /dev/mmcblk0p1\n");
		errs++;
	} else {
		klog("<6>PARTA: mounted SD ROMFS at /mnt (ro)\n");
		log_mem("<6>PARTA: mem_mounted:\n");

		/* 1. BusyBox applet dispatch */
		{
			char *a[] = { "/mnt/bin/busybox", "echo", "BB-ECHO-OK", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: busybox echo rc=%d\n", rc);
			klog(msg);
			if (rc != 0) errs++;
		}
		{
			char *a[] = { "/mnt/bin/busybox", "uname", "-a", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: busybox uname rc=%d\n", rc);
			klog(msg);
			if (rc != 0) errs++;
		}
		{
			char *a[] = { "/mnt/bin/busybox", "ls", "/mnt/bin", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: busybox ls rc=%d\n", rc);
			klog(msg);
			if (rc != 0) errs++;
		}
		{
			char *a[] = { "/mnt/bin/busybox", "hush", "-c", "cd /mnt/etc; cat version; false; echo HUSH-RC=$?", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: busybox hush rc=%d\n", rc);
			klog(msg);
			if (rc != 0) errs++;
		}
		{
			char *a[] = { "/mnt/bin/busybox", "no_such_applet", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: busybox bad_applet rc=%d (expect nonzero)\n", rc);
			klog(msg);
			if (rc == 0) errs++;
		}
		log_mem("<6>PARTA: mem_after_busybox:\n");

		/* 2. LXF1 target runtime */
		{
			char *a[] = { "/mnt/bin/lxf1_probe", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: lxf1_probe rc=%d\n", rc);
			klog(msg);
			if (rc != 0) errs++;
		}
		log_mem("<6>PARTA: mem_after_lxf1:\n");

		/* 3. LavVM target runtime */
		{
			char *a[] = { "/mnt/bin/lavvm_demo", NULL };
			rc = run_cmd(a);
			snprintf(msg, sizeof(msg), "<6>PARTA: lavvm_demo rc=%d\n", rc);
			klog(msg);
			if (rc != 0) errs++;
		}
		log_mem("<6>PARTA: mem_after_lavvm:\n");
	}

	klog(errs == 0 ? "<6>PARTA: PASS\n" : "<3>PARTA: FAIL\n");
	for (;;)
		nanosleep(&ts, NULL);
	return errs;
}
