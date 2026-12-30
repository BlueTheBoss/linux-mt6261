/* SPDX-License-Identifier: GPL-2.0-only
 * lavshell_apps_ext.c - Additional essential Stage 5 LavOS apps:
 *   Calculator, Package Manager, Music Player, Clock & Stopwatch.
 *
 * All apps share the single LavShell LVGL runtime and avoid heavy dependencies.
 */
#include "lavshell.h"
#include "lavcalc.h"
#include "lavstore.h"
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

/* =========================================================================
 * 7. CALCULATOR (bounded fixed-point arithmetic with precedence and groups)
 * ========================================================================= */
typedef struct {
    char expr[32];
    char result[24];
    int len;
    int btn_idx; /* 0..19, four columns by five rows */
    int err;
    int tools_page;
    int result_valid;
    int initialized;
    int64_t result_value;
    lavcalc_history_t history;
    lavcalc_memory_t memory;
} calc_state_t;

static calc_state_t g_calc;
static const char *const k_calc_keys[20] = {
    "7", "8", "9", "/",
    "4", "5", "6", "*",
    "1", "2", "3", "-",
    "0", ".", "(", "+",
    "C", ")", "%", "="
};
static const char *const k_calc_tools[20] = {
    "M+", "M-", "MR", "MC",
    "H1", "H2", "H3", "H4",
    "H5", "H6", "H7", "H8",
    "ANS", "C", "DEL", "=",
    " ", " ", " ", " "
};

static void calc_eval(void)
{
    int64_t res;
    lavcalc_status_t status;

    if (g_calc.len == 0) {
        snprintf(g_calc.result, sizeof(g_calc.result), "0");
        g_calc.err = 0;
        g_calc.result_valid = 0;
        return;
    }
    status = lavcalc_eval(g_calc.expr, &res);
    g_calc.err = (int)status;
    if (status == LAVCALC_DIV_ZERO)
        snprintf(g_calc.result, sizeof(g_calc.result), "DIV/0");
    else if (status == LAVCALC_RANGE)
        snprintf(g_calc.result, sizeof(g_calc.result), "RANGE");
    else if (status != LAVCALC_OK)
        snprintf(g_calc.result, sizeof(g_calc.result), "ERR");
    else if (lavcalc_format(res, g_calc.result, sizeof(g_calc.result)) < 0)
        snprintf(g_calc.result, sizeof(g_calc.result), "RANGE");
    g_calc.result_valid = status == LAVCALC_OK;
    if (g_calc.result_valid)
        g_calc.result_value = res;
}

static int calc_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    if (!g_calc.initialized) {
        lavcalc_history_init(&g_calc.history);
        lavcalc_memory_init(&g_calc.memory);
        g_calc.initialized = 1;
    }
    if (!g_calc.result[0]) {
        snprintf(g_calc.expr, sizeof(g_calc.expr), "0");
        g_calc.len = 1;
        snprintf(g_calc.result, sizeof(g_calc.result), "0");
    }
    return 0;
}

static void calc_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16];
    int i;
    snprintf(clk, sizeof(clk), s->time_valid ? "%02u:%02u" : "--:--", s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_divider(scr, 6, 17, 116, 1, p->border);

    /* Display box: expression top, result bold right-aligned */
    lv_obj_t *disp = lv_obj_create(scr);
    lav_style_flat_box(disp, p->surface, p->border, 1);
    lv_obj_set_pos(disp, 6, 20);
    lv_obj_set_size(disp, 116, 36);

    lv_obj_t *elbl = lv_label_create(disp);
    lv_label_set_text(elbl, g_calc.expr[0] ? g_calc.expr : "0");
    lv_label_set_long_mode(elbl, LV_LABEL_LONG_CLIP);
    lv_obj_set_width(elbl, 108);
    lv_obj_set_style_text_align(elbl, LV_TEXT_ALIGN_RIGHT, 0);
    lv_obj_set_style_text_font(elbl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(elbl, p->fg_secondary, 0);
    lv_obj_set_pos(elbl, 3, 2);

    lv_obj_t *rlbl = lv_label_create(disp);
    lv_label_set_text(rlbl, g_calc.result);
    lv_obj_set_width(rlbl, 108);
    lv_obj_set_style_text_align(rlbl, LV_TEXT_ALIGN_RIGHT, 0);
    lv_obj_set_style_text_font(rlbl, &lv_font_montserrat_18, 0);
    lv_obj_set_style_text_color(rlbl, p->fg, 0);
    lv_obj_set_pos(rlbl, 3, 13);

    /* The tools page uses four rows so every visible button is actionable. */
    for (i = 0; i < (g_calc.tools_page ? 16 : 20); i++) {
        lv_coord_t x = (lv_coord_t)(6 + (i % 4) * 29 + (i % 4));
        lv_coord_t y = (lv_coord_t)(59 + (i / 4) * 17);
        lav_create_button(scr, x, y, 28, 15,
                          g_calc.tools_page ? k_calc_tools[i] : k_calc_keys[i],
                          i == (g_calc.tools_page ? 15 : 19),
                          i == g_calc.btn_idx);
    }

    lav_create_softkeys(scr, g_calc.tools_page ? "CALC" : "DEL",
                        "# TOOLS", "BACK");
}

static void calc_append_char(char ch)
{
    if (g_calc.len == 1 && g_calc.expr[0] == '0' && ch >= '0' && ch <= '9') {
        g_calc.expr[0] = ch;
        g_calc.result_valid = 0;
        return;
    }
    if (g_calc.len == 1 && g_calc.expr[0] == '0' && ch == '(') {
        g_calc.expr[0] = ch;
        g_calc.result_valid = 0;
        return;
    }
    if (g_calc.len < (int)sizeof(g_calc.expr) - 1) {
        g_calc.expr[g_calc.len++] = ch;
        g_calc.expr[g_calc.len] = '\0';
        g_calc.result_valid = 0;
    }
}

static void calc_load_value(int64_t value)
{
    if (lavcalc_format(value, g_calc.expr, sizeof(g_calc.expr)) < 0) {
        g_calc.expr[0] = '0';
        g_calc.expr[1] = '\0';
        g_calc.len = 1;
        g_calc.result_valid = 0;
        return;
    }
    g_calc.len = (int)strlen(g_calc.expr);
    g_calc.result_value = value;
    g_calc.result_valid = 1;
    g_calc.err = 0;
    snprintf(g_calc.result, sizeof(g_calc.result), "%s", g_calc.expr);
}

static void calc_tool_activate(void)
{
    int64_t value;
    lavcalc_status_t status;

    switch (g_calc.btn_idx) {
    case 0:
    case 1:
        if (!g_calc.result_valid)
            calc_eval();
        if (!g_calc.result_valid)
            return;
        status = g_calc.btn_idx == 0 ?
            lavcalc_memory_add(&g_calc.memory, g_calc.result_value) :
            lavcalc_memory_subtract(&g_calc.memory, g_calc.result_value);
        if (status == LAVCALC_RANGE) {
            snprintf(g_calc.result, sizeof(g_calc.result), "RANGE");
            g_calc.err = (int)status;
        }
        break;
    case 2:
        status = lavcalc_memory_recall(&g_calc.memory, &value);
        if (status == LAVCALC_OK)
            calc_load_value(value);
        else
            snprintf(g_calc.result, sizeof(g_calc.result), "EMPTY");
        break;
    case 3:
        lavcalc_memory_clear(&g_calc.memory);
        break;
    case 4: case 5: case 6: case 7:
    case 8: case 9: case 10: case 11:
        status = lavcalc_history_get(&g_calc.history,
                                     (unsigned int)(g_calc.btn_idx - 4), &value);
        if (status == LAVCALC_OK)
            calc_load_value(value);
        else
            snprintf(g_calc.result, sizeof(g_calc.result), "EMPTY");
        break;
    case 12:
        status = lavcalc_history_get(&g_calc.history, 0, &value);
        if (status == LAVCALC_OK)
            calc_load_value(value);
        else
            snprintf(g_calc.result, sizeof(g_calc.result), "EMPTY");
        break;
    case 13:
        g_calc.expr[0] = '0';
        g_calc.expr[1] = '\0';
        g_calc.len = 1;
        g_calc.result_valid = 0;
        snprintf(g_calc.result, sizeof(g_calc.result), "0");
        break;
    case 14:
        if (g_calc.len > 0)
            g_calc.expr[--g_calc.len] = '\0';
        if (!g_calc.len) {
            g_calc.expr[0] = '0';
            g_calc.expr[1] = '\0';
            g_calc.len = 1;
        }
        g_calc.result_valid = 0;
        break;
    case 15:
        calc_eval();
        if (g_calc.result_valid)
            lavcalc_history_push(&g_calc.history, g_calc.result_value);
        break;
    default:
        break;
    }
}

static int calc_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    int last_index = g_calc.tools_page ? 15 : 19;
    (void)ev; (void)now_ms;
    if (key == LAV_KEY_HASH) {
        g_calc.tools_page = !g_calc.tools_page;
        g_calc.btn_idx = 0;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_RIGHT && g_calc.btn_idx < last_index &&
        (g_calc.btn_idx % 4) < 3) { g_calc.btn_idx++; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_LEFT && (g_calc.btn_idx % 4) > 0) { g_calc.btn_idx--; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_DOWN && g_calc.btn_idx + 4 <= last_index) { g_calc.btn_idx += 4; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_UP && g_calc.btn_idx >= 4) { g_calc.btn_idx -= 4; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_SOFT_LEFT || key == LAV_KEY_STAR) {
        if (g_calc.tools_page && key == LAV_KEY_SOFT_LEFT) {
            g_calc.tools_page = 0;
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (g_calc.len > 0) g_calc.expr[--g_calc.len] = '\0';
        if (g_calc.len == 0) { g_calc.expr[0] = '0'; g_calc.expr[1] = '\0'; g_calc.len = 1; }
        g_calc.result_valid = 0;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (!g_calc.tools_page && key >= LAV_KEY_0 && key <= LAV_KEY_9) {
        calc_append_char((char)('0' + (key - LAV_KEY_0)));
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_OK) {
        if (g_calc.tools_page) {
            calc_tool_activate();
            lavsdk_request_redraw(ctx);
            return 1;
        }
        const char *k = k_calc_keys[g_calc.btn_idx];
        if (k[0] == 'C') {
            g_calc.expr[0] = '0'; g_calc.expr[1] = '\0'; g_calc.len = 1;
            snprintf(g_calc.result, sizeof(g_calc.result), "0");
            g_calc.result_valid = 0;
        } else if (k[0] == '=') {
            calc_eval();
            if (g_calc.result_valid)
                lavcalc_history_push(&g_calc.history, g_calc.result_value);
        } else {
            calc_append_char(k[0]);
        }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

const lav_app_desc_t g_app_calc = {
    .app_id = "lavos.calc", .name = "Calc", .version = "1.0",
    .icon = LAV_ICON_CALC, .capabilities = 0,
    .on_enter = calc_enter, .on_render = calc_render, .on_key = calc_key,
};

/* =========================================================================
 * 8. PACKAGE MANAGER (scans LAVOS_PKG_DIR / /apps using lavsdk_manifest_parse)
 * ========================================================================= */
#define PKG_MAX 12
typedef struct {
    lav_manifest_t pkgs[PKG_MAX];
    const char *sources[PKG_MAX];
    int count;
    int selected;
    int inspecting;
} pkg_state_t;

static pkg_state_t *g_pkg = NULL;

static void pkg_scan_dir(const char *base, const char *src_tag)
{
    DIR *d;
    struct dirent *de;
    if (!g_pkg || !base) return;
    d = opendir(base);
    if (!d) return;
    while ((de = readdir(d)) != NULL && g_pkg->count < PKG_MAX) {
        char mpath[160];
        FILE *f;
        char mbuf[512];
        size_t n;
        int mlen;
        if (de->d_name[0] == '.') continue;
        mlen = snprintf(mpath, sizeof(mpath), "%s/%s/manifest.kv", base, de->d_name);
        if (mlen < 0 || (size_t)mlen >= sizeof(mpath)) continue;
        f = fopen(mpath, "r");
        if (!f) continue;
        n = fread(mbuf, 1, sizeof(mbuf) - 1, f);
        mbuf[n] = '\0';
        fclose(f);
        if (lavsdk_manifest_parse_kv(mbuf, n, &g_pkg->pkgs[g_pkg->count], NULL, 0) == 0) {
            g_pkg->sources[g_pkg->count] = src_tag;
            g_pkg->count++;
        }
    }
    closedir(d);
}

static void pkg_reload(void)
{
    const char *override = getenv("LAVOS_PKG_DIR");
    if (!g_pkg) return;
    g_pkg->count = 0;
    if (override && override[0]) {
        pkg_scan_dir(override, "DIR");
    } else {
        pkg_scan_dir("/apps", "NOR");
        pkg_scan_dir("/mnt/sd/apps", "SD");
    }
    if (g_pkg->selected >= g_pkg->count)
        g_pkg->selected = g_pkg->count > 0 ? g_pkg->count - 1 : 0;
}

static int pkg_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    if (!g_pkg) {
        g_pkg = (pkg_state_t *)calloc(1, sizeof(*g_pkg));
        if (!g_pkg)
            return -12; /* -ENOMEM */
    }
    g_pkg->inspecting = 0;
    pkg_reload();
    return 0;
}

static void pkg_leave(lav_app_ctx_t *ctx)
{
    (void)ctx;
    free(g_pkg);
    g_pkg = NULL;
}

static void pkg_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    char clk[16];
    int i;
    if (!g_pkg) return;
    snprintf(clk, sizeof(clk), s->time_valid ? "%02u:%02u" : "--:--", s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_header(scr, "Packages");

    if (g_pkg->inspecting && g_pkg->count > 0) {
        const lav_manifest_t *m = &g_pkg->pkgs[g_pkg->selected];
        char rambuf[20];
        snprintf(rambuf, sizeof(rambuf), "%u KiB", (unsigned)m->memory_limit_kib);
        lav_create_list_row(scr, 6, 46, 116, "Name", m->name, 0);
        lav_create_list_row(scr, 6, 64, 116, "Version", m->version, 0);
        lav_create_list_row(scr, 6, 82, 116, "SDK", m->sdk_version, 0);
        lav_create_list_row(scr, 6, 100, 116, "RAM cap", rambuf, 0);
        lav_create_list_row(scr, 6, 118, 116, "Source", g_pkg->sources[g_pkg->selected] ? g_pkg->sources[g_pkg->selected] : "--", 0);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
        return;
    }

    if (g_pkg->count == 0) {
        lav_create_state_view(scr, 46, 94, "No packages", "No manifests in /apps or SD.");
    } else {
        for (i = 0; i < g_pkg->count && i < 5; i++) {
            lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 18), 116,
                                g_pkg->pkgs[i].name, g_pkg->pkgs[i].version,
                                i == g_pkg->selected);
        }
    }
    lav_create_softkeys(scr, g_pkg->count ? "INFO" : NULL, NULL, "BACK");
}

static int pkg_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev; (void)now_ms;
    if (!g_pkg) return 0;
    if (g_pkg->inspecting) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK) {
            g_pkg->inspecting = 0;
            lavsdk_request_redraw(ctx);
        }
        return 1;
    }
    if (key == LAV_KEY_DOWN && g_pkg->selected + 1 < g_pkg->count) { g_pkg->selected++; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_UP && g_pkg->selected > 0) { g_pkg->selected--; lavsdk_request_redraw(ctx); return 1; }
    if ((key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) && g_pkg->count > 0) {
        g_pkg->inspecting = 1;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

const lav_app_desc_t g_app_packages = {
    .app_id = "lavos.packages", .name = "Packages", .version = "1.0",
    .icon = LAV_ICON_PKG, .capabilities = LAV_CAP_STORAGE,
    .on_enter = pkg_enter, .on_exit = pkg_leave,
    .on_render = pkg_render, .on_key = pkg_key,
};

/* =========================================================================
 * 9. MUSIC PLAYER (UI + decoupled software pipeline; audio HW pending)
 * ========================================================================= */
typedef struct {
    int playing;
    int track_idx;
    uint8_t progress_pct;
} music_state_t;

static music_state_t g_music;

static void music_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16];
    snprintf(clk, sizeof(clk), s->time_valid ? "%02u:%02u" : "--:--", s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_header(scr, "Music");

    lv_obj_t *trk = lv_label_create(scr);
    lv_label_set_text(trk, "No media loaded");
    lv_obj_set_style_text_font(trk, &lv_font_montserrat_10, 0);
    lv_obj_set_style_text_color(trk, p->fg, 0);
    lv_obj_set_pos(trk, 6, 48);

    lv_obj_t *st = lv_label_create(scr);
    lv_label_set_text(st, "AUDIO HW PENDING");
    lv_obj_set_style_text_font(st, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(st, p->fg_secondary, 0);
    lv_obj_set_pos(st, 6, 66);

    lav_create_progress(scr, 6, 86, 116, 6, g_music.progress_pct, 0);

    lav_create_button(scr, 6, 102, 36, 20, "PREV", 0, 0);
    lav_create_button(scr, 46, 102, 36, 20, g_music.playing ? "PAUSE" : "PLAY", 1, 1);
    lav_create_button(scr, 86, 102, 36, 20, "NEXT", 0, 0);

    lav_create_softkeys(scr, NULL, NULL, "BACK");
}

static int music_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev; (void)now_ms;
    if (key == LAV_KEY_OK) {
        lavsdk_notify(ctx, "AUDIO", "Hardware DSP pending");
        return 1;
    }
    return 0;
}

const lav_app_desc_t g_app_music = {
    .app_id = "lavos.music", .name = "Music", .version = "0.9",
    .icon = LAV_ICON_MUSIC, .capabilities = 0,
    .on_render = music_render, .on_key = music_key,
};

/* =========================================================================
 * 10. CLOCK, STOPWATCH, TIMERS & PERSISTENT ALARM
 * ========================================================================= */
#define CLOCK_MODE_COUNT 5
#define CLOCK_MODE_ALARM 4
static const uint32_t k_clock_presets_ms[4] = { 0U, 60000U, 300000U, 600000U };
static const char *const k_clock_mode_names[CLOCK_MODE_COUNT] = {
    "STOPWATCH", "TIMER 1M", "TIMER 5M", "TIMER 10M", "ALARM"
};

typedef struct {
    int mode; /* 0=stopwatch, 1..3=countdown presets, 4=alarm */
    int running;
    uint32_t start_ms;
    uint32_t elapsed_ms;
    uint32_t last_shown_ds;
    uint8_t alarm_loaded;
    uint8_t alarm_enabled;
    uint8_t alarm_hour;
    uint8_t alarm_min;
    int last_alarm_key;
    lv_obj_t *sw_lbl;
} clock_state_t;

static clock_state_t g_clk;

static const char *clock_alarm_path(void)
{
    static char s_path[128];
    const char *p = getenv("LAVOS_ALARM_PATH");
    if (p && p[0])
        return p;
    if (lavstore_path(NULL, "alarm.kv", s_path, sizeof(s_path)) == 0)
        return s_path;
    return "/tmp/lavos_alarm.kv";
}

static void clock_alarm_load(void)
{
    FILE *f;
    char buf[64];
    int en = 0, hh = 7, mm = 0;
    if (g_clk.alarm_loaded)
        return;
    g_clk.alarm_loaded = 1;
    g_clk.alarm_enabled = 0;
    g_clk.alarm_hour = 7;
    g_clk.alarm_min = 0;
    g_clk.last_alarm_key = -1;
    f = fopen(clock_alarm_path(), "r");
    if (!f)
        return;
    if (fgets(buf, sizeof(buf), f) && sscanf(buf, "%d %d %d", &en, &hh, &mm) == 3) {
        if (hh >= 0 && hh <= 23 && mm >= 0 && mm <= 59) {
            g_clk.alarm_enabled = en ? 1 : 0;
            g_clk.alarm_hour = (uint8_t)hh;
            g_clk.alarm_min = (uint8_t)mm;
        }
    }
    fclose(f);
}

static int clock_alarm_save(void)
{
    char buf[32];
    int n = snprintf(buf, sizeof(buf), "%u %u %u\n", (unsigned)g_clk.alarm_enabled,
                     (unsigned)g_clk.alarm_hour, (unsigned)g_clk.alarm_min);
    if (n < 0 || (size_t)n >= sizeof(buf))
        return 0;
    return lavstore_write_atomic(clock_alarm_path(), buf, (size_t)n) == 0;
}

static uint32_t clock_display_ms(uint32_t elapsed_ms)
{
    if (g_clk.mode == 0)
        return elapsed_ms;
    uint32_t target = k_clock_presets_ms[g_clk.mode];
    return (elapsed_ms >= target) ? 0U : (target - elapsed_ms);
}

static void clock_format_sw(uint32_t total_ms, char *buf, size_t cap)
{
    uint32_t disp_ms = clock_display_ms(total_ms);
    uint32_t mins = disp_ms / 60000U;
    uint32_t secs = (disp_ms / 1000U) % 60U;
    uint32_t ds = (disp_ms / 100U) % 10U;
    snprintf(buf, cap, "%02lu:%02lu.%lu",
             (unsigned long)mins, (unsigned long)secs, (unsigned long)ds);
}

static int clock_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    clock_alarm_load();
    return 0;
}

static void clock_leave(lav_app_ctx_t *ctx)
{
    (void)ctx;
    g_clk.sw_lbl = NULL;
}

static void clock_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16], swbuf[24];
    uint32_t total_ms = g_clk.elapsed_ms;

    clock_alarm_load();
    if (g_clk.running) {
        total_ms += (uint32_t)(lavui_pal_tick_ms() - g_clk.start_ms);
    }

    snprintf(clk, sizeof(clk), s->time_valid ? "%02u:%02u" : "--:--", s->hour, s->minute);

    lav_create_status_bar(scr, 0, g_clk.alarm_enabled ? "ALM" : "CLK", s->bat_valid, s->bat_pct);
    lav_create_header(scr, "Clock");

    lv_obj_t *now = lv_label_create(scr);
    lv_label_set_text(now, clk);
#ifdef LAVOS_COMPACT_FONTS
    lv_obj_set_style_text_font(now, &lv_font_montserrat_18, 0);
#else
    lv_obj_set_style_text_font(now, &lv_font_montserrat_30, 0);
#endif
    lv_obj_set_style_text_color(now, p->fg, 0);
    lv_obj_set_pos(now, 6, 44);

    lav_create_divider(scr, 6, 80, 116, 1, p->border_dim);

    lv_obj_t *swl = lv_label_create(scr);
    lv_label_set_text(swl, k_clock_mode_names[g_clk.mode]);
    lv_obj_set_style_text_font(swl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(swl, p->fg_secondary, 0);
    lv_obj_set_pos(swl, 6, 88);

    if (g_clk.mode == CLOCK_MODE_ALARM) {
        snprintf(swbuf, sizeof(swbuf), "%02u:%02u %s",
                 (unsigned)g_clk.alarm_hour, (unsigned)g_clk.alarm_min,
                 g_clk.alarm_enabled ? "ON" : "OFF");
        lv_obj_t *sw = lv_label_create(scr);
        lv_label_set_text(sw, swbuf);
#ifdef LAVOS_COMPACT_FONTS
        lv_obj_set_style_text_font(sw, &lv_font_montserrat_18, 0);
#else
        lv_obj_set_style_text_font(sw, &lv_font_montserrat_22, 0);
#endif
        lv_obj_set_style_text_color(sw, p->fg, 0);
        lv_obj_set_pos(sw, 6, 102);
        g_clk.sw_lbl = NULL;
        lav_create_softkeys(scr, g_clk.alarm_enabled ? "OFF" : "ON", "+5M", "BACK");
        return;
    }

    clock_format_sw(total_ms, swbuf, sizeof(swbuf));
    lv_obj_t *sw = lv_label_create(scr);
    lv_label_set_text(sw, swbuf);
#ifdef LAVOS_COMPACT_FONTS
    lv_obj_set_style_text_font(sw, &lv_font_montserrat_18, 0);
#else
    lv_obj_set_style_text_font(sw, &lv_font_montserrat_22, 0);
#endif
    lv_obj_set_style_text_color(sw, p->fg, 0);
    lv_obj_set_pos(sw, 6, 102);
    g_clk.sw_lbl = sw;

    lav_create_softkeys(scr, g_clk.running ? "PAUSE" : "START", "RESET", "BACK");
}

static int clock_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev;
    clock_alarm_load();
    if (key == LAV_KEY_UP && !g_clk.running) {
        g_clk.mode = (g_clk.mode + CLOCK_MODE_COUNT - 1) % CLOCK_MODE_COUNT;
        g_clk.elapsed_ms = 0;
        g_clk.last_shown_ds = 0;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_DOWN && !g_clk.running) {
        g_clk.mode = (g_clk.mode + 1) % CLOCK_MODE_COUNT;
        g_clk.elapsed_ms = 0;
        g_clk.last_shown_ds = 0;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (g_clk.mode == CLOCK_MODE_ALARM) {
        if (key == LAV_KEY_LEFT) {
            g_clk.alarm_hour = (uint8_t)((g_clk.alarm_hour + 23U) % 24U);
            (void)clock_alarm_save();
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_RIGHT) {
            g_clk.alarm_hour = (uint8_t)((g_clk.alarm_hour + 1U) % 24U);
            (void)clock_alarm_save();
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_HASH) {
            g_clk.alarm_min = (uint8_t)((g_clk.alarm_min + 5U) % 60U);
            (void)clock_alarm_save();
            lavsdk_request_redraw(ctx);
            return 1;
        }
        if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT || key == LAV_KEY_STAR) {
            g_clk.alarm_enabled = g_clk.alarm_enabled ? 0 : 1;
            g_clk.last_alarm_key = -1;
            if (clock_alarm_save())
                lavsdk_notify(ctx, "ALARM", g_clk.alarm_enabled ? "Alarm enabled" : "Alarm off");
            else
                lavsdk_notify(ctx, "ALARM", "Save failed");
            lavsdk_request_redraw(ctx);
            return 1;
        }
        return 0;
    }
    if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
        if (g_clk.running) {
            g_clk.elapsed_ms += (uint32_t)(now_ms - g_clk.start_ms);
            g_clk.running = 0;
        } else {
            g_clk.start_ms = now_ms;
            g_clk.running = 1;
        }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_HASH || key == LAV_KEY_0) {
        g_clk.running = 0;
        g_clk.elapsed_ms = 0;
        g_clk.last_shown_ds = 0;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

static void clock_tick(lav_app_ctx_t *ctx, uint32_t now_ms)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    clock_alarm_load();
    if (g_clk.alarm_enabled && s && s->time_valid) {
        int key = (int)s->day * 1440 + (int)s->hour * 60 + (int)s->minute;
        if (s->hour == g_clk.alarm_hour && s->minute == g_clk.alarm_min &&
            key != g_clk.last_alarm_key) {
            char msg[24];
            g_clk.last_alarm_key = key;
            snprintf(msg, sizeof(msg), "Alarm %02u:%02u",
                     (unsigned)g_clk.alarm_hour, (unsigned)g_clk.alarm_min);
            lavsdk_notify(ctx, "ALARM", msg);
            lavsdk_request_redraw(ctx);
        }
    }
    if (g_clk.running) {
        uint32_t total_ms = g_clk.elapsed_ms + (uint32_t)(now_ms - g_clk.start_ms);
        if (g_clk.mode > 0 && g_clk.mode < CLOCK_MODE_ALARM &&
            total_ms >= k_clock_presets_ms[g_clk.mode]) {
            g_clk.running = 0;
            g_clk.elapsed_ms = k_clock_presets_ms[g_clk.mode];
            lavsdk_notify(ctx, "CLOCK", "Timer done");
            lavsdk_request_redraw(ctx);
            return;
        }
        uint32_t ds = total_ms / 100U;
        if (ds != g_clk.last_shown_ds) {
            g_clk.last_shown_ds = ds;
            if (g_clk.sw_lbl) {
                char swbuf[24];
                clock_format_sw(total_ms, swbuf, sizeof(swbuf));
                lv_label_set_text(g_clk.sw_lbl, swbuf);
            } else {
                lavsdk_request_redraw(ctx);
            }
        }
    }
}

const lav_app_desc_t g_app_clock = {
    .app_id = "lavos.clock", .name = "Clock", .version = "1.3",
    .icon = LAV_ICON_CLOCK, .capabilities = 0,
    .on_enter = clock_enter, .on_render = clock_render,
    .on_key = clock_key, .on_tick = clock_tick, .on_exit = clock_leave,
};
