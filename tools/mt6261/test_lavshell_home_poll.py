#!/usr/bin/env python3
"""Keep the first home-screen time poll from forcing a duplicate full redraw."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "userspace/lavshell/src/lavshell_shell.c"


class LavShellHomePollTests(unittest.TestCase):
    def test_poll_baseline_is_seeded_from_initial_system_snapshot(self):
        source = SOURCE.read_text(encoding="utf-8")
        init = source[source.index("void lavshell_init(void)"):source.index("void lavshell_set_screen")]
        self.assertIn("lavui_pal_sys_query(&g_ctx.sys);", init)
        self.assertIn("g_last_sys_poll_ms = lavui_pal_tick_ms();", init)
        self.assertIn("g_prev_minute = g_ctx.sys.minute;", init)
        self.assertIn("g_prev_day = g_ctx.sys.day;", init)
        self.assertLess(init.index("lavui_pal_sys_query(&g_ctx.sys);"),
                        init.index("g_prev_minute = g_ctx.sys.minute;"))

    def test_home_redraw_requires_a_changed_clock_field(self):
        source = SOURCE.read_text(encoding="utf-8")
        tick = source[source.index("void lavshell_tick(uint32_t now_ms)"):]
        self.assertIn("g_ctx.sys.minute != g_prev_minute", tick)
        self.assertIn("g_ctx.sys.day != g_prev_day", tick)
        self.assertIn("g_prev_minute = g_ctx.sys.minute;", tick)
        self.assertIn("g_prev_day = g_ctx.sys.day;", tick)
        self.assertIn("lv_label_set_text(clk_lbl, clk);", tick)
        self.assertIn("lv_label_set_text(date_lbl, date);", tick)


if __name__ == "__main__":
    unittest.main()
