"""1.3.0 (Nov 26): the K100 keys on each app page, "not chosen yet" buttons, Last button for every mouse button,
and the window's new parts. Run: QT_QPA_PLATFORM=offscreen python3 tests/test_130.py"""
import copy
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
os.environ.setdefault("HOME", tempfile.mkdtemp())
import versebind_core as core   # noqa: E402

S = dict(core.DEFAULT_SETTINGS)


def pages():
    return core.clean_apps([core.page_defaults("desktop", S), core.page_defaults("sc", S)], S)


class Keys(unittest.TestCase):
    def test_first_pages_keep_the_old_jobs(self):
        desk, sc = pages()
        # 1.4.0: Click & Hold carries the button it holds (from the old one-for-all setting)
        self.assertEqual(sc["keys"]["kNumLk"], {"do": "action", "action": "click_hold", "layer": "normal",
                                                "button": S["click_button"]})
        self.assertEqual(sc["keys"]["kG3"]["action"], "sprint")
        self.assertEqual(sc["keys"]["kG4"]["action"], "antiafk")
        self.assertEqual(sc["keys"]["kG2"]["do"], "pass")
        self.assertTrue(all(b["do"] == "pass" for b in desk["keys"].values()))

    def test_pages_from_before_130_get_keys(self):
        old = [core.page_defaults("desktop", S), core.page_defaults("sc", S)]
        game = core.blank_page("Elite", "elite.exe", "elite")
        game["antiafk"] = True
        old.append(game)
        for p in old:
            p.pop("keys", None)
        a = core.clean_apps(old, S)
        self.assertEqual(a[1]["keys"]["kG3"]["action"], "sprint")
        self.assertEqual(a[2]["keys"]["kG3"]["action"], "sprint")     # a game page: as G3 did before 1.3.0
        self.assertEqual(a[0]["keys"]["kG3"]["do"], "pass")

    def test_key_bindings_are_cleaned(self):
        a = pages()
        a[1]["keys"]["kG2"] = {"do": "repeat", "what": "wheel_up"}       # not offered for K100 keys
        a[1]["keys"]["kG5"] = {"do": "key", "keys": [15]}
        c = core.clean_apps(a, S)
        self.assertEqual(c[1]["keys"]["kG2"]["do"], "pass")
        self.assertEqual(c[1]["keys"]["kG5"]["keys"], [15])

    def test_mapper_uses_the_page_keys(self):
        m = core.NagaMapper(S)
        sc = pages()[1]
        sc["keys"]["kG2"] = {"do": "key", "keys": [15]}
        m.set_page(sc, 0, "test")
        self.assertEqual(m.button("kG2", 1, 0), [("press", [15])])
        self.assertEqual(m.button("kG2", 0, 0.1), [("release", [15])])
        self.assertEqual([e[:2] for e in m.button("kG3", 1, 0.2)], [("vb", "sprint")])   # 1.4.0: + the binding
        self.assertEqual(m.button("kG5", 1, 0.3), [])                  # pass: the F key already reached the app
        self.assertIsNone(m.last)                                     # K100 keys aren't "Last button"

    def test_page_change_lets_go_of_a_held_key(self):
        m = core.NagaMapper(S)
        desk, sc = pages()
        sc["keys"]["kG2"] = {"do": "key", "keys": [15]}
        m.set_page(sc, 0, "t")
        m.button("kG2", 1, 0)
        self.assertIn(("release", [15]), m.set_page(desk, 1, "Alt+Tab"))

    def test_keys_and_buttons_table(self):
        s = dict(S, apps=pages())
        rows = {r[0]: r for r in core.key_rows(s)}
        self.assertTrue(rows["G3"][1].startswith("Sprint on / off"))
        self.assertIn("F13", rows["G3"][3])
        self.assertEqual(rows["NumLk"][2], "Num Lock")


class Unset(unittest.TestCase):
    def test_start_clean_buttons_are_unchosen_and_work_like_pass(self):
        p = core.blank_page("Elite", "elite.exe", "elite", unset=True)
        c = core.clean_apps([pages()[0], p], S)[1]
        self.assertTrue(c["bindings"]["t3"].get("unset"))
        self.assertTrue(c["keys"]["kG3"].get("unset"))
        self.assertEqual(c["bindings"]["d1"], {"do": "onmouse", "layer": "normal"})
        m = core.NagaMapper(S)
        m.set_page(c, 0, "t")
        self.assertEqual(m.button("t3", 1, 0, src_code=185), [("pass", 185, 1)])

    def test_copy_from_another_page_is_not_unchosen(self):
        p = core.blank_page("Elite", "elite.exe", "elite")
        self.assertFalse(any(b.get("unset") for b in p["bindings"].values()))


class LastButton(unittest.TestCase):
    def test_watched_buttons_show(self):
        m = core.NagaMapper(S)
        m.seen("lb", "Normal (passed on)")
        self.assertEqual(m.last["name"], "Left button")
        m.seen("d1", "DPI 1600 (stage 3 of 5)")
        self.assertEqual(m.last["result"], "DPI 1600 (stage 3 of 5)")
        m.seen("pb", "Now on profile 3 (green)")
        self.assertEqual(m.last["name"], "Profile button (underneath)")


class Settings(unittest.TestCase):
    def test_badge_setting(self):
        self.assertTrue(core.DEFAULT_SETTINGS["afk_badge"])
        self.assertEqual(core.check_setting("afk_badge", False)[:2], (True, False))

    def test_version(self):
        self.assertTrue(core.version_lines()[1] >= "1.3.0")


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        import versebind_window as vw
        import versebind_themes as themes
        cls.vw = vw
        cls.app = QApplication.instance() or QApplication(sys.argv)
        themes.load_fonts()

    def make(self, apps=None, seen=("kNumLk", "kG3", "kG4")):
        vw = self.vw
        src = open(os.path.join(HERE, "shot121.py")).read()
        ns = {"core": core, "time": __import__("time"), "S": dict(core.DEFAULT_SETTINGS)}
        exec(src[src.index("STATUS = {"):src.index("class FakeClient")], ns)
        st = copy.deepcopy(ns["STATUS"])
        st["settings"]["apps"] = apps or pages()
        st["settings"]["theme"] = "Black Hole"
        st["k100_seen"] = list(seen)

        class C:
            def __init__(self):
                self.st = st

            def status(self):
                return copy.deepcopy(self.st)

            def command(self, c, timeout=2):
                return "ok"

            def set(self, k, v):
                ok, v2, msg = core.check_setting(k, v)
                if ok:
                    self.st["settings"][k] = v2
                return "ok" if ok else "error: " + msg
        c = C()
        w = vw.MainWindow(c, False)
        w.refresh()
        return w, c

    def test_apps_opens_all_apps_and_no_submenu(self):
        w, _c = self.make()
        w.sub_clicked("Apps", None)
        self.assertEqual(w.cur[0], "Apps")
        texts = [b.text() for b in w.sub_btns]
        self.assertNotIn("Star Citizen", texts)
        self.assertNotIn("+ Add app", texts)

    def test_app_page_opens_on_the_choice(self):
        w, _c = self.make()
        w.go("App", "sc")
        page = w.pages["App"]
        self.assertIsNone(page.cur_tab)
        self.assertFalse(page.tabs.isVisibleTo(page))
        page.show_tab("dpi")
        self.assertTrue(page.sub_row.isVisibleTo(page))
        w.go("App", "desktop")
        self.assertIsNone(page.cur_tab)                           # always the same place (Nov 26: F)

    def test_keyboard_editing_saves_to_the_page(self):
        w, c = self.make(seen=("kNumLk", "kG2", "kG3", "kG4"))
        w.go("App", "sc")
        page = w.pages["App"]
        page.show_tab("kbd")
        page.kselect("G2")
        page.kind.setCurrentIndex(page.kind.findData("media"))
        page.binding_changed("kind")
        self.assertEqual(c.st["settings"]["apps"][1]["keys"]["kG2"]["do"], "media")
        self.assertEqual(c.st["settings"]["apps"][1]["bindings"]["t9"]["do"], "repeat")   # mouse untouched

    def test_g5_not_set_up_is_greyed(self):
        w, _c = self.make()
        w.go("App", "sc")
        page = w.pages["App"]
        page.show_tab("kbd")
        page.kselect("G5")
        self.assertFalse(page.kind.isEnabled())
        self.assertIn("F17", page.k_note.text())
        page.kselect("G1")
        self.assertFalse(page.editor.isVisibleTo(page))
        self.assertTrue(page.k_card.isVisibleTo(page))

    def test_editor_goes_back_to_the_mouse(self):
        w, _c = self.make()
        w.go("App", "sc")
        page = w.pages["App"]
        page.show_tab("kbd")
        page.kselect("G1")
        page.show_tab("bind")
        self.assertTrue(page.editor.isVisibleTo(page))
        self.assertEqual(page.sel_name.text(), core.BTN_NAME[page.sel])

    def test_help_topic(self):
        names = [t for t, _h in self.vw.help_topics(core.DEFAULT_SETTINGS)]
        self.assertIn("Keyboard and ckb-next", names)
        self.assertEqual(names[self.vw.help_index("Keyboard and ckb-next")], "Keyboard and ckb-next")

    def test_terminal_command_in_a_sentence_has_no_box(self):
        self.assertIn('<code style="background-color:transparent">versebind start</code> command',
                      self.vw.terminal_html())


if __name__ == "__main__":
    unittest.main()
