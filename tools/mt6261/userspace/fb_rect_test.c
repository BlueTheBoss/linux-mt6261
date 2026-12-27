/* SPDX-License-Identifier: GPL-2.0-only
 * Native LCD correctness patterns and rectangular-transfer acceptance.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define LCD_W 128
#define LCD_H 160
#define TILE_W 16
#define TILE_H 16

struct mt6261_fb_rect {
	uint16_t x, y, w, h;
	const uint16_t *pixels;
};
#define MT6261_FB_IOCTL_FLUSH_RECT _IOW('L', 1, struct mt6261_fb_rect)

static int flush_rect(int fd, const char *name, uint16_t x, uint16_t y,
		      uint16_t w, uint16_t h, const uint16_t *pixels,
		      unsigned long *payload_bytes)
{
	struct mt6261_fb_rect rect;
	int rc, saved_errno;
	rect.x = x;
	rect.y = y;
	rect.w = w;
	rect.h = h;
	rect.pixels = pixels;
	errno = 0;
	rc = ioctl(fd, MT6261_FB_IOCTL_FLUSH_RECT, &rect);
	saved_errno = rc == 0 ? 0 : errno;
	printf("%s: x=%u y=%u w=%u h=%u payload_bytes=%u rc=%d errno=%d\n",
	       name, (unsigned)x, (unsigned)y, (unsigned)w, (unsigned)h,
	       (unsigned)w * (unsigned)h * 2U, rc, saved_errno);
	if (rc == 0)
		*payload_bytes += (unsigned long)w * (unsigned long)h * 2UL;
	return rc;
}

static void fill_solid(uint16_t *pixels, unsigned count, uint16_t color)
{
	unsigned i;
	for (i = 0; i < count; i++)
		pixels[i] = color;
}

static int check_pattern(int fd, const char *name, uint16_t *pixels,
			 uint16_t x, uint16_t y, unsigned long *payload_bytes)
{
	return flush_rect(fd, name, x, y, TILE_W, TILE_H, pixels, payload_bytes);
}

int main(void)
{
	static const uint16_t colors[] = {
		0x0000, 0xffff, 0xf800, 0x07e0, 0x001f
	};
	static const char *const color_names[] = {
		"black", "white", "red", "green", "blue"
	};
	static const uint16_t marker_colors[] = { 0xf800, 0x07e0, 0x001f, 0xffff };
	static const char *const marker_names[] = {
		"orientation_top_left_red", "orientation_top_right_green",
		"orientation_bottom_left_blue", "orientation_bottom_right_white"
	};
	uint16_t tile[TILE_W * TILE_H];
	uint16_t marker[8 * 8];
	unsigned long payload_bytes = 0;
	int fd, i, x, y, rc, failed = 0;

	fd = open("/dev/fb0", O_RDWR);
	if (fd < 0) {
		printf("fb_rect_test: open /dev/fb0 failed errno=%d\n", errno);
		return 1;
	}

	/* Five RGB565 reference colors, each sent as one exact 16x16 payload. */
	for (i = 0; i < (int)(sizeof(colors) / sizeof(colors[0])); i++) {
		fill_solid(tile, TILE_W * TILE_H, colors[i]);
		if (check_pattern(fd, color_names[i], tile, 16, 16,
				  &payload_bytes) != 0)
			failed++;
	}

	/* Checkerboard and horizontal/vertical line patterns reveal channel order,
	 * row/column stride, clipping and panel orientation on physical hardware. */
	for (y = 0; y < TILE_H; y++)
		for (x = 0; x < TILE_W; x++)
			tile[y * TILE_W + x] = ((x + y) & 1) ? 0xffff : 0x0000;
	if (check_pattern(fd, "checkerboard", tile, 36, 16, &payload_bytes) != 0)
		failed++;
	for (y = 0; y < TILE_H; y++)
		for (x = 0; x < TILE_W; x++)
			tile[y * TILE_W + x] = (y & 1) ? 0x07e0 : 0xf800;
	if (check_pattern(fd, "horizontal_lines", tile, 56, 16, &payload_bytes) != 0)
		failed++;
	for (y = 0; y < TILE_H; y++)
		for (x = 0; x < TILE_W; x++)
			tile[y * TILE_W + x] = (x & 1) ? 0x001f : 0xffff;
	if (check_pattern(fd, "vertical_lines", tile, 76, 16, &payload_bytes) != 0)
		failed++;

	/* Four corner markers are left on screen for guided orientation review. */
	for (i = 0; i < 4; i++) {
		fill_solid(marker, 8 * 8, marker_colors[i]);
		x = (i & 1) ? LCD_W - 8 : 0;
		y = (i & 2) ? LCD_H - 8 : 0;
		if (flush_rect(fd, marker_names[i], (uint16_t)x, (uint16_t)y,
			       8, 8, marker, &payload_bytes) != 0)
			failed++;
	}

	/* Repeat the same interior rectangle with distinct values to catch stale or
	 * duplicated transfers while keeping each update bounded to 512 bytes. */
	for (i = 0; i < 5; i++) {
		fill_solid(tile, TILE_W * TILE_H, colors[(i + 2) % 5]);
		if (check_pattern(fd, "repeated_interior", tile, 56, 72,
				  &payload_bytes) != 0)
			failed++;
	}

	/* Edge clipping and invalid bounds remain part of the original contract. */
	fill_solid(tile, TILE_W * TILE_H, 0x07e0);
	if (flush_rect(fd, "rect_edge", LCD_W - TILE_W, LCD_H - TILE_H,
		       TILE_W, TILE_H, tile, &payload_bytes) != 0)
		failed++;
	rc = flush_rect(fd, "rect_oob", LCD_W - 8, 0, TILE_W, TILE_H,
			 tile, &payload_bytes);
	if (rc != -1 || errno != EINVAL)
		failed++;
	rc = flush_rect(fd, "rect_zero", 0, 0, 0, TILE_H, tile,
			 &payload_bytes);
	if (rc != -1 || errno != EINVAL)
		failed++;

	close(fd);
	printf("fb_rect_test: %s patterns=black,white,red,green,blue,checkerboard,horizontal,vertical,corners,repeated payload_bytes=%lu failed=%d\n",
	       failed ? "FAIL" : "PASS", payload_bytes, failed);
	return failed ? 1 : 0;
}
