/* SPDX-License-Identifier: GPL-2.0-only
 * lavfb_bench.c - Native LavOS /dev/fb0 rendering benchmark (OPT-07).
 * Measures full-screen fill, partial dirty-row writes, and repeated redraw
 * latency using CLOCK_MONOTONIC, separating buffer prep from write() transfer.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define LCD_W 128
#define LCD_H 160
#define ROW_BYTES (LCD_W * 2)
#define FB_BYTES (LCD_W * LCD_H * 2)

static uint64_t now_us(void)
{
	struct timespec ts;
	if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
		return 0;
	return (uint64_t)ts.tv_sec * 1000000ULL + (uint64_t)(ts.tv_nsec / 1000ULL);
}

static int write_all(int fd, off_t off, const uint8_t *buf, size_t len)
{
	size_t done = 0;
	if (lseek(fd, off, SEEK_SET) < 0)
		return -1;
	while (done < len) {
		ssize_t n = write(fd, buf + done, len - done);
		if (n <= 0)
			return -1;
		done += (size_t)n;
	}
	return 0;
}

static int bench_pattern(int fd, const char *name, off_t off, uint8_t *buf,
			 size_t len, uint16_t color, int iters)
{
	uint64_t prep_us = 0, xfer_us = 0;
	int i;

	for (i = 0; i < iters; i++) {
		uint16_t c = (i & 1) ? color : (uint16_t)~color;
		uint64_t t0 = now_us();
		size_t p;
		for (p = 0; p + 1 < len; p += 2) {
			buf[p] = (uint8_t)(c & 0xff);
			buf[p + 1] = (uint8_t)(c >> 8);
		}
		uint64_t t1 = now_us();
		if (write_all(fd, off, buf, len) != 0) {
			printf("%s: FAIL errno=%d\n", name, errno);
			return 1;
		}
		uint64_t t2 = now_us();
		prep_us += t1 - t0;
		xfer_us += t2 - t1;
	}
	{
		uint64_t avg_prep = prep_us / (uint64_t)iters;
		uint64_t avg_xfer = xfer_us / (uint64_t)iters;
		uint64_t bps = avg_xfer ? ((uint64_t)len * 1000000ULL) / avg_xfer : 0;
		printf("%s: bytes=%u iters=%d prep_us=%llu xfer_us=%llu Bps=%llu\n",
		       name, (unsigned)len, iters,
		       (unsigned long long)avg_prep,
		       (unsigned long long)avg_xfer,
		       (unsigned long long)bps);
	}
	return 0;
}

int main(int argc, char **argv)
{
	const char *fb_path = (argc > 1) ? argv[1] : "/dev/fb0";
	int iters = (argc > 2) ? atoi(argv[2]) : 5;
	static uint8_t frame[FB_BYTES];
	int fd, rc = 0;

	if (iters <= 0 || iters > 100)
		iters = 5;
	fd = open(fb_path, O_RDWR);
	if (fd < 0) {
		printf("lavfb_bench: open %s failed errno=%d\n", fb_path, errno);
		return 1;
	}
	printf("lavfb_bench: path=%s iters=%d\n", fb_path, iters);
	rc |= bench_pattern(fd, "full_frame", 0, frame, FB_BYTES, 0xf800, iters);
	rc |= bench_pattern(fd, "dirty_10rows", (off_t)(20 * ROW_BYTES), frame,
			    10 * ROW_BYTES, 0x07e0, iters);
	rc |= bench_pattern(fd, "dirty_1row", (off_t)(80 * ROW_BYTES), frame,
			    ROW_BYTES, 0x001f, iters);
	close(fd);
	return rc;
}
