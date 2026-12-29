/* SPDX-License-Identifier: GPL-2.0-only
 * lavsdk.h - LavOS Stage 5 Application SDK public API (v1.0).
 *
 * Designed for ARMv5TEJ NOMMU (4 MiB PSRAM, no shared libraries, no fork()).
 * Core applications register as lightweight lavapp_desc_t descriptors inside
 * LavShell so LVGL, fonts, and the design system are never duplicated in RAM.
 */
#ifndef LAVSDK_H
#define LAVSDK_H

#include <stddef.h>
#include <stdint.h>
#include "lavsdk_manifest.h"
#include "lvgl.h"
#include "lavui_icons.h"
#include "lavui_pal.h"
#include "lavui_theme.h"
#include "lavui_widgets.h"
#include "lavui_textin.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Opaque host context passed to application lifecycle callbacks. */
typedef struct lav_app_ctx lav_app_ctx_t;

/* Application descriptor registered with LavShell. */
typedef struct {
    const char *app_id;
    const char *name;
    const char *version;
    lav_icon_id_t icon;
    uint32_t capabilities;

    int  (*on_enter)(lav_app_ctx_t *ctx, lv_obj_t *screen);
    void (*on_render)(lav_app_ctx_t *ctx, lv_obj_t *screen);
    int  (*on_key)(lav_app_ctx_t *ctx, lav_key_t key, lav_key_ev_t ev, uint32_t now_ms);
    void (*on_tick)(lav_app_ctx_t *ctx, uint32_t now_ms);
    void (*on_exit)(lav_app_ctx_t *ctx);
} lav_app_desc_t;

/* Navigation & shell services available to apps via lav_app_ctx_t. */
void lavsdk_request_redraw(lav_app_ctx_t *ctx);
void lavsdk_go_back(lav_app_ctx_t *ctx);
void lavsdk_notify(lav_app_ctx_t *ctx, const char *source, const char *title);
const lav_sys_info_t *lavsdk_sys_info(lav_app_ctx_t *ctx);
void lavsdk_set_error(lav_app_ctx_t *ctx, const char *heading, const char *detail);

#ifdef __cplusplus
}
#endif

#endif /* LAVSDK_H */
