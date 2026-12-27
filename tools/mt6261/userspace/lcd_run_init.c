/* SPDX-License-Identifier: GPL-2.0-only
 * lcd_run_init.c - PID 1 runner to execute fb_rect_test and lavfb_bench
 * inside actual Linux and emit results to /dev/kmsg (LCD-RUN-01 / LCD-RUN-02).
 */
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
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

static int run_bin(const char *path, char *const argv[])
{
	char line[96];
	int status = -1;
	pid_t pid;

	snprintf(line, sizeof(line), "<6>LCD-RUN: exec %s\n", path);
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
	snprintf(line, sizeof(line), "<6>LCD-RUN: %s rc=%d\n",
		 path, WIFEXITED(status) ? WEXITSTATUS(status) : -1);
	klog(line);
	return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

int main(void)
{
	char *const argv_rect[] = { "/bin/fb_rect_test", NULL };
	char *const argv_bench[] = { "/bin/lavfb_bench", "/dev/fb0", "1", NULL };
	int r1, r2;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	r1 = run_bin("/bin/fb_rect_test", argv_rect);
	r2 = run_bin("/bin/lavfb_bench", argv_bench);
	if (r1 == 0 && r2 == 0)
		klog("<6>LCD-RUN: ALL-PASS\n");
	else
		klog("<3>LCD-RUN: FAIL\n");
	for (;;)
		pause();
	return 0;
}
