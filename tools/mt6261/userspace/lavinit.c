/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3C minimal LavOS PID 1 init + SD-backed ROMFS handoff (Stage 3D).
 *
 * Mounts devtmpfs/proc/sysfs, optionally mounts /dev/mmcblk0p1 read-only as
 * ROMFS and executes /mnt/bin/lavsh via vfork()+execve() (Stage 3D SD-backed
 * userspace), falling back to built-in recovery shell if SD is absent/corrupt.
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

static void mount_core_fs(void)
{
	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
}

static int try_mount_sd_rootfs(void)
{
	int tries;
	struct timespec ts = { 0, 100000000L };

	for (tries = 0; tries < 20; tries++) {
		int fd = open("/dev/mmcblk0p1", O_RDONLY);
		if (fd >= 0) {
			close(fd);
			break;
		}
		nanosleep(&ts, NULL);
	}
	if (mount("/dev/mmcblk0p1", "/mnt", "romfs", MS_RDONLY, NULL) == 0) {
		klog("<6>LAVINIT-3C: mounted SD ROMFS at /mnt (ro)\n");
		return 0;
	}
	klog("<4>LAVINIT-3C: SD ROMFS unavailable, staying on recovery root\n");
	return -1;
}

static int run_child_and_wait(const char *path, char *const argv[], char *const envp[])
{
	pid_t pid;
	int status = 0;

	pid = vfork();
	if (pid == 0) {
		execve(path, argv, envp);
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
	return -1;
}

int main(int argc, char **argv, char **envp)
{
	char *sh_argv[] = { "/mnt/bin/lavsh", NULL };
	char *rec_argv[] = { "/bin/lavsh", NULL };
	char *sh_env[] = { "PATH=/mnt/bin:/bin", "HOME=/", "SHELL=/bin/lavsh", NULL };
	struct timespec idle = { 0, 200000000L };

	(void)argc;
	(void)argv;
	(void)envp;

	mount_core_fs();
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>LAVINIT-3C: PID 1 online\n");

	if (try_mount_sd_rootfs() == 0 && access("/mnt/bin/lavsh", X_OK) == 0) {
		klog("<6>LAVINIT-3C: exec /mnt/bin/lavsh from SD ROMFS\n");
		(void)run_child_and_wait("/mnt/bin/lavsh", sh_argv, sh_env);
	}

	if (access("/bin/lavsh", X_OK) == 0) {
		klog("<6>LAVINIT-3C: starting recovery /bin/lavsh\n");
		(void)run_child_and_wait("/bin/lavsh", rec_argv, sh_env);
	}

	/* Reap any remaining zombies safely without exiting PID 1. */
	for (;;) {
		while (waitpid(-1, NULL, WNOHANG) > 0)
			;
		nanosleep(&idle, NULL);
	}
	return 0;
}
