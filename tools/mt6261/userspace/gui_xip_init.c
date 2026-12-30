/* SPDX-License-Identifier: GPL-2.0-only
 * gui_xip_init.c - PID 1 runner for unified LavOS Kernel XIP + App XIP GUI.
 *
 * Mounts devtmpfs, devpts, proc, sysfs, tmpfs, and read-only NOR ROMFS (/dev/mtd0)
 * at /apps; records /proc/meminfo metrics to /dev/kmsg; starts USB recovery shell
 * if /dev/ttyGS0 exists; and launches full LavShell GOTPIC XIP directly from NOR.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static void klog(const char *msg)
{
	int fd = open("/dev/kmsg", O_WRONLY);
	if (fd >= 0) {
		(void)write(fd, msg, strlen(msg));
		close(fd);
	}
}

static void dump_meminfo(const char *tag)
{
	FILE *f = fopen("/proc/meminfo", "r");
	char line[96], out[128];
	if (!f) {
		snprintf(out, sizeof(out), "<4>CAMPA-MEM[%s]: unavailable\n", tag);
		klog(out);
		return;
	}
	while (fgets(line, sizeof(line), f)) {
		if (strncmp(line, "MemTotal:", 9) == 0 ||
		    strncmp(line, "MemFree:", 8) == 0 ||
		    strncmp(line, "MemAvailable:", 13) == 0 ||
		    strncmp(line, "Slab:", 5) == 0 ||
		    strncmp(line, "SReclaimable:", 13) == 0 ||
		    strncmp(line, "SUnreclaim:", 11) == 0 ||
		    strncmp(line, "KernelStack:", 12) == 0 ||
		    strncmp(line, "Unevictable:", 12) == 0 ||
		    strncmp(line, "MmapCopy:", 9) == 0) {
			snprintf(out, sizeof(out), "<6>CAMPA-MEM[%s]: %s", tag, line);
			klog(out);
		}
	}
	fclose(f);
}

static pid_t start_usb_recovery_shell(void)
{
	int sfd = open("/dev/ttyGS0", O_RDWR);
	pid_t pid;
	int status = 0;

	if (sfd < 0) {
		klog("<6>CAMPA-RUN: /dev/ttyGS0 unavailable\n");
		return -1;
	}
	pid = vfork();
	if (pid == 0) {
		char *const argv_sh[] = { "/bin/lavsh", NULL };
		char *const envp[] = { "PATH=/bin:/sbin", "TERM=vt100", NULL };
		(void)setsid();
		(void)dup2(sfd, STDIN_FILENO);
		(void)dup2(sfd, STDOUT_FILENO);
		(void)dup2(sfd, STDERR_FILENO);
		if (sfd > STDERR_FILENO)
			close(sfd);
		execve("/bin/lavsh", argv_sh, envp);
		_exit(127);
	}
	close(sfd);
	if (pid > 0 && waitpid(pid, &status, WNOHANG) == 0) {
		klog("<6>CAMPA-RUN: USB recovery shell started\n");
		return pid;
	}
	klog("<4>CAMPA-RUN: USB recovery shell spawn failed\n");
	return -1;
}

int main(void)
{
	const char *app_path = "/apps/bin/xip_tiny_pic_xip.bflt";
	char msg[160];
	pid_t pid;
	int status = 0;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	if (mkdir("/dev/pts", 0755) == 0 || errno == EEXIST)
		(void)mount("devpts", "/dev/pts", "devpts", MS_NOSUID | MS_NOEXEC, "mode=620");
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	(void)mount("tmpfs", "/tmp", "tmpfs", 0, "size=262144");
	(void)mkdir("/apps", 0555);

	dump_meminfo("PRE-MOUNT");

	if (mount("/dev/mtd0", "/apps", "romfs", MS_RDONLY, NULL) != 0) {
		int e1 = errno;
		if (mount("mtd0", "/apps", "romfs", MS_RDONLY, NULL) != 0) {
			snprintf(msg, sizeof(msg),
				 "<3>CAMPA-RUN: ROMFS mount failed (/dev/mtd0 err=%d, mtd0 err=%d)\n",
				 e1, errno);
			klog(msg);
			for (;;)
				pause();
		}
	}
	klog("<6>CAMPA-RUN: mounted read-only NOR ROMFS at /apps\n");
	(void)start_usb_recovery_shell();

	dump_meminfo("PRE-GUI");

	snprintf(msg, sizeof(msg), "<6>CAMPA-RUN: launching %s\n", app_path);
	klog(msg);
	pid = vfork();
	if (pid == 0) {
		char *const argv_gui[] = {
			(char *)app_path,
			"--fb", "/dev/fb0",
			"--evdev", "/dev/input/event0",
			NULL
		};
		char *const envp[] = {
			"PATH=/bin:/sbin:/apps/bin",
			"LAVOS_SETTINGS_PATH=/tmp/settings.kv",
			"TERM=vt100",
			NULL
		};
		execve(app_path, argv_gui, envp);
		_exit(127);
	}
	if (pid > 0) {
		(void)waitpid(pid, &status, 0);
		snprintf(msg, sizeof(msg), "<6>CAMPA-RUN: GUI exited status=%d\n",
			 WIFEXITED(status) ? WEXITSTATUS(status) : -1);
		klog(msg);
	} else {
		snprintf(msg, sizeof(msg), "<3>CAMPA-RUN: vfork failed err=%d\n", errno);
		klog(msg);
	}
	dump_meminfo("POST-GUI");
	klog("<6>CAMPA-RUN: COMPLETE\n");
	for (;;)
		pause();
	return 0;
}
