/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LAVSDK_MANIFEST_H
#define LAVSDK_MANIFEST_H

#include <stddef.h>
#include <stdint.h>

#define LAVSDK_VERSION_STR "1.0"

/* Application types supported by the manifest format. */
typedef enum {
	LAV_APP_TYPE_BUILTIN = 0,
	LAV_APP_TYPE_NATIVE_BFLT,
	LAV_APP_TYPE_SCRIPT
} lav_app_type_t;

/* Capability hints are informational; NOMMU has no memory protection. */
#define LAV_CAP_STORAGE       (1U << 0)
#define LAV_CAP_SETTINGS      (1U << 1)
#define LAV_CAP_NOTIFICATIONS (1U << 2)
#define LAV_CAP_PROCESSES     (1U << 3)
#define LAV_CAP_EXEC          (1U << 4)
#define LAV_CAP_SYSTEM_INFO   (1U << 5)

typedef struct {
	char format[24];
	char app_id[48];
	char name[32];
	char version[16];
	char entry[64];
	char license[32];
	char sdk_version[16];
	lav_app_type_t app_type;
	uint32_t memory_limit_kib;
	uint32_t storage_limit_kib;
	uint32_t capabilities;
} lav_manifest_t;

int lavsdk_manifest_parse_kv(const char *text, size_t len, lav_manifest_t *out,
			     char *err_buf, size_t err_cap);
int lavsdk_manifest_validate(const lav_manifest_t *manifest, char *err_buf,
			     size_t err_cap);

#endif
