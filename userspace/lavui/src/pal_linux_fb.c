/* SPDX-License-Identifier: GPL-2.0-only
 * pal_linux_fb.c - Native MT6261 /dev/fb0 display backend for LVGL.
 *
 * Uses MT6261_FB_IOCTL_FLUSH_RECT (patches/0046) to transfer ONLY the dirty
 * (x, y, w, h) rectangle with zero duplicate writes. Falls back to bounded
 * lseek() + write() only when ioctl returns ENOTTY on older kernels.
 * Does NOT assume mmap() support (unavailable on MT6261 NOMMU fbdev).
 */
#include "lavui_pal.h"
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

struct mt6261_fb_rect {
    uint16_t x, y, w, h;
    const uint16_t *pixels;
};
#define MT6261_FB_IOCTL_FLUSH_RECT _IOW('L', 1, struct mt6261_fb_rect)

static int g_fb_fd = -1;
static int g_use_ioctl = 1;
static lav_disp_stats_t g_stats;

int lavui_pal_disp_init(const char *fb_path)
{
    const char *path = (fb_path && fb_path[0]) ? fb_path : "/dev/fb0";
    memset(&g_stats, 0, sizeof(g_stats));
    g_use_ioctl = 1;
    g_fb_fd = open(path, O_RDWR);
    if (g_fb_fd < 0)
        return -errno;
    return 0;
}

void lavui_pal_disp_shutdown(void)
{
    if (g_fb_fd >= 0) {
        close(g_fb_fd);
        g_fb_fd = -1;
    }
}

static int flush_via_write(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                           const uint16_t *pixels)
{
    uint16_t row;
    for (row = 0; row < h; row++) {
        off_t off = (off_t)(((uint32_t)(y + row) * LAVUI_LCD_W + x) * 2U);
        const uint8_t *src = (const uint8_t *)(pixels + (uint32_t)row * w);
        size_t left = (size_t)w * 2U;
        if (lseek(g_fb_fd, off, SEEK_SET) < 0)
            return -errno;
        while (left > 0) {
            ssize_t n = write(g_fb_fd, src, left);
            if (n <= 0)
                return (n < 0) ? -errno : -EIO;
            src += n;
            left -= (size_t)n;
        }
    }
    g_stats.write_flushes++;
    return 0;
}

int lavui_pal_disp_flush_rect(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                              const uint16_t *pixels)
{
    struct mt6261_fb_rect r;
    int rc;

    if (g_fb_fd < 0 || !pixels || w == 0 || h == 0) {
        g_stats.errors++;
        return -EINVAL;
    }
    if (x >= LAVUI_LCD_W || y >= LAVUI_LCD_H ||
        w > LAVUI_LCD_W - x || h > LAVUI_LCD_H - y) {
        g_stats.errors++;
        return -EINVAL;
    }

    if (g_use_ioctl) {
        r.x = x;
        r.y = y;
        r.w = w;
        r.h = h;
        r.pixels = pixels;
        if (ioctl(g_fb_fd, MT6261_FB_IOCTL_FLUSH_RECT, &r) == 0) {
            g_stats.flush_count++;
            g_stats.ioctl_flushes++;
            g_stats.pixels_transferred += (uint32_t)w * h;
            g_stats.bytes_transferred += (uint32_t)w * h * 2U;
            return 0;
        }
        if (errno == ENOTTY) {
            g_use_ioctl = 0;
        } else {
            g_stats.errors++;
            return -errno;
        }
    }

    rc = flush_via_write(x, y, w, h, pixels);
    if (rc == 0) {
        g_stats.flush_count++;
        g_stats.pixels_transferred += (uint32_t)w * h;
        g_stats.bytes_transferred += (uint32_t)w * h * 2U;
    } else {
        g_stats.errors++;
    }
    return rc;
}

void lavui_pal_disp_get_stats(lav_disp_stats_t *out)
{
    if (out)
        *out = g_stats;
}

void lavui_pal_disp_reset_stats(void)
{
    memset(&g_stats, 0, sizeof(g_stats));
}

int lavui_pal_export_ppm(const char *path)
{
    (void)path;
    return -ENOSYS;
}
