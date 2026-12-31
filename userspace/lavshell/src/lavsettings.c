/* SPDX-License-Identifier: GPL-2.0-only
 * lavsettings.c - Atomic key=value settings store with safe fallback.
 */
#include "lavsettings.h"
#include "lavstore.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t g_clock_24h = 1;

static uint16_t clamp_repeat(long v)
{
    if (v < 150) return 150;
    if (v > 1000) return 1000;
    return (uint16_t)v;
}

void lavsettings_defaults(lav_settings_t *out)
{
    if (!out) return;
    out->paper_theme = 0;
    out->clock_24h = 1;
    out->key_repeat_ms = 400;
    out->loaded_from_disk = 0;
}

const char *lavsettings_default_path(void)
{
    static char s_path[128];
    const char *env = getenv("LAVOS_SETTINGS_PATH");
    if (env && env[0])
        return env;
    if (lavstore_path(NULL, "settings.kv", s_path, sizeof(s_path)) == 0)
        return s_path;
    return "/tmp/lavos_data/settings.kv";
}

static void trim_crlf(char *s)
{
    size_t n = strlen(s);
    while (n > 0 && (s[n - 1] == '\n' || s[n - 1] == '\r'))
        s[--n] = '\0';
}

int lavsettings_load(const char *path, lav_settings_t *out)
{
    FILE *f;
    char line[96];

    if (!out) return -1;
    lavsettings_defaults(out);
    g_clock_24h = 1;
    if (!path || !path[0])
        path = lavsettings_default_path();

    f = fopen(path, "r");
    if (!f)
        return -errno;

    while (fgets(line, sizeof(line), f)) {
        char *eq;
        trim_crlf(line);
        if (line[0] == '\0' || line[0] == '#')
            continue;
        eq = strchr(line, '=');
        if (!eq)
            continue;
        *eq++ = '\0';
        if (strcmp(line, "theme") == 0) {
            if (strcmp(eq, "paper") == 0)
                out->paper_theme = 1;
            else if (strcmp(eq, "obsidian") == 0)
                out->paper_theme = 0;
        } else if (strcmp(line, "clock_24h") == 0) {
            if (strcmp(eq, "0") == 0) out->clock_24h = 0;
            else if (strcmp(eq, "1") == 0) out->clock_24h = 1;
        } else if (strcmp(line, "key_repeat_ms") == 0) {
            char *endp = NULL;
            long val = strtol(eq, &endp, 10);
            if (endp && *endp == '\0')
                out->key_repeat_ms = clamp_repeat(val);
        }
    }
    fclose(f);
    out->loaded_from_disk = 1;
    g_clock_24h = out->clock_24h;
    return 0;
}

int lavsettings_save(const char *path, const lav_settings_t *in)
{
    char buf[160];
    int blen;
    int rc;

    if (!in) return -1;
    if (!path || !path[0])
        path = lavsettings_default_path();

    blen = snprintf(buf, sizeof(buf),
                    "theme=%s\nclock_24h=%u\nkey_repeat_ms=%u\n",
                    in->paper_theme ? "paper" : "obsidian",
                    in->clock_24h ? 1U : 0U,
                    (unsigned)clamp_repeat(in->key_repeat_ms));
    if (blen < 0 || (size_t)blen >= sizeof(buf))
        return -EINVAL;

    rc = lavstore_write_atomic(path, buf, (size_t)blen);
    if (rc != 0)
        return rc;
    g_clock_24h = in->clock_24h ? 1 : 0;
    return 0;
}

int lavsettings_reset(const char *path, lav_settings_t *out)
{
    if (!out) return -1;
    lavsettings_defaults(out);
    return lavsettings_save(path, out);
}

void lavsettings_format_clock(char *out, uint32_t cap, int valid,
			      uint8_t hour, uint8_t minute)
{
	unsigned int display_hour;

	if (!out || cap == 0)
		return;
	if (!valid || hour > 23 || minute > 59) {
		snprintf(out, cap, "--:--");
		return;
	}
	if (g_clock_24h) {
		snprintf(out, cap, "%02u:%02u", (unsigned int)hour,
			 (unsigned int)minute);
		return;
	}
	display_hour = hour % 12U;
	if (display_hour == 0)
		display_hour = 12U;
	snprintf(out, cap, "%u:%02u%c", display_hour,
		 (unsigned int)minute, hour < 12U ? 'a' : 'p');
}
