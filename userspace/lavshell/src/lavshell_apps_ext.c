/* SPDX-License-Identifier: GPL-2.0-only
 * lavshell_apps_ext.c - Additional essential Stage 5 LavOS apps:
 *   Calculator, Package Manager, Music Player, Clock & Stopwatch.
 *
 * All apps share the single LavShell LVGL runtime and avoid heavy dependencies.
 */
#include "lavshell.h"
#include <dirent.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* =========================================================================
 * 7. CALCULATOR (fixed-point 4-decimal parser: +, -, *, /, unary -, div/0)
 * ========================================================================= */
#define CALC_SCALE 10000LL

typedef struct {
    char expr[32];
    char result[24];
    int len;
    int btn_idx; /* 0..15 grid: 7 8 9 / 4 5 6 * 1 2 3 - 0 . C = */
    int err;
} calc_state_t;

static calc_state_t g_calc;
static const char *const k_calc_keys[16] = {
    "7", "8", "9", "/",
    "4", "5", "6", "*",
    "1", "2", "3", "-",
    "0", ".", "C", "="
};

typedef struct {
    const char *s;
    int err;
} calc_parser_t;

static long long calc_parse_expr(calc_parser_t *p);

static long long calc_parse_number(calc_parser_t *p)
{
    int neg = 0;
    long long whole = 0;
    long long frac = 0;
    long long fdiv = 1;
    int digits = 0;

    if (*p->s == '-') {
        neg = 1;
        p->s++;
    } else if (*p->s == '+') {
        p->s++;
    }
    while (*p->s >= '0' && *p->s <= '9') {
        whole = whole * 10 + (*p->s - '0');
        p->s++;
        digits++;
    }
    if (*p->s == '.') {
        p->s++;
        while (*p->s >= '0' && *p->s <= '9') {
            if (fdiv < CALC_SCALE) {
                frac = frac * 10 + (*p->s - '0');
                fdiv *= 10;
            }
            p->s++;
            digits++;
        }
    }
    if (digits == 0) {
        p->err = 1;
        return 0;
    }
    long long val = whole * CALC_SCALE + (frac * (CALC_SCALE / fdiv));
    return neg ? -val : val;
}

static long long calc_parse_term(calc_parser_t *p)
{
    long long left = calc_parse_number(p);
    while (!p->err && (*p->s == '*' || *p->s == '/')) {
        char op = *p->s++;
        long long right = calc_parse_number(p);
        if (p->err) return 0;
        if (op == '*') {
            left = (left * right) / CALC_SCALE;
        } else {
            if (right == 0) {
                p->err = 2; /* div by zero */
                return 0;
            }
            left = (left * CALC_SCALE) / right;
        }
    }
    return left;
}

static long long calc_parse_expr(calc_parser_t *p)
{
    long long left = calc_parse_term(p);
    while (!p->err && (*p->s == '+' || *p->s == '-')) {
        char op = *p->s++;
        long long right = calc_parse_term(p);
        if (p->err) return 0;
        left = (op == '+') ? (left + right) : (left - right);
    }
    return left;
}

static void calc_format_fixed(long long val, char *buf, size_t cap)
{
    int neg = 0;
    unsigned long long u;
    unsigned long long whole, frac;
    if (val < 0) {
        neg = 1;
        u = (unsigned long long)(-val);
    } else {
        u = (unsigned long long)val;
    }
    whole = u / (unsigned long long)CALC_SCALE;
    frac = u % (unsigned long long)CALC_SCALE;
    if (frac == 0) {
        snprintf(buf, cap, "%s%llu", neg ? "-" : "", whole);
    } else {
        char fbuf[8];
        int i;
        snprintf(fbuf, sizeof(fbuf), "%04llu", frac);
        for (i = 3; i > 0 && fbuf[i] == '0'; i--)
            fbuf[i] = '\0';
        snprintf(buf, cap, "%s%llu.%s", neg ? "-" : "", whole, fbuf);
    }
}

static void calc_eval(void)
{
    calc_parser_t p = { g_calc.expr, 0 };
    long long res;
    if (g_calc.len == 0) {
        snprintf(g_calc.result, sizeof(g_calc.result), "0");
        g_calc.err = 0;
        return;
    }
    res = calc_parse_expr(&p);
    if (!p.err && *p.s != '\0')
        p.err = 1;
    g_calc.err = p.err;
    if (p.err == 2)
        snprintf(g_calc.result, sizeof(g_calc.result), "DIV/0");
    else if (p.err)
        snprintf(g_calc.result, sizeof(g_calc.result), "ERR");
    else
        calc_format_fixed(res, g_calc.result, sizeof(g_calc.result));
}

static int calc_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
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

    /* 4x4 brutalist keypad grid */
    for (i = 0; i < 16; i++) {
        lv_coord_t x = (lv_coord_t)(6 + (i % 4) * 29 + (i % 4));
        lv_coord_t y = (lv_coord_t)(60 + (i / 4) * 21);
        lav_create_button(scr, x, y, 28, 19, k_calc_keys[i],
                          i == 15, i == g_calc.btn_idx);
    }

    lav_create_softkeys(scr, "DEL", NULL, "BACK");
}

static void calc_append_char(char ch)
{
    if (g_calc.len == 1 && g_calc.expr[0] == '0' && ch >= '0' && ch <= '9') {
        g_calc.expr[0] = ch;
        return;
    }
    if (g_calc.len < (int)sizeof(g_calc.expr) - 1) {
        g_calc.expr[g_calc.len++] = ch;
        g_calc.expr[g_calc.len] = '\0';
    }
}

static int calc_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev; (void)now_ms;
    if (key == LAV_KEY_RIGHT && (g_calc.btn_idx % 4) < 3) { g_calc.btn_idx++; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_LEFT && (g_calc.btn_idx % 4) > 0) { g_calc.btn_idx--; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_DOWN && g_calc.btn_idx < 12) { g_calc.btn_idx += 4; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_UP && g_calc.btn_idx >= 4) { g_calc.btn_idx -= 4; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_SOFT_LEFT || key == LAV_KEY_STAR) {
        if (g_calc.len > 0) g_calc.expr[--g_calc.len] = '\0';
        if (g_calc.len == 0) { g_calc.expr[0] = '0'; g_calc.expr[1] = '\0'; g_calc.len = 1; }
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key >= LAV_KEY_0 && key <= LAV_KEY_9) {
        calc_append_char((char)('0' + (key - LAV_KEY_0)));
        lavsdk_request_redraw(ctx);
        return 1;
    }
    if (key == LAV_KEY_OK) {
        const char *k = k_calc_keys[g_calc.btn_idx];
        if (k[0] == 'C') {
            g_calc.expr[0] = '0'; g_calc.expr[1] = '\0'; g_calc.len = 1;
            snprintf(g_calc.result, sizeof(g_calc.result), "0");
        } else if (k[0] == '=') {
            calc_eval();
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
    int count;
    int selected;
    int inspecting;
} pkg_state_t;

static pkg_state_t g_pkg;

static const char *pkg_dir_path(void)
{
    const char *p = getenv("LAVOS_PKG_DIR");
    return (p && p[0]) ? p : "/apps";
}

static void pkg_reload(void)
{
    DIR *d;
    struct dirent *de;
    const char *base = pkg_dir_path();
    g_pkg.count = 0;
    d = opendir(base);
    if (!d) return;
    while ((de = readdir(d)) != NULL && g_pkg.count < PKG_MAX) {
        char mpath[160];
        FILE *f;
        char mbuf[512];
        size_t n;
        if (de->d_name[0] == '.') continue;
        snprintf(mpath, sizeof(mpath), "%s/%s/manifest.kv", base, de->d_name);
        f = fopen(mpath, "r");
        if (!f) continue;
        n = fread(mbuf, 1, sizeof(mbuf) - 1, f);
        mbuf[n] = '\0';
        fclose(f);
        if (lavsdk_manifest_parse_kv(mbuf, n, &g_pkg.pkgs[g_pkg.count], NULL, 0) == 0) {
            g_pkg.count++;
        }
    }
    closedir(d);
    if (g_pkg.selected >= g_pkg.count)
        g_pkg.selected = g_pkg.count > 0 ? g_pkg.count - 1 : 0;
}

static int pkg_enter(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    (void)ctx; (void)scr;
    g_pkg.inspecting = 0;
    pkg_reload();
    return 0;
}

static void pkg_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    char clk[16];
    int i;
    snprintf(clk, sizeof(clk), s->time_valid ? "%02u:%02u" : "--:--", s->hour, s->minute);

    lav_create_status_bar(scr, 0, clk, s->bat_valid, s->bat_pct);
    lav_create_header(scr, "Packages");

    if (g_pkg.inspecting && g_pkg.count > 0) {
        const lav_manifest_t *m = &g_pkg.pkgs[g_pkg.selected];
        char rambuf[20];
        snprintf(rambuf, sizeof(rambuf), "%u KiB", (unsigned)m->memory_limit_kib);
        lav_create_list_row(scr, 6, 46, 116, "Name", m->name, 0);
        lav_create_list_row(scr, 6, 64, 116, "Version", m->version, 0);
        lav_create_list_row(scr, 6, 82, 116, "SDK", m->sdk_version, 0);
        lav_create_list_row(scr, 6, 100, 116, "RAM cap", rambuf, 0);
        lav_create_list_row(scr, 6, 118, 116, "Isolation", "NOMMU", 0);
        lav_create_softkeys(scr, NULL, NULL, "BACK");
        return;
    }

    if (g_pkg.count == 0) {
        lav_create_state_view(scr, 46, 94, "No packages", "No manifests found in /apps.");
    } else {
        for (i = 0; i < g_pkg.count && i < 5; i++) {
            lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 18), 116,
                                g_pkg.pkgs[i].name, g_pkg.pkgs[i].version,
                                i == g_pkg.selected);
        }
    }
    lav_create_softkeys(scr, g_pkg.count ? "INFO" : NULL, NULL, "BACK");
}

static int pkg_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev; (void)now_ms;
    if (g_pkg.inspecting) {
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK) {
            g_pkg.inspecting = 0;
            lavsdk_request_redraw(ctx);
        }
        return 1;
    }
    if (key == LAV_KEY_DOWN && g_pkg.selected + 1 < g_pkg.count) { g_pkg.selected++; lavsdk_request_redraw(ctx); return 1; }
    if (key == LAV_KEY_UP && g_pkg.selected > 0) { g_pkg.selected--; lavsdk_request_redraw(ctx); return 1; }
    if ((key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) && g_pkg.count > 0) {
        g_pkg.inspecting = 1;
        lavsdk_request_redraw(ctx);
        return 1;
    }
    return 0;
}

const lav_app_desc_t g_app_packages = {
    .app_id = "lavos.packages", .name = "Packages", .version = "1.0",
    .icon = LAV_ICON_PKG, .capabilities = LAV_CAP_STORAGE,
    .on_enter = pkg_enter, .on_render = pkg_render, .on_key = pkg_key,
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
 * 10. CLOCK & STOPWATCH (live clock + monotonic stopwatch)
 * ========================================================================= */
typedef struct {
    int running;
    uint32_t start_ms;
    uint32_t elapsed_ms;
    uint32_t last_shown_ds;
} clock_state_t;

static clock_state_t g_clk;

static void clock_render(lav_app_ctx_t *ctx, lv_obj_t *scr)
{
    const lav_sys_info_t *s = lavsdk_sys_info(ctx);
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16], swbuf[24];
    uint32_t total_ms = g_clk.elapsed_ms;
    uint32_t secs, mins, ds;

    if (g_clk.running) {
        total_ms += (uint32_t)(lavui_pal_tick_ms() - g_clk.start_ms);
    }
    mins = total_ms / 60000U;
    secs = (total_ms / 1000U) % 60U;
    ds = (total_ms / 100U) % 10U;

    snprintf(clk, sizeof(clk), s->time_valid ? "%02u:%02u" : "--:--", s->hour, s->minute);
    snprintf(swbuf, sizeof(swbuf), "%02lu:%02lu.%lu",
             (unsigned long)mins, (unsigned long)secs, (unsigned long)ds);

    lav_create_status_bar(scr, 0, "CLK", s->bat_valid, s->bat_pct);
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
    lv_label_set_text(swl, "STOPWATCH");
    lv_obj_set_style_text_font(swl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(swl, p->fg_secondary, 0);
    lv_obj_set_pos(swl, 6, 88);

    lv_obj_t *sw = lv_label_create(scr);
    lv_label_set_text(sw, swbuf);
#ifdef LAVOS_COMPACT_FONTS
    lv_obj_set_style_text_font(sw, &lv_font_montserrat_18, 0);
#else
    lv_obj_set_style_text_font(sw, &lv_font_montserrat_22, 0);
#endif
    lv_obj_set_style_text_color(sw, p->fg, 0);
    lv_obj_set_pos(sw, 6, 102);

    lav_create_softkeys(scr, g_clk.running ? "PAUSE" : "START", "RESET", "BACK");
}

static int clock_key(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    (void)ev;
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
    if (g_clk.running) {
        uint32_t ds = (g_clk.elapsed_ms + (uint32_t)(now_ms - g_clk.start_ms)) / 100U;
        if (ds != g_clk.last_shown_ds) {
            g_clk.last_shown_ds = ds;
            lavsdk_request_redraw(ctx);
        }
    }
}

const lav_app_desc_t g_app_clock = {
    .app_id = "lavos.clock", .name = "Clock", .version = "1.0",
    .icon = LAV_ICON_CLOCK, .capabilities = 0,
    .on_render = clock_render, .on_key = clock_key, .on_tick = clock_tick,
};
