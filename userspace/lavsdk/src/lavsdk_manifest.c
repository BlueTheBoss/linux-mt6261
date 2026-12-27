/* SPDX-License-Identifier: GPL-2.0-only
 * lavsdk_manifest.c - Strict, dependency-free manifest validator for LavOS apps.
 */
#include "lavsdk.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void set_err(char *buf, size_t cap, const char *msg)
{
    if (buf && cap > 0)
        snprintf(buf, cap, "%s", msg);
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
    for (p = s; *p; p++) {
        char c = *p;
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '.' || c == '-' || c == '_'))
            return 0;
    }
    return 1;
}

int lavsdk_manifest_validate(const lav_manifest_t *m, char *err_buf, size_t err_cap)
{
    if (!m) {
        set_err(err_buf, err_cap, "null manifest");
        return -EINVAL;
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
    return 0;
}

static void trim_inplace(char *s)
{
    size_t n = strlen(s);
    while (n > 0 && (s[n - 1] == '\n' || s[n - 1] == '\r' ||
                     s[n - 1] == ' '  || s[n - 1] == '\t'))
        s[--n] = '\0';
}

static uint32_t parse_caps(const char *val)
{
    uint32_t caps = 0;
    if (strstr(val, "storage"))       caps |= LAV_CAP_STORAGE;
    if (strstr(val, "settings"))      caps |= LAV_CAP_SETTINGS;
    if (strstr(val, "notifications")) caps |= LAV_CAP_NOTIFICATIONS;
    if (strstr(val, "processes"))     caps |= LAV_CAP_PROCESSES;
    if (strstr(val, "exec"))          caps |= LAV_CAP_EXEC;
    if (strstr(val, "system"))        caps |= LAV_CAP_SYSTEM_INFO;
    return caps;
}

/* Parses a compact line-oriented key=value manifest (no dynamic allocation). */
int lavsdk_manifest_parse_kv(const char *text, size_t len, lav_manifest_t *out,
                             char *err_buf, size_t err_cap)
{
    char line[160];
    size_t pos = 0;

    if (!text || !out) {
        set_err(err_buf, err_cap, "null argument");
        return -EINVAL;
    }
    memset(out, 0, sizeof(*out));
    snprintf(out->sdk_version, sizeof(out->sdk_version), "%s", LAVSDK_VERSION_STR);
    out->app_type = LAV_APP_TYPE_BUILTIN;

    while (pos < len) {
        size_t l = 0;
        while (pos < len && text[pos] != '\n') {
            if (l + 1 < sizeof(line))
                line[l++] = text[pos];
            pos++;
        }
        if (pos < len && text[pos] == '\n')
            pos++;
        line[l] = '\0';
        trim_inplace(line);
        if (!line[0] || line[0] == '#')
            continue;

        char *eq = strchr(line, '=');
        if (!eq) {
            set_err(err_buf, err_cap, "malformed line (missing '=')");
            return -EINVAL;
        }
        *eq = '\0';
        const char *k = line;
        const char *v = eq + 1;

        if (strcmp(k, "format") == 0) {
            snprintf(out->format, sizeof(out->format), "%s", v);
        } else if (strcmp(k, "app_id") == 0) {
            snprintf(out->app_id, sizeof(out->app_id), "%s", v);
        } else if (strcmp(k, "name") == 0) {
            snprintf(out->name, sizeof(out->name), "%s", v);
        } else if (strcmp(k, "version") == 0) {
            snprintf(out->version, sizeof(out->version), "%s", v);
        } else if (strcmp(k, "entry") == 0) {
            snprintf(out->entry, sizeof(out->entry), "%s", v);
        } else if (strcmp(k, "license") == 0) {
            snprintf(out->license, sizeof(out->license), "%s", v);
        } else if (strcmp(k, "sdk_version") == 0) {
            snprintf(out->sdk_version, sizeof(out->sdk_version), "%s", v);
        } else if (strcmp(k, "memory_limit_kib") == 0) {
            out->memory_limit_kib = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(k, "storage_limit_kib") == 0) {
            out->storage_limit_kib = (uint32_t)strtoul(v, NULL, 10);
        } else if (strcmp(k, "capabilities") == 0) {
            out->capabilities = parse_caps(v);
        } else if (strcmp(k, "app_type") == 0) {
            if (strcmp(v, "native-bflt") == 0)
                out->app_type = LAV_APP_TYPE_NATIVE_BFLT;
            else if (strcmp(v, "script") == 0)
                out->app_type = LAV_APP_TYPE_SCRIPT;
            else
                out->app_type = LAV_APP_TYPE_BUILTIN;
        }
    }

    return lavsdk_manifest_validate(out, err_buf, err_cap);
}
