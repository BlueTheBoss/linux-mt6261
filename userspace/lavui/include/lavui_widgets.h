/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_widgets.h - Reusable Modern Monochrome Brutalist UI components.
 *
 * Implements the component library from docs/design/COMPONENTS.md.
 * All widgets use Obsidian/Paper semantic tokens, 0px corner radius,
 * inverted rectangular focus, and physical keypad navigation.
 */
#ifndef LAVUI_WIDGETS_H
#define LAVUI_WIDGETS_H

#include <stdint.h>
#include "lvgl.h"
#include "lavui_icons.h"
#include "lavui_theme.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Apply crisp flat container defaults (0 radius, 0 pad, 0 border, theme bg). */
void lav_style_flat_box(lv_obj_t *obj, lv_color_t bg, lv_color_t border,
                        lv_coord_t border_w);

/* Horizontal crisp rule divider (1px minor or 2px major). */
lv_obj_t *lav_create_divider(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                             lv_coord_t w, lv_coord_t thickness, lv_color_t color);

/* Status bar (top 17px): brand mark/time on left, battery or — on right. */
lv_obj_t *lav_create_status_bar(lv_obj_t *parent, int show_brand,
                                const char *left_text,
                                uint8_t bat_valid, uint8_t bat_pct);

/* Standard app heading + 2px divider at y=39. */
lv_obj_t *lav_create_header(lv_obj_t *parent, const char *title);

/* Contextual soft-key footer bar (divider at y=146, labels at y=148). */
lv_obj_t *lav_create_softkeys(lv_obj_t *parent, const char *left,
                              const char *center, const char *right);

/* Home screen tile (57x36, icon upper-left, bold label lower-left). */
lv_obj_t *lav_create_home_tile(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                               lav_icon_id_t icon, const char *label, int focused);

/* Compact launcher tile (57x28, icon left + label right). */
lv_obj_t *lav_create_launcher_tile(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                   lav_icon_id_t icon, const char *label, int focused);

/* List row (116x18, left label, right value/chevron, inverted on focus). */
lv_obj_t *lav_create_list_row(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                              lv_coord_t w, const char *label, const char *value,
                              int focused);

/* List row with leading 9x9 monochrome icon (e.g. directory indicator in Files). */
lv_obj_t *lav_create_list_row_icon(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                   lv_coord_t w, lav_icon_id_t icon,
                                   const char *label, const char *value, int focused);

/* Toggle row (explicit "On" / "Off" state independent of focus). */
lv_obj_t *lav_create_toggle_row(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                lv_coord_t w, const char *label, int on, int focused);

/* Rectangular button (primary solid or secondary outlined). */
lv_obj_t *lav_create_button(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                            lv_coord_t w, lv_coord_t h, const char *label,
                            int primary, int focused);

/* Progress bar (sharp 0px track + fill, optional pct text). */
lv_obj_t *lav_create_progress(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                              lv_coord_t w, lv_coord_t h, uint8_t pct, int valid);

/* Slider (thin track, rectangular handle, value label). enabled=0 marks HW N/A. */
lv_obj_t *lav_create_slider(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                            lv_coord_t w, int value, int min_v, int max_v,
                            const char *unit, int focused, int enabled);

/* Checkbox row (sharp [x]/[ ] indicator + label). */
lv_obj_t *lav_create_checkbox(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                              lv_coord_t w, const char *label, int checked, int focused);

/* Text/numeric input field box (proportional Montserrat 10 for Notes/body). */
lv_obj_t *lav_create_text_field(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                lv_coord_t w, lv_coord_t h, const char *text,
                                const char *mode_hint, int focused);

/* Monospaced text field (unscii 8 for Terminal/code/raw output). */
lv_obj_t *lav_create_mono_field(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                lv_coord_t w, lv_coord_t h, const char *text,
                                const char *mode_hint, int focused);

/* Metric block (large number, label, unit). Shows "—" when valid=0. */
lv_obj_t *lav_create_metric(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                            lv_coord_t w, const char *label, const char *value,
                            const char *unit);

/* Modal dialog / confirmation prompt (safe choice focused by default). */
lv_obj_t *lav_create_dialog(lv_obj_t *parent, const char *title,
                            const char *message, const char *cancel_label,
                            const char *confirm_label, int focus_confirm);

/* Context menu overlay. */
lv_obj_t *lav_create_context_menu(lv_obj_t *parent, const char *title,
                                  const char *const *items, int count, int selected);

/* Centered empty / error / loading state panel. */
lv_obj_t *lav_create_state_view(lv_obj_t *parent, lv_coord_t y, lv_coord_t h,
                                const char *heading, const char *detail);

/* Scroll indicator bar on the right margin (2px wide). */
lv_obj_t *lav_create_scrollbar(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                               lv_coord_t h, int total, int visible, int offset);

#ifdef __cplusplus
}
#endif

#endif /* LAVUI_WIDGETS_H */
