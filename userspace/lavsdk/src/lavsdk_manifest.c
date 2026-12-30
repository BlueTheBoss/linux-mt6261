/* SPDX-License-Identifier: GPL-2.0-only
 * lavsdk_manifest.c - Strict, dependency-free manifest validator for LavOS apps.
 */
#include "lavsdk_manifest.h"
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void set_err(char *buf, size_t cap, const char *msg)
{
    if (buf && cap > 0)
        snprintf(buf, cap, "%s", msg);
}

static int copy_field(char *dst, size_t capacity, const char *src)
{
	size_t length = strlen(src);
	if (length >= capacity)
		return -1;
	memcpy(dst, src, length + 1);
	return 0;
}

static int has_bad_path(const char *path)
{
    if (!path || !path[0] || path[0] == '/' || strchr(path, '\\') != NULL)
        return 1;
    if (strstr(path, "..") != NULL)
        return 1;
    if (strncmp(path, "./", 2) == 0 || strcmp(path, ".") == 0)
        return 1;
    return 0;
}

static int is_valid_id(const char *s)
{
    const char *p;
    if (!s || !s[0])
        return 0;
    if (s[0] < 'a' || s[0] > 'z')
        return 0;
    for (p = s; *p; p++) {
        char c = *p;
        int alnum = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
        if (alnum)
            continue;
        if ((c != '.' && c != '-') || p == s || !p[1] ||
            p[-1] == '.' || p[-1] == '-' ||
            !((p[-1] >= 'a' && p[-1] <= 'z') ||
              (p[-1] >= '0' && p[-1] <= '9')))
            return 0;
    }
    return 1;
}

int lavsdk_manifest_validate(const lav_manifest_t *m, char *err_buf, size_t err_cap)
{
	const char *fields[] = { m ? m->format : NULL, m ? m->app_id : NULL,
		m ? m->name : NULL, m ? m->version : NULL, m ? m->entry : NULL,
		m ? m->license : NULL, m ? m->sdk_version : NULL };
	const size_t sizes[] = { sizeof(m->format), sizeof(m->app_id), sizeof(m->name),
		sizeof(m->version), sizeof(m->entry), sizeof(m->license),
		sizeof(m->sdk_version) };
	size_t i;
	const uint32_t allowed_caps = LAV_CAP_STORAGE | LAV_CAP_SETTINGS |
		LAV_CAP_NOTIFICATIONS | LAV_CAP_PROCESSES | LAV_CAP_EXEC |
		LAV_CAP_SYSTEM_INFO;

    if (!m) {
        set_err(err_buf, err_cap, "null manifest");
        return -EINVAL;
    }
    for (i = 0; i < sizeof(fields) / sizeof(fields[0]); i++) {
	if (!memchr(fields[i], '\0', sizes[i])) {
	    set_err(err_buf, err_cap, "manifest string is not terminated");
	    return -EINVAL;
	}
    }
    if (strcmp(m->format, "lavos-app-v1") != 0) {
        set_err(err_buf, err_cap, "unsupported format (expected lavos-app-v1)");
        return -EINVAL;
    }
    if (!is_valid_id(m->app_id)) {
        set_err(err_buf, err_cap, "invalid app_id");
        return -EINVAL;
    }
    if (!m->name[0] || !m->version[0] || !m->license[0]) {
        set_err(err_buf, err_cap, "missing required name/version/license");
        return -EINVAL;
    }
    if (has_bad_path(m->entry)) {
        set_err(err_buf, err_cap, "invalid or unsafe entry path");
        return -EINVAL;
    }
    if (m->memory_limit_kib > 2048) {
        set_err(err_buf, err_cap, "memory_limit_kib exceeds NOMMU budget");
        return -EINVAL;
    }
    if (m->app_type < LAV_APP_TYPE_BUILTIN ||
        m->app_type > LAV_APP_TYPE_SCRIPT) {
	set_err(err_buf, err_cap, "unsupported application type");
	return -EINVAL;
    }
    if (m->capabilities & ~allowed_caps) {
	set_err(err_buf, err_cap, "unknown capability bits");
	return -EINVAL;
    }
    return 0;
}

static void trim_inplace(char *s)
{
    size_t n = strlen(s);
    while (n > 0 && (s[n - 1] == '\n' || s[n - 1] == '\r' ||
                     s[n - 1] == ' '  || s[n - 1] == '\t'))
        s[--n] = '\0';
    while (*s == ' ' || *s == '\t')
        memmove(s, s + 1, strlen(s));
}

static int parse_u32(const char *value, uint32_t *out)
{
    char *end;
    unsigned long parsed;
    const unsigned char *p = (const unsigned char *)value;

    if (!*p)
        return -1;
    for (; *p; p++)
        if (*p < '0' || *p > '9')
            return -1;
    errno = 0;
    parsed = strtoul(value, &end, 10);
    if (errno || *end || parsed > UINT32_MAX)
        return -1;
    *out = (uint32_t)parsed;
    return 0;
}

static int parse_caps(char *value, uint32_t *out)
{
    uint32_t caps = 0;
    char *cursor = value;

    if (!*cursor) {
        *out = 0;
        return 0;
    }
    while (*cursor) {
        char *end = strchr(cursor, ',');
        if (end)
            *end = '\0';
        trim_inplace(cursor);
        if (strcmp(cursor, "storage") == 0)
            caps |= LAV_CAP_STORAGE;
        else if (strcmp(cursor, "settings") == 0)
            caps |= LAV_CAP_SETTINGS;
        else if (strcmp(cursor, "notifications") == 0)
            caps |= LAV_CAP_NOTIFICATIONS;
        else if (strcmp(cursor, "processes") == 0)
            caps |= LAV_CAP_PROCESSES;
        else if (strcmp(cursor, "exec") == 0)
            caps |= LAV_CAP_EXEC;
        else if (strcmp(cursor, "system") == 0)
            caps |= LAV_CAP_SYSTEM_INFO;
        else
            return -1;
        if (!end)
            break;
        cursor = end + 1;
        if (!*cursor)
            return -1;
    }
    *out = caps;
    return 0;
}

/* Parses a compact line-oriented key=value manifest (no dynamic allocation). */
int lavsdk_manifest_parse_kv(const char *text, size_t len, lav_manifest_t *out,
                             char *err_buf, size_t err_cap)
{
    char line[160];
    size_t pos = 0;
    uint32_t seen = 0;

    if (!text || !out) {
        set_err(err_buf, err_cap, "null argument");
        return -EINVAL;
    }
    memset(out, 0, sizeof(*out));
    snprintf(out->sdk_version, sizeof(out->sdk_version), "%s", LAVSDK_VERSION_STR);
    out->app_type = LAV_APP_TYPE_BUILTIN;

    while (pos < len) {
        size_t l = 0;
        int too_long = 0;
        while (pos < len && text[pos] != '\n') {
            if (text[pos] == '\0') {
                set_err(err_buf, err_cap, "manifest contains NUL byte");
                return -EINVAL;
            }
            if (l + 1 < sizeof(line))
                line[l++] = text[pos];
            else
                too_long = 1;
            pos++;
        }
        if (pos < len && text[pos] == '\n')
            pos++;
        line[l] = '\0';
        if (too_long) {
            set_err(err_buf, err_cap, "manifest line exceeds limit");
            return -EINVAL;
        }
        trim_inplace(line);
        if (!line[0] || line[0] == '#')
            continue;

        char *eq = strchr(line, '=');
        if (!eq) {
            set_err(err_buf, err_cap, "malformed line (missing '=')");
            return -EINVAL;
        }
        *eq = '\0';
        char *k = line;
        char *v = eq + 1;
        uint32_t bit;
        trim_inplace(k);
        trim_inplace(v);
        if (!*k || !*v) {
            set_err(err_buf, err_cap, "manifest key or value is empty");
            return -EINVAL;
        }

        if (strcmp(k, "format") == 0) {
            bit = 1U << 0;
            if (copy_field(out->format, sizeof(out->format), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "app_id") == 0) {
            bit = 1U << 1;
            if (copy_field(out->app_id, sizeof(out->app_id), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "name") == 0) {
            bit = 1U << 2;
            if (copy_field(out->name, sizeof(out->name), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "version") == 0) {
            bit = 1U << 3;
            if (copy_field(out->version, sizeof(out->version), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "entry") == 0) {
            bit = 1U << 4;
            if (copy_field(out->entry, sizeof(out->entry), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "license") == 0) {
            bit = 1U << 5;
            if (copy_field(out->license, sizeof(out->license), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "sdk_version") == 0) {
            bit = 1U << 6;
            if (copy_field(out->sdk_version, sizeof(out->sdk_version), v) != 0)
                goto invalid_value;
        } else if (strcmp(k, "memory_limit_kib") == 0) {
            bit = 1U << 7;
            if (parse_u32(v, &out->memory_limit_kib) != 0)
                goto invalid_value;
        } else if (strcmp(k, "storage_limit_kib") == 0) {
            bit = 1U << 8;
            if (parse_u32(v, &out->storage_limit_kib) != 0)
                goto invalid_value;
        } else if (strcmp(k, "capabilities") == 0) {
            bit = 1U << 9;
            if (parse_caps(v, &out->capabilities) != 0)
                goto invalid_value;
        } else if (strcmp(k, "app_type") == 0) {
            bit = 1U << 10;
            if (strcmp(v, "native-bflt") == 0)
                out->app_type = LAV_APP_TYPE_NATIVE_BFLT;
            else if (strcmp(v, "script") == 0)
                out->app_type = LAV_APP_TYPE_SCRIPT;
            else if (strcmp(v, "builtin") == 0)
                out->app_type = LAV_APP_TYPE_BUILTIN;
            else
                goto invalid_value;
        } else {
            set_err(err_buf, err_cap, "unknown manifest key");
            return -EINVAL;
        }
        if (seen & bit) {
            set_err(err_buf, err_cap, "duplicate manifest key");
            return -EINVAL;
        }
        seen |= bit;
        continue;
invalid_value:
        set_err(err_buf, err_cap, "invalid manifest value");
        return -EINVAL;
    }

    return lavsdk_manifest_validate(out, err_buf, err_cap);
}
