/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_icons.c - Crisp 1-bit alpha icons matching docs/design/references/icons.svg.
 *
 * Uses LV_IMG_CF_ALPHA_1BIT so LVGL recolors icons dynamically via img_recolor
 * for Obsidian, Paper, and inverted focus states with zero duplicated bitmaps.
 */
#include "lavui_icons.h"

/* 9x9 LAV geometric mark (home.svg: M6 5H9V11H15V14H6ZM11 5H15V9H13V7H11Z, shifted by -6,-5)
 * Row stride = 2 bytes (9 bits MSB first) */
static const uint8_t icon_brand_map[] = {
    0xE7, 0x80, /* 11100111 1 */
    0xE7, 0x80, /* 11100111 1 */
    0xE1, 0x80, /* 11100001 1 */
    0xE1, 0x80, /* 11100001 1 */
    0xE0, 0x00, /* 11100000 0 */
    0xE0, 0x00, /* 11100000 0 */
    0xFF, 0x80, /* 11111111 1 */
    0xFF, 0x80, /* 11111111 1 */
    0xFF, 0x80, /* 11111111 1 */
};

/* 14x14 folder outline (icons.svg: M1 3H6L8 5H13V12H1ZM1 6H13) */
static const uint8_t icon_files_map[] = {
    0x00, 0x00,
    0x00, 0x00,
    0x00, 0x00,
    0x7E, 0x00, /* .111111....... */
    0x41, 0x00, /* .1.....1...... */
    0x40, 0xFC, /* .1......111111 */
    0x7F, 0xFC, /* .1111111111111 */
    0x40, 0x04, /* .1...........1 */
    0x40, 0x04,
    0x40, 0x04,
    0x40, 0x04,
    0x40, 0x04,
    0x7F, 0xFC, /* .1111111111111 */
    0x00, 0x00,
};

/* 14x14 terminal >_ box (icons.svg: M1 2H13V12H1ZM3 5L5 7L3 9M7 9H10) */
static const uint8_t icon_terminal_map[] = {
    0x00, 0x00,
    0x00, 0x00,
    0x7F, 0xFC, /* .1111111111111 */
    0x40, 0x04,
    0x40, 0x04,
    0x50, 0x04, /* .1.1.........1 */
    0x48, 0x04, /* .1..1........1 */
    0x44, 0x04, /* .1...1.......1 */
    0x48, 0x04, /* .1..1........1 */
    0x51, 0xE4, /* .1.1...1111..1 */
    0x40, 0x04,
    0x40, 0x04,
    0x7F, 0xFC, /* .1111111111111 */
    0x00, 0x00,
};

/* 14x14 system bars (icons.svg: M1 12H13M2 10V7H4V10ZM6 10V5H8V10ZM10 10V2H12V10Z) */
static const uint8_t icon_system_map[] = {
    0x00, 0x00,
    0x00, 0x00,
    0x00, 0x38, /* ..........111. */
    0x00, 0x28, /* ..........1.1. */
    0x00, 0x28,
    0x03, 0xA8, /* ......111.1.1. */
    0x02, 0xA8, /* ......1.1.1.1. */
    0x3A, 0xA8, /* ..111.1.1.1.1. */
    0x2A, 0xA8, /* ..1.1.1.1.1.1. */
    0x2A, 0xA8,
    0x3B, 0xB8, /* ..111.111.111. */
    0x00, 0x00,
    0x7F, 0xFC, /* .1111111111111 */
    0x00, 0x00,
};

/* 14x14 settings sliders (icons.svg: M1 4H5M8 4H13M5 2H8V6H5ZM1 10H8M11 10H13M8 8H11V12H8Z) */
static const uint8_t icon_settings_map[] = {
    0x00, 0x00,
    0x00, 0x00,
    0x07, 0x80, /* .....1111..... */
    0x04, 0x80, /* .....1..1..... */
    0x7C, 0xFC, /* .11111..111111 */
    0x04, 0x80, /* .....1..1..... */
    0x07, 0x80, /* .....1111..... */
    0x00, 0x00,
    0x00, 0xF0, /* ........1111.. */
    0x00, 0x90, /* ........1..1.. */
    0x7F, 0x9C, /* .11111111..111 */
    0x00, 0x90, /* ........1..1.. */
    0x00, 0xF0, /* ........1111.. */
    0x00, 0x00,
};

/* 14x14 notes document */
static const uint8_t icon_notes_map[] = {
    0x00, 0x00,
    0x3F, 0xE0, /* ..111111111... */
    0x20, 0x20,
    0x20, 0x20,
    0x2F, 0xA0,
    0x20, 0x20,
    0x2F, 0xA0,
    0x20, 0x20,
    0x2F, 0xA0,
    0x20, 0x20,
    0x27, 0x20,
    0x20, 0x20,
    0x3F, 0xE0,
    0x00, 0x00,
};

/* 14x14 processes list */
static const uint8_t icon_processes_map[] = {
    0x00, 0x00,
    0x00, 0x00,
    0x7F, 0xFC,
    0x40, 0x04,
    0x5F, 0xF4,
    0x40, 0x04,
    0x7F, 0xFC,
    0x40, 0x04,
    0x5F, 0xF4,
    0x40, 0x04,
    0x7F, 0xFC,
    0x00, 0x00,
    0x00, 0x00,
    0x00, 0x00,
};

/* 14x14 launcher 2x2 grid */
static const uint8_t icon_launcher_map[] = {
    0x00, 0x00,
    0x7C, 0x7C,
    0x44, 0x44,
    0x44, 0x44,
    0x44, 0x44,
    0x7C, 0x7C,
    0x00, 0x00,
    0x00, 0x00,
    0x7C, 0x7C,
    0x44, 0x44,
    0x44, 0x44,
    0x44, 0x44,
    0x7C, 0x7C,
    0x00, 0x00,
};

/* 14x14 notifications tray */
static const uint8_t icon_notif_map[] = {
    0x00, 0x00,
    0x00, 0x00,
    0x7F, 0xFC,
    0x40, 0x04,
    0x40, 0x04,
    0x40, 0x04,
    0x40, 0x04,
    0x5C, 0x74,
    0x44, 0x44,
    0x47, 0xC4,
    0x40, 0x04,
    0x7F, 0xFC,
    0x00, 0x00,
    0x00, 0x00,
};

/* 14x14 power symbol */
static const uint8_t icon_power_map[] = {
    0x00, 0x00,
    0x01, 0x80,
    0x01, 0x80,
    0x09, 0x90,
    0x19, 0x98,
    0x31, 0x8C,
    0x21, 0x84,
    0x20, 0x04,
    0x20, 0x04,
    0x30, 0x0C,
    0x18, 0x18,
    0x0F, 0xF0,
    0x03, 0xC0,
    0x00, 0x00,
};

/* 14x14 lock symbol */
static const uint8_t icon_lock_map[] = {
    0x00, 0x00,
    0x0F, 0xE0,
    0x08, 0x20,
    0x08, 0x20,
    0x08, 0x20,
    0x7F, 0xFC,
    0x40, 0x04,
    0x40, 0x04,
    0x43, 0x84,
    0x43, 0x84,
    0x41, 0x04,
    0x40, 0x04,
    0x7F, 0xFC,
    0x00, 0x00,
};

#define DEFINE_ICON_14(sym, map) { \
    .header.cf = LV_IMG_CF_ALPHA_1BIT, \
    .header.always_zero = 0, \
    .header.reserved = 0, \
    .header.w = 14, \
    .header.h = 14, \
    .data_size = sizeof(map), \
    .data = (map), \
}

static const lv_img_dsc_t g_icons[LAV_ICON_COUNT] = {
    [LAV_ICON_BRAND] = {
        .header.cf = LV_IMG_CF_ALPHA_1BIT,
        .header.always_zero = 0,
        .header.reserved = 0,
        .header.w = 9,
        .header.h = 9,
        .data_size = sizeof(icon_brand_map),
        .data = icon_brand_map,
    },
    [LAV_ICON_FILES]     = DEFINE_ICON_14(files, icon_files_map),
    [LAV_ICON_TERMINAL]  = DEFINE_ICON_14(terminal, icon_terminal_map),
    [LAV_ICON_SYSTEM]    = DEFINE_ICON_14(system, icon_system_map),
    [LAV_ICON_SETTINGS]  = DEFINE_ICON_14(settings, icon_settings_map),
    [LAV_ICON_NOTES]     = DEFINE_ICON_14(notes, icon_notes_map),
    [LAV_ICON_PROCESSES] = DEFINE_ICON_14(processes, icon_processes_map),
    [LAV_ICON_LAUNCHER]  = DEFINE_ICON_14(launcher, icon_launcher_map),
    [LAV_ICON_NOTIF]     = DEFINE_ICON_14(notif, icon_notif_map),
    [LAV_ICON_POWER]     = DEFINE_ICON_14(power, icon_power_map),
    [LAV_ICON_LOCK]      = DEFINE_ICON_14(lock, icon_lock_map),
};

const lv_img_dsc_t *lavui_icon_get(lav_icon_id_t id)
{
    if (id < 0 || id >= LAV_ICON_COUNT)
        return &g_icons[LAV_ICON_FILES];
    return &g_icons[id];
}
