/* SPDX-License-Identifier: GPL-2.0-only
 * gui_run_init.c - PID 1 runner for isolated LavOS Stage 4/5 GUI dev image.
 *
 * Mounts devtmpfs, proc, sysfs, tmpfs; records /proc/meminfo baseline to
 * /dev/kmsg; executes /bin/lavshell; and provides a clean recovery loop
 * (spawning /bin/lavsh if present, otherwise idle pause with kmsg marker).
 */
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
		snprintf(out, sizeof(out), "<4>GUI-MEM[%s]: /proc/meminfo unavailable\n", tag);
		klog(out);
		return;
	}
	while (fgets(line, sizeof(line), f)) {
		if (strncmp(line, "MemTotal:", 9) == 0 ||
		    strncmp(line, "MemFree:", 8) == 0 ||
		    strncmp(line, "MemAvailable:", 13) == 0 ||
		    strncmp(line, "Slab:", 5) == 0 ||
		    strncmp(line, "Buffers:", 8) == 0 ||
		    strncmp(line, "Cached:", 7) == 0) {
			snprintf(out, sizeof(out), "<6>GUI-MEM[%s]: %s", tag, line);
			klog(out);
		}
	}
	fclose(f);
}

static int run_bin(const char *path, char *const argv[])
{
	char line[96];
	int status = -1;
	pid_t pid;

	snprintf(line, sizeof(line), "<6>GUI-RUN: exec %s\n", path);
	klog(line);
	pid = vfork();
	if (pid == 0) {
		int kfd = open("/dev/kmsg", O_WRONLY);
		if (kfd >= 0) {
			dup2(kfd, 1);
			dup2(kfd, 2);
			if (kfd > 2)
				close(kfd);
		}
		execve(path, argv, NULL);
		_exit(127);
	}
	if (pid > 0)
		waitpid(pid, &status, 0);
	snprintf(line, sizeof(line), "<6>GUI-RUN: %s rc=%d\n",
		 path, WIFEXITED(status) ? WEXITSTATUS(status) : -1);
	klog(line);
	return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

int main(void)
{
	char *const argv_gui[] = {
		"/bin/lavshell",
		"--fb", "/dev/fb0",
		"--evdev", "/dev/input/event0",
		NULL
	};
	char *const argv_sh[] = { "/bin/lavsh", NULL };
	struct stat st;
	int rc;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	(void)mount("tmpfs", "/tmp", "tmpfs", 0, "size=262144");

	klog("<6>GUI-RUN: LavOS Stage 4/5 GUI dev init started\n");
	dump_meminfo("PRE-GUI");

	rc = run_bin("/bin/lavshell", argv_gui);
	dump_meminfo("POST-GUI");

	if (rc == 0)
		klog("<6>GUI-RUN: lavshell exited cleanly\n");
	else
		klog("<3>GUI-RUN: lavshell exited with error; entering recovery\n");

	if (stat("/bin/lavsh", &st) == 0) {
		klog("<6>GUI-RUN: spawning /bin/lavsh recovery\n");
		(void)run_bin("/bin/lavsh", argv_sh);
	}

	klog("<6>GUI-RUN: COMPLETE\n");
	for (;;)
		pause();
	return 0;
}
