/* SPDX-License-Identifier: GPL-2.0-only */
/* Stage 3B real C/uClibc-ng NOMMU bFLT acceptance program.
 * Runs as PID 1 in LavEmu and logs structured evidence to /dev/kmsg.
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

static int check(int cond, const char *ok, const char *fail)
{
	klog(cond ? ok : fail);
	return cond ? 0 : 1;
}

int main(int argc, char **argv, char **envp)
{
	int errs = 0;
	char buf[256];
	char *p;
	struct stat st;
	struct timespec ts;
	int fd;
	ssize_t n;
	pid_t pid;
	int status = 0;

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
	(void)mount("proc", "/proc", "proc", 0, NULL);
	kmsg_fd = open("/dev/kmsg", O_WRONLY);
	klog("<6>LIBC-3B: starting C main()\n");

	/* argc / argv / envp */
	errs += check(argc >= 1 && argv[0] != NULL,
		      "<6>LIBC-3B: argc/argv OK\n",
		      "<3>LIBC-3B: FAIL argc/argv\n");
	errs += check(envp != NULL,
		      "<6>LIBC-3B: envp OK\n",
		      "<3>LIBC-3B: FAIL envp\n");

	/* snprintf formatting */
	n = snprintf(buf, sizeof(buf), "<6>LIBC-3B: snprintf argc=%d val=0x%x\n", argc, 0x3b);
	errs += check(n > 0 && strstr(buf, "val=0x3b") != NULL,
		      buf,
		      "<3>LIBC-3B: FAIL snprintf\n");

	/* malloc / realloc / free */
	p = (char *)malloc(128);
	if (p) {
		memset(p, 0x5a, 128);
		p = (char *)realloc(p, 512);
	}
	errs += check(p != NULL && (unsigned char)p[0] == 0x5a && (unsigned char)p[127] == 0x5a,
		      "<6>LIBC-3B: malloc/realloc/free OK\n",
		      "<3>LIBC-3B: FAIL malloc/realloc\n");
	free(p);

	/* errno + open missing file */
	errno = 0;
	fd = open("/does_not_exist_3b", O_RDONLY);
	errs += check(fd < 0 && errno == ENOENT,
		      "<6>LIBC-3B: errno ENOENT OK\n",
		      "<3>LIBC-3B: FAIL errno ENOENT\n");

	/* read + lseek + stat on /proc/version */
	errs += check(stat("/proc/version", &st) == 0,
		      "<6>LIBC-3B: stat(/proc/version) OK\n",
		      "<3>LIBC-3B: FAIL stat\n");
	fd = open("/proc/version", O_RDONLY);
	if (fd >= 0) {
		n = read(fd, buf, 32);
		(void)lseek(fd, 0, SEEK_SET);
		close(fd);
		errs += check(n > 0 && strncmp(buf, "Linux", 5) == 0,
			      "<6>LIBC-3B: open/read/lseek/close OK\n",
			      "<3>LIBC-3B: FAIL read\n");
	} else {
		errs += check(0, "", "<3>LIBC-3B: FAIL open /proc/version\n");
	}

	/* time / clock_gettime */
	ts.tv_sec = 0;
	ts.tv_nsec = 0;
	errs += check(clock_gettime(CLOCK_MONOTONIC, &ts) == 0 && ts.tv_sec >= 0,
		      "<6>LIBC-3B: clock_gettime OK\n",
		      "<3>LIBC-3B: FAIL clock_gettime\n");

	/* NOMMU vfork() + _exit(42) + waitpid() */
	pid = vfork();
	if (pid == 0) {
		_exit(42);
	} else if (pid > 0) {
		waitpid(pid, &status, 0);
		errs += check(WIFEXITED(status) && WEXITSTATUS(status) == 42,
			      "<6>LIBC-3B: vfork/waitpid exit=42 OK\n",
			      "<3>LIBC-3B: FAIL vfork/waitpid\n");
	} else {
		errs += check(0, "", "<3>LIBC-3B: FAIL vfork\n");
	}

	klog(errs == 0 ? "<6>LIBC-3B: PASS\n" : "<3>LIBC-3B: FAIL\n");
	if (argc > 1 && strcmp(argv[1], "--once") == 0)
		return errs;

	ts.tv_sec = 0;
	ts.tv_nsec = 200000000L;
	for (;;)
		nanosleep(&ts, NULL);
	return errs;
}
