/* SPDX-License-Identifier: GPL-2.0-only
 * lavsettings.h - Lightweight atomic persistent settings service for LavOS.
 */
#ifndef LAVSETTINGS_H
#define LAVSETTINGS_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint8_t paper_theme;      /* 0 = Obsidian, 1 = Paper */
    uint8_t clock_24h;        /* 1 = 24h, 0 = 12h */
    uint16_t key_repeat_ms;   /* clamped 150..1000 */
    uint8_t loaded_from_disk; /* 1 if read from existing file */
} lav_settings_t;

void lavsettings_defaults(lav_settings_t *out);
int lavsettings_load(const char *path, lav_settings_t *out);
int lavsettings_save(const char *path, const lav_settings_t *in);
int lavsettings_reset(const char *path, lav_settings_t *out);
void lavsettings_format_clock(char *out, uint32_t cap, int valid,
			      uint8_t hour, uint8_t minute);
const char *lavsettings_default_path(void);

#ifdef __cplusplus
}
#endif

#endif /* LAVSETTINGS_H */
