/* SPDX-License-Identifier: GPL-2.0-only
 * timing_diag_init.c - Headless (no GUI) RAM-boot timing diagnostic PID 1.
 *
 * Never touches LCD PIO or flash. Opens /dev/ttyGS0, dumps kernel telemetry,
 * runs /bin/lavtime 20, then execs /bin/lavsh for interactive inspection.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static void write_all(int fd, const char *s, size_t n)
{
	while (n > 0) {
		ssize_t w = write(fd, s, n);
		if (w <= 0)
			break;
		s += w;
		n -= (size_t)w;
	}
}

static void emit(int fd, const char *s)
{
	if (fd >= 0)
		write_all(fd, s, strlen(s));
}

static void dump_file(int out_fd, const char *title, const char *path)
{
	char buf[256];
	int fd = open(path, O_RDONLY);
	emit(out_fd, "\n=== ");
	emit(out_fd, title);
	emit(out_fd, " ===\n");
	if (fd < 0) {
		emit(out_fd, "(open failed)\n");
		return;
	}
	for (;;) {
		ssize_t n = read(fd, buf, sizeof(buf));
		if (n <= 0)
			break;
		if (out_fd >= 0)
			write_all(out_fd, buf, (size_t)n);
	}
	close(fd);
}

static void run_lavtime(int out_fd, const char *samples)
{
	pid_t pid;
	int status = 0;

	emit(out_fd, "\n=== LAVTIME ");
	emit(out_fd, samples);
	emit(out_fd, " ===\n");
	pid = vfork();
	if (pid == 0) {
		char *const argv[] = { "/bin/lavtime", (char *)samples, NULL };
		char *const envp[] = { "PATH=/bin:/sbin", NULL };
		if (out_fd >= 0) {
			dup2(out_fd, 1);
			dup2(out_fd, 2);
			if (out_fd > 2)
				close(out_fd);
		}
		execve("/bin/lavtime", argv, envp);
		_exit(127);
	}
	if (pid > 0)
		(void)waitpid(pid, &status, 0);
}

int main(void)
{
	int sfd = -1;
	int i;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	(void)mount("tmpfs", "/tmp", "tmpfs", 0, "size=131072");

	/* Wait for /dev/ttyGS0 to become ready. */
	for (i = 0; i < 60; i++) {
		sfd = open("/dev/ttyGS0", O_RDWR);
		if (sfd >= 0)
			break;
		sleep(1);
	}
	if (sfd >= 0) {
		/* Dump initial snapshot immediately, then repeat on any Enter key. */
		dump_file(sfd, "VERSION", "/proc/version");
		dump_file(sfd, "MEMINFO", "/proc/meminfo");
		dump_file(sfd, "TIMING", "/proc/mt6261-timing");
		dump_file(sfd, "INTERRUPTS", "/proc/interrupts");
		dump_file(sfd, "UPTIME", "/proc/uptime");
		run_lavtime(sfd, "10");

		dup2(sfd, 0);
		dup2(sfd, 1);
		dup2(sfd, 2);
		if (sfd > 2)
			close(sfd);
		{
			char *const argv_sh[] = { "/bin/lavsh", NULL };
			char *const envp[] = { "PATH=/bin:/sbin", "TERM=vt100", NULL };
			execve("/bin/lavsh", argv_sh, envp);
		}
	}
	for (;;)
		pause();
	return 0;
}
