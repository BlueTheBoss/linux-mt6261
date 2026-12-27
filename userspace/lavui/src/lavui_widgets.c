/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_widgets.c - Reusable Modern Monochrome Brutalist UI components.
 */
#include "lavui_widgets.h"
#include <stdio.h>
#include <string.h>

void lav_style_flat_box(lv_obj_t *obj, lv_color_t bg, lv_color_t border,
                        lv_coord_t border_w)
{
    lv_obj_set_style_radius(obj, 0, 0);
    lv_obj_set_style_pad_all(obj, 0, 0);
    lv_obj_set_style_shadow_width(obj, 0, 0);
    lv_obj_set_style_outline_width(obj, 0, 0);
    lv_obj_set_style_bg_color(obj, bg, 0);
    lv_obj_set_style_bg_opa(obj, LV_OPA_COVER, 0);
    lv_obj_set_style_border_color(obj, border, 0);
    lv_obj_set_style_border_width(obj, border_w, 0);
    lv_obj_set_style_border_opa(obj, border_w ? LV_OPA_COVER : LV_OPA_TRANSP, 0);
    lv_obj_clear_flag(obj, LV_OBJ_FLAG_SCROLLABLE);
}

lv_obj_t *lav_create_divider(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                             lv_coord_t w, lv_coord_t thickness, lv_color_t color)
{
    lv_obj_t *bar = lv_obj_create(parent);
    lav_style_flat_box(bar, color, color, 0);
    lv_obj_set_pos(bar, x, y);
    lv_obj_set_size(bar, w, thickness);
    return bar;
}

lv_obj_t *lav_create_status_bar(lv_obj_t *parent, int show_brand,
                                const char *left_text,
                                uint8_t bat_valid, uint8_t bat_pct)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *bar = lv_obj_create(parent);
    lav_style_flat_box(bar, p->bg, p->bg, 0);
    lv_obj_set_pos(bar, 0, 0);
    lv_obj_set_size(bar, 128, LAV_STATUS_H);

    if (show_brand) {
        lv_obj_t *mark = lv_img_create(bar);
        lv_img_set_src(mark, lavui_icon_get(LAV_ICON_BRAND));
        lv_obj_set_style_img_recolor(mark, p->fg, 0);
        lv_obj_set_style_img_recolor_opa(mark, LV_OPA_COVER, 0);
        lv_obj_set_pos(mark, 6, 5);

        lv_obj_t *lbl = lv_label_create(bar);
        lv_label_set_text(lbl, left_text ? left_text : "LAV");
        lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(lbl, p->fg, 0);
        lv_obj_set_pos(lbl, 19, 5);
    } else if (left_text) {
        lv_obj_t *lbl = lv_label_create(bar);
        lv_label_set_text(lbl, left_text);
        lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(lbl, p->fg, 0);
        lv_obj_set_pos(lbl, 6, 5);
    }

    /* Battery indicator: show real percentage only when bat_valid != 0. */
    char bat_buf[8];
    if (bat_valid)
        snprintf(bat_buf, sizeof(bat_buf), "%u%%", (unsigned)bat_pct);
    else
        snprintf(bat_buf, sizeof(bat_buf), "--");

    lv_obj_t *blbl = lv_label_create(bar);
    lv_label_set_text(blbl, bat_buf);
    lv_obj_set_style_text_font(blbl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(blbl, bat_valid ? p->fg : p->fg_secondary, 0);
    lv_obj_set_width(blbl, 34);
    lv_obj_set_style_text_align(blbl, LV_TEXT_ALIGN_RIGHT, 0);
    lv_obj_set_pos(blbl, 70, 5);

    lv_obj_t *shell = lv_obj_create(bar);
    lav_style_flat_box(shell, p->bg, bat_valid ? p->fg : p->fg_secondary, 1);
    lv_obj_set_pos(shell, 108, 6);
    lv_obj_set_size(shell, 13, 7);

    if (bat_valid && bat_pct > 0) {
        lv_coord_t fw = (lv_coord_t)((bat_pct > 100 ? 100 : bat_pct) * 9 / 100);
        if (fw < 1)
            fw = 1;
        lv_obj_t *fill = lv_obj_create(shell);
        lav_style_flat_box(fill, p->fg, p->fg, 0);
        lv_obj_set_pos(fill, 1, 1);
        lv_obj_set_size(fill, fw, 3);
    } else if (!bat_valid) {
        /* Distinct unavailable indicator so empty outline != 0% charge */
        lv_obj_t *dash = lv_obj_create(shell);
        lav_style_flat_box(dash, p->fg_secondary, p->fg_secondary, 0);
        lv_obj_set_pos(dash, 2, 2);
        lv_obj_set_size(dash, 7, 1);
    }

    lv_obj_t *tip = lv_obj_create(bar);
    lav_style_flat_box(tip, bat_valid ? p->fg : p->fg_secondary,
                       bat_valid ? p->fg : p->fg_secondary, 0);
    lv_obj_set_pos(tip, 121, 8);
    lv_obj_set_size(tip, 1, 3);

    return bar;
}

lv_obj_t *lav_create_header(lv_obj_t *parent, const char *title)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *lbl = lv_label_create(parent);
    lv_label_set_text(lbl, title ? title : "");
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_18, 0);
    lv_obj_set_style_text_color(lbl, p->fg, 0);
    lv_obj_set_pos(lbl, LAV_MARGIN_X, 17);

    lav_create_divider(parent, LAV_MARGIN_X, 39, LAV_CONTENT_W,
                       LAV_MAJOR_DIV_W, p->border);
    return lbl;
}

lv_obj_t *lav_create_softkeys(lv_obj_t *parent, const char *left,
                              const char *center, const char *right)
{
    const lav_palette_t *p = lavui_theme_palette();
    lav_create_divider(parent, LAV_MARGIN_X, LAV_FOOTER_DIV_Y, LAV_CONTENT_W,
                       1, p->fg_secondary);

    if (left && left[0]) {
        lv_obj_t *l = lv_label_create(parent);
        lv_label_set_text(l, left);
        lv_obj_set_style_text_font(l, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(l, p->fg, 0);
        lv_obj_set_pos(l, LAV_MARGIN_X, LAV_SOFTKEY_Y);
    }
    if (center && center[0]) {
        lv_obj_t *c = lv_label_create(parent);
        lv_label_set_text(c, center);
        lv_obj_set_style_text_font(c, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(c, p->fg_secondary, 0);
        lv_obj_set_width(c, 50);
        lv_obj_set_style_text_align(c, LV_TEXT_ALIGN_CENTER, 0);
        lv_obj_set_pos(c, 39, LAV_SOFTKEY_Y);
    }
    if (right && right[0]) {
        lv_obj_t *r = lv_label_create(parent);
        lv_label_set_text(r, right);
        lv_obj_set_style_text_font(r, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(r, p->fg, 0);
        lv_obj_set_width(r, 46);
        lv_obj_set_style_text_align(r, LV_TEXT_ALIGN_RIGHT, 0);
        lv_obj_set_pos(r, 76, LAV_SOFTKEY_Y);
    }
    return parent;
}

lv_obj_t *lav_create_home_tile(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                               lav_icon_id_t icon, const char *label, int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg = focused ? p->sel_bg : p->bg;
    lv_color_t fg = focused ? p->sel_fg : p->fg;

    lv_obj_t *tile = lv_obj_create(parent);
    lav_style_flat_box(tile, bg, p->border, focused ? 0 : 1);
    lv_obj_set_pos(tile, x, y);
    lv_obj_set_size(tile, LAV_TILE_W, LAV_HOME_TILE_H);

    lv_obj_t *img = lv_img_create(tile);
    lv_img_set_src(img, lavui_icon_get(icon));
    lv_obj_set_style_img_recolor(img, fg, 0);
    lv_obj_set_style_img_recolor_opa(img, LV_OPA_COVER, 0);
    lv_obj_set_pos(img, focused ? 5 : 4, focused ? 5 : 4);

    lv_obj_t *lbl = lv_label_create(tile);
    lv_label_set_text(lbl, label ? label : "");
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_10, 0);
    lv_obj_set_style_text_color(lbl, fg, 0);
    lv_obj_set_pos(lbl, focused ? 5 : 4, focused ? 22 : 21);

    return tile;
}

lv_obj_t *lav_create_launcher_tile(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                   lav_icon_id_t icon, const char *label, int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg = focused ? p->sel_bg : p->bg;
    lv_color_t fg = focused ? p->sel_fg : p->fg;

    lv_obj_t *tile = lv_obj_create(parent);
    lav_style_flat_box(tile, bg, focused ? p->sel_bg : p->border_dim, focused ? 0 : 1);
    lv_obj_set_pos(tile, x, y);
    lv_obj_set_size(tile, LAV_TILE_W, 24);

    lv_obj_t *img = lv_img_create(tile);
    lv_img_set_src(img, lavui_icon_get(icon));
    lv_obj_set_style_img_recolor(img, fg, 0);
    lv_obj_set_style_img_recolor_opa(img, LV_OPA_COVER, 0);
    lv_obj_set_pos(img, focused ? 2 : 1, focused ? 5 : 4);

    lv_obj_t *lbl = lv_label_create(tile);
    lv_label_set_text(lbl, label ? label : "");
    lv_label_set_long_mode(lbl, LV_LABEL_LONG_CLIP);
    lv_obj_set_width(lbl, 38);
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(lbl, fg, 0);
    lv_obj_set_pos(lbl, focused ? 17 : 16, focused ? 8 : 7);

    return tile;
}

lv_obj_t *lav_create_list_row(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                              lv_coord_t w, const char *label, const char *value,
                              int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg = focused ? p->sel_bg : p->bg;
    lv_color_t fg = focused ? p->sel_fg : p->fg;
    lv_color_t fg2 = focused ? p->sel_fg : p->fg_secondary;

    lv_obj_t *row = lv_obj_create(parent);
    lav_style_flat_box(row, bg, p->border_dim, 0);
    lv_obj_set_pos(row, x, y);
    lv_obj_set_size(row, w, LAV_ROW_H);

    if (!focused) {
        lv_obj_set_style_border_side(row, LV_BORDER_SIDE_BOTTOM, 0);
        lv_obj_set_style_border_width(row, 1, 0);
        lv_obj_set_style_border_opa(row, LV_OPA_COVER, 0);
    }

    lv_coord_t val_w = 0;
    if (value && value[0]) {
        size_t vlen = strlen(value);
        if (vlen == 1) val_w = 12;
        else if (vlen <= 3) val_w = 24;
        else if (vlen <= 6) val_w = 38;
        else val_w = 54;
    }

    lv_obj_t *lbl = lv_label_create(row);
    lv_label_set_text(lbl, label ? label : "");
    lv_label_set_long_mode(lbl, LV_LABEL_LONG_CLIP);
    lv_obj_set_width(lbl, val_w ? (w - val_w - 6) : (w - 6));
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_10, 0);
    lv_obj_set_style_text_color(lbl, fg, 0);
    lv_obj_set_pos(lbl, 3, 4);

    if (val_w) {
        lv_obj_t *val = lv_label_create(row);
        lv_label_set_text(val, value);
        lv_label_set_long_mode(val, LV_LABEL_LONG_CLIP);
        lv_obj_set_width(val, val_w);
        lv_obj_set_style_text_align(val, LV_TEXT_ALIGN_RIGHT, 0);
        lv_obj_set_style_text_font(val, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(val, fg2, 0);
        lv_obj_set_pos(val, w - val_w - 2, 5);
    }
    return row;
}

lv_obj_t *lav_create_list_row_icon(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                   lv_coord_t w, lav_icon_id_t icon,
                                   const char *label, const char *value, int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg = focused ? p->sel_bg : p->bg;
    lv_color_t fg = focused ? p->sel_fg : p->fg;
    lv_color_t fg2 = focused ? p->sel_fg : p->fg_secondary;

    lv_obj_t *row = lv_obj_create(parent);
    lav_style_flat_box(row, bg, p->border_dim, 0);
    lv_obj_set_pos(row, x, y);
    lv_obj_set_size(row, w, LAV_ROW_H);

    if (!focused) {
        lv_obj_set_style_border_side(row, LV_BORDER_SIDE_BOTTOM, 0);
        lv_obj_set_style_border_width(row, 1, 0);
        lv_obj_set_style_border_opa(row, LV_OPA_COVER, 0);
    }

    lv_obj_t *img = lv_img_create(row);
    lv_img_set_src(img, lavui_icon_get(icon));
    lv_obj_set_style_img_recolor(img, fg, 0);
    lv_obj_set_style_img_recolor_opa(img, LV_OPA_COVER, 0);
    lv_obj_set_pos(img, 2, 4);

    lv_obj_t *lbl = lv_label_create(row);
    lv_label_set_text(lbl, label ? label : "");
    lv_label_set_long_mode(lbl, LV_LABEL_LONG_CLIP);
    lv_obj_set_width(lbl, value && value[0] ? w - 46 : w - 16);
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_10, 0);
    lv_obj_set_style_text_color(lbl, fg, 0);
    lv_obj_set_pos(lbl, 14, 4);

    if (value && value[0]) {
        lv_obj_t *val = lv_label_create(row);
        lv_label_set_text(val, value);
        lv_label_set_long_mode(val, LV_LABEL_LONG_CLIP);
        lv_obj_set_width(val, 30);
        lv_obj_set_style_text_align(val, LV_TEXT_ALIGN_RIGHT, 0);
        lv_obj_set_style_text_font(val, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(val, fg2, 0);
        lv_obj_set_pos(val, w - 32, 5);
    }
    return row;
}

lv_obj_t *lav_create_toggle_row(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                lv_coord_t w, const char *label, int on, int focused)
{
    return lav_create_list_row(parent, x, y, w, label, on ? "ON" : "OFF", focused);
}

lv_obj_t *lav_create_button(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                            lv_coord_t w, lv_coord_t h, const char *label,
                            int primary, int focused)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t bg, fg, bdr;

    if (focused) {
        bg = p->sel_bg;
        fg = p->sel_fg;
        bdr = p->sel_bg;
    } else if (primary) {
        bg = p->surface;
        fg = p->fg;
        bdr = p->border;
    } else {
        bg = p->bg;
        fg = p->fg;
        bdr = p->border_dim;
    }

    lv_obj_t *btn = lv_obj_create(parent);
    lav_style_flat_box(btn, bg, bdr, 1);
    lv_obj_set_pos(btn, x, y);
    lv_obj_set_size(btn, w, h);

    lv_obj_t *lbl = lv_label_create(btn);
    lv_label_set_text(lbl, label ? label : "");
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(lbl, fg, 0);
    lv_obj_center(lbl);
    return btn;
}

lv_obj_t *lav_create_progress(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                              lv_coord_t w, lv_coord_t h, uint8_t pct, int valid)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *track = lv_obj_create(parent);
    lav_style_flat_box(track, p->bg, p->border_dim, 1);
    lv_obj_set_pos(track, x, y);
    lv_obj_set_size(track, w, h);

    if (valid && pct > 0) {
        uint8_t clamped = pct > 100 ? 100 : pct;
        lv_coord_t inner_w = (lv_coord_t)((w - 2) * clamped / 100);
        if (inner_w < 1)
            inner_w = 1;
        lv_obj_t *fill = lv_obj_create(track);
        lav_style_flat_box(fill, p->fg, p->fg, 0);
        lv_obj_set_pos(fill, 0, 0);
        lv_obj_set_size(fill, inner_w, h - 2);
    }
    return track;
}

lv_obj_t *lav_create_slider(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                            lv_coord_t w, int value, int min_v, int max_v,
                            const char *unit, int focused, int enabled)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_color_t accent = enabled ? p->fg : p->fg_secondary;
    lv_obj_t *box = lv_obj_create(parent);
    lav_style_flat_box(box, focused ? p->surface : p->bg,
                       focused ? p->border : p->border_dim, 1);
    lv_obj_set_pos(box, x, y);
    lv_obj_set_size(box, w, 18);

    lv_coord_t track_w = w - 38;
    lv_obj_t *track = lv_obj_create(box);
    lav_style_flat_box(track, p->border_dim, p->border_dim, 0);
    lv_obj_set_pos(track, 4, 8);
    lv_obj_set_size(track, track_w, 2);

    if (enabled) {
        int span = max_v - min_v;
        int pos = (span > 0) ? ((value - min_v) * (track_w - 6)) / span : 0;
        if (pos < 0) pos = 0;
        if (pos > track_w - 6) pos = track_w - 6;

        lv_obj_t *knob = lv_obj_create(box);
        lav_style_flat_box(knob, accent, accent, 0);
        lv_obj_set_pos(knob, 4 + pos, 4);
        lv_obj_set_size(knob, 6, 10);
    }

    char vbuf[16];
    if (enabled)
        snprintf(vbuf, sizeof(vbuf), "%d%s", value, unit ? unit : "");
    else
        snprintf(vbuf, sizeof(vbuf), "N/A");
    lv_obj_t *lbl = lv_label_create(box);
    lv_label_set_text(lbl, vbuf);
    lv_obj_set_width(lbl, 30);
    lv_obj_set_style_text_align(lbl, LV_TEXT_ALIGN_RIGHT, 0);
    lv_obj_set_style_text_font(lbl, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(lbl, accent, 0);
    lv_obj_set_pos(lbl, w - 34, 5);
    return box;
}

lv_obj_t *lav_create_checkbox(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                              lv_coord_t w, const char *label, int checked, int focused)
{
    return lav_create_list_row(parent, x, y, w, label, checked ? "[X]" : "[ ]", focused);
}

static lv_obj_t *create_field_common(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                     lv_coord_t w, lv_coord_t h, const char *text,
                                     const char *mode_hint, int focused,
                                     const lv_font_t *font)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *box = lv_obj_create(parent);
    lav_style_flat_box(box, p->surface, focused ? p->border : p->border_dim, 1);
    lv_obj_set_pos(box, x, y);
    lv_obj_set_size(box, w, h);

    lv_obj_t *lbl = lv_label_create(box);
    lv_label_set_text(lbl, text ? text : "");
    lv_label_set_long_mode(lbl, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(lbl, w - 8);
    lv_obj_set_style_text_font(lbl, font, 0);
    lv_obj_set_style_text_color(lbl, p->fg, 0);
    lv_obj_set_pos(lbl, 4, 4);

    if (mode_hint && mode_hint[0]) {
        lv_obj_t *m = lv_label_create(box);
        lv_label_set_text(m, mode_hint);
        lv_obj_set_style_text_font(m, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(m, p->fg_secondary, 0);
        lv_obj_set_pos(m, w - 22, h - 12);
    }
    return box;
}

lv_obj_t *lav_create_text_field(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                lv_coord_t w, lv_coord_t h, const char *text,
                                const char *mode_hint, int focused)
{
    return create_field_common(parent, x, y, w, h, text, mode_hint, focused,
                               &lv_font_montserrat_10);
}

lv_obj_t *lav_create_mono_field(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                                lv_coord_t w, lv_coord_t h, const char *text,
                                const char *mode_hint, int focused)
{
    return create_field_common(parent, x, y, w, h, text, mode_hint, focused,
                               &lv_font_unscii_8);
}

lv_obj_t *lav_create_metric(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                            lv_coord_t w, const char *label, const char *value,
                            const char *unit)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *box = lv_obj_create(parent);
    lav_style_flat_box(box, p->bg, p->border_dim, 0);
    lv_obj_set_pos(box, x, y);
    lv_obj_set_size(box, w, 34);

    lv_obj_t *val = lv_label_create(box);
    lv_label_set_text(val, value ? value : "--");
#ifdef LAVOS_COMPACT_FONTS
    lv_obj_set_style_text_font(val, &lv_font_montserrat_18, 0);
#else
    lv_obj_set_style_text_font(val, &lv_font_montserrat_22, 0);
#endif
    lv_obj_set_style_text_color(val, p->fg, 0);
    lv_obj_set_pos(val, 0, 0);

    lv_obj_t *sub = lv_label_create(box);
    char sbuf[32];
    if (unit && unit[0])
        snprintf(sbuf, sizeof(sbuf), "%s (%s)", label ? label : "", unit);
    else
        snprintf(sbuf, sizeof(sbuf), "%s", label ? label : "");
    lv_label_set_text(sub, sbuf);
    lv_obj_set_style_text_font(sub, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(sub, p->fg_secondary, 0);
    lv_obj_set_pos(sub, 0, 23);
    return box;
}

lv_obj_t *lav_create_dialog(lv_obj_t *parent, const char *title,
                            const char *message, const char *cancel_label,
                            const char *confirm_label, int focus_confirm)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *dlg = lv_obj_create(parent);
    lav_style_flat_box(dlg, p->bg, p->border, 2);
    lv_obj_set_pos(dlg, 8, 34);
    lv_obj_set_size(dlg, 112, 92);

    lv_obj_t *t = lv_label_create(dlg);
    lv_label_set_text(t, title ? title : "Confirm");
    lv_obj_set_style_text_font(t, &lv_font_montserrat_12, 0);
    lv_obj_set_style_text_color(t, p->fg, 0);
    lv_obj_set_pos(t, 6, 6);

    lav_create_divider(dlg, 6, 22, 100, 1, p->border_dim);

    lv_obj_t *m = lv_label_create(dlg);
    lv_label_set_text(m, message ? message : "");
    lv_label_set_long_mode(m, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(m, 100);
    lv_obj_set_style_text_font(m, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(m, p->fg_secondary, 0);
    lv_obj_set_pos(m, 6, 28);

    lav_create_button(dlg, 6, 64, 48, 20, cancel_label ? cancel_label : "CANCEL",
                      0, !focus_confirm);
    lav_create_button(dlg, 58, 64, 48, 20, confirm_label ? confirm_label : "OK",
                      1, focus_confirm);
    return dlg;
}

lv_obj_t *lav_create_context_menu(lv_obj_t *parent, const char *title,
                                  const char *const *items, int count, int selected)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_coord_t h = (lv_coord_t)(22 + count * LAV_ROW_H + 4);
    if (h > 120) h = 120;
    lv_coord_t y = (lv_coord_t)(142 - h);

    lv_obj_t *menu = lv_obj_create(parent);
    lav_style_flat_box(menu, p->bg, p->border, 1);
    lv_obj_set_pos(menu, 10, y);
    lv_obj_set_size(menu, 108, h);

    lv_obj_t *t = lv_label_create(menu);
    lv_label_set_text(t, title ? title : "ACTIONS");
    lv_obj_set_style_text_font(t, &lv_font_montserrat_8, 0);
    lv_obj_set_style_text_color(t, p->fg_secondary, 0);
    lv_obj_set_pos(t, 4, 4);

    lav_create_divider(menu, 0, 16, 106, 1, p->border);

    int i;
    for (i = 0; i < count && (18 + (i + 1) * LAV_ROW_H) <= h; i++) {
        lav_create_list_row(menu, 1, (lv_coord_t)(18 + i * LAV_ROW_H),
                            104, items[i], NULL, i == selected);
    }
    return menu;
}

lv_obj_t *lav_create_state_view(lv_obj_t *parent, lv_coord_t y, lv_coord_t h,
                                const char *heading, const char *detail)
{
    const lav_palette_t *p = lavui_theme_palette();
    lv_obj_t *box = lv_obj_create(parent);
    lav_style_flat_box(box, p->bg, p->bg, 0);
    lv_obj_set_pos(box, LAV_MARGIN_X, y);
    lv_obj_set_size(box, LAV_CONTENT_W, h);

    lv_obj_t *hd = lv_label_create(box);
    lv_label_set_text(hd, heading ? heading : "");
    lv_obj_set_width(hd, LAV_CONTENT_W);
    lv_obj_set_style_text_align(hd, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_set_style_text_font(hd, &lv_font_montserrat_12, 0);
    lv_obj_set_style_text_color(hd, p->fg, 0);
    lv_obj_set_pos(hd, 0, h / 2 - 14);

    if (detail && detail[0]) {
        lv_obj_t *dt = lv_label_create(box);
        lv_label_set_text(dt, detail);
        lv_label_set_long_mode(dt, LV_LABEL_LONG_WRAP);
        lv_obj_set_width(dt, LAV_CONTENT_W);
        lv_obj_set_style_text_align(dt, LV_TEXT_ALIGN_CENTER, 0);
        lv_obj_set_style_text_font(dt, &lv_font_montserrat_8, 0);
        lv_obj_set_style_text_color(dt, p->fg_secondary, 0);
        lv_obj_set_pos(dt, 0, h / 2 + 2);
    }
    return box;
}

lv_obj_t *lav_create_scrollbar(lv_obj_t *parent, lv_coord_t x, lv_coord_t y,
                               lv_coord_t h, int total, int visible, int offset)
{
    const lav_palette_t *p = lavui_theme_palette();
    if (total <= visible || total <= 0)
        return NULL;

    lv_obj_t *track = lv_obj_create(parent);
    lav_style_flat_box(track, p->border_dim, p->border_dim, 0);
    lv_obj_set_pos(track, x, y);
    lv_obj_set_size(track, 2, h);

    lv_coord_t thumb_h = (lv_coord_t)((h * visible) / total);
    if (thumb_h < 6) thumb_h = 6;
    lv_coord_t max_off = (lv_coord_t)(h - thumb_h);
    int denom = total - visible;
    lv_coord_t thumb_y = (denom > 0) ? (lv_coord_t)((offset * max_off) / denom) : 0;
    if (thumb_y < 0) thumb_y = 0;
    if (thumb_y > max_off) thumb_y = max_off;

    lv_obj_t *thumb = lv_obj_create(track);
    lav_style_flat_box(thumb, p->fg, p->fg, 0);
    lv_obj_set_pos(thumb, 0, thumb_y);
    lv_obj_set_size(thumb, 2, thumb_h);
    return track;
}
