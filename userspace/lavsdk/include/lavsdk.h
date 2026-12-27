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
#include "lvgl.h"
#include "lavui_icons.h"
#include "lavui_pal.h"
#include "lavui_theme.h"
#include "lavui_widgets.h"
#include "lavui_textin.h"

#ifdef __cplusplus
extern "C" {
#endif

#define LAVSDK_VERSION_STR "1.0"

/* Application types supported by the manifest format. */
typedef enum {
    LAV_APP_TYPE_BUILTIN = 0,
    LAV_APP_TYPE_NATIVE_BFLT,
    LAV_APP_TYPE_SCRIPT
} lav_app_type_t;

/* Manifest capability hints (informational ONLY; NOMMU has no memory protection). */
#define LAV_CAP_STORAGE       (1U << 0)
#define LAV_CAP_SETTINGS      (1U << 1)
#define LAV_CAP_NOTIFICATIONS (1U << 2)
#define LAV_CAP_PROCESSES     (1U << 3)
#define LAV_CAP_EXEC          (1U << 4)
#define LAV_CAP_SYSTEM_INFO   (1U << 5)

typedef struct {
    char format[24];          /* Must be "lavos-app-v1" */
    char app_id[48];          /* Reverse-DNS identifier */
    char name[32];            /* Display name */
    char version[16];         /* Semantic version */
    char entry[64];           /* Relative executable path */
    char license[32];         /* SPDX identifier */
    char sdk_version[16];     /* Optional, defaults to "1.0" */
    lav_app_type_t app_type;
    uint32_t memory_limit_kib;
    uint32_t storage_limit_kib;
    uint32_t capabilities;
} lav_manifest_t;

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

/* Manifest parser & validator (returns 0 on valid manifest, -errno/error code otherwise). */
int lavsdk_manifest_parse_kv(const char *text, size_t len, lav_manifest_t *out,
                             char *err_buf, size_t err_cap);
int lavsdk_manifest_validate(const lav_manifest_t *m, char *err_buf, size_t err_cap);

#ifdef __cplusplus
}
#endif

#endif /* LAVSDK_H */
