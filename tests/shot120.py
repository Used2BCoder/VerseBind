"""1.2.0 (Mouse control update): render the new and changed pages off-screen in every theme.
Usage: QT_QPA_PLATFORM=offscreen python3 tests/shot120.py OUTDIR [theme ...]"""
import copy
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
os.environ["HOME"] = os.path.join(os.environ.get("TMPDIR", "/tmp"), "vbhome120")
os.makedirs(os.environ["HOME"], exist_ok=True)

import versebind_core as core  # noqa: E402
import versebind_window as vw  # noqa: E402
import versebind_themes as themes  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots120"
ONLY = sys.argv[2:]
os.makedirs(OUT, exist_ok=True)
S, _ = core.load_settings("/nonexistent")
STATUS = {
    "version": core.VERSION, "pid": 4242, "uptime_s": 3725, "restarted_after_problem": False,
    "game": "focused", "game_running_since": time.time() - 4523, "now": time.time(),
    "focused_class": "starcitizen.exe", "profile": "Star Citizen", "profile_wanted": "Star Citizen",
    "ckb_running": True, "k100": True, "naga": True,
    "naga_keypad": {"taken_over": True, "note": "taken over (keypad and tilt)"}, "naga_slot_warning": "",
    "naga_live": {"scrolling": "up", "held": ["up"], "stutters": 0, "clicks": 40,
                  "last": {"bid": "t9", "name": "Thumb 9", "sends": "F21", "result": "Scroll up while held (9 a second)",
                           "seq": 3, "page": "Star Citizen"}},
    "naga_pointer": False, "app_page": {"id": "sc", "name": "Star Citizen"},
    "mouse": {"state": "connected", "text": "", "firmware": "1.0", "profiles": [1, 2, 3, 4, 5],
              "names": {"1": None, "2": "VerseBind", "3": "Windows", "4": "Star Citizen", "5": None}, "active": 2,
              "integrity": {"state": "ok", "text": "VerseBind profile matches", "at": "15:02"},
              "live": {"dpi": 800, "stage": 2, "stages": [400, 800, 1600, 3200, 6400], "polling": 1000,
                       "light": {"logo": {"effect": "static", "colour": "#4d9bff"},
                                 "scroll": {"effect": "static", "colour": "#4d9bff"},
                                 "side": {"effect": "static", "colour": "#4d9bff"}}, "page": "Star Citizen"},
              "stored_stage": 2, "message": {"seq": 1, "text": "The mouse was on its \"Windows\" profile. VerseBind "
                                             "switched it back to the VerseBind profile."},
              "result": None, "detail": {"summary": {"2": {"stage": 2, "stages": [400, 800, 1600, 3200, 6400],
                                                           "polling": 1000}}, "layout_ok": True, "at": "15:02:10"},
              "vb_profile": 2, "colours": core.MOUSE["profile_colours"], "busy": [], "selftest": False},
    "virtual": "ready", "kwin_script": True, "sleep_block": False, "sleep_block_detail": [],
    "held_click": False, "sprint": False, "afk": {"state": "off"}, "afk_since_s": None,
    "lights": {"NumLk": False, "G3": False, "G4": False}, "settings": {k: S[k] for k in core.SETTING_RULES},
    "fkey_warning": "", "test_hold_sc": False, "test_events": [], "events": [], "recent": ["13:02:11  App page -> Star Citizen"],
}


class FakeClient:
    def __init__(self, st):
        self.st = st

    def status(self):
        return copy.deepcopy(self.st)

    def command(self, c, timeout=2):
        return "ok"

    def set(self, k, v):
        ok, v2, msg = core.check_setting(k, v)
        if not ok:
            return "error: " + msg
        self.st["settings"][k] = v2
        return "ok"


app = QApplication(sys.argv)
app.setStyle("Fusion")
themes.load_fonts()


def settle(win, n=4):
    for _ in range(n):
        win.refresh()
        app.processEvents()


for theme in (ONLY or core.THEMES_BUILT):
    st = copy.deepcopy(STATUS)
    st["settings"]["theme"] = theme
    win = vw.MainWindow(FakeClient(st), False)
    win.resize(1000, 760)
    win.show()
    settle(win)
    t = theme.replace(" ", "")
    t0 = time.time()
    win.go("Status")
    settle(win)
    win.grab().save(os.path.join(OUT, "%s-status.png" % t))
    shots = [("general", "General", None), ("keyboard", "Keyboard (K100)", None), ("mouse", "Mouse (Naga)", None),
             ("apps", "Apps", None), ("app-sc", "App", "sc"), ("app-desktop", "App", "desktop"),
             ("themes", "Themes", None), ("keys", "Keys and buttons", None), ("test-mouse", "Test screen", "mouse"),
             ("help-mouse", "Help", 6), ("help-winname", "Help", 8)]
    for name, page, arg in shots:
        win.go(page, arg)
        win.resize(1000, 1000)
        settle(win)
        win.grab().save(os.path.join(OUT, "%s-%s.png" % (t, name)))
    win.go("App", "sc")
    for tab in ("dpi", "light", "rules"):
        win.pages["App"].show_tab(tab)
        settle(win)
        win.grab().save(os.path.join(OUT, "%s-app-sc-%s.png" % (t, tab)))
    win.pages["App"].show_tab("bind")
    win.sub_clicked("Apps", None)            # open the Apps list in the left column
    win.go("App", "sc")
    settle(win)
    win.grab().save(os.path.join(OUT, "%s-nav-apps-open.png" % t))
    print(theme, "%.1f s" % (time.time() - t0), flush=True)
    win.close()
    win.deleteLater()
    app.processEvents()
