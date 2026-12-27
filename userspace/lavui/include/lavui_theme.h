/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_theme.h - Official LavOS Modern Monochrome Brutalist design tokens.
 *
 * Source of truth: docs/design/DESIGN_TOKENS.md & docs/design/tokens.json
 */
#ifndef LAVUI_THEME_H
#define LAVUI_THEME_H

#include <stdint.h>
#include "lvgl.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    LAV_THEME_OBSIDIAN = 0,  /* Default dark theme */
    LAV_THEME_PAPER    = 1   /* High-contrast light theme */
} lav_theme_id_t;

typedef struct {
    lav_theme_id_t id;
    lv_color_t bg;            /* Obsidian #090909 | Paper #F5F5F5 */
    lv_color_t surface;       /* Obsidian #181818 | Paper #E5E5E5 */
    lv_color_t fg;            /* Obsidian #FFFFFF | Paper #090909 */
    lv_color_t fg_secondary;  /* Obsidian #AAAAAA | Paper #555555 */
    lv_color_t border;        /* Obsidian #FFFFFF | Paper #090909 */
    lv_color_t border_dim;    /* Obsidian #444444 | Paper #BBBBBB */
    lv_color_t inactive;      /* Obsidian #555555 | Paper #555555 */
    lv_color_t sel_bg;        /* Obsidian #FFFFFF | Paper #090909 */
    lv_color_t sel_fg;        /* Obsidian #090909 | Paper #FFFFFF */
} lav_palette_t;

/* Canonical geometry constants from docs/design/tokens.json */
#define LAV_MARGIN_X         6
#define LAV_CONTENT_W        116
#define LAV_SPACE_UNIT       2
#define LAV_GRID_GAP_X       2
#define LAV_HOME_GAP_Y       3
#define LAV_TILE_W           57
#define LAV_HOME_TILE_H      36
#define LAV_ROW_H            18
#define LAV_STATUS_H         17
#define LAV_FOOTER_DIV_Y     145
#define LAV_SOFTKEY_Y        148
#define LAV_SOFTKEY_BASELINE 155
#define LAV_BORDER_W         1
#define LAV_BORDER_THIN      1
#define LAV_MAJOR_DIV_W      2
#define LAV_RADIUS           0

const lav_palette_t *lavui_theme_palette(void);
lav_theme_id_t lavui_theme_current(void);
void lavui_theme_set(lav_theme_id_t id);
void lavui_theme_toggle(void);

#ifdef __cplusplus
}
#endif

#endif /* LAVUI_THEME_H */
