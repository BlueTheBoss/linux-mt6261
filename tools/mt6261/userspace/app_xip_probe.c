/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual Linux ROMFS MTD and repeated freestanding bFLT XIP guest probe. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define APP_PATH "/xip/bin/xip_tiny_pic_xip.bflt"
#define BUSYBOX_PIPELINE_SCRIPT \
	"echo APP-XIP-PIPELINE-OK | grep APP-XIP-PIPELINE-OK"

static int log_fd = -1;

static void klog(const char *text)
{
	if (log_fd >= 0)
		(void)write(log_fd, text, strlen(text));
}

static int run_app(int iteration)
{
	char iteration_arg[24];
#ifdef APP_XIP_BUSYBOX_PIPELINE
	char *argv[] = { (char *)"busybox", (char *)"hush", (char *)"-c",
			 (char *)BUSYBOX_PIPELINE_SCRIPT, NULL };
#elif defined(APP_XIP_BUSYBOX)
	char *argv[] = { (char *)"busybox", (char *)"true", iteration_arg, NULL };
#else
	char *argv[] = { (char *)APP_PATH, (char *)"app-xip-probe",
			 iteration_arg, NULL };
#endif
	char *envp[] = { (char *)"APP_XIP_PROBE=1",
			 (char *)"PATH=/bin:/xip/bin", NULL };
	pid_t pid;
	int status = 0;
	int n;

	n = snprintf(iteration_arg, sizeof(iteration_arg), "iteration=%d", iteration);
	if (n <= 0 || (size_t)n >= sizeof(iteration_arg))
		return -1;

	pid = vfork();
	if (pid == 0) {
		if (log_fd >= 0) {
			(void)dup2(log_fd, STDOUT_FILENO);
			(void)dup2(log_fd, STDERR_FILENO);
		}
		execve(APP_PATH, argv, envp);
		_exit(126);
	}
	if (pid < 0)
		return -1;
	while (waitpid(pid, &status, 0) < 0) {
		if (errno != EINTR)
			return -1;
	}
	if (!WIFEXITED(status) || WEXITSTATUS(status) != 0)
		return WIFEXITED(status) ? WEXITSTATUS(status) : -2;
	return 0;
}

int main(void)
{
	struct stat st;
	int write_fd;
	int errors = 0;
	int iteration;

	log_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>APP-XIP-GUEST: START actual Linux ROMFS/MTD probe\n");
	if (mkdir("/xip", 0755) != 0 && errno != EEXIST) {
		klog("<3>APP-XIP-GUEST: FAIL create /xip\n");
		for (;;)
			pause();
	}
	if (mount("mtd:physmap-flash", "/xip", "romfs", MS_RDONLY, NULL) != 0) {
		klog("<3>APP-XIP-GUEST: FAIL mount mtd:physmap-flash\n");
		for (;;)
			pause();
	}
	klog("<6>APP-XIP-GUEST: mounted direct NOR ROMFS read-only\n");

	if (stat(APP_PATH, &st) == 0 && st.st_size > 64 && (st.st_mode & S_IXUSR)) {
		char metadata[96];
		int n = snprintf(metadata, sizeof(metadata),
				 "<6>APP-XIP-GUEST: file size=%lu executable=1\n",
				 (unsigned long)st.st_size);
		if (n > 0 && (size_t)n < sizeof(metadata))
			klog(metadata);
	}
	else {
		klog("<3>APP-XIP-GUEST: FAIL file metadata\n");
		errors++;
	}
	write_fd = open(APP_PATH, O_WRONLY);
	if (write_fd < 0)
		klog("<6>APP-XIP-GUEST: write-open rejected\n");
	else {
		close(write_fd);
		klog("<3>APP-XIP-GUEST: FAIL write-open accepted\n");
		errors++;
	}

	for (iteration = 1; iteration <= 2; iteration++) {
		int rc = run_app(iteration);
		char result[96];
		int n = snprintf(result, sizeof(result),
				 rc == 0 ? "<6>APP-XIP-GUEST: iteration=%d exit=0 PASS\n" :
				 "<3>APP-XIP-GUEST: iteration=%d exit=%d FAIL\n",
				 iteration, rc);
		if (n > 0 && (size_t)n < sizeof(result))
			klog(result);
		if (rc != 0)
			errors++;
	}

#ifdef APP_XIP_BUSYBOX_PIPELINE
	if (errors == 0)
		klog("<6>APP-XIP-GUEST: PASS BusyBox GOTPIC Hush pipeline\n");
#endif

	if (errors == 0)
		klog("<6>APP-XIP-GUEST: PASS repeated direct XIP, writable data/BSS, stack, syscalls, exit\n");
	else
		klog("<3>APP-XIP-GUEST: FAIL one or more checks\n");
	for (;;)
		pause();
}
