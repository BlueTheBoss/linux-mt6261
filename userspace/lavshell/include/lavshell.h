/* SPDX-License-Identifier: GPL-2.0-only
 * lavshell.h - LavOS Stage 4 graphical system shell interface.
 */
#ifndef LAVSHELL_H
#define LAVSHELL_H

#include <stdint.h>
#include "lavsdk.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    LAV_SCREEN_HOME = 0,
    LAV_SCREEN_LAUNCHER,
    LAV_SCREEN_LOCK,
    LAV_SCREEN_QUICK_SETTINGS,
    LAV_SCREEN_NOTIFICATIONS,
    LAV_SCREEN_POWER_MENU,
    LAV_SCREEN_APP,
    LAV_SCREEN_ERROR
} lav_screen_t;

#define LAVSHELL_MAX_NOTIFS 8

typedef struct {
    char source[16];
    char title[48];
    uint32_t timestamp_s;
} lav_notif_t;

void lavshell_init(void);
void lavshell_register_builtin_apps(void);
void lavshell_set_screen(lav_screen_t scr);
lav_screen_t lavshell_get_screen(void);
void lavshell_launch_app_by_id(const char *app_id);
void lavshell_handle_key(lav_key_t key, lav_key_ev_t ev, uint32_t now_ms);
void lavshell_tick(uint32_t now_ms);
void lavshell_render_now(void);
void lavshell_set_key_repeat_ms(uint16_t repeat_ms);

/* Built-in Stage 5 apps (registered in lavshell_apps.c / lavshell_apps_ext.c). */
extern const lav_app_desc_t g_app_files;
extern const lav_app_desc_t g_app_terminal;
extern const lav_app_desc_t g_app_system;
extern const lav_app_desc_t g_app_settings;
extern const lav_app_desc_t g_app_processes;
extern const lav_app_desc_t g_app_notes;
extern const lav_app_desc_t g_app_calc;
extern const lav_app_desc_t g_app_packages;
extern const lav_app_desc_t g_app_music;
extern const lav_app_desc_t g_app_clock;

int lavshell_register_app(const lav_app_desc_t *desc);
int lavshell_app_count(void);
const lav_app_desc_t *lavshell_app_at(int idx);

#ifdef __cplusplus
}
#endif

#endif /* LAVSHELL_H */
