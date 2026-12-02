"""Stage 3 live check: the real engine on a private D-Bus (fake devices, no KWin), driven the way the
window drives it, then the real window against it, shot to PNG.
Run: dbus-run-session -- python3.12 tests/live3.py OUTDIR"""
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src")
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/live3"
os.makedirs(OUT, exist_ok=True)
home = tempfile.mkdtemp(prefix="vbhome-")
env = dict(os.environ, HOME=home, XDG_RUNTIME_DIR=tempfile.mkdtemp(), VERSEBIND_TEST_AS_ROOT="1",
           VERSEBIND_FAKE_UINPUT=os.path.join(home, "uinput.txt"), VERSEBIND_FAKE_GRAB=os.path.join(home, "grab.txt"),
           VERSEBIND_INPUT_DEVICES=os.path.join(home, "devices"))
open(env["VERSEBIND_INPUT_DEVICES"], "w").close()
eng = subprocess.Popen([sys.executable, os.path.join(SRC, "versebind_engine.py")], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
import dbus  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append((ok, name))
    print("%s  %s %s" % ("PASS" if ok else "FAIL", name, detail))


bus = dbus.SessionBus()
for _ in range(40):
    try:
        o = bus.get_object("org.versebind.Engine", "/Engine", introspect=False)
        st = json.loads(str(o.GetStatus(dbus_interface="org.versebind.Engine")))
        break
    except dbus.DBusException:
        time.sleep(0.25)
else:
    print(eng.stdout.read() if eng.poll() is not None else "engine not answering")
    sys.exit(1)


def cmd(c):
    return str(o.Command(c, dbus_interface="org.versebind.Engine"))


def status():
    return json.loads(str(o.GetStatus(dbus_interface="org.versebind.Engine")))


check("engine answers, version 0.4 or later", tuple(int(x) for x in st["version"].split()[0].split(".")) >= (0, 4), st["version"])
check("status carries the Stage 3 settings", "g_keys" in st["settings"] and
      st["settings"]["naga_profile_colour"] == "Red" and st["settings"]["theme"] == "Cosmos")
check("set g_keys", cmd('set g_keys {"G2": "Quantum drive"}') == "ok" and
      status()["settings"]["g_keys"]["G2"] == "Quantum drive")
check("set colour", cmd('set naga_profile_colour "Purple"') == "ok")
check("bad colour refused", cmd('set naga_profile_colour "Orange"').startswith("error"))
check("scroll button 10 refused", cmd("set scroll_buttons [10, 12]").startswith("error"))
check("cut theme refused", cmd('set theme "Holo Star Map"').startswith("error"))
n = len(status()["events"])
cmd("antiafk on")
time.sleep(0.3)
st = status()
check("anti-AFK on: no pop-up", len(st["events"]) == n and st["afk"]["state"] != "off")
check("away clock source present", st["afk_since_s"] is not None and "now" in st)
saved = json.load(open(os.path.join(home, ".config", "versebind", "settings.json")))
check("settings saved to disk", saved["g_keys"]["G2"] == "Quantum drive" and saved["naga_profile_colour"] == "Purple")

# the real window against the real engine
os.environ.update(HOME=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, SRC)
import versebind_window as vw  # noqa: E402
import versebind_themes as themes  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
app = QApplication(sys.argv)
app.setStyle("Fusion")
themes.load_fonts()
win = vw.MainWindow(vw.EngineClient(), False)
win.resize(1000, 720)
win.show()
for _ in range(5):
    win.refresh()
    app.processEvents()
check("window opens in Cosmos (saved default)", win.theme_name == "Cosmos")
check("animation running while the game isn't focused", win.anim.isActive())
win.grab().save(os.path.join(OUT, "live-Cosmos-Status.png"))
win.go("Keys and buttons")
app.processEvents()
tbl = win.pages["Keys and buttons"].table
cells = [tbl.item(r, 1).text() for r in range(tbl.rowCount())]
check("Keys page shows the G2 text", "Quantum drive" in cells)
win.go("Help")
hp = win.pages["Help"]
hp.show_topic(11)  # Terminal commands (11 since 1.2.0)
app.processEvents()
check("Terminal commands has copy marks", hp.text.toHtml().count("copy:") >= 19)
from PySide6.QtCore import QUrl
hp.on_link(QUrl("copy:versebind%20log%20200"))
check("copy mark puts the command on the clipboard", QApplication.clipboard().text() == "versebind log 200",
      QApplication.clipboard().text())
win.go("Status")
app.processEvents()
sp = win.pages["Status"]
h0 = sp.g4.height()
cmd("antiafk off")
for _ in range(3):
    win.refresh()
    app.processEvents()
h1 = sp.g4.height()
cmd("antiafk on")
for _ in range(3):
    win.refresh()
    app.processEvents()
check("anti-AFK card keeps its height on/off", sp.g4.height() == h1 == h0, "%s %s %s" % (h0, h1, sp.g4.height()))
check("Right now: no Naga/K100 rows in Cosmos", not sp.vals["naga"].isVisible() and not sp.vals["k100"].isVisible())
check("K100 shown red when not found", win.pages["Status"].gadgets.k100_val.text() == "Not found")
win.go("Settings")
app.processEvents()
win.pages["Settings"].pick_theme("KDE native")
for _ in range(4):
    win.refresh()
    app.processEvents()
check("theme switch saved and applied", status()["settings"]["theme"] == "KDE native" and win.theme_name == "KDE native")
check("no animation in KDE native", not win.anim.isActive())
check("gadgets hidden in KDE native", not win.pages["Status"].gadgets.isVisible())
check("Right now keeps Naga/K100 rows in KDE native", win.pages["Status"].vals["naga"].isVisible())
win.grab().save(os.path.join(OUT, "live-KDE-Status.png"))
cmd('set theme "Cosmos"')
for _ in range(4):
    win.refresh()
    app.processEvents()
check("theme changed from outside the window follows", win.theme_name == "Cosmos")
cmd("antiafk off")
cmd("quit")
time.sleep(1.0)
log = open(os.path.join(home, ".local", "state", "versebind", "versebind.log")).read()
check("log: no Python errors", "Traceback" not in log and "Internal error" not in log)
print("\n%d of %d passed" % (sum(1 for r in results if r[0]), len(results)))
sys.exit(0 if all(r[0] for r in results) else 1)
