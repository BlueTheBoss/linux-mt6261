/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_theme.c - Official Obsidian & Paper palettes (docs/design/tokens.json).
 */
#include "lavui_theme.h"

static lav_theme_id_t g_theme_id = LAV_THEME_OBSIDIAN;
static lav_palette_t g_palette;
static int g_initialized = 0;

static void build_palette(lav_theme_id_t id)
{
    g_palette.id = id;
    if (id == LAV_THEME_PAPER) {
        g_palette.bg           = lv_color_hex(0xF5F5F5);
        g_palette.surface      = lv_color_hex(0xE5E5E5);
        g_palette.fg           = lv_color_hex(0x090909);
        g_palette.fg_secondary = lv_color_hex(0x555555);
        g_palette.border       = lv_color_hex(0x090909);
        g_palette.border_dim   = lv_color_hex(0xBBBBBB);
        g_palette.inactive     = lv_color_hex(0x555555);
        g_palette.sel_bg       = lv_color_hex(0x090909);
        g_palette.sel_fg       = lv_color_hex(0xFFFFFF);
    } else {
        g_palette.bg           = lv_color_hex(0x090909);
        g_palette.surface      = lv_color_hex(0x181818);
        g_palette.fg           = lv_color_hex(0xFFFFFF);
        g_palette.fg_secondary = lv_color_hex(0xAAAAAA);
        g_palette.border       = lv_color_hex(0xFFFFFF);
        g_palette.border_dim   = lv_color_hex(0x444444);
        g_palette.inactive     = lv_color_hex(0x555555);
        g_palette.sel_bg       = lv_color_hex(0xFFFFFF);
        g_palette.sel_fg       = lv_color_hex(0x090909);
    }
    g_theme_id = id;
    g_initialized = 1;
}

const lav_palette_t *lavui_theme_palette(void)
{
    if (!g_initialized)
        build_palette(LAV_THEME_OBSIDIAN);
    return &g_palette;
}

lav_theme_id_t lavui_theme_current(void)
{
    return g_theme_id;
}

void lavui_theme_set(lav_theme_id_t id)
{
    build_palette(id);
}

void lavui_theme_toggle(void)
{
    build_palette(g_theme_id == LAV_THEME_OBSIDIAN ? LAV_THEME_PAPER : LAV_THEME_OBSIDIAN);
}
