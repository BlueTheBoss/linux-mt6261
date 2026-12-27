/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3C minimal LavOS PID 1 init + SD-backed ROMFS process-root transition.
 *
 * Starts in a tiny RAM initramfs, mounts /dev/mmcblk0p1 read-only as ROMFS,
 * prepares runtime mounts, then moves the SD mount to / and execs the SD copy
 * of LavInit as the same PID 1. If the card or required files are absent or
 * invalid before the mount move, PID 1 stays in RAM recovery.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int kmsg_fd = -1;

static int run_child_and_wait(const char *path, char *const argv[],
			      char *const envp[]);

static void klog(const char *msg)
{
	if (kmsg_fd >= 0)
		(void)write(kmsg_fd, msg, strlen(msg));
}

static int mount_devpts_at(const char *path)
{
	if (mount("devpts", path, "devpts", MS_NOSUID | MS_NOEXEC,
		  "mode=620") != 0)
		return -1;
	return 0;
}

static int mount_core_fs(void)
{
	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	(void)mount("sysfs", "/sys", "sysfs", 0, NULL);
	/* devtmpfs replaces the initramfs /dev tree and need not create pts. */
	if (mkdir("/dev/pts", 0755) != 0 && errno != EEXIST)
		return -1;
	return mount_devpts_at("/dev/pts");
}

static int mount_core_fs_at(const char *root)
{
	char path[64];
	int n;

	n = snprintf(path, sizeof(path), "%s/dev", root);
	if (n <= 0 || (size_t)n >= sizeof(path) ||
	    mount("devtmpfs", path, "devtmpfs", 0, NULL) != 0)
		return -1;
	n = snprintf(path, sizeof(path), "%s/proc", root);
	if (n <= 0 || (size_t)n >= sizeof(path) ||
	    mount("proc", path, "proc", 0, NULL) != 0)
		return -1;
	n = snprintf(path, sizeof(path), "%s/sys", root);
	if (n <= 0 || (size_t)n >= sizeof(path) ||
	    mount("sysfs", path, "sysfs", 0, NULL) != 0)
		return -1;
	n = snprintf(path, sizeof(path), "%s/dev/pts", root);
	if (n <= 0 || (size_t)n >= sizeof(path))
		return -1;
	if (mkdir(path, 0755) != 0 && errno != EEXIST)
		return -1;
	if (mount_devpts_at(path) != 0)
		return -1;
	return 0;
}

static void report_root_identity(void)
{
	struct statfs fs;
	char msg[128];
	int n;

	if (statfs("/", &fs) != 0) {
		klog("<3>LAVINIT-3C: statfs(/) failed\n");
		return;
	}
	n = snprintf(msg, sizeof(msg),
		     "<6>LAVINIT-3C: process-root=/ fs-magic=0x%lx\n",
		     (unsigned long)fs.f_type);
	if (n > 0)
		klog(msg);
}

static int mount_runtime_tmpfs_at(const char *path)
{
	if (mount("tmpfs", path, "tmpfs", MS_NOSUID | MS_NODEV,
		  "size=262144,mode=1777") == 0) {
		klog("<6>LAVINIT-3C: /tmp is 256 KiB capped tmpfs\n");
		return 0;
	}
	klog("<4>LAVINIT-3C: tmpfs /tmp mount failed\n");
	return -1;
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
		if (access("/mnt/bin/lavinit", X_OK) != 0 ||
		    access("/mnt/bin/lavsh", X_OK) != 0) {
			klog("<3>LAVINIT-3C: SD root missing executable init or shell; RAM recovery\n");
			(void)umount("/mnt");
			return -1;
		}
		{
			char *init_argv[] = { "/mnt/bin/lavinit", "--validate-exec", NULL };
			char *shell_argv[] = { "/mnt/bin/lavsh", "--validate-exec", NULL };
			char *check_env[] = { "PATH=/mnt/bin:/bin", "HOME=/", NULL };
			if (run_child_and_wait("/mnt/bin/lavinit", init_argv,
					       check_env) != 0 ||
			    run_child_and_wait("/mnt/bin/lavsh", shell_argv,
					       check_env) != 0) {
				klog("<3>LAVINIT-3C: SD init or shell executable load failed; RAM recovery\n");
				(void)umount("/mnt");
				return -1;
			}
		}
		if (mount_core_fs_at("/mnt") != 0 ||
		    mount_runtime_tmpfs_at("/mnt/tmp") != 0) {
			klog("<3>LAVINIT-3C: SD runtime mounts failed; RAM recovery\n");
			(void)umount("/mnt/tmp");
			(void)umount("/mnt/sys");
			(void)umount("/mnt/proc");
			(void)umount("/mnt/dev");
			(void)umount("/mnt");
			return -1;
		}
		if (chdir("/mnt") != 0 || mount(".", "/", NULL, MS_MOVE, NULL) != 0) {
			klog("<3>LAVINIT-3C: SD process-root transition failed; RAM recovery\n");
			(void)chdir("/");
			(void)umount("/mnt/tmp");
			(void)umount("/mnt/sys");
			(void)umount("/mnt/proc");
			(void)umount("/mnt/dev");
			(void)umount("/mnt");
			return -1;
		}
		if (chroot(".") != 0 || chdir("/") != 0) {
			klog("<3>LAVINIT-3C: SD root attach succeeded but process-root setup failed\n");
			return 1;
		}
		klog("<6>LAVINIT-3C: PID 1 process root changed to SD ROMFS\n");
		report_root_identity();
		{
			char *root_argv[] = { "/bin/lavinit", "--sd-root", NULL };
			char *root_env[] = {
				"PATH=/bin:/sbin", "HOME=/", "SHELL=/bin/lavsh",
				"LAVOS_SD_ROOT=1", NULL
			};
			execve("/bin/lavinit", root_argv, root_env);
		}
		klog("<3>LAVINIT-3C: SD root init exec failed; using SD recovery shell\n");
		return 1;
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
	char *sh_argv[] = { "/bin/lavsh", NULL };
	char *rec_argv[] = { "/bin/lavsh", NULL };
	char *sh_env[] = { "PATH=/bin:/sbin", "HOME=/", "SHELL=/bin/lavsh", NULL };
	struct timespec idle = { 0, 200000000L };
	int primary_root = 0;

	if (argc > 1 && strcmp(argv[1], "--validate-exec") == 0)
		return 0;
	if (envp) {
		int i;
		for (i = 0; envp[i]; i++) {
			if (strcmp(envp[i], "LAVOS_SD_ROOT=1") == 0) {
				primary_root = 1;
				break;
			}
		}
	}

	if (primary_root) {
		kmsg_fd = open("/dev/kmsg", O_WRONLY);
		report_root_identity();
		klog("<6>LAVINIT-3C: running from SD primary root\n");
		(void)run_child_and_wait("/bin/lavsh", sh_argv, sh_env);
	} else {
		int mount_result = mount_core_fs();
		kmsg_fd = open("/dev/kmsg", O_WRONLY);
		if (kmsg_fd >= 0)
			(void)fcntl(kmsg_fd, F_SETFD, FD_CLOEXEC);
		if (mount_result != 0)
			klog("<4>LAVINIT-3C: devpts mount failed; PTY workloads unavailable\n");
		klog("<6>LAVINIT-3C: PID 1 online\n");
		int hardware_acceptance =
			access("/etc/lavos-hardware-acceptance", R_OK) == 0;
		int root_result;
		if (hardware_acceptance) {
			/* The dedicated acceptance initramfs owns LavTest. Keep its
			 * RAM root while exposing ordinary SD reads through devtmpfs;
			 * a user SD root may not contain the diagnostic coordinator.
			 */
			klog("<6>LAVINIT-3C: hardware acceptance RAM root selected; SD remains a block device\n");
			root_result = -1;
		} else {
			root_result = try_mount_sd_rootfs();
		}
		if (root_result == 0) {
			/* The SD copy of LavInit has replaced this PID 1 already. */
			klog("<3>LAVINIT-3C: unexpected return after SD root exec\n");
		} else if (root_result > 0) {
			(void)run_child_and_wait("/bin/lavsh", sh_argv, sh_env);
		}
	}

	/* Keep recovery /bin/lavsh available across USB disconnects/exits. */
	for (;;) {
		while (waitpid(-1, NULL, WNOHANG) > 0)
			;
		if (access("/bin/lavsh", X_OK) == 0) {
			klog("<6>LAVINIT-3C: starting recovery /bin/lavsh\n");
			(void)run_child_and_wait("/bin/lavsh", rec_argv, sh_env);
		}
		nanosleep(&idle, NULL);
	}
	return 0;
}
