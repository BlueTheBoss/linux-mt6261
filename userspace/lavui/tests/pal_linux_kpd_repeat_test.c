/* SPDX-License-Identifier: GPL-2.0-only */
#define _POSIX_C_SOURCE 200809L
#include "lavui_pal.h"
#include <assert.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void push_key(int fd, int value)
{
    struct input_event event;
    memset(&event, 0, sizeof(event));
    event.type = EV_KEY;
    event.code = KEY_DOWN;
    event.value = value;
    assert(write(fd, &event, sizeof(event)) == (ssize_t)sizeof(event));
}

static int poll_event(uint32_t at, lav_key_ev_t expected)
{
    lav_key_event_t event;
    int rc = lavui_pal_input_poll(&event, at);
    if (expected == (lav_key_ev_t)-1)
        return rc == 0;
    return rc == 1 && event.key == LAV_KEY_DOWN && event.ev == expected &&
           event.timestamp_ms == at;
}

int main(void)
{
    char fifo[] = "/tmp/lav-kpd-repeat-XXXXXX";
    int tempfd = mkstemp(fifo);
    int writer;
    assert(tempfd >= 0);
    close(tempfd);
    unlink(fifo);
    assert(mkfifo(fifo, 0600) == 0);
    assert(lavui_pal_input_init(fifo) == 0);
    writer = open(fifo, O_WRONLY | O_NONBLOCK);
    assert(writer >= 0);

    lavui_pal_input_set_repeat(200, 0);
    push_key(writer, 1);
    assert(poll_event(0, LAV_KEY_EV_PRESS));
    assert(poll_event(599, (lav_key_ev_t)-1));
    assert(poll_event(600, LAV_KEY_EV_LONG));
    assert(poll_event(600, LAV_KEY_EV_REPEAT));
    assert(poll_event(799, (lav_key_ev_t)-1));
    assert(poll_event(800, LAV_KEY_EV_REPEAT));
    push_key(writer, 0);
    assert(poll_event(801, LAV_KEY_EV_RELEASE));
    assert(poll_event(1000, (lav_key_ev_t)-1));

    push_key(writer, 1);
    assert(poll_event(2000, LAV_KEY_EV_PRESS));
    lavui_pal_input_set_repeat(150, 2100);
    assert(poll_event(2249, (lav_key_ev_t)-1));
    assert(poll_event(2250, LAV_KEY_EV_REPEAT));
    assert(poll_event(2599, LAV_KEY_EV_REPEAT));
    assert(poll_event(2600, LAV_KEY_EV_LONG));
    assert(poll_event(2600, (lav_key_ev_t)-1));
    push_key(writer, 0);
    assert(poll_event(2601, LAV_KEY_EV_RELEASE));

    lavui_pal_input_set_repeat(50, 3000); /* clamp to the 150 ms minimum */
    push_key(writer, 1);
    assert(poll_event(0xffffff00U, LAV_KEY_EV_PRESS));
    assert(poll_event(0x157U, (lav_key_ev_t)-1));
    assert(poll_event(0x158U, LAV_KEY_EV_LONG));
    assert(poll_event(0x158U, LAV_KEY_EV_REPEAT));
    lavui_pal_input_set_repeat(2000, 0x158U); /* clamp to 1000 ms */
    assert(poll_event(0x159U, (lav_key_ev_t)-1));
    push_key(writer, 0);
    assert(poll_event(0x15aU, LAV_KEY_EV_RELEASE));

    lavui_pal_input_shutdown();
    close(writer);
    unlink(fifo);
    puts("Linux keypad repeat cases passed");
    return 0;
}
