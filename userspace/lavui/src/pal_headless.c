/* SPDX-License-Identifier: GPL-2.0-only
 * pal_headless.c - Deterministic 128x160 RGB565 headless PAL for CI & tests.
 *
 * Records exact dirty-rect transfers, byte counts, and exports crisp P6 PPM
 * screenshots so LavOS screens can be visually verified against docs/design/references SVG sheets.
 */
#include "lavui_pal.h"
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static uint16_t g_fb[LAVUI_LCD_W * LAVUI_LCD_H];
static lav_disp_stats_t g_stats;
static uint32_t g_tick_ms = 0;

/* Scripted input queue for deterministic interaction tests. */
#define MAX_SCRIPTED_EVENTS 64
static lav_key_event_t g_queue[MAX_SCRIPTED_EVENTS];
static int g_q_head = 0;
static int g_q_tail = 0;

void lavui_headless_set_tick(uint32_t ms)
{
    g_tick_ms = ms;
}

void lavui_headless_push_key(lav_key_t key, lav_key_ev_t ev, uint32_t ts_ms)
{
    int next = (g_q_tail + 1) % MAX_SCRIPTED_EVENTS;
    if (next == g_q_head)
        return;
    g_queue[g_q_tail].key = key;
    g_queue[g_q_tail].ev = ev;
    g_queue[g_q_tail].timestamp_ms = ts_ms;
    g_q_tail = next;
}

uint32_t lavui_pal_tick_ms(void)
{
    return g_tick_ms;
}

int lavui_pal_disp_init(const char *fb_path)
{
    (void)fb_path;
    memset(g_fb, 0, sizeof(g_fb));
    memset(&g_stats, 0, sizeof(g_stats));
    return 0;
}

void lavui_pal_disp_shutdown(void)
{
}

int lavui_pal_disp_flush_rect(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                              const uint16_t *pixels)
{
    uint16_t row;
    if (!pixels || w == 0 || h == 0 ||
        x >= LAVUI_LCD_W || y >= LAVUI_LCD_H ||
        w > LAVUI_LCD_W - x || h > LAVUI_LCD_H - y) {
        g_stats.errors++;
        return -EINVAL;
    }
    for (row = 0; row < h; row++) {
        memcpy(&g_fb[(y + row) * LAVUI_LCD_W + x],
               pixels + (uint32_t)row * w,
               (size_t)w * 2U);
    }
    g_stats.flush_count++;
    g_stats.pixels_transferred += (uint32_t)w * h;
    g_stats.bytes_transferred += (uint32_t)w * h * 2U;
    return 0;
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

int lavui_pal_input_init(const char *evdev_path)
{
    (void)evdev_path;
    g_q_head = 0;
    g_q_tail = 0;
    return 0;
}

void lavui_pal_input_set_repeat(uint16_t period_ms, uint32_t now_ms)
{
    (void)period_ms;
    (void)now_ms;
}

void lavui_pal_input_shutdown(void)
{
}

int lavui_pal_input_poll(lav_key_event_t *out, uint32_t now_ms)
{
    (void)now_ms;
    if (g_q_head == g_q_tail)
        return 0;
    *out = g_queue[g_q_head];
    g_q_head = (g_q_head + 1) % MAX_SCRIPTED_EVENTS;
    return 1;
}

void lavui_pal_wait_ms(uint32_t timeout_ms)
{
    g_tick_ms += (timeout_ms > 50) ? 50 : timeout_ms;
}

int lavui_pal_should_quit(void)
{
    return 0;
}

int lavui_pal_export_ppm(const char *path)
{
    FILE *f;
    int i;
    if (!path || !path[0])
        return -EINVAL;
    f = fopen(path, "wb");
    if (!f)
        return -errno;
    fprintf(f, "P6\n%d %d\n255\n", LAVUI_LCD_W, LAVUI_LCD_H);
    for (i = 0; i < LAVUI_LCD_W * LAVUI_LCD_H; i++) {
        uint16_t px = g_fb[i];
        uint8_t r = (uint8_t)(((px >> 11) & 0x1F) * 255 / 31);
        uint8_t g = (uint8_t)(((px >> 5) & 0x3F) * 255 / 63);
        uint8_t b = (uint8_t)((px & 0x1F) * 255 / 31);
        fputc(r, f);
        fputc(g, f);
        fputc(b, f);
    }
    fclose(f);
    return 0;
}
