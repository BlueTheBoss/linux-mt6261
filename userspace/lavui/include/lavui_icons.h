/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_icons.h - Monochrome 1-bit icons matching docs/design/references SVG sheets.
 *
 * Crisp pixel-aligned geometry designed for 128x160 RGB565 with zero anti-aliasing
 * artifacts and instant inversion on focus selection.
 */
#ifndef LAVUI_ICONS_H
#define LAVUI_ICONS_H

#include <stdint.h>
#include "lvgl.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    LAV_ICON_BRAND = 0,   /* 9x9 LAV geometric mark (home.svg) */
    LAV_ICON_FILES,       /* 14x14 folder outline */
    LAV_ICON_TERMINAL,    /* 14x14 terminal >_ box */
    LAV_ICON_SYSTEM,      /* 14x14 bar graph */
    LAV_ICON_SETTINGS,    /* 14x14 sliders */
    LAV_ICON_NOTES,       /* 14x14 document lines */
    LAV_ICON_PROCESSES,   /* 14x14 task stack */
    LAV_ICON_LAUNCHER,    /* 14x14 2x2 grid */
    LAV_ICON_NOTIF,       /* 14x14 inbox/bell frame */
    LAV_ICON_POWER,       /* 14x14 power symbol */
    LAV_ICON_LOCK,        /* 14x14 padlock */
    LAV_ICON_CALC,        /* 14x14 calculator grid */
    LAV_ICON_PKG,         /* 14x14 package box */
    LAV_ICON_MUSIC,       /* 14x14 music note */
    LAV_ICON_CLOCK,       /* 14x14 clock face */
    LAV_ICON_FOLDER_SM,   /* 9x9 compact folder indicator */
    LAV_ICON_COUNT
} lav_icon_id_t;

const lv_img_dsc_t *lavui_icon_get(lav_icon_id_t id);

#ifdef __cplusplus
}
#endif

#endif /* LAVUI_ICONS_H */
