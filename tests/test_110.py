"""1.1.0 checks (the owner's update list, Nov 24): profile key, version lines, terminal document, yellow messages,
tray, Key lights. Run: QT_QPA_PLATFORM=offscreen python3 tests/test_110.py"""
import copy
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
os.environ["HOME"] = tempfile.mkdtemp(prefix="vb110-")

import versebind_core as core  # noqa: E402

CONF = r"""[Devices]
0123456789ABCDEF0123456789ABCDEF\CurrentProfile={00000000-0000-4000-8000-000000000000}
0123456789ABCDEF0123456789ABCDEF\%7B00000000-0000-4000-8000-000000000000%7D\0\GUID={11111111-1111-4111-8111-111111111111}
0123456789ABCDEF0123456789ABCDEF\%7B00000000-0000-4000-8000-000000000000%7D\0\Name=Desktop
0123456789ABCDEF0123456789ABCDEF\%7B00000000-0000-4000-8000-000000000000%7D\1\GUID={22222222-2222-4222-8222-222222222222}
0123456789ABCDEF0123456789ABCDEF\%7B00000000-0000-4000-8000-000000000000%7D\1\Name=Star Citizen
0123456789ABCDEF0123456789ABCDEF\%7B00000000-0000-4000-8000-000000000000%7D\CurrentMode=%s
"""


class Planner(unittest.TestCase):
    def setUp(self):
        self.p = core.ProfilePlanner(0.35)
        self.p.want(core.PROFILE_SC, 0)
        self.p.done(core.PROFILE_SC)

    def test_key_press_is_left_alone(self):
        self.assertTrue(self.p.seen(core.PROFILE_DESKTOP))
        self.assertTrue(self.p.manual)
        self.p.want(core.PROFILE_SC, 5)              # still in the game: nothing changed
        self.assertFalse(self.p.due(10))

    def test_next_focus_change_takes_over(self):
        self.p.seen(core.PROFILE_DESKTOP)
        self.p.want(core.PROFILE_DESKTOP, 5)         # click out: already Desktop
        self.assertFalse(self.p.manual)
        self.assertFalse(self.p.due(10))
        self.p.want(core.PROFILE_SC, 11)             # click in: switch
        self.assertTrue(self.p.due(12))

    def test_unknown_profile_not_adopted(self):
        p = core.ProfilePlanner()
        self.assertFalse(p.seen(core.PROFILE_SC))
        self.assertIsNone(p.current)

    def test_force_clears_manual(self):
        self.p.seen(core.PROFILE_DESKTOP)
        self.p.force()
        self.assertFalse(self.p.manual)
        self.assertTrue(self.p.due(10))

    def test_conf_mode(self):
        self.assertEqual(core.ckb_current_mode(CONF.replace("%s", "{22222222-2222-4222-8222-222222222222}")),
                         "Star Citizen")
        self.assertEqual(core.ckb_current_mode(CONF.replace("%s", "{11111111-1111-4111-8111-111111111111}")),
                         "Desktop")
        self.assertIsNone(core.ckb_current_mode("nothing"))


class Versions(unittest.TestCase):
    def test_lines(self):
        self.assertEqual(core.version_lines("1.1.0 (2026-11-24)"), ("1.1", "1.1.0", "11-24-2026"))
        self.assertEqual(core.version_lines("2.0 (2027-01-05)"), ("2.0", "2.0.0", "01-05-2027"))
        self.assertEqual(core.INSTALLER_NAME, "versebind_install_%s.py" % core.build_number())

    def test_terminal_document(self):
        md = core.terminal_markdown()
        for head, rows in core.TERMINAL_COMMANDS:
            self.assertIn("## " + head, md)
            for cmd, _d in rows:
                self.assertIn("`%s`" % cmd, md)
        self.assertNotIn("&amp;", md)
        self.assertNotIn("<code>", md)
        self.assertIn(core.INSTALLER_NAME, md)

    def test_tray_setting(self):
        self.assertEqual(core.check_setting("start_in_tray", True), (True, True, "ok"))
        self.assertFalse(core.DEFAULT_SETTINGS["start_in_tray"])


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        import versebind_window as vw
        cls.vw = vw
        cls.app = QApplication.instance() or QApplication(sys.argv)
        src = open(os.path.join(HERE, "shot3.py"), encoding="utf-8").read().split("app = QApplication")[0]
        ns = {"__file__": os.path.join(HERE, "shot3.py")}
        exec(compile(src, "shot3.py", "exec"), ns)      # its canned status, without running the shots
        cls.STATUS = ns["STATUS"]

    def make(self, **kw):
        st = copy.deepcopy(self.STATUS)
        st.update(kw)

        class Client:
            def __init__(self):
                self.st = st
                self.sent = []

            def status(self):
                return copy.deepcopy(self.st)

            def command(self, c, timeout=2):
                self.sent.append(c)
                return "ok"

            def set(self, k, v):
                self.st["settings"][k] = v
                return "ok"
        c = Client()
        w = self.vw.MainWindow(c, False)
        w.refresh()
        return w, c

    def test_warnings_close_and_come_back(self):
        fk = "G4 sent its Star Citizen key while you were on the desktop. x."
        w, c = self.make(fkey_warning=fk)
        ws = w.pages["Status"].warn
        self.assertTrue(ws.rows["fkey"][0].isVisibleTo(ws))
        ws.close_one("fkey")
        w.refresh()
        self.assertFalse(ws.rows["fkey"][0].isVisibleTo(ws), "closed stays closed while the same")
        c.st["fkey_warning"] = ""
        w.refresh()
        c.st["fkey_warning"] = fk
        w.refresh()
        self.assertTrue(ws.rows["fkey"][0].isVisibleTo(ws), "a new occurrence shows again")

    def test_ckb_missing_after_a_minute(self):
        w, c = self.make(ckb_running=False, ckb_missing_s=20)
        ws = w.pages["Status"].warn
        self.assertFalse(ws.rows["ckb"][0].isVisibleTo(ws))
        c.st["ckb_missing_s"] = 61
        w.refresh()
        self.assertTrue(ws.rows["ckb"][0].isVisibleTo(ws))
        self.assertEqual(ws.rows["ckb"][2].text(), "Start ckb-next")
        c.st.update(ckb_running=True, ckb_missing_s=0)
        w.refresh()
        self.assertFalse(ws.rows["ckb"][0].isVisibleTo(ws), "clears by itself")

    def test_lamps_dim_only_without_game(self):
        st = dict(settings=dict(self.STATUS["settings"], theme="Cosmos"))
        w, c = self.make(game="not running", **st)
        g = w.findChild(self.vw.Gadgets)
        self.assertIsNotNone(g)
        for lamp in g.lamps.values():
            self.assertLess(lamp.graphicsEffect().opacity(), 0.5)
        c.st["game"] = "in background"                # running, Alt+Tabbed: Desktop profile, still grey (1.1.2)
        w.refresh()
        for lamp in g.lamps.values():
            self.assertLess(lamp.graphicsEffect().opacity(), 0.5)
        c.st["profile"] = "Star Citizen"
        w.refresh()
        for lamp in g.lamps.values():
            self.assertEqual(lamp.graphicsEffect().opacity(), 1.0)
        self.assertEqual((g.lamp_note.text(), g.lamp_prof.text()), ("Keyboard Profile:", "Star Citizen"))
        self.assertIn("5aa9ff", g.lamp_prof.styleSheet())
        self.assertIn("#ffffff", g.lamp_note.styleSheet())
        c.st["profile"] = "Desktop"
        w.refresh()
        self.assertEqual(g.lamp_prof.text(), "Desktop")
        self.assertIn("#ffffff", g.lamp_prof.styleSheet())

    def test_tray_hides_instead_of_closing(self):
        from PySide6.QtWidgets import QSystemTrayIcon
        QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: True)    # the test screen has none
        w, c = self.make()
        w.sync_tray(True)
        self.assertIsNotNone(w.tray)
        self.assertFalse(self.app.quitOnLastWindowClosed())
        w.show()
        w.close_from_button()
        self.assertFalse(w.isVisible())
        w.bring_up()
        self.assertTrue(w.isVisible())
        self.assertIn("testscreen 0", c.sent)
        w.hide()
        w.sync_tray(False)                            # turned off while hidden: the window comes back
        self.assertIsNone(w.tray)
        self.assertTrue(w.isVisible())
        self.assertTrue(self.app.quitOnLastWindowClosed())


if __name__ == "__main__":
    unittest.main(verbosity=1)
