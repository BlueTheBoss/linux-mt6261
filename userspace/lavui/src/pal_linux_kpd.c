/* SPDX-License-Identifier: GPL-2.0-only
 * pal_linux_kpd.c - Native MT6261 /dev/input/event0 keypad backend.
 *
 * Maps the 20 verified individual keys from patches/0016-input-add-mt6261-polled-keypad.patch
 * and tracks press, release, repeat, and long-press state.
 */
#include "lavui_pal.h"
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define LAV_LONG_PRESS_MS 600
#define LAV_REPEAT_DEFAULT_MS 400

static int g_kpd_fd = -1;
static lav_key_t g_held_key = LAV_KEY_NONE;
static uint32_t g_held_since_ms = 0;
static uint32_t g_next_repeat_ms = 0;
static uint16_t g_repeat_period_ms = LAV_REPEAT_DEFAULT_MS;
static int g_long_fired = 0;

static int repeat_eligible(lav_key_t key)
{
    /* Repeating action keys can retrigger navigation or mode changes after
     * their long-press action. Repeat movement keys and text backspace only. */
    return key == LAV_KEY_UP || key == LAV_KEY_DOWN ||
           key == LAV_KEY_LEFT || key == LAV_KEY_RIGHT ||
           key == LAV_KEY_STAR;
}

static lav_key_t map_evdev_code(uint16_t code)
{
    switch (code) {
    case KEY_UP:            return LAV_KEY_UP;
    case KEY_DOWN:          return LAV_KEY_DOWN;
    case KEY_LEFT:          return LAV_KEY_LEFT;
    case KEY_RIGHT:         return LAV_KEY_RIGHT;
    case KEY_OK:
    case KEY_ENTER:         return LAV_KEY_OK;
    case KEY_F1:            return LAV_KEY_SOFT_LEFT;
    case KEY_F2:
    case KEY_ESC:           return LAV_KEY_SOFT_RIGHT;
    case KEY_SEND:          return LAV_KEY_SEND;
    case KEY_0:             return LAV_KEY_0;
    case KEY_1:             return LAV_KEY_1;
    case KEY_2:             return LAV_KEY_2;
    case KEY_3:             return LAV_KEY_3;
    case KEY_4:             return LAV_KEY_4;
    case KEY_5:             return LAV_KEY_5;
    case KEY_6:             return LAV_KEY_6;
    case KEY_7:             return LAV_KEY_7;
    case KEY_8:             return LAV_KEY_8;
    case KEY_9:             return LAV_KEY_9;
    case KEY_KPASTERISK:    return LAV_KEY_STAR;
    case KEY_NUMERIC_POUND: return LAV_KEY_HASH;
    case KEY_POWER:         return LAV_KEY_POWER;
    default:                return LAV_KEY_NONE;
    }
}

int lavui_pal_input_init(const char *evdev_path)
{
    const char *path = (evdev_path && evdev_path[0]) ? evdev_path : "/dev/input/event0";
    g_held_key = LAV_KEY_NONE;
    g_long_fired = 0;
    g_repeat_period_ms = LAV_REPEAT_DEFAULT_MS;
    g_kpd_fd = open(path, O_RDONLY | O_NONBLOCK);
    if (g_kpd_fd < 0)
        return -errno;
    return 0;
}

void lavui_pal_input_set_repeat(uint16_t period_ms, uint32_t now_ms)
{
    if (period_ms < 150)
        period_ms = 150;
    else if (period_ms > 1000)
        period_ms = 1000;
    g_repeat_period_ms = period_ms;
    if (g_held_key != LAV_KEY_NONE)
        g_next_repeat_ms = now_ms + g_repeat_period_ms;
}

void lavui_pal_input_shutdown(void)
{
    if (g_kpd_fd >= 0) {
        close(g_kpd_fd);
        g_kpd_fd = -1;
    }
}

int lavui_pal_input_poll(lav_key_event_t *out, uint32_t now_ms)
{
    /* Linux 3.18.140 ARM32 emits 16-byte input_event (32-bit timeval), while
     * modern uClibc-ng headers expose 24-byte 64-bit timeval. Read the exact
     * kernel wire layout so native /dev/input/event0 events never misalign. */
#if defined(__arm__) && !defined(__aarch64__)
    struct {
        uint32_t tv_sec;
        uint32_t tv_usec;
        uint16_t type;
        uint16_t code;
        int32_t value;
    } ev;
#else
    struct input_event ev;
#endif

    if (g_kpd_fd >= 0) {
        while (read(g_kpd_fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
            if (ev.type != EV_KEY)
                continue;
            lav_key_t k = map_evdev_code(ev.code);
            if (k == LAV_KEY_NONE)
                continue;
            if (ev.value == 1) {
                g_held_key = k;
                g_held_since_ms = now_ms;
                g_next_repeat_ms = now_ms + LAV_LONG_PRESS_MS;
                g_long_fired = 0;
                out->key = k;
                out->ev = LAV_KEY_EV_PRESS;
                out->timestamp_ms = now_ms;
                return 1;
            } else if (ev.value == 2) {
                /* Use the saved LavOS interval below instead of kernel REP
                 * timing, which may differ between stock and virtual input. */
                continue;
            } else if (ev.value == 0) {
                if (g_held_key == k) {
                    g_held_key = LAV_KEY_NONE;
                    g_long_fired = 0;
                }
                out->key = k;
                out->ev = LAV_KEY_EV_RELEASE;
                out->timestamp_ms = now_ms;
                return 1;
            }
        }
    }

    if (g_held_key != LAV_KEY_NONE && !g_long_fired &&
        (uint32_t)(now_ms - g_held_since_ms) >= LAV_LONG_PRESS_MS) {
        g_long_fired = 1;
        out->key = g_held_key;
        out->ev = LAV_KEY_EV_LONG;
        out->timestamp_ms = now_ms;
        return 1;
    }

    if (g_held_key != LAV_KEY_NONE && repeat_eligible(g_held_key) &&
        (int32_t)(now_ms - g_next_repeat_ms) >= 0) {
        /* Do not emit catch-up bursts if the main loop was delayed. */
        g_next_repeat_ms = now_ms + g_repeat_period_ms;
        out->key = g_held_key;
        out->ev = LAV_KEY_EV_REPEAT;
        out->timestamp_ms = now_ms;
        return 1;
    }

    return 0;
}

void lavui_pal_wait_ms(uint32_t timeout_ms)
{
    struct pollfd pfd;
    int ms = (timeout_ms > 250) ? 250 : (int)timeout_ms;
    if (ms < 1)
        ms = 1;
    if (g_kpd_fd >= 0) {
        pfd.fd = g_kpd_fd;
        pfd.events = POLLIN;
        pfd.revents = 0;
        (void)poll(&pfd, 1, ms);
    } else {
        struct timespec req;
        req.tv_sec = 0;
        req.tv_nsec = (long)ms * 1000000L;
        (void)nanosleep(&req, NULL);
    }
}

int lavui_pal_should_quit(void)
{
    return 0;
}
