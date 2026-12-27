/* SPDX-License-Identifier: GPL-2.0-only
 * Native LavOS framebuffer and rectangular-transfer benchmark (OPT-07).
 * Timer values are range-checked; all latency statistics use 32-bit wrap-safe
 * microseconds and include minimum, median, maximum and transfer throughput.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define LCD_W 128
#define LCD_H 160
#define ROW_BYTES (LCD_W * 2)
#define FB_BYTES (LCD_W * LCD_H * 2)
#define MAX_ITERS 100

struct mt6261_fb_rect {
	uint16_t x, y, w, h;
	const uint16_t *pixels;
};
#define MT6261_FB_IOCTL_FLUSH_RECT _IOW('L', 1, struct mt6261_fb_rect)

static const char *timer_source = "unavailable";

static int now_us(uint32_t *value)
{
	struct timespec ts;
	if (clock_gettime(CLOCK_MONOTONIC, &ts) == 0 && ts.tv_sec >= 0 &&
	    ts.tv_nsec >= 0 && ts.tv_nsec < 1000000000L) {
		*value = (uint32_t)((uint64_t)ts.tv_sec * 1000000ULL +
				    (uint32_t)ts.tv_nsec / 1000U);
		timer_source = "clock_gettime_monotonic";
		return 0;
	}
	{
		struct timeval tv;
		if (gettimeofday(&tv, NULL) == 0 && tv.tv_sec >= 0 &&
		    tv.tv_usec >= 0 && tv.tv_usec < 1000000L) {
			*value = (uint32_t)((uint64_t)tv.tv_sec * 1000000ULL +
					    (uint32_t)tv.tv_usec);
			timer_source = "gettimeofday_fallback";
			return 0;
		}
	}
	return -1;
}

static int write_all(int fd, off_t offset, const uint8_t *buffer, size_t length)
{
	size_t written = 0;
	if (lseek(fd, offset, SEEK_SET) < 0)
		return -1;
	while (written < length) {
		ssize_t n = write(fd, buffer + written, length - written);
		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0)
			return -1;
		written += (size_t)n;
	}
	return 0;
}

static void sort_samples(uint32_t *values, int count)
{
	int i;
	for (i = 1; i < count; i++) {
		uint32_t value = values[i];
		int j = i;
		while (j > 0 && values[j - 1] > value) {
			values[j] = values[j - 1];
			j--;
		}
		values[j] = value;
	}
}

static int report_stats(const char *name, size_t bytes, int iters,
			uint32_t *prep, uint32_t *transfer)
{
	uint32_t prep_sorted[MAX_ITERS], transfer_sorted[MAX_ITERS];
	uint32_t median, throughput_kbps, fps_x1000 = 0;
	int i;
	for (i = 0; i < iters; i++) {
		prep_sorted[i] = prep[i];
		transfer_sorted[i] = transfer[i];
	}
	sort_samples(prep_sorted, iters);
	sort_samples(transfer_sorted, iters);
	median = transfer_sorted[iters / 2];
	if (!median) {
		printf("%s: FAIL timer_resolution_below_transfer_latency bytes=%u iters=%d timer=%s\n",
		       name, (unsigned)bytes, iters, timer_source);
		return -1;
	}
	throughput_kbps = median ? (uint32_t)(((uint64_t)bytes * 1000ULL) / median) : 0;
	if (!strcmp(name, "full_frame") && median)
		fps_x1000 = (uint32_t)(1000000000ULL / median);
	printf("%s: bytes=%u iters=%d prep_us_min=%u prep_us_median=%u prep_us_max=%u "
	       "transfer_us_min=%u transfer_us_median=%u transfer_us_max=%u "
	       "throughput_kBps=%u full_screen_equivalent_fps_x1000=%u timer=%s\n",
	       name, (unsigned)bytes, iters, prep_sorted[0], prep_sorted[iters / 2],
	       prep_sorted[iters - 1], transfer_sorted[0], median,
	       transfer_sorted[iters - 1], throughput_kbps, fps_x1000, timer_source);
	return 0;
}

static int bench_write(int fd, const char *name, off_t offset, uint8_t *buffer,
		       size_t length, uint16_t color, int iters)
{
	uint32_t prep[MAX_ITERS], transfer[MAX_ITERS];
	int i;
	for (i = 0; i < iters; i++) {
		uint32_t start, prepared, completed;
		size_t p;
		uint16_t value = (i & 1) ? color : (uint16_t)~color;
		if (now_us(&start) != 0)
			return -1;
		for (p = 0; p + 1 < length; p += 2) {
			buffer[p] = (uint8_t)(value & 0xff);
			buffer[p + 1] = (uint8_t)(value >> 8);
		}
		if (now_us(&prepared) != 0 || write_all(fd, offset, buffer, length) != 0 ||
		    now_us(&completed) != 0) {
			printf("%s: FAIL errno=%d timer=%s\n", name, errno, timer_source);
			return -1;
		}
		if (prepared < start || completed < prepared) {
			printf("%s: FAIL timer_regressed start=%u prepared=%u completed=%u\n",
			       name, start, prepared, completed);
			return -1;
		}
		prep[i] = prepared - start;
		transfer[i] = completed - prepared;
	}
	return report_stats(name, length, iters, prep, transfer);
}

static int bench_rectangle(int fd, const char *name, uint16_t x, uint16_t y,
			   uint16_t width, uint16_t height, uint16_t *pixels,
			   uint16_t color, int iters)
{
	uint32_t prep[MAX_ITERS], transfer[MAX_ITERS];
	struct mt6261_fb_rect rect;
	unsigned count = (unsigned)width * height;
	int i;
	rect.x = x;
	rect.y = y;
	rect.w = width;
	rect.h = height;
	for (i = 0; i < iters; i++) {
		uint32_t start, prepared, completed;
		unsigned p;
		uint16_t value = (i & 1) ? color : (uint16_t)~color;
		if (now_us(&start) != 0)
			return -1;
		for (p = 0; p < count; p++)
			pixels[p] = value;
		rect.pixels = pixels;
		if (now_us(&prepared) != 0 || ioctl(fd, MT6261_FB_IOCTL_FLUSH_RECT, &rect) != 0 ||
		    now_us(&completed) != 0) {
			printf("%s: FAIL x=%u y=%u w=%u h=%u errno=%d timer=%s\n",
			       name, (unsigned)x, (unsigned)y, (unsigned)width,
			       (unsigned)height, errno, timer_source);
			return -1;
		}
		if (prepared < start || completed < prepared) {
			printf("%s: FAIL timer_regressed start=%u prepared=%u completed=%u\n",
			       name, start, prepared, completed);
			return -1;
		}
		prep[i] = prepared - start;
		transfer[i] = completed - prepared;
	}
	return report_stats(name, (size_t)count * 2, iters, prep, transfer);
}

int main(int argc, char **argv)
{
	const char *path = argc > 1 ? argv[1] : "/dev/fb0";
	int iters = argc > 2 ? atoi(argv[2]) : 5;
	static uint8_t frame[FB_BYTES];
	static uint16_t rect_pixels[64 * 64];
	int fd, rc = 0;
	uint32_t timer_probe;

	if (iters <= 0 || iters > MAX_ITERS)
		iters = 5;
	if (now_us(&timer_probe) != 0) {
		printf("lavfb_bench: no validated timer source\n");
		return 1;
	}
	fd = open(path, O_RDWR);
	if (fd < 0) {
		printf("lavfb_bench: open %s failed errno=%d\n", path, errno);
		return 1;
	}
	printf("lavfb_bench: path=%s iters=%d timer=%s\n", path, iters, timer_source);
	rc |= bench_write(fd, "full_frame", 0, frame, FB_BYTES, 0xf800, iters) != 0;
	rc |= bench_write(fd, "dirty_10rows", 20 * ROW_BYTES, frame,
			 10 * ROW_BYTES, 0x07e0, iters) != 0;
	rc |= bench_write(fd, "dirty_1row", 80 * ROW_BYTES, frame,
			 ROW_BYTES, 0x001f, iters) != 0;
	rc |= bench_rectangle(fd, "small_rectangle_16x16", 8, 8, 16, 16,
			      rect_pixels, 0xf800, iters) != 0;
	rc |= bench_rectangle(fd, "large_rectangle_64x64", 32, 48, 64, 64,
			      rect_pixels, 0x07e0, iters) != 0;
	rc |= bench_rectangle(fd, "repeated_rectangle_16x16", 56, 72, 16, 16,
			      rect_pixels, 0x001f, iters) != 0;
	close(fd);
	return rc ? 1 : 0;
}
