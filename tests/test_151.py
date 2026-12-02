"""1.5.1 (the owner's list "1.5.0 Updates and fixes needed", Dec 1). Run: QT_QPA_PLATFORM=offscreen python3 tests/test_151.py"""
import copy
import importlib.util
import os
import re
import sys
import tempfile
import time
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC = os.path.join(ROOT, "src")
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0], "/tmp/shots151test"]
sys.path.insert(0, HERE)
import shot140 as S  # noqa: E402
sys.argv = _ARGV

vw, core, themes, app = S.vw, S.core, S.themes, S.app
FX = themes.FX


def make(theme="Black Hole", fix=None, page="Status"):
    st = copy.deepcopy(S.STATUS)
    st["settings"]["theme"] = theme
    st["game"] = "in background"
    st["mouse"]["message"] = None
    if fix:
        fix(st)
    win = vw.MainWindow(S.FakeClient(st), False)
    win.resize(1000, 930)
    win.show()
    S.settle(win)
    win.go(page)
    S.settle(win)
    return win


def close(win):
    from PySide6.QtCore import QEvent
    win.timer.stop()
    win.fx.overlay.timer.stop()
    win.close()
    win.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def pump(sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def read(name):
    return open(os.path.join(SRC, name), encoding="utf-8").read()


APPS = [{"id": "desktop", "name": "Desktop", "window": ""},
        {"id": "sc", "name": "Star Citizen", "window": "starcitizen.exe"},
        {"id": "elite", "name": "Elite Dangerous", "window": "elitedangerous64.exe"},
        {"id": "ff", "name": "Firefox", "window": "firefox"}]


class Core(unittest.TestCase):
    def test_version(self):
        self.assertTrue(core.VERSION.startswith("1.5"))

    def test_apps_status_order(self):
        # item 7: the app in use first, then most recently used; Desktop is not listed
        rows = core.apps_status(APPS, {"Firefox", "elitedangerous64.exe"}, "elite",
                                {"sc": 100, "ff": 200}, sc_running=True)
        self.assertEqual([r["id"] for r in rows], ["elite", "ff", "sc"])
        self.assertEqual([r["state"] for r in rows], ["in use", "running", "running"])

    def test_apps_status_not_running(self):
        rows = core.apps_status(APPS, set(), "desktop", {}, sc_running=False)
        self.assertEqual([r["id"] for r in rows], ["sc", "elite", "ff"])          # never used: page order
        self.assertTrue(all(r["state"] == "not running" for r in rows))

    def test_engine_integrity_date(self):
        self.assertIn('"at": time.strftime("%Y-%m-%d %H:%M")}', read("versebind_engine.py"))

    def test_kwin_windows_report(self):
        js = read("versebind_focus.js")
        self.assertIn('kind: "windows"', js)
        self.assertIn("reportWindows(w);", js)              # on removal, the removed window is left out


class Window(unittest.TestCase):
    def test_application_lines(self):
        st = {"apps_state": [{"name": "Star Citizen", "state": "in use"}, {"name": "Elite", "state": "running"},
                             {"name": "Firefox", "state": "not running"}]}
        h = vw.apps_state_html(st)
        self.assertEqual(h.count("<br>"), 2)
        self.assertTrue(h.index("Star Citizen") < h.index("Elite") < h.index("Firefox"))
        self.assertIn("running, in use", h)
        st["apps_state"] = [dict(r, state="not running") for r in st["apps_state"]]
        self.assertIn("No active application", vw.apps_state_html(st))
        self.assertIn("Star Citizen", vw.apps_state_html({"game": "focused"}))   # older engine

    def test_status_row_named_application(self):
        win = make()
        self.assertEqual(win.pages["Status"].keys["game"].text(), "Application")
        close(win)

    def test_backup_on_general_only(self):
        win = make(page="General")
        gen = win.pages["General"]
        self.assertTrue(hasattr(gen, "bk_vals") and hasattr(gen, "undo_btn"))
        self.assertFalse(hasattr(win.pages["Apps"], "bk_vals"))
        self.assertIn("2026-11-27 13:58", gen.bk_vals["Newest backup"].text())
        self.assertFalse(hasattr(win.pages["Keyboard (K100)"], "bk_vals"))
        close(win)

    def test_legend_folds(self):
        win = make(page="Keyboard (K100)")
        kp = win.pages["Keyboard (K100)"]
        self.assertFalse(kp.legend_box.isVisible())
        self.assertIn("What the G key outlines mean", kp.legend_btn.text())
        kp.legend_btn.click()
        S.settle(win)
        self.assertTrue(kp.legend_box.isVisible())
        kp.legend_btn.click()
        S.settle(win)
        self.assertFalse(kp.legend_box.isVisible())
        close(win)

    def test_test_screen_layout(self):
        win = make(page="Test screen")
        tp = win.pages["Test screen"]
        keys_page = tp.tab_pages["keys"][0]
        self.assertTrue(keys_page.isAncestorOf(tp.holdbar))
        tp.show_tab("mouse")
        S.settle(win)
        self.assertFalse(tp.holdbar.isVisible())
        from PySide6.QtWidgets import QLabel
        texts = [lb.text() for lb in tp.findChildren(QLabel)]
        self.assertIn("Last key or button pressed (mouse or keyboard)", texts)
        close(win)

    def test_danger_zone_result_hidden(self):
        win = make(page="Mouse (Naga)")
        self.assertFalse(win.pages["Mouse (Naga)"].result.isVisible())
        close(win)

    def test_docs_button_name(self):
        self.assertIn('QPushButton("Open User Documentation folder")', read("versebind_window.py"))
        self.assertNotIn("Open VerseBind user documentation folder", read("versebind_window.py"))

    def test_no_backup_on_all_apps_text(self):
        w = read("versebind_window.py") + read("versebind_core.py")
        self.assertNotIn("All apps \\u203a Backup and restore", w)
        self.assertNotIn("All apps › Backup and restore)", w)


class Themes(unittest.TestCase):
    def test_subnav_boxes(self):
        self.assertTrue(themes.THEMES["KDE native"].get("subnav_plain"))
        self.assertTrue(themes.THEMES["Cosmos"].get("subnav_plain"))
        self.assertIn("Settings", themes.THEMES["Aurora Drift"].get("subnav_tint", {}))
        for name in ("Cosmos", "Planetfall"):
            m = re.search(r"QPushButton\.helpnav:checked \{[^}]*\}", themes.THEMES[name]["qss"])
            self.assertIn("background: transparent", m.group(0), name)

    def test_aurora_group_tint_applied(self):
        win = make("Aurora Drift", page="General")
        f = win.subnav["Settings"][0]
        self.assertEqual(f.property("group"), "Settings")
        self.assertIn('QFrame#subnav[group="Settings"]', win.styleSheet())
        close(win)

    def test_start_effect_on_pick(self):
        win = make("Black Hole", page="Themes")
        win.fx.overlay.mode = None
        win.last["settings"]["theme"] = "Hangar"
        win.client.st["settings"]["theme"] = "Hangar"
        S.settle(win)
        pump(0.4)
        self.assertEqual(win.theme_name, "Hangar")
        self.assertEqual(win.fx.overlay.mode, "doors")
        close(win)

    def test_widget_preview_and_scrollbar(self):
        win = make("Black Hole", page="Themes")
        win.client.st["settings"]["theme"] = "Widget-like"
        S.settle(win)
        pump(0.6)
        self.assertLess(FX.get("widget_chrome", 1.0), 1.0)          # the preview fades the frame on Themes
        sb = win.pages["Status"].scroll_area.verticalScrollBar()
        self.assertIn(sb, win.fx.chrome_widgets())
        win.fx.set_chrome(0.2)
        self.assertAlmostEqual(sb.graphicsEffect().opacity(), 0.2, places=2)
        win.fx.set_chrome(1.0)
        close(win)

    def test_widget_status_goes_clear_without_click(self):
        win = make("Widget-like")
        pump(4.0 + 1.3)
        S.settle(win)
        self.assertTrue(win.fx.clear)
        close(win)


class Install(unittest.TestCase):
    def test_desktop_entry(self):
        t = open(os.path.join(ROOT, "installer_template.py"), encoding="utf-8").read()
        self.assertIn("Comment=Keybinding and anti-AFK platform\n", t)
        self.assertNotIn("Star Citizen key binds", t)
        self.assertIn('QPushButton("Open User Documentation folder")', t)

    def test_docs_subfolders(self):
        t = open(os.path.join(ROOT, "installer_template.py"), encoding="utf-8").read()
        self.assertIn('DOCS_KIND_SUB = {".docx": "docx User Docs", ".md": "md User Docs"}', t)

    def test_narrow_margins(self):
        spec = importlib.util.spec_from_file_location("build_docs", os.path.join(ROOT, "build_docs.py"))
        bd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bd)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.docx")
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("word/document.xml", "<w:document><w:body><w:p/><w:sectPr /></w:body></w:document>")
            bd.narrow_margins(p)
            xml = zipfile.ZipFile(p).read("word/document.xml").decode()
            self.assertIn('w:top="720" w:right="720" w:bottom="720" w:left="720"', xml)
            self.assertEqual(xml.count("<w:sectPr"), 1)

    def test_every_doc_three_ways(self):
        names = os.listdir(os.path.join(ROOT, "docs"))
        stems = {os.path.splitext(n)[0] for n in names if n.endswith((".md", ".docx", ".pdf"))}
        for s in stems:
            for ext in (".md", ".docx", ".pdf"):
                self.assertIn(s + ext, names)
        self.assertTrue(any(s.startswith("START HERE - VerseBind 1.5") for s in stems))


if __name__ == "__main__":
    unittest.main(verbosity=1)
