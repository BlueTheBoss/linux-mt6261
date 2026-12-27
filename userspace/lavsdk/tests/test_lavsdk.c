/* SPDX-License-Identifier: GPL-2.0-only
 * test_lavsdk.c - Host unit tests for Stage 5 manifest validator and multi-tap textin.
 */
#include "lavsdk.h"
#include "lavui_textin.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_manifest_valid(void)
{
    const char *txt =
        "format=lavos-app-v1\n"
        "app_id=lavos.notes\n"
        "name=Notes\n"
        "version=1.0.0\n"
        "entry=bin/notes.bflt\n"
        "license=GPL-2.0-only\n"
        "sdk_version=1.0\n"
        "memory_limit_kib=96\n"
        "capabilities=storage,settings\n";
    lav_manifest_t m;
    char err[64];
    int rc = lavsdk_manifest_parse_kv(txt, strlen(txt), &m, err, sizeof(err));
    assert(rc == 0);
    assert(strcmp(m.app_id, "lavos.notes") == 0);
    assert(m.memory_limit_kib == 96);
    assert((m.capabilities & LAV_CAP_STORAGE) != 0);
    assert((m.capabilities & LAV_CAP_SETTINGS) != 0);
    printf("PASS: test_manifest_valid\n");
}

static void test_manifest_rejects_traversal(void)
{
    const char *txt =
        "format=lavos-app-v1\n"
        "app_id=lavos.evil\n"
        "name=Evil\n"
        "version=1.0.0\n"
        "entry=../../bin/sh\n"
        "license=MIT\n";
    lav_manifest_t m;
    char err[64];
    int rc = lavsdk_manifest_parse_kv(txt, strlen(txt), &m, err, sizeof(err));
    assert(rc != 0);
    printf("PASS: test_manifest_rejects_traversal (%s)\n", err);
}

static void test_manifest_rejects_over_budget(void)
{
    const char *txt =
        "format=lavos-app-v1\n"
        "app_id=lavos.huge\n"
        "name=Huge\n"
        "version=1.0.0\n"
        "entry=bin/huge.bflt\n"
        "license=MIT\n"
        "memory_limit_kib=4096\n";
    lav_manifest_t m;
    char err[64];
    int rc = lavsdk_manifest_parse_kv(txt, strlen(txt), &m, err, sizeof(err));
    assert(rc != 0);
    printf("PASS: test_manifest_rejects_over_budget (%s)\n", err);
}

static void test_multitap_textin(void)
{
    char buf[32];
    lav_textin_t ti;
    lav_textin_init(&ti, buf, sizeof(buf), LAV_TEXT_MODE_LOWER);

    /* Tap '2' twice quickly -> 'b' */
    lav_textin_handle_key(&ti, LAV_KEY_2, LAV_KEY_EV_PRESS, 100);
    lav_textin_handle_key(&ti, LAV_KEY_2, LAV_KEY_EV_PRESS, 250);
    assert(strcmp(buf, "b") == 0);

    /* After timeout, tap '2' once -> 'ba' */
    lav_textin_tick(&ti, 1500);
    lav_textin_handle_key(&ti, LAV_KEY_2, LAV_KEY_EV_PRESS, 1600);
    assert(strcmp(buf, "ba") == 0);

    /* Backspace '*' -> 'b' */
    lav_textin_handle_key(&ti, LAV_KEY_STAR, LAV_KEY_EV_PRESS, 1700);
    assert(strcmp(buf, "b") == 0);

    /* Cycle to UPPER ('#') and tap '4' -> 'bG' */
    lav_textin_handle_key(&ti, LAV_KEY_HASH, LAV_KEY_EV_PRESS, 1800);
    assert(ti.mode == LAV_TEXT_MODE_UPPER);
    lav_textin_handle_key(&ti, LAV_KEY_4, LAV_KEY_EV_PRESS, 1900);
    assert(strcmp(buf, "bG") == 0);

    /* Cycle to DIGIT ('#') and tap '7' -> 'bG7' */
    lav_textin_handle_key(&ti, LAV_KEY_HASH, LAV_KEY_EV_PRESS, 2000);
    assert(ti.mode == LAV_TEXT_MODE_DIGIT);
    lav_textin_handle_key(&ti, LAV_KEY_7, LAV_KEY_EV_PRESS, 2100);
    assert(strcmp(buf, "bG7") == 0);

    printf("PASS: test_multitap_textin\n");
}

int main(void)
{
    test_manifest_valid();
    test_manifest_rejects_traversal();
    test_manifest_rejects_over_budget();
    test_multitap_textin();
    printf("test_lavsdk: ALL PASS\n");
    return 0;
}
