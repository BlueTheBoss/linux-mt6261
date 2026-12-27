/* SPDX-License-Identifier: GPL-2.0-only
 * fb_rect_test.c - Native test exercising MT6261_FB_IOCTL_FLUSH_RECT (OPT-07 / LCD-C).
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define LCD_W 128
#define LCD_H 160

struct mt6261_fb_rect {
	uint16_t x, y, w, h;
	const uint16_t *pixels;
};
#define MT6261_FB_IOCTL_FLUSH_RECT _IOW('L', 1, struct mt6261_fb_rect)

int main(void)
{
	uint16_t tile[16 * 16];
	struct mt6261_fb_rect r;
	int fd, i, rc, failed = 0;

	fd = open("/dev/fb0", O_RDWR);
	if (fd < 0) {
		printf("fb_rect_test: open /dev/fb0 failed errno=%d\n", errno);
		return 1;
	}
	for (i = 0; i < 16 * 16; i++)
		tile[i] = 0xf800;

	/* 1. Valid 16x16 interior rectangle */
	r.x = 10; r.y = 20; r.w = 16; r.h = 16; r.pixels = tile;
	rc = ioctl(fd, MT6261_FB_IOCTL_FLUSH_RECT, &r);
	printf("rect_interior: rc=%d errno=%d\n", rc, rc ? errno : 0);
	if (rc != 0) failed++;

	/* 2. Valid bottom-right edge rectangle */
	r.x = LCD_W - 16; r.y = LCD_H - 16; r.w = 16; r.h = 16; r.pixels = tile;
	rc = ioctl(fd, MT6261_FB_IOCTL_FLUSH_RECT, &r);
	printf("rect_edge: rc=%d errno=%d\n", rc, rc ? errno : 0);
	if (rc != 0) failed++;

	/* 3. Invalid out-of-bounds rectangle -> must return -1 (EINVAL) */
	r.x = LCD_W - 8; r.y = 0; r.w = 16; r.h = 16; r.pixels = tile;
	rc = ioctl(fd, MT6261_FB_IOCTL_FLUSH_RECT, &r);
	printf("rect_oob: rc=%d errno=%d (expect -1/%d)\n", rc, errno, EINVAL);
	if (rc != -1 || errno != EINVAL) failed++;

	/* 4. Zero-size rectangle -> must return -1 (EINVAL) */
	r.x = 0; r.y = 0; r.w = 0; r.h = 16; r.pixels = tile;
	rc = ioctl(fd, MT6261_FB_IOCTL_FLUSH_RECT, &r);
	printf("rect_zero: rc=%d errno=%d (expect -1/%d)\n", rc, errno, EINVAL);
	if (rc != -1 || errno != EINVAL) failed++;

	close(fd);
	printf("fb_rect_test: %s (failed=%d)\n", failed ? "FAIL" : "PASS", failed);
	return failed ? 1 : 0;
}
