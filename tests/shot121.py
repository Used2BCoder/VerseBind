"""1.3.0: render the changed pages off-screen (before/after mockups and the 1.3.0 check).
Usage: QT_QPA_PLATFORM=offscreen python3 tests/shot121.py OUTDIR [theme] [shot ...]"""
import copy
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
os.environ["HOME"] = os.path.join(os.environ.get("TMPDIR", "/tmp"), "vbhome121")
os.makedirs(os.environ["HOME"], exist_ok=True)

import versebind_core as core  # noqa: E402
import versebind_window as vw  # noqa: E402
import versebind_themes as themes  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots121"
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



def shoot(theme, name, fn, size=(1000, 1000), status=None):
    st = copy.deepcopy(STATUS)
    if status:
        status(st)
    st["settings"]["theme"] = theme
    win = vw.MainWindow(FakeClient(st), False)
    win.resize(*size)
    win.show()
    settle(win)
    fn(win)
    win.resize(*size)
    settle(win)
    win.grab().save(os.path.join(OUT, "%s-%s.png" % (theme.replace(" ", ""), name)))
    win.close()
    win.deleteLater()
    app.processEvents()


def app_tab(tab, sel=None, ksel=None):
    def f(win):
        win.go("App", "sc")
        settle(win)
        if sel:
            win.pages["App"].select(sel)
        if ksel:
            win.pages["App"].kselect(ksel)
        win.pages["App"].show_tab(tab)
    return f


def new_page(st):
    pg = core.blank_page("Elite Dangerous", "elitedangerous64.exe", "elite")
    for b in pg["bindings"].values():
        b["unset"] = True
    st["settings"]["apps"] = list(st["settings"]["apps"]) + [pg]


SHOTS = {
    "status": (lambda w: w.go("Status"), (1000, 930), None),
    "apps": (lambda w: w.go("Apps"), (1000, 760), None),
    "app-bind": (app_tab("bind", "t9"), (1000, 860), None),
    "app-bind-new": (lambda w: (w.go("App", "elite"), settle(w), w.pages["App"].select("t3"),
                                w.pages["App"].show_tab("bind")), (1000, 860), new_page),
    "app-dpi": (app_tab("dpi"), (1000, 760), None),
    "help-kbd": (lambda w: w.go("Help", vw.help_index("Keyboard and ckb-next")), (1000, 1000), None),
    "app-kbd-g2": (app_tab("kbd", ksel="G2"), (1000, 1000), None),
    "app-kbd-g3": (app_tab("kbd", ksel="G3"), (1000, 1000), None),
    "app-kbd-g1": (app_tab("kbd", ksel="G1"), (1000, 1000), None),
    "general": (lambda w: w.go("General"), (1000, 1000), None),
    "keyboard": (lambda w: w.go("Keyboard (K100)"), (1000, 900), None),
    "mouse": (lambda w: w.go("Mouse (Naga)"), (1000, 1000), None),
    "test-kbd": (lambda w: w.go("Test screen", "keys"), (1000, 1000), None),
    "test-mouse": (lambda w: w.go("Test screen", "mouse"), (1000, 1250), None),
    "help-terminal": (lambda w: (w.go("Help", vw.help_index("Terminal commands")), settle(w), [b.verticalScrollBar().setValue(
        b.verticalScrollBar().maximum()) for b in w.pages["Help"].findChildren(vw.HelpBrowser)]), (1000, 1000), None),
    "app-open": (lambda w: (w.go("App", "elite"), settle(w), w.pages["App"].show_tab(None)), (1000, 760), new_page),
    "app-rules": (app_tab("rules"), (1000, 760), None),
    "nav-gen": (lambda w: w.go("General"), (1000, 760), None),
}
want = ONLY[1:] if ONLY and ONLY[0] in core.THEMES_BUILT or (ONLY and ONLY[0] == "-") else ONLY
themes_ = [ONLY[0]] if ONLY and ONLY[0] in core.THEMES_BUILT else ["Black Hole"]
for theme in themes_:
    for name in (want or SHOTS):
        fn, size, stf = SHOTS[name]
        shoot(theme, name, fn, size, stf)
        print(theme, name, flush=True)
