/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_textin.h - Reusable multi-tap keypad text entry engine.
 *
 * Shared by Notes, Terminal, file renaming, and Settings.
 * Supports lowercase, uppercase, numeric modes, backspace, cursor movement,
 * bounded buffers, and multi-tap commit timeout.
 */
#ifndef LAVUI_TEXTIN_H
#define LAVUI_TEXTIN_H

#include <stddef.h>
#include <stdint.h>
#include "lavui_pal.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    LAV_TEXT_MODE_LOWER = 0,
    LAV_TEXT_MODE_UPPER = 1,
    LAV_TEXT_MODE_DIGIT = 2
} lav_text_mode_t;

typedef struct {
    char *buf;
    size_t cap;
    size_t len;
    size_t cursor;
    lav_text_mode_t mode;

    lav_key_t last_key;
    uint8_t tap_index;
    uint8_t composing;
    uint32_t last_tap_ms;
    uint32_t commit_timeout_ms;
} lav_textin_t;

void lav_textin_init(lav_textin_t *ti, char *buf, size_t cap,
                     lav_text_mode_t initial_mode);
void lav_textin_set_text(lav_textin_t *ti, const char *text);
void lav_textin_cycle_mode(lav_textin_t *ti);
const char *lav_textin_mode_label(lav_text_mode_t mode);

/* Feed a key event. Returns 1 if text or cursor changed, 0 otherwise. */
int lav_textin_handle_key(lav_textin_t *ti, lav_key_t key, lav_key_ev_t ev,
                          uint32_t now_ms);

/* Insert an explicit ASCII character (used by desktop keyboard / tests). */
int lav_textin_insert_char(lav_textin_t *ti, char ch);
int lav_textin_backspace(lav_textin_t *ti);

/* Commit pending multi-tap character if timeout elapsed. Returns 1 if changed. */
int lav_textin_tick(lav_textin_t *ti, uint32_t now_ms);

#ifdef __cplusplus
}
#endif

#endif /* LAVUI_TEXTIN_H */
