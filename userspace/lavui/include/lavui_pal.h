/* SPDX-License-Identifier: GPL-2.0-only
 * lavui_pal.h - Platform Abstraction Layer for LavOS GUI (target, SDL2, headless).
 */
#ifndef LAVUI_PAL_H
#define LAVUI_PAL_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define LAVUI_LCD_W 128
#define LAVUI_LCD_H 160
#define LAVUI_LCD_BYTES (LAVUI_LCD_W * LAVUI_LCD_H * 2)

#ifndef LAVUI_DRAW_BUF_ROWS
#define LAVUI_DRAW_BUF_ROWS 16
#endif

/* Logical LavOS keypad identifiers mapped from Linux evdev or desktop keys. */
typedef enum {
    LAV_KEY_NONE = 0,
    LAV_KEY_UP,
    LAV_KEY_DOWN,
    LAV_KEY_LEFT,
    LAV_KEY_RIGHT,
    LAV_KEY_OK,
    LAV_KEY_SOFT_LEFT,   /* KEY_F1 - contextual primary / long: quick settings */
    LAV_KEY_SOFT_RIGHT,  /* KEY_F2 - back / cancel / long: recent apps */
    LAV_KEY_SEND,        /* KEY_SEND */
    LAV_KEY_0,
    LAV_KEY_1,
    LAV_KEY_2,
    LAV_KEY_3,
    LAV_KEY_4,
    LAV_KEY_5,
    LAV_KEY_6,
    LAV_KEY_7,
    LAV_KEY_8,
    LAV_KEY_9,
    LAV_KEY_STAR,        /* KEY_KPASTERISK */
    LAV_KEY_HASH,        /* KEY_NUMERIC_POUND */
    LAV_KEY_POWER,       /* optional power/lock key */
    LAV_KEY_COUNT
} lav_key_t;

typedef enum {
    LAV_KEY_EV_RELEASE = 0,
    LAV_KEY_EV_PRESS   = 1,
    LAV_KEY_EV_REPEAT  = 2,
    LAV_KEY_EV_LONG    = 3
} lav_key_ev_t;

typedef struct {
    lav_key_t key;
    lav_key_ev_t ev;
    uint32_t timestamp_ms;
} lav_key_event_t;

/* Display flush statistics for benchmarking & regression verification. */
typedef struct {
    uint32_t flush_count;
    uint32_t ioctl_flushes;
    uint32_t write_flushes;
    uint32_t bytes_transferred;
    uint32_t pixels_transferred;
    uint32_t errors;
} lav_disp_stats_t;

/* Environment identity: distinguishes Host, Target Simulation, and Native guest. */
typedef enum {
    LAV_ENV_NATIVE     = 0,
    LAV_ENV_HOST       = 1,
    LAV_ENV_TARGET_SIM = 2
} lav_env_mode_t;

/* Real system telemetry snapshot (unavailable fields marked valid=0). */
typedef struct {
    lav_env_mode_t env_mode;

    uint8_t time_valid;
    uint8_t hour;
    uint8_t minute;
    uint8_t second;
    uint8_t day;
    uint8_t month;
    uint16_t year;
    uint8_t weekday;         /* 0=SUN .. 6=SAT */

    uint8_t bat_valid;       /* 0 when no verified power_supply source exists */
    uint8_t bat_pct;

    uint8_t net_valid;       /* 0 when connectivity state is unknown */
    char net_label[12];

    uint8_t mem_valid;
    uint32_t mem_total_kb;
    uint32_t mem_free_kb;
    uint32_t mem_avail_kb;

    uint8_t uptime_valid;
    uint32_t uptime_s;

    uint8_t storage_valid;
    uint8_t storage_rw;
    uint8_t nor_apps_present;
    uint8_t nor_apps_ro;
    uint8_t sd_present;
    uint8_t sd_rw;
    uint32_t storage_total_kb;
    uint32_t storage_free_kb;

    char kernel_release[32];
} lav_sys_info_t;

/* Monotonic tick in milliseconds (safe for uint32_t wraparound). */
uint32_t lavui_pal_tick_ms(void);

/* Display backend lifecycle & flush. */
int lavui_pal_disp_init(const char *fb_path);
void lavui_pal_disp_shutdown(void);
int lavui_pal_disp_flush_rect(uint16_t x, uint16_t y, uint16_t w, uint16_t h,
                              const uint16_t *pixels);
void lavui_pal_disp_get_stats(lav_disp_stats_t *out);
void lavui_pal_disp_reset_stats(void);

/* Input backend lifecycle & polling. */
int lavui_pal_input_init(const char *evdev_path);
void lavui_pal_input_shutdown(void);
int lavui_pal_input_poll(lav_key_event_t *out, uint32_t now_ms);
void lavui_pal_input_set_repeat(uint16_t period_ms, uint32_t now_ms);

/* Sleep / wait for input up to timeout_ms (reduces idle CPU). */
void lavui_pal_wait_ms(uint32_t timeout_ms);

/* Real telemetry query (never fabricates unavailable values). */
void lavui_pal_sys_query(lav_sys_info_t *out);

/* Optional backend hook: request quit (e.g. SDL window closed). */
int lavui_pal_should_quit(void);

/* Optional headless / simulator screenshot export (P6 RGB PPM). */
int lavui_pal_export_ppm(const char *path);

#ifdef __cplusplus
}
#endif

#endif /* LAVUI_PAL_H */
