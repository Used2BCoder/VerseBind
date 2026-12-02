"""Stage 3: render every window page off-screen, in each built theme, against a canned engine status.
Usage: QT_QPA_PLATFORM=offscreen python3 tests/shot3.py OUTDIR"""
import copy
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
os.environ["HOME"] = os.path.join(os.environ.get("TMPDIR", "/tmp"), "vbhome")
os.makedirs(os.environ["HOME"], exist_ok=True)

import versebind_core as core  # noqa: E402
import versebind_window as vw  # noqa: E402
import versebind_themes as themes  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"
os.makedirs(OUT, exist_ok=True)

S, _n = core.load_settings("/nonexistent")       # 1.2.0: with the app pages
STATUS = {
    "version": core.VERSION, "pid": 4242, "uptime_s": 3725, "restarted_after_problem": False,
    "game": "in background", "game_running_since": time.time() - 4523, "now": time.time(),
    "focused_class": "org.kde.konsole", "profile": "Desktop", "profile_wanted": "Desktop", "ckb_running": True,
    "k100": True, "naga": True, "naga_keypad": {"taken_over": True, "note": "taken over (keypad and tilt)"},
    "naga_slot_warning": "", "naga_live": {"scrolling": None, "held": [], "stutters": 0, "clicks": 0},
    "virtual": "ready", "kwin_script": True, "sleep_block": True, "sleep_block_detail": ["screen lock: blocked"],
    "held_click": True, "sprint": False,
    "afk": {"state": "countdown", "next_s": 11.0, "of_s": 30, "first": False, "nudges": 3}, "afk_since_s": 754,
    "lights": {"NumLk": True, "G3": False, "G4": True}, "settings": {k: S[k] for k in core.SETTING_RULES},
    "fkey_warning": "", "test_hold_sc": False, "test_events": [], "events": [], "recent": [
        "13:02:11  Keyboard profile -> Star Citizen (0.41 s)", "13:02:30  Anti-AFK nudge 3 (a circle 20 units across)"],
}


class FakeClient:
    def __init__(self, st):
        self.st = st

    def status(self):
        return copy.deepcopy(self.st)

    def command(self, c, timeout=2):
        return "ok"

    def set(self, k, v):
        self.st["settings"][k] = v
        return "ok"


def variants():
    yield "normal", STATUS
    sc = copy.deepcopy(STATUS)
    sc.update(game="focused", profile="Star Citizen", profile_wanted="Star Citizen", focused_class="starcitizen.exe",
              naga_slot_warning="The Naga is on its green profile, not the VerseBind profile. The keypad and tilt won't "
              "work properly. Press the button under the mouse until its light is red.",
              naga_live={"scrolling": "up", "held": ["up"], "stutters": 2, "clicks": 40})
    sc["afk"] = {"state": "nudging", "nudges": 4}
    yield "ingame", sc
    # 1.1.0: game not running (dimmed Key lights), ckb-next missing a while, a Desktop-profile warning
    ng = copy.deepcopy(STATUS)
    ng.update(game="not running", profile="unknown", ckb_running=False, ckb_missing_s=95,
              fkey_warning="G4 sent its Star Citizen key while you were on the desktop. In ckb-next's Desktop "
              "profile, G4 should be unassigned.")
    yield "nogame", ng


app = QApplication(sys.argv)
app.setStyle("Fusion")
print("fonts:", themes.load_fonts())
for theme in core.THEMES_BUILT:
    for tag, st in variants():
        st = copy.deepcopy(st)
        st["settings"]["theme"] = theme
        win = vw.MainWindow(FakeClient(st), False)
        win.resize(1000, 700)
        win.show()
        for _ in range(3):
            win.refresh()
            app.processEvents()
        pages = vw.PAGES if tag == "normal" else ["Status"]
        for page in pages:
            win.go(page)
            win.resize(1000, 700 if page == "Status" else 900)
            if page == "Help" and tag == "normal":
                win.pages["Help"].show_topic(len(vw.help_topics(st["settings"])) - 1)     # About (1.1.0)
                for _ in range(3):
                    app.processEvents()
                win.grab().save(os.path.join(OUT, "%s-about-Help.png" % theme.replace(" ", "")))
            if page == "Help":
                win.pages["Help"].show_topic(11)           # Terminal commands (11 since 1.2.0)
                win.grab()
                win.pages["Help"].show_topic(5)            # Closing and quitting (Nov 22)
                for _ in range(3):
                    app.processEvents()
                win.grab().save(os.path.join(OUT, "%s-closing-Help.png" % theme.replace(" ", "")))
                win.pages["Help"].show_topic(11)
            for _ in range(3):
                app.processEvents()
            path = os.path.join(OUT, "%s-%s-%s.png" % (theme.replace(" ", ""), tag, page.replace(" ", "")))
            win.grab().save(path)
            print("saved", path)
        win.close()
        win.deleteLater()
        app.processEvents()
