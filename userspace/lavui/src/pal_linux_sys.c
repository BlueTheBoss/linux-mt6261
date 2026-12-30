/* SPDX-License-Identifier: GPL-2.0-only
 * pal_linux_sys.c - Real Linux telemetry queries (no fabricated data).
 */
#include "lavui_pal.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/statvfs.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

static void parse_meminfo(lav_sys_info_t *out)
{
    FILE *f = fopen("/proc/meminfo", "r");
    char line[96];
    unsigned long val;
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        if (sscanf(line, "MemTotal: %lu kB", &val) == 1) {
            out->mem_total_kb = (uint32_t)val;
            out->mem_valid = 1;
        } else if (sscanf(line, "MemFree: %lu kB", &val) == 1) {
            out->mem_free_kb = (uint32_t)val;
        } else if (sscanf(line, "MemAvailable: %lu kB", &val) == 1) {
            out->mem_avail_kb = (uint32_t)val;
        }
    }
    fclose(f);
}

static void parse_uptime(lav_sys_info_t *out)
{
    FILE *f = fopen("/proc/uptime", "r");
    unsigned long secs = 0;
    if (!f)
        return;
    if (fscanf(f, "%lu", &secs) == 1) {
        out->uptime_s = (uint32_t)secs;
        out->uptime_valid = 1;
    }
    fclose(f);
}

static void parse_battery(lav_sys_info_t *out)
{
    FILE *f = fopen("/sys/class/power_supply/battery/capacity", "r");
    unsigned int pct = 0;
    if (!f) {
        out->bat_valid = 0;
        return;
    }
    if (fscanf(f, "%u", &pct) == 1 && pct <= 100) {
        out->bat_valid = 1;
        out->bat_pct = (uint8_t)pct;
    }
    fclose(f);
}

void lavui_pal_sys_query(lav_sys_info_t *out)
{
    time_t now;
    struct tm tmbuf;
    struct utsname uts;
    struct statvfs vfs;

    memset(out, 0, sizeof(*out));
    out->net_valid = 0;
    out->net_label[0] = '\0';

#ifdef LAVOS_ENV_TARGET_SIM
    /* Deterministic MT6261 target-simulation fixture (explicitly marked SIM). */
    out->env_mode = LAV_ENV_TARGET_SIM;
    out->time_valid = 1;
    out->hour = 18;
    out->minute = 19;
    out->second = 0;
    out->day = 27;
    out->month = 12;
    out->year = 2026;
    out->weekday = 0; /* SUN */
    out->bat_valid = 0;
    out->mem_valid = 1;
    out->mem_total_kb = 4096;
    out->mem_free_kb = 1660;
    out->mem_avail_kb = 1780;
    out->uptime_valid = 1;
    out->uptime_s = 3920;
    out->storage_valid = 1;
    out->storage_rw = 0;
    out->storage_total_kb = 4096;
    out->storage_free_kb = 1420;
    snprintf(out->kernel_release, sizeof(out->kernel_release), "3.18.140");
    return;
#elif defined(LAVOS_ENV_HOST)
    out->env_mode = LAV_ENV_HOST;
#else
    out->env_mode = LAV_ENV_NATIVE;
#endif

    now = time(NULL);
    if (now > 0 && gmtime_r(&now, &tmbuf) != NULL &&
        tmbuf.tm_mon >= 0 && tmbuf.tm_mon <= 11 &&
        tmbuf.tm_mday >= 1 && tmbuf.tm_mday <= 31) {
        out->time_valid = 1;
        out->hour = (uint8_t)tmbuf.tm_hour;
        out->minute = (uint8_t)tmbuf.tm_min;
        out->second = (uint8_t)tmbuf.tm_sec;
        out->day = (uint8_t)tmbuf.tm_mday;
        out->month = (uint8_t)(tmbuf.tm_mon + 1);
        out->year = (uint16_t)(tmbuf.tm_year + 1900);
        out->weekday = (uint8_t)tmbuf.tm_wday;
    }

    parse_meminfo(out);
    parse_uptime(out);
    parse_battery(out);

    if (uname(&uts) == 0) {
        snprintf(out->kernel_release, sizeof(out->kernel_release), "%.31s", uts.release);
    } else {
        snprintf(out->kernel_release, sizeof(out->kernel_release), "--");
    }

    if (statvfs("/", &vfs) == 0 && vfs.f_frsize > 0) {
        unsigned long long bsize = (unsigned long long)vfs.f_frsize;
        out->storage_valid = 1;
        out->storage_rw = (vfs.f_flag & ST_RDONLY) ? 0 : 1;
        out->storage_total_kb = (uint32_t)(((unsigned long long)vfs.f_blocks * bsize) / 1024ULL);
        out->storage_free_kb = (uint32_t)(((unsigned long long)vfs.f_bavail * bsize) / 1024ULL);
    }
    if (statvfs("/apps", &vfs) == 0 && vfs.f_frsize > 0) {
        out->nor_apps_present = 1;
        out->nor_apps_ro = (vfs.f_flag & ST_RDONLY) ? 1 : 0;
    }
    if (statvfs("/mnt/sd", &vfs) == 0 && vfs.f_frsize > 0 && vfs.f_blocks > 0) {
        /* Only count /mnt/sd as a mounted SD card if its fsid differs from root. */
        struct statvfs root_vfs;
        if (statvfs("/", &root_vfs) != 0 || vfs.f_fsid != root_vfs.f_fsid) {
            out->sd_present = 1;
            out->sd_rw = (vfs.f_flag & ST_RDONLY) ? 0 : 1;
        }
    }
}
