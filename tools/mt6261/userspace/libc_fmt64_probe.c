/* SPDX-License-Identifier: GPL-2.0-only */
/* Native uClibc-ng variadic-format regression probe for ARM EABI bFLT. */
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <time.h>
#include <unistd.h>

static int check(const char *label, const char *got, const char *want)
{
	int fd = open("/dev/kmsg", O_WRONLY);
	char line[192];
	int ok = strcmp(got, want) == 0;
	int n = snprintf(line, sizeof(line), "<%s>LIBC-FMT64: %s got=[%s] expected=[%s]\n",
			 ok ? "6" : "3", label, got, want);
	if (fd >= 0) {
		if (n > 0)
			(void)write(fd, line, (size_t)n < sizeof(line) ? (size_t)n : sizeof(line) - 1);
		close(fd);
	}
	return ok ? 0 : 1;
}

int main(void)
{
	char buf[128];
	int errors = 0;
	volatile int32_t s32 = -123456789;
	volatile uint32_t u32 = 4000000000U;
	volatile int64_t s64 = -1234567890123456789LL;
	volatile uint64_t u64 = 12345678901234567890ULL;
	struct timespec pause = { 1, 0 };

	(void)mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);

	snprintf(buf, sizeof(buf), "%d", (int)s32);
	errors += check("signed32", buf, "-123456789");
	snprintf(buf, sizeof(buf), "%u", (unsigned int)u32);
	errors += check("unsigned32", buf, "4000000000");
	snprintf(buf, sizeof(buf), "%lld", (long long)s64);
	errors += check("signed64", buf, "-1234567890123456789");
	snprintf(buf, sizeof(buf), "%llu", (unsigned long long)u64);
	errors += check("unsigned64", buf, "12345678901234567890");
	snprintf(buf, sizeof(buf), "%d|%llu|%u|%lld|%d", 17,
		 (unsigned long long)u64, 4000000000U,
		 (long long)s64, -23);
	errors += check("mixed", buf,
		 "17|12345678901234567890|4000000000|-1234567890123456789|-23");
	snprintf(buf, sizeof(buf), "%s|%s|%s|%s|%s|%s|%s|%llu|%lld",
		 "a", "b", "c", "d", "e", "f", "g",
		 (unsigned long long)u64, (long long)s64);
	errors += check("spilled_mixed", buf,
		 "a|b|c|d|e|f|g|12345678901234567890|-1234567890123456789");

	{
		int fd = open("/dev/kmsg", O_WRONLY);
		const char *line = errors ? "<3>LIBC-FMT64: FAIL\n" : "<6>LIBC-FMT64: PASS\n";
		if (fd >= 0) {
			(void)write(fd, line, strlen(line));
			close(fd);
		}
	}
	/* Keep PID 1 alive so the guest harness can inspect its kernel log. */
	for (;;)
		(void)nanosleep(&pause, NULL);
}
