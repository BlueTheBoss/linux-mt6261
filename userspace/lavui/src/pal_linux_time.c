/* SPDX-License-Identifier: GPL-2.0-only
 * pal_linux_time.c - Monotonic millisecond tick (wraparound-safe).
 */
#include "lavui_pal.h"
#include <time.h>

uint32_t lavui_pal_tick_ms(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0)
        return 0;
    return (uint32_t)((uint64_t)ts.tv_sec * 1000ULL +
                      (uint64_t)(ts.tv_nsec / 1000000ULL));
}
