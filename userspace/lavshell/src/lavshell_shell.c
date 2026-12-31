/* SPDX-License-Identifier: GPL-2.0-only
 * lavshell_shell.c - LavShell canonical Home, Launcher, Lock, Quick Settings,
 *                    Notifications, and Power Menu.
 *
 * Follows docs/design/DESIGN_LANGUAGE.md and docs/design/references/ SVGs strictly:
 *   - Home clock baseline y~43 (~30px bold), main divider y=49 (2px)
 *   - Date left (x=6), connectivity right (x=122) at y~59
 *   - 2x2 grid: Files (6,65), Terminal (65,65), System (6,104), Settings (65,104), 57x36
 *   - Footer divider y=146, soft keys left/right
 */
#include "lavshell.h"
#include "lavsettings.h"
#include "lavui_pal.h"
#include <stdio.h>
#include <string.h>

struct lav_app_ctx {
    lav_sys_info_t sys;
    int dirty;
};

#define LAVSHELL_MAX_APPS 16
static const lav_app_desc_t *g_apps[LAVSHELL_MAX_APPS];
static int g_app_count = 0;

static lav_screen_t g_screen = LAV_SCREEN_HOME;
static lav_screen_t g_prev_screen = LAV_SCREEN_HOME;
static int g_home_focus = 0;       /* 0=Files, 1=Terminal, 2=System, 3=Settings */
static int g_launcher_focus = 0;
static int g_launcher_scroll = 0;  /* row offset in 2-column launcher */
static int g_qs_focus = 0;
static int g_power_focus = 0;      /* Safe default: 0 = Cancel */
static int g_notif_focus = 0;
static int g_active_app = -1;
static int g_dirty = 1;
static uint32_t g_last_sys_poll_ms = 0;
static uint32_t g_sys_poll_loops = 0;
static uint8_t g_prev_minute = 255;
static uint8_t g_prev_day = 255;

static lav_notif_t g_notifs[LAVSHELL_MAX_NOTIFS];
static int g_notif_count = 0;

static char g_err_heading[32];
static char g_err_detail[96];

static struct lav_app_ctx g_ctx;
static lv_obj_t *g_root = NULL;
static lv_obj_t *g_home_tiles[4];
static lv_obj_t *g_home_icons[4];
static lv_obj_t *g_home_labels[4];
static lv_obj_t *g_launcher_tiles[6];
static lv_obj_t *g_launcher_icons[6];
static lv_obj_t *g_launcher_labels[6];
static lv_obj_t *g_home_clock_lbl;
static lv_obj_t *g_home_date_lbl;
static lv_obj_t *g_lock_clock_lbl;
static lv_obj_t *g_lock_date_lbl;

static void update_home_tile_style(int idx, int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg = focused ? p->sel_bg : p->bg;
    lv_color_t fg = focused ? p->sel_fg : p->fg;
    if (!g_home_tiles[idx])
        return;
    lv_obj_set_style_bg_color(g_home_tiles[idx], bg, 0);
    lv_obj_set_style_border_width(g_home_tiles[idx], focused ? 0 : 1, 0);
    lv_obj_set_style_border_opa(g_home_tiles[idx], focused ? LV_OPA_TRANSP : LV_OPA_COVER, 0);
    if (g_home_icons[idx]) {
        lv_obj_set_style_img_recolor(g_home_icons[idx], fg, 0);
        lv_obj_set_pos(g_home_icons[idx], focused ? 5 : 4, focused ? 5 : 4);
    }
    if (g_home_labels[idx]) {
        lv_obj_set_style_text_color(g_home_labels[idx], fg, 0);
        lv_obj_set_pos(g_home_labels[idx], focused ? 5 : 4, focused ? 22 : 21);
    }
}

static void move_home_focus(int new_idx)
{
    if (new_idx == g_home_focus || new_idx < 0 || new_idx > 3)
        return;
    if (g_home_tiles[g_home_focus] && g_home_tiles[new_idx]) {
        update_home_tile_style(g_home_focus, 0);
        update_home_tile_style(new_idx, 1);
        g_home_focus = new_idx;
    } else {
        g_home_focus = new_idx;
        g_dirty = 1;
    }
}

static void update_launcher_tile_style(int slot, int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg = focused ? p->sel_bg : p->bg;
    lv_color_t fg = focused ? p->sel_fg : p->fg;
    if (slot < 0 || slot >= 6 || !g_launcher_tiles[slot])
        return;
    lv_obj_set_style_bg_color(g_launcher_tiles[slot], bg, 0);
    lv_obj_set_style_border_width(g_launcher_tiles[slot], focused ? 0 : 1, 0);
    lv_obj_set_style_border_opa(g_launcher_tiles[slot], focused ? LV_OPA_TRANSP : LV_OPA_COVER, 0);
    if (g_launcher_icons[slot]) {
        lv_obj_set_style_img_recolor(g_launcher_icons[slot], fg, 0);
        lv_obj_set_pos(g_launcher_icons[slot], focused ? 2 : 1, focused ? 5 : 4);
    }
    if (g_launcher_labels[slot]) {
        lv_obj_set_style_text_color(g_launcher_labels[slot], fg, 0);
        lv_obj_set_pos(g_launcher_labels[slot], focused ? 17 : 16, focused ? 8 : 7);
    }
}

static void move_launcher_focus(int new_idx, int total_rows)
{
    int old_idx = g_launcher_focus;
    int old_scroll = g_launcher_scroll;
    int new_scroll = old_scroll;
    int cur_row;
    if (new_idx == old_idx || new_idx < 0 || new_idx >= g_app_count)
        return;
    cur_row = new_idx / 2;
    if (cur_row < new_scroll)
        new_scroll = cur_row;
    if (cur_row >= new_scroll + 3)
        new_scroll = cur_row - 2;
    if (new_scroll > total_rows - 3)
        new_scroll = total_rows > 3 ? total_rows - 3 : 0;
    g_launcher_focus = new_idx;
    g_launcher_scroll = new_scroll;
    if (new_scroll == old_scroll) {
        int old_slot = old_idx - old_scroll * 2;
        int new_slot = new_idx - old_scroll * 2;
        if (old_slot >= 0 && old_slot < 6 && g_launcher_tiles[old_slot] &&
            new_slot >= 0 && new_slot < 6 && g_launcher_tiles[new_slot]) {
            update_launcher_tile_style(old_slot, 0);
            update_launcher_tile_style(new_slot, 1);
            return;
        }
    }
    g_dirty = 1;
}

static const char *const k_weekdays[7] = {
    "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"
};
static const char *const k_months[12] = {
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"
};

void lavsdk_request_redraw(lav_app_ctx_t *ctx)
{
    (void)ctx;
    g_dirty = 1;
}

void lavsdk_go_back(lav_app_ctx_t *ctx)
{
    (void)ctx;
    if (g_active_app >= 0 && g_apps[g_active_app]->on_exit)
        g_apps[g_active_app]->on_exit(&g_ctx);
    g_active_app = -1;
    g_screen = LAV_SCREEN_HOME;
    g_dirty = 1;
}

void lavsdk_notify(lav_app_ctx_t *ctx, const char *source, const char *title)
{
    (void)ctx;
    if (g_notif_count < LAVSHELL_MAX_NOTIFS) {
        lav_notif_t *n = &g_notifs[g_notif_count++];
        snprintf(n->source, sizeof(n->source), "%s", source ? source : "SYS");
        snprintf(n->title, sizeof(n->title), "%s", title ? title : "");
        n->timestamp_s = g_ctx.sys.uptime_valid ? g_ctx.sys.uptime_s : 0;
    }
    g_dirty = 1;
}

const lav_sys_info_t *lavsdk_sys_info(lav_app_ctx_t *ctx)
{
    return ctx ? &ctx->sys : &g_ctx.sys;
}

void lavsdk_set_error(lav_app_ctx_t *ctx, const char *heading, const char *detail)
{
    (void)ctx;
    snprintf(g_err_heading, sizeof(g_err_heading), "%s", heading ? heading : "ERROR");
    snprintf(g_err_detail, sizeof(g_err_detail), "%s", detail ? detail : "");
    g_screen = LAV_SCREEN_ERROR;
    g_dirty = 1;
}

int lavshell_register_app(const lav_app_desc_t *desc)
{
    int i;
    if (!desc || !desc->app_id || !desc->app_id[0] ||
        !desc->name || !desc->name[0] || g_app_count >= LAVSHELL_MAX_APPS)
        return -1;
    for (i = 0; i < g_app_count; i++) {
        if (strcmp(g_apps[i]->app_id, desc->app_id) == 0)
            return -1;
    }
    g_apps[g_app_count++] = desc;
    return 0;
}

int lavshell_app_count(void)
{
    return g_app_count;
}

const lav_app_desc_t *lavshell_app_at(int idx)
{
    if (idx < 0 || idx >= g_app_count)
        return NULL;
    return g_apps[idx];
}

void lavshell_register_builtin_apps(void)
{
    g_app_count = 0;
    lavshell_register_app(&g_app_files);
    lavshell_register_app(&g_app_terminal);
    lavshell_register_app(&g_app_system);
    lavshell_register_app(&g_app_settings);
    lavshell_register_app(&g_app_processes);
    lavshell_register_app(&g_app_notes);
    lavshell_register_app(&g_app_calc);
    lavshell_register_app(&g_app_packages);
    lavshell_register_app(&g_app_music);
    lavshell_register_app(&g_app_clock);
}

void lavshell_init(void)
{
    lav_settings_t st;
    memset(&g_ctx, 0, sizeof(g_ctx));
    if (lavsettings_load(NULL, &st) == 0)
        lavui_theme_set(st.paper_theme ? LAV_THEME_PAPER : LAV_THEME_OBSIDIAN);
    lavui_pal_input_set_repeat(st.key_repeat_ms, lavui_pal_tick_ms());
    lavui_pal_sys_query(&g_ctx.sys);
    g_last_sys_poll_ms = lavui_pal_tick_ms();
    g_sys_poll_loops = 0;
    g_prev_minute = g_ctx.sys.minute;
    g_prev_day = g_ctx.sys.day;
    lavshell_register_builtin_apps();
    g_screen = LAV_SCREEN_HOME;
    g_home_focus = 0;
    g_dirty = 1;
    g_root = lv_scr_act();
    lavsdk_notify(&g_ctx, "LAV", "LavShell initialized");
}

void lavshell_set_key_repeat_ms(uint16_t repeat_ms)
{
    lavui_pal_input_set_repeat(repeat_ms, lavui_pal_tick_ms());
}

void lavshell_set_screen(lav_screen_t scr)
{
    if (scr != g_screen)
        g_prev_screen = g_screen;
    g_screen = scr;
    g_dirty = 1;
}

lav_screen_t lavshell_get_screen(void)
{
    return g_screen;
}

static void launch_app_index(int idx)
{
    int rc;
    if (idx < 0 || idx >= g_app_count)
        return;
    /* Power/Quick Settings can hide an app without ending its lifetime. Resume
     * that instance instead of running on_enter again and resetting its state. */
    if (g_active_app == idx) {
        g_screen = LAV_SCREEN_APP;
        g_dirty = 1;
        return;
    }
    /* Ensure any previously active app releases its lazy resources first. */
    if (g_active_app >= 0 && g_active_app != idx && g_apps[g_active_app]->on_exit)
        g_apps[g_active_app]->on_exit(&g_ctx);
    g_active_app = idx;
    g_prev_screen = g_screen;
    if (g_apps[idx]->on_enter) {
        rc = g_apps[idx]->on_enter(&g_ctx, g_root);
        if (rc != 0) {
            char msg[64];
            snprintf(msg, sizeof(msg), "App failed to start (err %d)", rc);
            lavsdk_set_error(&g_ctx, g_apps[idx]->name, msg);
            g_active_app = -1;
            return;
        }
    }
    g_screen = LAV_SCREEN_APP;
    g_dirty = 1;
}

void lavshell_launch_app_by_id(const char *app_id)
{
    int i;
    if (!app_id) return;
    for (i = 0; i < g_app_count; i++) {
        if (strcmp(g_apps[i]->app_id, app_id) == 0) {
            launch_app_index(i);
            return;
        }
    }
}

static void format_clock(char *buf, size_t cap)
{
    lavsettings_format_clock(buf, (uint32_t)cap, g_ctx.sys.time_valid,
			     g_ctx.sys.hour, g_ctx.sys.minute);
}

static void format_date(char *buf, size_t cap)
{
    if (g_ctx.sys.time_valid && g_ctx.sys.weekday < 7 &&
        g_ctx.sys.month >= 1 && g_ctx.sys.month <= 12) {
        snprintf(buf, cap, "%s %02u %s",
                 k_weekdays[g_ctx.sys.weekday],
                 g_ctx.sys.day,
                 k_months[g_ctx.sys.month - 1]);
    } else {
        snprintf(buf, cap, "DATE --");
    }
}

static void render_home(lv_obj_t *scr)
{
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16], date[24];
    format_clock(clk, sizeof(clk));
    format_date(date, sizeof(date));

    lav_create_status_bar(scr, 1, "LAV", g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);

    lv_obj_t *clock_lbl = lv_label_create(scr);
    lv_label_set_text(clock_lbl, clk);
#ifdef LAVOS_COMPACT_FONTS
    lv_obj_set_style_text_font(clock_lbl, &lv_font_montserrat_18, 0);
#else
    lv_obj_set_style_text_font(clock_lbl, &lv_font_montserrat_30, 0);
#endif
    lv_obj_set_style_text_color(clock_lbl, p->fg, 0);
    lv_obj_set_pos(clock_lbl, 5, 16);
    g_home_clock_lbl = clock_lbl;

    lav_create_divider(scr, LAV_MARGIN_X, 49, LAV_CONTENT_W, LAV_MAJOR_DIV_W, p->border);

    lv_obj_t *dlbl = lv_label_create(scr);
    lv_label_set_text(dlbl, date);
    lv_obj_set_style_text_font(dlbl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(dlbl, p->fg, 0);
    lv_obj_set_pos(dlbl, LAV_MARGIN_X, 53);
    g_home_date_lbl = dlbl;

    const char *right_meta = "";
    if (g_ctx.sys.net_valid && g_ctx.sys.net_label[0])
        right_meta = g_ctx.sys.net_label;
    else if (g_ctx.sys.env_mode == LAV_ENV_TARGET_SIM)
        right_meta = "SIM";
    else if (g_ctx.sys.env_mode == LAV_ENV_HOST)
        right_meta = "HOST";

    if (right_meta[0]) {
        lv_obj_t *nlbl = lv_label_create(scr);
        lv_label_set_text(nlbl, right_meta);
        lv_obj_set_width(nlbl, 54);
        lv_obj_set_style_text_align(nlbl, LV_TEXT_ALIGN_RIGHT, 0);
        lv_obj_set_style_text_font(nlbl, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(nlbl, p->fg_secondary, 0);
        lv_obj_set_pos(nlbl, 68, 53);
    }

    /* Canonical 2x2 tile grid matching docs/design/references/home.svg */
    g_home_tiles[0] = lav_create_home_tile(scr, 6,  65,  LAV_ICON_FILES,    "Files",    g_home_focus == 0);
    g_home_tiles[1] = lav_create_home_tile(scr, 65, 65,  LAV_ICON_TERMINAL, "Terminal", g_home_focus == 1);
    g_home_tiles[2] = lav_create_home_tile(scr, 6,  104, LAV_ICON_SYSTEM,   "System",   g_home_focus == 2);
    g_home_tiles[3] = lav_create_home_tile(scr, 65, 104, LAV_ICON_SETTINGS, "Settings", g_home_focus == 3);
    for (int i = 0; i < 4; i++) {
        g_home_icons[i]  = lv_obj_get_child(g_home_tiles[i], 0);
        g_home_labels[i] = lv_obj_get_child(g_home_tiles[i], 1);
    }

    lav_create_softkeys(scr, "APPS", NULL, "LOCK");
}

static void render_launcher(lv_obj_t *scr)
{
    char clk[16];
    int i;
    int visible_rows = 3;
    int total_rows = (g_app_count + 1) / 2;
    int start_idx = g_launcher_scroll * 2;
    int end_idx = start_idx + visible_rows * 2;
    format_clock(clk, sizeof(clk));
    lav_create_status_bar(scr, 0, clk, g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);
    lav_create_header(scr, "Apps");

    for (i = start_idx; i < g_app_count && i < end_idx; i++) {
        int rel = i - start_idx;
        lv_coord_t x = (rel % 2 == 0) ? 6 : 64;
        lv_coord_t y = (lv_coord_t)(46 + (rel / 2) * 28);
        g_launcher_tiles[rel] = lav_create_launcher_tile(
            scr, x, y, g_apps[i]->icon, g_apps[i]->name, i == g_launcher_focus);
        g_launcher_icons[rel] = lv_obj_get_child(g_launcher_tiles[rel], 0);
        g_launcher_labels[rel] = lv_obj_get_child(g_launcher_tiles[rel], 1);
    }
    if (total_rows > visible_rows) {
        lav_create_scrollbar(scr, 123, 46, 82, total_rows, visible_rows, g_launcher_scroll);
    }
    lav_create_softkeys(scr, "OPEN", NULL, "BACK");
}

static void render_lock(lv_obj_t *scr)
{
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16], date[24];
    format_clock(clk, sizeof(clk));
    format_date(date, sizeof(date));

    lav_create_status_bar(scr, 1, "LAV", g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);

    lv_obj_t *clock_lbl = lv_label_create(scr);
    lv_label_set_text(clock_lbl, clk);
#ifdef LAVOS_COMPACT_FONTS
    lv_obj_set_style_text_font(clock_lbl, &lv_font_montserrat_18, 0);
#else
    lv_obj_set_style_text_font(clock_lbl, &lv_font_montserrat_36, 0);
#endif
    lv_obj_set_style_text_color(clock_lbl, p->fg, 0);
    lv_obj_set_pos(clock_lbl, 6, 48);
    g_lock_clock_lbl = clock_lbl;

    lav_create_divider(scr, LAV_MARGIN_X, 90, LAV_CONTENT_W, LAV_MAJOR_DIV_W, p->border);

    lv_obj_t *dlbl = lv_label_create(scr);
    lv_label_set_text(dlbl, date);
    lv_obj_set_style_text_font(dlbl, &lv_font_montserrat_10, 0);
    lv_obj_set_style_text_color(dlbl, p->fg, 0);
    g_lock_date_lbl = dlbl;
    lv_obj_set_pos(dlbl, LAV_MARGIN_X, 98);

    lav_create_softkeys(scr, NULL, NULL, "UNLOCK");
}

static void render_quick_settings(lv_obj_t *scr)
{
    const lav_palette_t *p = lavui_theme_palette();
    char clk[16];
    format_clock(clk, sizeof(clk));
    lav_create_status_bar(scr, 0, clk, g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);
    lav_create_header(scr, "Quick");

    lav_create_toggle_row(scr, 6, 46, 116, "Paper theme",
                          lavui_theme_current() == LAV_THEME_PAPER, g_qs_focus == 0);

    lv_obj_t *bl = lv_label_create(scr);
    lv_label_set_text(bl, "BACKLIGHT (HW N/A)");
    lv_obj_set_style_text_font(bl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(bl, p->fg_secondary, 0);
    lv_obj_set_pos(bl, 6, 68);
    lav_create_slider(scr, 6, 78, 116, 0, 10, 100, "%", g_qs_focus == 1, 0);

    lav_create_list_row(scr, 6, 102, 116, "Notifications", ">", g_qs_focus == 2);
    lav_create_list_row(scr, 6, 120, 116, "Power menu", ">", g_qs_focus == 3);

    lav_create_softkeys(scr, "SET", NULL, "BACK");
}

static void render_notifications(lv_obj_t *scr)
{
    char clk[16];
    int i;
    format_clock(clk, sizeof(clk));
    lav_create_status_bar(scr, 0, clk, g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);
    lav_create_header(scr, "Inbox");

    if (g_notif_count == 0) {
        lav_create_state_view(scr, 46, 96, "No items", "System messages appear here.");
    } else {
        for (i = 0; i < g_notif_count && i < 5; i++) {
            lav_create_list_row(scr, 6, (lv_coord_t)(46 + i * 19), 116,
                                g_notifs[i].title, g_notifs[i].source,
                                i == g_notif_focus);
        }
    }
    lav_create_softkeys(scr, g_notif_count ? "CLEAR" : NULL, NULL, "BACK");
}

static void render_power_menu(lv_obj_t *scr)
{
    char clk[16];
    format_clock(clk, sizeof(clk));
    lav_create_status_bar(scr, 0, clk, g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);
    lav_create_header(scr, "Power");

    lav_create_list_row(scr, 6, 46, 116, "Cancel",   NULL, g_power_focus == 0);
    lav_create_list_row(scr, 6, 65, 116, "Lock",     NULL, g_power_focus == 1);
    lav_create_list_row(scr, 6, 84, 116, "Restart",  "--", g_power_focus == 2);
    lav_create_list_row(scr, 6, 103, 116, "Shutdown", "--", g_power_focus == 3);

    lav_create_softkeys(scr, "OK", NULL, "BACK");
}

void lavshell_render_now(void)
{
    const lav_palette_t *p = lavui_theme_palette();
    if (!g_root)
        g_root = lv_scr_act();

    lv_obj_clean(g_root);
    memset(g_home_tiles, 0, sizeof(g_home_tiles));
    memset(g_home_icons, 0, sizeof(g_home_icons));
    memset(g_home_labels, 0, sizeof(g_home_labels));
    memset(g_launcher_tiles, 0, sizeof(g_launcher_tiles));
    memset(g_launcher_icons, 0, sizeof(g_launcher_icons));
    memset(g_launcher_labels, 0, sizeof(g_launcher_labels));
    g_home_clock_lbl = NULL;
    g_home_date_lbl = NULL;
    g_lock_clock_lbl = NULL;
    g_lock_date_lbl = NULL;
    lav_style_flat_box(g_root, p->bg, p->bg, 0);

    switch (g_screen) {
    case LAV_SCREEN_HOME:           render_home(g_root); break;
    case LAV_SCREEN_LAUNCHER:       render_launcher(g_root); break;
    case LAV_SCREEN_LOCK:           render_lock(g_root); break;
    case LAV_SCREEN_QUICK_SETTINGS: render_quick_settings(g_root); break;
    case LAV_SCREEN_NOTIFICATIONS:  render_notifications(g_root); break;
    case LAV_SCREEN_POWER_MENU:     render_power_menu(g_root); break;
    case LAV_SCREEN_APP:
        if (g_active_app >= 0 && g_apps[g_active_app]->on_render)
            g_apps[g_active_app]->on_render(&g_ctx, g_root);
        break;
    case LAV_SCREEN_ERROR:
        lav_create_status_bar(g_root, 0, "ERR", g_ctx.sys.bat_valid, g_ctx.sys.bat_pct);
        lav_create_header(g_root, g_err_heading);
        lav_create_state_view(g_root, 46, 94, "Error", g_err_detail);
        lav_create_softkeys(g_root, NULL, NULL, "BACK");
        break;
    }
    g_dirty = 0;
}

void lavshell_handle_key(lav_key_t key, lav_key_ev_t ev, uint32_t now_ms)
{
    if (ev == LAV_KEY_EV_RELEASE)
        return;

    /* Global long-press shortcuts per docs/design/INTERACTION_GUIDELINES.md */
    if (ev == LAV_KEY_EV_LONG && key == LAV_KEY_SOFT_LEFT) {
        lavshell_set_screen(LAV_SCREEN_QUICK_SETTINGS);
        return;
    }
    if (key == LAV_KEY_POWER && ev == LAV_KEY_EV_PRESS) {
        if (g_screen == LAV_SCREEN_LOCK)
            lavshell_set_screen(LAV_SCREEN_HOME);
        else
            lavshell_set_screen(LAV_SCREEN_LOCK);
        return;
    }

    switch (g_screen) {
    case LAV_SCREEN_HOME:
        if (key == LAV_KEY_RIGHT && (g_home_focus % 2 == 0)) { move_home_focus(g_home_focus + 1); }
        else if (key == LAV_KEY_LEFT && (g_home_focus % 2 == 1)) { move_home_focus(g_home_focus - 1); }
        else if (key == LAV_KEY_DOWN && g_home_focus < 2) { move_home_focus(g_home_focus + 2); }
        else if (key == LAV_KEY_UP && g_home_focus >= 2) { move_home_focus(g_home_focus - 2); }
        else if (key == LAV_KEY_OK) { launch_app_index(g_home_focus); }
        else if (key == LAV_KEY_SOFT_LEFT) { lavshell_set_screen(LAV_SCREEN_LAUNCHER); }
        else if (key == LAV_KEY_SOFT_RIGHT) { lavshell_set_screen(LAV_SCREEN_LOCK); }
        break;

    case LAV_SCREEN_LAUNCHER: {
        int total_rows = (g_app_count + 1) / 2;
        if (key == LAV_KEY_RIGHT && g_launcher_focus + 1 < g_app_count) { move_launcher_focus(g_launcher_focus + 1, total_rows); }
        else if (key == LAV_KEY_LEFT && g_launcher_focus > 0) { move_launcher_focus(g_launcher_focus - 1, total_rows); }
        else if (key == LAV_KEY_DOWN && g_launcher_focus + 2 < g_app_count) { move_launcher_focus(g_launcher_focus + 2, total_rows); }
        else if (key == LAV_KEY_UP && g_launcher_focus >= 2) { move_launcher_focus(g_launcher_focus - 2, total_rows); }
        else if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) { launch_app_index(g_launcher_focus); return; }
        else if (key == LAV_KEY_SOFT_RIGHT) { lavshell_set_screen(LAV_SCREEN_HOME); return; }
        break;
    }

    case LAV_SCREEN_LOCK:
        if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_RIGHT)
            lavshell_set_screen(LAV_SCREEN_HOME);
        break;

    case LAV_SCREEN_QUICK_SETTINGS:
        if (key == LAV_KEY_DOWN && g_qs_focus < 3) { g_qs_focus++; g_dirty = 1; }
        else if (key == LAV_KEY_UP && g_qs_focus > 0) { g_qs_focus--; g_dirty = 1; }
        else if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
            if (g_qs_focus == 0) {
                lav_settings_t st;
                int paper = (lavui_theme_current() != LAV_THEME_PAPER);
                (void)lavsettings_load(NULL, &st);
                st.paper_theme = paper;
                if (lavsettings_save(NULL, &st) == 0) {
                    lavui_theme_set(paper ? LAV_THEME_PAPER : LAV_THEME_OBSIDIAN);
                    g_dirty = 1;
                } else {
                    lavsdk_notify(&g_ctx, "SET", "Theme save failed");
                }
            }
            else if (g_qs_focus == 1) { lavsdk_notify(&g_ctx, "DISP", "Backlight HW unavailable"); }
            else if (g_qs_focus == 2) { lavshell_set_screen(LAV_SCREEN_NOTIFICATIONS); }
            else if (g_qs_focus == 3) { g_power_focus = 0; lavshell_set_screen(LAV_SCREEN_POWER_MENU); }
        } else if (key == LAV_KEY_SOFT_RIGHT) {
            lavshell_set_screen(LAV_SCREEN_HOME);
        }
        break;

    case LAV_SCREEN_NOTIFICATIONS:
        if (key == LAV_KEY_DOWN && g_notif_focus + 1 < g_notif_count) { g_notif_focus++; g_dirty = 1; }
        else if (key == LAV_KEY_UP && g_notif_focus > 0) { g_notif_focus--; g_dirty = 1; }
        else if (key == LAV_KEY_SOFT_LEFT && g_notif_count > 0) { g_notif_count = 0; g_notif_focus = 0; g_dirty = 1; }
        else if (key == LAV_KEY_SOFT_RIGHT) { lavshell_set_screen(LAV_SCREEN_HOME); }
        break;

    case LAV_SCREEN_POWER_MENU:
        if (key == LAV_KEY_DOWN && g_power_focus < 3) { g_power_focus++; g_dirty = 1; }
        else if (key == LAV_KEY_UP && g_power_focus > 0) { g_power_focus--; g_dirty = 1; }
        else if (key == LAV_KEY_OK || key == LAV_KEY_SOFT_LEFT) {
            if (g_power_focus == 0) lavshell_set_screen(LAV_SCREEN_HOME);
            else if (g_power_focus == 1) lavshell_set_screen(LAV_SCREEN_LOCK);
            else lavsdk_set_error(&g_ctx, "Power", "System power action unavailable");
        } else if (key == LAV_KEY_SOFT_RIGHT) {
            lavshell_set_screen(LAV_SCREEN_HOME);
        }
        break;

    case LAV_SCREEN_APP:
        if (g_active_app >= 0 && g_apps[g_active_app]->on_key) {
            if (!g_apps[g_active_app]->on_key(&g_ctx, key, ev, now_ms)) {
                if (key == LAV_KEY_SOFT_RIGHT)
                    lavsdk_go_back(&g_ctx);
            }
        } else if (key == LAV_KEY_SOFT_RIGHT) {
            lavsdk_go_back(&g_ctx);
        }
        break;

    case LAV_SCREEN_ERROR:
        if (key == LAV_KEY_SOFT_RIGHT || key == LAV_KEY_OK)
            lavshell_set_screen(LAV_SCREEN_HOME);
        break;
    }
}

void lavshell_tick(uint32_t now_ms)
{
    /* Guard against fast/uncalibrated hardware clocksource hammering full-screen
     * redraws every loop iteration and starving keypad input. */
    g_sys_poll_loops++;
    if (g_sys_poll_loops >= 200U &&
        (uint32_t)(now_ms - g_last_sys_poll_ms) >= 5000U) {
        g_sys_poll_loops = 0;
        g_last_sys_poll_ms = now_ms;
        lavui_pal_sys_query(&g_ctx.sys);
        if (g_screen == LAV_SCREEN_HOME || g_screen == LAV_SCREEN_LOCK) {
            int min_changed = (g_ctx.sys.minute != g_prev_minute);
            int day_changed = (g_ctx.sys.day != g_prev_day);
            if (min_changed || day_changed) {
                g_prev_minute = g_ctx.sys.minute;
                g_prev_day = g_ctx.sys.day;
                lv_obj_t *clk_lbl = (g_screen == LAV_SCREEN_HOME) ? g_home_clock_lbl : g_lock_clock_lbl;
                lv_obj_t *date_lbl = (g_screen == LAV_SCREEN_HOME) ? g_home_date_lbl : g_lock_date_lbl;
                if (clk_lbl && date_lbl) {
                    if (min_changed) {
                        char clk[16];
                        format_clock(clk, sizeof(clk));
                        lv_label_set_text(clk_lbl, clk);
                    }
                    if (day_changed) {
                        char date[24];
                        format_date(date, sizeof(date));
                        lv_label_set_text(date_lbl, date);
                    }
                } else {
                    g_dirty = 1;
                }
            }
        } else if (g_screen == LAV_SCREEN_APP && g_active_app >= 0 &&
                   strcmp(g_apps[g_active_app]->app_id, "lavos.system") == 0) {
            g_dirty = 1;
        }
    }
    if (g_screen == LAV_SCREEN_APP && g_active_app >= 0 && g_apps[g_active_app]->on_tick)
        g_apps[g_active_app]->on_tick(&g_ctx, now_ms);

    if (g_dirty)
        lavshell_render_now();
}
