/* SPDX-License-Identifier: GPL-2.0-only
 * lavshell_main.c - Shared entry point for MT6261 bFLT, SDL2 sim, and headless CI.
 */
#include "lavshell.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static lv_color_t g_draw_buf[LAVUI_LCD_W * LAVUI_DRAW_BUF_ROWS];
static lv_disp_draw_buf_t g_disp_buf;
static lv_disp_drv_t g_disp_drv;

static void lvgl_flush_cb(lv_disp_drv_t *drv, const lv_area_t *area, lv_color_t *color_p)
{
    uint16_t x = (uint16_t)area->x1;
    uint16_t y = (uint16_t)area->y1;
    uint16_t w = (uint16_t)(area->x2 - area->x1 + 1);
    uint16_t h = (uint16_t)(area->y2 - area->y1 + 1);

    (void)lavui_pal_disp_flush_rect(x, y, w, h, (const uint16_t *)color_p);
    lv_disp_flush_ready(drv);
}

#ifdef LAVOS_HEADLESS_MODE
extern void lavui_headless_set_tick(uint32_t ms);
extern void lavui_headless_push_key(lav_key_t key, lav_key_ev_t ev, uint32_t ts_ms);

static unsigned g_lifecycle_enters;
static unsigned g_lifecycle_exits;

static int lifecycle_test_enter(lav_app_ctx_t *ctx, lv_obj_t *screen)
{
    (void)ctx;
    (void)screen;
    g_lifecycle_enters++;
    return 0;
}

static void lifecycle_test_exit(lav_app_ctx_t *ctx)
{
    (void)ctx;
    g_lifecycle_exits++;
}

static const lav_app_desc_t g_lifecycle_test_app = {
    .app_id = "lavos.test.resume",
    .name = "Resume test",
    .version = "1",
    .on_enter = lifecycle_test_enter,
    .on_exit = lifecycle_test_exit,
};

static void render_and_shot(const char *path, uint32_t t_ms)
{
    lavui_headless_set_tick(t_ms);
    lavshell_tick(t_ms);
    lv_refr_now(NULL);
    if (path && lavui_pal_export_ppm(path) == 0)
        printf("SHOT: %s\n", path);
}
#endif

int main(int argc, char **argv)
{
    const char *fb_path = "/dev/fb0";
    const char *evdev_path = "/dev/input/event0";
    const char *out_dir = NULL;
    int max_frames = 0;
#ifdef LAVOS_HEADLESS_MODE
    int lifecycle_test = 0;
#endif
    int i;

    for (i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--fb") == 0 && i + 1 < argc) fb_path = argv[++i];
        else if (strcmp(argv[i], "--evdev") == 0 && i + 1 < argc) evdev_path = argv[++i];
        else if (strcmp(argv[i], "--shots") == 0 && i + 1 < argc) out_dir = argv[++i];
        else if (strcmp(argv[i], "--frames") == 0 && i + 1 < argc) max_frames = atoi(argv[++i]);
        else if (strcmp(argv[i], "--paper") == 0) lavui_theme_set(LAV_THEME_PAPER);
#ifdef LAVOS_HEADLESS_MODE
        else if (strcmp(argv[i], "--lifecycle-test") == 0) lifecycle_test = 1;
#endif
    }

    (void)max_frames;
    {
        int drc = lavui_pal_disp_init(fb_path);
        if (drc != 0) {
            printf("lavshell: display init failed (%s) err=%d\n", fb_path, drc);
            return 1;
        }
    }
    (void)lavui_pal_input_init(evdev_path);

    lv_init();
    lv_disp_draw_buf_init(&g_disp_buf, g_draw_buf, NULL,
                          LAVUI_LCD_W * LAVUI_DRAW_BUF_ROWS);
    lv_disp_drv_init(&g_disp_drv);
    g_disp_drv.hor_res = LAVUI_LCD_W;
    g_disp_drv.ver_res = LAVUI_LCD_H;
    g_disp_drv.flush_cb = lvgl_flush_cb;
    g_disp_drv.draw_buf = &g_disp_buf;
    lv_disp_drv_register(&g_disp_drv);

    lavshell_init();
#ifdef LAVOS_HEADLESS_MODE
    if (lifecycle_test) {
        unsigned cycle;
        if (lavshell_register_app(&g_lifecycle_test_app) != 0) {
            fprintf(stderr, "lifecycle-test: registration failed\n");
            return 1;
        }
        if (lavshell_register_app(&g_lifecycle_test_app) == 0) {
            fprintf(stderr, "lifecycle-test: duplicate app ID accepted\n");
            return 1;
        }
        lavshell_launch_app_by_id(g_lifecycle_test_app.app_id);
        lavshell_set_screen(LAV_SCREEN_LOCK);
        lavshell_launch_app_by_id(g_lifecycle_test_app.app_id);
        if (g_lifecycle_enters != 1 || g_lifecycle_exits != 0 ||
            lavshell_get_screen() != LAV_SCREEN_APP) {
            fprintf(stderr, "lifecycle-test: resume mismatch enter=%u exit=%u screen=%u\n",
                    g_lifecycle_enters, g_lifecycle_exits,
                    (unsigned)lavshell_get_screen());
            return 1;
        }
        lavsdk_go_back(NULL);
        if (g_lifecycle_exits != 1 || lavshell_get_screen() != LAV_SCREEN_HOME) {
            fprintf(stderr, "lifecycle-test: exit mismatch enter=%u exit=%u screen=%u\n",
                    g_lifecycle_enters, g_lifecycle_exits,
                    (unsigned)lavshell_get_screen());
            return 1;
        }
        for (cycle = 0; cycle < 100; cycle++) {
            lavshell_launch_app_by_id(g_lifecycle_test_app.app_id);
            lavshell_set_screen(LAV_SCREEN_LOCK);
            lavshell_launch_app_by_id(g_lifecycle_test_app.app_id);
            lavsdk_go_back(NULL);
        }
        if (g_lifecycle_enters != 101 || g_lifecycle_exits != 101 ||
            lavshell_get_screen() != LAV_SCREEN_HOME) {
            fprintf(stderr, "lifecycle-test: repeated transitions mismatch enter=%u exit=%u screen=%u\n",
                    g_lifecycle_enters, g_lifecycle_exits,
                    (unsigned)lavshell_get_screen());
            return 1;
        }
        printf("lifecycle-test: resume, duplicate-ID rejection, and 100 transitions PASS\n");
    }
#endif
    lavshell_render_now();
    (void)lv_timer_handler();

#ifdef LAVOS_HEADLESS_MODE
    {
        lav_disp_stats_t st;
        lavui_pal_disp_get_stats(&st);
        printf("lavshell-headless: init flushes=%u bytes=%u draw_buf_rows=%d draw_buf_bytes=%u\n",
               (unsigned)st.flush_count, (unsigned)st.bytes_transferred,
               LAVUI_DRAW_BUF_ROWS, (unsigned)sizeof(g_draw_buf));

        if (out_dir) {
            char p[160];
            snprintf(p, sizeof(p), "%s/home-obsidian.ppm", out_dir);
            lavui_theme_set(LAV_THEME_OBSIDIAN);
            lavshell_set_screen(LAV_SCREEN_HOME);
            render_and_shot(p, 100);

            snprintf(p, sizeof(p), "%s/home-paper.ppm", out_dir);
            lavui_theme_set(LAV_THEME_PAPER);
            lavshell_set_screen(LAV_SCREEN_HOME);
            render_and_shot(p, 200);

            lavui_theme_set(LAV_THEME_OBSIDIAN);
            snprintf(p, sizeof(p), "%s/launcher.ppm", out_dir);
            lavshell_set_screen(LAV_SCREEN_LAUNCHER);
            render_and_shot(p, 300);

            snprintf(p, sizeof(p), "%s/lock.ppm", out_dir);
            lavshell_set_screen(LAV_SCREEN_LOCK);
            render_and_shot(p, 400);

            snprintf(p, sizeof(p), "%s/quick-settings.ppm", out_dir);
            lavshell_set_screen(LAV_SCREEN_QUICK_SETTINGS);
            render_and_shot(p, 500);

            snprintf(p, sizeof(p), "%s/system.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.system");
            render_and_shot(p, 600);

            snprintf(p, sizeof(p), "%s/files.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.files");
            render_and_shot(p, 700);

            snprintf(p, sizeof(p), "%s/settings.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.settings");
            render_and_shot(p, 800);

            snprintf(p, sizeof(p), "%s/notes.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.notes");
            render_and_shot(p, 900);

            snprintf(p, sizeof(p), "%s/terminal.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.terminal");
            render_and_shot(p, 1000);

            snprintf(p, sizeof(p), "%s/processes.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.processes");
            render_and_shot(p, 1100);

            snprintf(p, sizeof(p), "%s/calc.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.calc");
            render_and_shot(p, 1200);

            snprintf(p, sizeof(p), "%s/packages.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.packages");
            render_and_shot(p, 1300);

            snprintf(p, sizeof(p), "%s/music.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.music");
            render_and_shot(p, 1400);

            snprintf(p, sizeof(p), "%s/clock.ppm", out_dir);
            lavshell_launch_app_by_id("lavos.clock");
            render_and_shot(p, 1500);

            /* Exercise partial redraw cost on single focus move */
            lavui_theme_set(LAV_THEME_OBSIDIAN);
            lavshell_set_screen(LAV_SCREEN_HOME);
            render_and_shot(NULL, 1600);
            lavui_pal_disp_reset_stats();
            lavshell_handle_key(LAV_KEY_RIGHT, LAV_KEY_EV_PRESS, 1650);
            render_and_shot(NULL, 1660);
            lavui_pal_disp_get_stats(&st);
            printf("lavshell-headless: focus_move flushes=%u pixels=%u bytes=%u\n",
                   (unsigned)st.flush_count, (unsigned)st.pixels_transferred,
                   (unsigned)st.bytes_transferred);
        }
    }
#else
    {
        int frames = 0;
        while (!lavui_pal_should_quit()) {
            uint32_t now = lavui_pal_tick_ms();
            lav_key_event_t kev;
            while (lavui_pal_input_poll(&kev, now)) {
                lavshell_handle_key(kev.key, kev.ev, kev.timestamp_ms);
            }
            lavshell_tick(now);
            uint32_t wait = lv_timer_handler();
            frames++;
            if (max_frames > 0 && frames >= max_frames)
                break;
            lavui_pal_wait_ms(wait);
        }
    }
#endif

    lavui_pal_input_shutdown();
    lavui_pal_disp_shutdown();
    return 0;
}
