"""Stage 3 rule tests (3-1): the new settings, the profile wording, fewer pop-ups, and the
Stage 2 keypad rules still behaving the same. Run: python3 tests/test_stage3.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import versebind_core as core  # noqa: E402


def fresh():
    return json.loads(json.dumps(core.DEFAULT_SETTINGS))


class Settings(unittest.TestCase):
    def test_nine_themes_cosmos_default(self):
        self.assertEqual(len(core.THEMES), 10)          # 1.5.0: Widget-like makes ten
        self.assertEqual(core.DEFAULT_SETTINGS["theme"], "Cosmos")
        for t in core.THEMES_BUILT:
            self.assertIn(t, core.THEMES)
        for cut in ("Deep Space", "Retro Terminal", "Mining Rig", "Follow KDE", "High Contrast",
                    "Quantum Tunnel", "Holo Star Map"):
            self.assertNotIn(cut, core.THEMES)
            self.assertFalse(core.check_setting("theme", cut)[0])

    def test_built_themes_have_their_fonts(self):
        """Every built theme is defined, and the fonts its style sheet names are bundled (R38: offline)."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import re
        from PySide6.QtGui import QGuiApplication
        import versebind_themes as themes
        QGuiApplication.instance() or QGuiApplication([])
        fams = set(themes.load_fonts()) | {"Noto Sans", "Noto Sans Mono"}
        for name in core.THEMES_BUILT:
            t = themes.THEMES[name]
            self.assertEqual(t["name"], name)
            for fam in re.findall(r'font-family:\s*"([^"]+)"', t["qss"] + t["help_css"]):
                self.assertIn(fam, fams, "%s uses %s" % (name, fam))
        self.assertIn("Gaming", core.THEMES_BUILT)
        self.assertTrue(themes.THEMES["Gaming"].get("topnav"))
        self.assertFalse(themes.THEMES["Gaming"]["animated"])      # nothing moves, so no CPU cost

    def test_old_settings_file_loads(self):
        """A 0.3.2 settings file (no g_keys, no colour, an old cut theme) loads with defaults filled in."""
        old = fresh()
        del old["g_keys"], old["naga_profile_colour"]
        old["theme"] = "Holo Star Map"
        old["afk_move"] = 33
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "settings.json")
            json.dump(old, open(p, "w"))
            s, note = core.load_settings(p)
        self.assertIsNone(note)
        self.assertEqual(s["g_keys"], core.G_KEY_DEFAULTS)
        self.assertEqual(s["naga_profile_colour"], "Red")
        self.assertEqual(s["theme"], "Cosmos")
        self.assertEqual(s["afk_move"], 33)

    def test_g_keys(self):
        ok, v, _ = core.check_setting("g_keys", {"G2": "  Quantum   drive ", "G5": ""})
        self.assertTrue(ok)
        self.assertEqual(v["G2"], "Quantum drive")
        self.assertEqual(v["G5"], "Nothing yet")             # empty -> default
        self.assertEqual(v["G1"], core.G_KEY_DEFAULTS["G1"])
        self.assertEqual(len(core.check_setting("g_keys", {"G1": "x" * 200})[1]["G1"]), core.G_KEY_MAX)
        self.assertFalse(core.check_setting("g_keys", {"G3": "no"})[0])
        self.assertFalse(core.check_setting("g_keys", {"G1": 5})[0])
        self.assertFalse(core.check_setting("g_keys", "G1")[0])

    def test_g_keys_shown_in_table(self):
        s = fresh()
        s["g_keys"] = core.check_setting("g_keys", {"G2": "Quantum drive", "G6": "Activities"})[1]
        rows = {r[0]: r for r in core.key_rows(s)}
        self.assertEqual(rows["G2"][1:3], ("Quantum drive", "Quantum drive"))
        self.assertEqual(rows["G6"][1:3], ("Activities", "Activities"))
        self.assertIn("G5", rows)
        self.assertIn("F17", rows["G5"][3])

    def test_scroll_buttons_never_tab(self):
        self.assertNotIn(core.TAB_BUTTON, core.SCROLL_BUTTON_CHOICES)
        self.assertFalse(core.check_setting("scroll_buttons", [10, 12])[0])
        self.assertFalse(core.check_setting("scroll_buttons", [9, 9])[0])
        self.assertTrue(core.check_setting("scroll_buttons", [3, 12])[0])
        s = fresh()
        s["scroll_buttons"] = [3, 7]
        rows = [r[0] for r in core.key_rows(s)]
        self.assertIn("Naga 3", rows)
        self.assertIn("3 and 7 together", rows)
        self.assertIn("Naga 10", rows)
        self.assertIn("Naga 1, 2, 4–6, 8, 9, 11 and 12", rows)

    def test_profile_colour(self):
        """1.2.0: the colour is the VerseBind profile's (red, fixed by the place number); the setting stays valid
        for old settings files but no longer changes any wording."""
        self.assertTrue(core.check_setting("naga_profile_colour", "Purple")[0])
        self.assertFalse(core.check_setting("naga_profile_colour", "Orange")[0])
        rows = " ".join(" ".join(r) for r in core.key_rows(fresh()))
        self.assertNotIn("slot", rows.lower())
        self.assertIn("Settings \u203a Apps", rows)

    def test_no_slot_word_left(self):
        for path in ("versebind_core.py", "versebind_window.py", "versebind_ctl.py"):
            text = open(os.path.join(os.path.dirname(core.__file__), path), encoding="utf-8").read().lower()
            for bad in ("red slot", "linux slot", "\"linux\" slot", "on another slot", "the slots"):
                self.assertNotIn(bad, text, "%s still says %r" % (path, bad))


class Notifications(unittest.TestCase):
    def test_afk_on_off_by_hand_no_popup(self):
        c = core.Controller(fresh())
        on = c.set_afk(True, 0.0, "G4")
        off = c.set_afk(False, 5.0, "G4")
        self.assertFalse([e for e in on + off if e[0] in ("notify", "event")])
        self.assertTrue([e for e in on if e[0] == "log"])

    def test_held_click_and_sprint_no_popup(self):
        c = core.Controller(fresh())
        eff = c.do_action("click_hold", 0) + c.do_action("click_hold", 1) + c.do_action("sprint", 2) + \
            c.do_action("sprint", 3)
        self.assertFalse([e for e in eff if e[0] in ("notify", "event")])

    def test_non_obvious_ones_stay(self):
        c = core.Controller(fresh())
        c.set_afk(True, 0.0, "G4", game_running=True)
        eff = c.on_game_running(False, 20.0)
        self.assertTrue([e for e in eff if e[0] == "notify" and "Star Citizen closed" in e[2]])
        c2 = core.Controller(fresh())
        eff = c2.restore_afk(True, 0.0)
        self.assertTrue([e for e in eff if e[0] == "notify" and e[-1] == 2])

    def test_countdown_reports_its_length(self):
        c = core.Controller(fresh())
        c.set_afk(True, 0.0, "G4")
        a = c.afk_status(True, 5.0)
        self.assertEqual(a["of_s"], 15)
        self.assertAlmostEqual(a["next_s"], 10.0)

    def test_clock_format(self):
        self.assertEqual(core.fmt_clock(0), "0:00:00")
        self.assertEqual(core.fmt_clock(3723), "1:02:03")
        self.assertEqual(core.fmt_clock(36000), "10:00:00")


class MapperLikeTheKeypad(unittest.TestCase):
    """1.2.0: the Star Citizen and Desktop pages made from the 1.1.2 settings behave as Stage 2's keypad did."""

    def setUp(self):
        s = fresh()
        s["apps"] = core.clean_apps([core.page_defaults("desktop", s), core.page_defaults("sc", s)])
        self.s = s
        self.m = core.NagaMapper(s)
        self.m.set_page(s["apps"][1], 0.0, "test")

    def test_scroll_and_tab_in_game(self):
        out = self.m.button("t9", 1, 0.0, 191)
        self.assertIn(("scroll", 1), out)
        self.assertEqual(self.m.status()["held"], ["up"])
        out = self.m.button("t10", 1, 0.01, 192)
        self.assertIn(("press", [core.KEY_TAB]), out)
        out = self.m.release_all("test")
        self.assertIn(("release", [core.KEY_TAB]), out)

    def test_tilt_desktop_copy(self):
        self.m.set_page(self.s["apps"][0], 1.0, "desktop")
        out = self.m.button("tl", 1, 1.01, core.KEY_102ND, "terminal")
        self.assertIn(("tap", [core.KEY_LEFTCTRL, core.KEY_LEFTSHIFT, core.KEY_C]), out)
        self.assertEqual(self.m.button("tl", 0, 1.5), [])

    def test_blocked_and_blip(self):
        self.assertEqual(self.m.button("t1", 1, 0.0, 183), [])
        self.m.button("t12", 1, 1.0, 194)
        self.m.button("t12", 0, 1.3)
        out = self.m.button("t12", 1, 1.33, 194)             # re-pressed 30 ms later: a worn-switch blip
        self.assertEqual(self.m.status()["stutters"], 1)
        self.assertTrue(any(e[0] == "log" for e in out))


if __name__ == "__main__":
    unittest.main(verbosity=1)
