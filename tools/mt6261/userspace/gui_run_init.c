/* SPDX-License-Identifier: GPL-2.0-only
 * gui_run_init.c - PID 1 runner for isolated LavOS Stage 4/5 GUI dev image.
 *
 * Mounts devtmpfs, proc, sysfs, tmpfs; records /proc/meminfo baseline to
 * /dev/kmsg; executes /bin/lavshell; and provides a clean recovery loop
 * (spawning /bin/lavsh if present, otherwise idle pause with kmsg marker).
 */
#include <fcntl.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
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
	char line[128];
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
	if (WIFEXITED(status))
		snprintf(line, sizeof(line), "<6>GUI-RUN: %s exit=%d\n", path, WEXITSTATUS(status));
	else if (WIFSIGNALED(status))
		snprintf(line, sizeof(line), "<3>GUI-RUN: %s sig=%d\n", path, WTERMSIG(status));
	else
		snprintf(line, sizeof(line), "<3>GUI-RUN: %s status=0x%x\n", path, status);
	klog(line);
	return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

#ifdef LAVOS_VIRT_SD_RW_TIMER_DIAGNOSTIC
static int write_virtual_marker(const char *name, const char *value)
{
	char path[96];
	int fd, n;
	size_t len;

	n = snprintf(path, sizeof(path), "/mnt/sd/%s", name);
	if (n <= 0 || (size_t)n >= sizeof(path))
		return -1;
	fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (fd < 0)
		return -1;
	len = strlen(value);
	if (write(fd, value, len) != (ssize_t)len || fsync(fd) != 0) {
		close(fd);
		return -1;
	}
	close(fd);
	return 0;
}

static int run_gui_virtual_timer_diagnostic(char *const argv[])
{
	struct timespec start, now, delay = { 0, 100000000L };
	char report[64];
	pid_t pid;
	unsigned int steps;
	long long elapsed_ms = 0;

	klog("<6>GUI-RUN: exec /bin/lavshell\n");
	pid = vfork();
	if (pid == 0) {
		int kfd = open("/dev/kmsg", O_WRONLY);
		if (kfd >= 0) {
			dup2(kfd, 1);
			dup2(kfd, 2);
			if (kfd > 2)
				close(kfd);
		}
		execve(argv[0], argv, NULL);
		_exit(127);
	}
	if (pid < 0)
		return -1;
	if (write_virtual_marker(".lavos-gui-after-exec", "GUI child exec returned to PID 1\n") != 0)
		return -1;
	if (clock_gettime(CLOCK_MONOTONIC, &start) != 0)
		return -1;
	for (steps = 0; steps < 500; steps++) {
		(void)nanosleep(&delay, NULL);
		if (clock_gettime(CLOCK_MONOTONIC, &now) != 0)
			return -1;
		elapsed_ms = (long long)(now.tv_sec - start.tv_sec) * 1000LL +
			(long long)(now.tv_nsec - start.tv_nsec) / 1000000LL;
		if (elapsed_ms >= 45000)
			break;
	}
	snprintf(report, sizeof(report), "steps=%u elapsed_ms=%lld\n",
		 steps + 1, elapsed_ms);
	if (write_virtual_marker(".lavos-gui-timer-wait", report) != 0)
		return -1;
	sync();
	if (umount("/mnt/sd") != 0)
		return -1;
	klog("<6>GUI-RUN: virtual timer diagnostic synced and unmounted\n");
	return 0;
}
#endif

static void mount_sd_read_only(void)
{
	int fd;
	char line[128];
	unsigned long ext2_flags = MS_RDONLY;

#ifdef LAVOS_VIRT_SD_RW_ACCEPTANCE
	/* This bFLT is packaged only into an explicitly virtual-write kernel
	 * fixture. Production and hardware acceptance initramfs stay read-only. */
	ext2_flags = 0;
#endif

	if ((mkdir("/mnt", 0755) != 0 && errno != EEXIST) ||
	    (mkdir("/mnt/sd", 0755) != 0 && errno != EEXIST)) {
		klog("<4>GUI-RUN: cannot prepare /mnt/sd; storage unavailable\n");
		return;
	}
	fd = open("/dev/mmcblk0p1", O_RDONLY | O_NONBLOCK);
	if (fd < 0) {
		klog("<6>GUI-RUN: no SD partition; using volatile data fallback\n");
		return;
	}
	close(fd);
	if (mount("/dev/mmcblk0p1", "/mnt/sd", "ext2", ext2_flags, NULL) == 0) {
#ifdef LAVOS_VIRT_SD_RW_ACCEPTANCE
		klog("<6>GUI-RUN: SD ext2 mounted read-write (virtual acceptance only)\n");
#else
		klog("<6>GUI-RUN: SD ext filesystem mounted read-only at /mnt/sd\n");
#endif
		return;
	}
	if (mount("/dev/mmcblk0p1", "/mnt/sd", "vfat", MS_RDONLY, NULL) == 0) {
		klog("<6>GUI-RUN: SD FAT filesystem mounted read-only at /mnt/sd\n");
		return;
	}
	snprintf(line, sizeof(line),
		 "<4>GUI-RUN: SD filesystem unsupported or invalid (errno=%d); data stays volatile\n",
		 errno);
	klog(line);
}

static pid_t start_usb_recovery_shell(char *const argv[])
{
	int sfd = open("/dev/ttyGS0", O_RDWR);
	pid_t pid;
	int status;

	if (sfd < 0) {
		klog("<3>GUI-RUN: USB recovery shell unavailable (no ttyGS0)\n");
		return -1;
	}
	pid = vfork();
	if (pid == 0) {
		dup2(sfd, 0);
		dup2(sfd, 1);
		dup2(sfd, 2);
		if (sfd > 2)
			close(sfd);
		execve("/bin/lavsh", argv, NULL);
		_exit(127);
	}
	close(sfd);
	if (pid <= 0) {
		klog("<3>GUI-RUN: USB recovery shell spawn failed\n");
		return -1;
	}
	if (waitpid(pid, &status, WNOHANG) == 0)
		klog("<6>GUI-RUN: USB recovery shell started\n");
	else {
		klog("<3>GUI-RUN: USB recovery shell exec failed\n");
		return -1;
	}
	return pid;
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
	pid_t shell_pid;
	int rc;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	if (mkdir("/dev/pts", 0755) != 0 && errno != EEXIST)
		klog("<3>GUI-RUN: mkdir /dev/pts failed; PTY unavailable\n");
	else if (mount("devpts", "/dev/pts", "devpts", MS_NOSUID | MS_NOEXEC,
		       "mode=620") != 0)
		klog("<3>GUI-RUN: devpts mount failed; PTY unavailable\n");
	else
		klog("<6>GUI-RUN: devpts mounted\n");
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	(void)mount("tmpfs", "/tmp", "tmpfs", 0, "size=262144");
	mount_sd_read_only();
	dump_meminfo("pre-gui");
	shell_pid = start_usb_recovery_shell(argv_sh);

	{
		char summary[160];
		int fb_ok = 0, kpd_ok = 0, fb_err = 0, free_kb = -1, tot_kb = -1;
		int tfd = open("/dev/fb0", O_RDWR);
		if (tfd >= 0) { fb_ok = 1; close(tfd); } else { fb_err = -tfd; }
		tfd = open("/dev/input/event0", O_RDONLY | O_NONBLOCK);
		if (tfd >= 0) { kpd_ok = 1; close(tfd); }

#ifdef LAVOS_VIRT_SD_RW_TIMER_DIAGNOSTIC
		rc = run_gui_virtual_timer_diagnostic(argv_gui);
#else
		rc = run_bin("/bin/lavshell", argv_gui);
#endif

		{
			FILE *mf = fopen("/proc/meminfo", "r");
			char ml[80];
			if (mf) {
				while (fgets(ml, sizeof(ml), mf)) {
					unsigned long v = 0;
					if (sscanf(ml, "MemTotal: %lu kB", &v) == 1) tot_kb = (int)v;
					if (sscanf(ml, "MemFree: %lu kB", &v) == 1) free_kb = (int)v;
				}
				fclose(mf);
			}
		}

		if (shell_pid > 0 && waitpid(shell_pid, NULL, WNOHANG) == shell_pid) {
			klog("<3>GUI-RUN: USB recovery shell exited after GUI return\n");
			shell_pid = start_usb_recovery_shell(argv_sh);
		}

		/* Keep final diagnostic summary on the bottom lines of the LCD */
		snprintf(summary, sizeof(summary),
			 "<6>FB=%d(e%d) KPD=%d RC=%d\n<6>MEM=%d/%dK\n",
			 fb_ok, fb_err, kpd_ok, rc, free_kb, tot_kb);
		klog(summary);
		klog("<6>GUI-RUN: COMPLETE\n");
	}
	for (;;)
		pause();
	return 0;
}
