/* SPDX-License-Identifier: GPL-2.0-only */
#include "lavsettings.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(void)
{
    char tmpl[] = "/tmp/lavsettings-test-XXXXXX";
    int fd = mkstemp(tmpl);
    assert(fd >= 0);
    close(fd);
    unlink(tmpl);

    /* Missing file yields defaults cleanly. */
    lav_settings_t s;
    assert(lavsettings_load(tmpl, &s) < 0);
    assert(s.paper_theme == 0);
    assert(s.clock_24h == 1);
    assert(s.key_repeat_ms == 400);
    assert(s.loaded_from_disk == 0);

    /* Save + reload round-trip. */
    s.paper_theme = 1;
    s.clock_24h = 0;
    s.key_repeat_ms = 250;
    assert(lavsettings_save(tmpl, &s) == 0);

    lav_settings_t r;
    assert(lavsettings_load(tmpl, &r) == 0);
    assert(r.paper_theme == 1);
    assert(r.clock_24h == 0);
    assert(r.key_repeat_ms == 250);
    assert(r.loaded_from_disk == 1);

    /* Corrupted / out-of-range lines are recovered safely. */
    FILE *f = fopen(tmpl, "w");
    assert(f != NULL);
    fputs("# comment\ngarbage_line\ntheme=neon\nclock_24h=9\nkey_repeat_ms=99999\n", f);
    fclose(f);
    assert(lavsettings_load(tmpl, &r) == 0);
    assert(r.paper_theme == 0);
    assert(r.clock_24h == 1);
    assert(r.key_repeat_ms == 1000);

    /* Reset restores defaults on disk. */
    assert(lavsettings_reset(tmpl, &r) == 0);
    assert(lavsettings_load(tmpl, &r) == 0);
    assert(r.paper_theme == 0);
    assert(r.clock_24h == 1);
    assert(r.key_repeat_ms == 400);

    /* A failed destination must be reported instead of looking persistent. */
    {
        char bad_path[256];
        int n = snprintf(bad_path, sizeof(bad_path), "%s/missing/settings.kv", tmpl);
        assert(n > 0 && (size_t)n < sizeof(bad_path));
        assert(lavsettings_save(bad_path, &r) < 0);
    }

    unlink(tmpl);
    puts("lavsettings tests passed");
    return 0;
}
