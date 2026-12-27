/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_textin.c - Multi-tap keypad text entry state machine.
 */
#include "lavui_textin.h"
#include <string.h>

static const char *const k_multitap_lower[10] = {
    " 0",         /* 0 */
    ".,?!-_/1",   /* 1 */
    "abc2",       /* 2 */
    "def3",       /* 3 */
    "ghi4",       /* 4 */
    "jkl5",       /* 5 */
    "mno6",       /* 6 */
    "pqrs7",      /* 7 */
    "tuv8",       /* 8 */
    "wxyz9",      /* 9 */
};

static char to_upper_ascii(char c)
{
    if (c >= 'a' && c <= 'z')
        return (char)(c - ('a' - 'A'));
    return c;
}

static int key_to_digit(lav_key_t key)
{
    if (key >= LAV_KEY_0 && key <= LAV_KEY_9)
        return (int)(key - LAV_KEY_0);
    return -1;
}

void lav_textin_init(lav_textin_t *ti, char *buf, size_t cap,
                     lav_text_mode_t initial_mode)
{
    memset(ti, 0, sizeof(*ti));
    ti->buf = buf;
    ti->cap = cap;
    ti->mode = initial_mode;
    ti->commit_timeout_ms = 900;
    if (buf && cap > 0)
        buf[0] = '\0';
}

void lav_textin_set_text(lav_textin_t *ti, const char *text)
{
    size_t n;
    if (!ti->buf || ti->cap == 0)
        return;
    n = text ? strlen(text) : 0;
    if (n >= ti->cap)
        n = ti->cap - 1;
    if (n > 0)
        memcpy(ti->buf, text, n);
    ti->buf[n] = '\0';
    ti->len = n;
    ti->cursor = n;
    ti->composing = 0;
}

void lav_textin_cycle_mode(lav_textin_t *ti)
{
    ti->composing = 0;
    ti->mode = (lav_text_mode_t)(((int)ti->mode + 1) % 3);
}

const char *lav_textin_mode_label(lav_text_mode_t mode)
{
    switch (mode) {
    case LAV_TEXT_MODE_UPPER: return "ABC";
    case LAV_TEXT_MODE_DIGIT: return "123";
    default:                  return "abc";
    }
}

int lav_textin_insert_char(lav_textin_t *ti, char ch)
{
    if (!ti->buf || ti->cap < 2 || ti->len + 1 >= ti->cap)
        return 0;
    ti->composing = 0;
    if (ti->cursor < ti->len)
        memmove(ti->buf + ti->cursor + 1, ti->buf + ti->cursor, ti->len - ti->cursor);
    ti->buf[ti->cursor] = ch;
    ti->len++;
    ti->cursor++;
    ti->buf[ti->len] = '\0';
    return 1;
}

int lav_textin_backspace(lav_textin_t *ti)
{
    if (!ti->buf || ti->cursor == 0 || ti->len == 0)
        return 0;
    ti->composing = 0;
    if (ti->cursor < ti->len)
        memmove(ti->buf + ti->cursor - 1, ti->buf + ti->cursor, ti->len - ti->cursor);
    ti->len--;
    ti->cursor--;
    ti->buf[ti->len] = '\0';
    return 1;
}

int lav_textin_tick(lav_textin_t *ti, uint32_t now_ms)
{
    if (ti->composing && (uint32_t)(now_ms - ti->last_tap_ms) >= ti->commit_timeout_ms) {
        ti->composing = 0;
        return 1;
    }
    return 0;
}

int lav_textin_handle_key(lav_textin_t *ti, lav_key_t key, lav_key_ev_t ev,
                          uint32_t now_ms)
{
    int digit;

    if (ev != LAV_KEY_EV_PRESS && ev != LAV_KEY_EV_REPEAT)
        return 0;

    if (key == LAV_KEY_HASH) {
        lav_textin_cycle_mode(ti);
        return 1;
    }
    if (key == LAV_KEY_STAR) {
        return lav_textin_backspace(ti);
    }
    if (key == LAV_KEY_LEFT) {
        ti->composing = 0;
        if (ti->cursor > 0) {
            ti->cursor--;
            return 1;
        }
        return 0;
    }
    if (key == LAV_KEY_RIGHT) {
        ti->composing = 0;
        if (ti->cursor < ti->len) {
            ti->cursor++;
            return 1;
        }
        return 0;
    }

    digit = key_to_digit(key);
    if (digit < 0)
        return 0;

    if (ti->mode == LAV_TEXT_MODE_DIGIT)
        return lav_textin_insert_char(ti, (char)('0' + digit));

    {
        const char *seq = k_multitap_lower[digit];
        size_t slen = strlen(seq);
        if (ti->composing && ti->last_key == key &&
            (uint32_t)(now_ms - ti->last_tap_ms) < ti->commit_timeout_ms &&
            ti->cursor > 0) {
            ti->tap_index = (uint8_t)((ti->tap_index + 1) % slen);
            char ch = seq[ti->tap_index];
            if (ti->mode == LAV_TEXT_MODE_UPPER)
                ch = to_upper_ascii(ch);
            ti->buf[ti->cursor - 1] = ch;
            ti->last_tap_ms = now_ms;
            return 1;
        } else {
            char ch = seq[0];
            if (ti->mode == LAV_TEXT_MODE_UPPER)
                ch = to_upper_ascii(ch);
            if (!lav_textin_insert_char(ti, ch))
                return 0;
            ti->last_key = key;
            ti->tap_index = 0;
            ti->composing = 1;
            ti->last_tap_ms = now_ms;
            return 1;
        }
    }
}
