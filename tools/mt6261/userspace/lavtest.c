/* SPDX-License-Identifier: GPL-2.0-only
 * lavtest.c - Lightweight native LavOS Hardware Acceptance coordinator.
 * Emits structured machine-parseable lines:
 *   LAVTEST|<id>|<req>|<state>|<detail>
 * Memory-aware: runs subtests sequentially and avoids resident bloat.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void emit(const char *id, const char *req, const char *state, const char *detail)
{
	printf("LAVTEST|%s|%s|%s|%s\n", id, req, state, detail);
	fflush(stdout);
}

static int run_exec(const char *path, char *const argv[])
{
	int status = -1;
	pid_t pid = vfork();
	if (pid == 0) {
		execve(path, argv, NULL);
		_exit(127);
	}
	if (pid > 0)
		waitpid(pid, &status, 0);
	return WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

static int read_first_line(const char *path, char *buf, size_t len)
{
	int fd = open(path, O_RDONLY);
	ssize_t n;
	if (fd < 0)
		return -1;
	n = read(fd, buf, len - 1);
	close(fd);
	if (n <= 0)
		return -1;
	buf[n] = '\0';
	{
		char *nl = strchr(buf, '\n');
		if (nl)
			*nl = '\0';
	}
	return 0;
}

static void test_boot_identity(void)
{
	char line[160];
	if (read_first_line("/proc/version", line, sizeof(line)) == 0)
		emit("HW-01", "S1-01", "PASS", line);
	else
		emit("HW-01", "S1-01", "FAIL", "cannot read /proc/version");
}

static void test_memory(void)
{
	char buf[256];
	int fd = open("/proc/meminfo", O_RDONLY);
	ssize_t n;
	if (fd < 0) {
		emit("HW-02", "S3-15", "FAIL", "cannot open /proc/meminfo");
		return;
	}
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n <= 0) {
		emit("HW-02", "S3-15", "FAIL", "empty /proc/meminfo");
		return;
	}
	buf[n] = '\0';
	for (ssize_t i = 0; i < n; i++)
		if (buf[i] == '\n')
			buf[i] = ';';
	emit("HW-02", "S3-15", "PASS", buf);
}

static void test_timer(void)
{
	char a[64], b[64];
	if (read_first_line("/proc/uptime", a, sizeof(a)) != 0) {
		emit("HW-14", "S1-03", "FAIL", "cannot read /proc/uptime");
		return;
	}
	sleep(1);
	if (read_first_line("/proc/uptime", b, sizeof(b)) != 0) {
		emit("HW-14", "S1-03", "FAIL", "cannot reread /proc/uptime");
		return;
	}
	if (strcmp(a, b) != 0)
		emit("HW-14", "S1-03", "PASS", b);
	else
		emit("HW-14", "S1-03", "FAIL", "uptime did not advance");
}

static void test_lcd(void)
{
	struct stat st;
	if (stat("/dev/fb0", &st) != 0) {
		emit("HW-04", "OPT-07", "SKIPPED", "/dev/fb0 missing");
		emit("HW-05", "OPT-07", "SKIPPED", "/dev/fb0 missing");
		return;
	}
	if (stat("/bin/fb_rect_test", &st) == 0) {
		char *const argv[] = { "/bin/fb_rect_test", NULL };
		int rc = run_exec("/bin/fb_rect_test", argv);
		emit("HW-04", "OPT-07", rc == 0 ? "PASS" : "FAIL",
		     rc == 0 ? "fb_rect_test PASS" : "fb_rect_test FAILED");
	} else {
		emit("HW-04", "OPT-07", "SKIPPED", "/bin/fb_rect_test not packaged");
	}
	if (stat("/bin/lavfb_bench", &st) == 0) {
		char *const argv[] = { "/bin/lavfb_bench", "/dev/fb0", "3", NULL };
		int rc = run_exec("/bin/lavfb_bench", argv);
		emit("HW-05", "OPT-07", rc == 0 ? "PASS" : "FAIL",
		     rc == 0 ? "lavfb_bench completed" : "lavfb_bench FAILED");
	} else {
		emit("HW-05", "OPT-07", "SKIPPED", "/bin/lavfb_bench not packaged");
	}
}

static void test_led(void)
{
	int fd = open("/sys/class/leds/lavos:keypad/brightness", O_WRONLY);
	if (fd < 0) {
		emit("HW-07", "S1-08", "SKIPPED", "LED sysfs missing");
		return;
	}
	(void)write(fd, "1\n", 2);
	sleep(1);
	(void)write(fd, "0\n", 2);
	close(fd);
	emit("HW-07", "S1-08", "USER_CONFIRMATION_REQUIRED", "confirm keypad LED flashed on/off");
}

static void test_mmc_ro(void)
{
	struct stat st;
	if (stat("/dev/mmcblk0", &st) != 0) {
		emit("HW-11", "S1-11", "SKIPPED", "/dev/mmcblk0 absent");
		return;
	}
	int fd = open("/dev/mmcblk0", O_RDONLY);
	unsigned char sec[512];
	if (fd < 0) {
		emit("HW-11", "S1-11", "FAIL", "open /dev/mmcblk0 RO failed");
		return;
	}
	ssize_t n = read(fd, sec, sizeof(sec));
	close(fd);
	emit("HW-11", "S1-11", n == 512 ? "PASS" : "FAIL",
	     n == 512 ? "sector0 512B read OK" : "short sector read");
}

static void test_rtc_ro(void)
{
	char line[96];
	if (read_first_line("/proc/driver/rtc", line, sizeof(line)) == 0)
		emit("HW-08", "S1-09", "PASS", line);
	else
		emit("HW-08", "S1-09", "SKIPPED", "/proc/driver/rtc missing");
}

static void test_fmt64(void)
{
	volatile uint64_t v = 4200000000ULL;
	char buf[64];
	snprintf(buf, sizeof(buf), "%lu", (unsigned long)(v / 1000000ULL));
	emit("HW-03", "LIBC-01", strcmp(buf, "4200") == 0 ? "PASS" : "FAIL", buf);
}

static void list_tests(void)
{
	puts("HW-01 boot_identity");
	puts("HW-02 memory");
	puts("HW-03 fmt64_libc");
	puts("HW-04 lcd_rect_ioctl");
	puts("HW-05 lcd_bench");
	puts("HW-07 led_toggle");
	puts("HW-08 rtc_ro");
	puts("HW-11 mmc_ro");
	puts("HW-14 timer_uptime");
	puts("HW-SD-RW deferred_disposable_card_only");
	puts("HW-B persistent_xip_separate_profile");
}

int main(int argc, char **argv)
{
	const char *cmd = (argc > 1) ? argv[1] : "run";
	const char *target = (argc > 2) ? argv[2] : "all";

	if (strcmp(cmd, "list") == 0) {
		list_tests();
		return 0;
	}
	if (strcmp(cmd, "status") == 0) {
		emit("STATUS", "LAVTEST", "PASS", "coordinator ready");
		return 0;
	}
	if (strcmp(cmd, "help") == 0) {
		puts("lavtest: list | status | run [all|lcd|memory|mmc|led|rtc|timer|boot|libc] | help");
		return 0;
	}
	if (strcmp(cmd, "run") == 0) {
		if (strcmp(target, "all") == 0 || strcmp(target, "boot") == 0)
			test_boot_identity();
		if (strcmp(target, "all") == 0 || strcmp(target, "memory") == 0)
			test_memory();
		if (strcmp(target, "all") == 0 || strcmp(target, "libc") == 0)
			test_fmt64();
		if (strcmp(target, "all") == 0 || strcmp(target, "timer") == 0)
			test_timer();
		if (strcmp(target, "all") == 0 || strcmp(target, "lcd") == 0)
			test_lcd();
		if (strcmp(target, "all") == 0 || strcmp(target, "led") == 0)
			test_led();
		if (strcmp(target, "all") == 0 || strcmp(target, "rtc") == 0)
			test_rtc_ro();
		if (strcmp(target, "all") == 0 || strcmp(target, "mmc") == 0)
			test_mmc_ro();
		if (strcmp(target, "all") == 0)
			emit("HW-SD-RW", "S3-13", "HARDWARE_PENDING", "requires approved disposable microSD");
		emit("DONE", "LAVTEST", "PASS", target);
		return 0;
	}
	printf("lavtest: unknown command '%s'\n", cmd);
	return 2;
}
