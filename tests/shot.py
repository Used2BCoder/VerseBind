"""Renders every page of the window off-screen to PNGs, against the real engine with fakes
(dark KDE palette forced, as the author's desktop uses).
Run:  QT_QPA_PLATFORM=offscreen dbus-run-session -- python3.12 tests/shot.py [outdir]
"""
import json, os, struct, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "shots")
os.makedirs(OUT, exist_ok=True)
T = tempfile.mkdtemp(); notes = os.path.join(T, "n")
DEV = os.path.join(T, "dev"); os.makedirs(DEV)
fds = {}
for ev in ("event12", "event3", "event4"):
    os.mkfifo(os.path.join(DEV, ev)); fds[ev] = os.open(os.path.join(DEV, ev), os.O_RDWR | os.O_NONBLOCK)
open(os.path.join(T, "devices"), "w").write(
    'I: Bus=0003 Vendor=1532 Product=008d Version=0111\nN: Name="Razer Naga"\nH: Handlers=kbd event4\n\n'
    'I: Bus=0003 Vendor=1532 Product=008d Version=0111\nN: Name="Razer Naga"\nH: Handlers=mouse2 event3\n\n'
    'I: Bus=0003 Vendor=1b1c Product=1b7d Version=0001\nN: Name="ckb1: CORSAIR K100 vKB"\nH: Handlers=kbd event12\n')
fk = subprocess.Popen([sys.executable, os.path.join(ROOT, "tests", "fakes.py"), notes])
time.sleep(1)
env = dict(os.environ, HOME=T, XDG_RUNTIME_DIR=T, VERSEBIND_TEST_AS_ROOT="1", VERSEBIND_DEV_DIR=DEV,
           VERSEBIND_FAKE_UINPUT=os.path.join(T, "u"), VERSEBIND_INPUT_DEVICES=os.path.join(T, "devices"))
eng = subprocess.Popen([sys.executable, os.path.join(ROOT, "src", "versebind_engine.py")], env=env,
                       stderr=subprocess.DEVNULL)
time.sleep(2)
import dbus
bus = dbus.SessionBus()
ctl = bus.get_object("test.Fakes", "/Control", introspect=False)
ctl.Focus("activated", json.dumps({"resourceClass": "starcitizen.exe", "pid": 9, "id": "g"}), dbus_interface="test.Control")
time.sleep(0.5)


def key(code, v):
    os.write(fds["event12"], struct.pack("llHHi", 0, 0, 1, code, v) + struct.pack("llHHi", 0, 0, 0, 0, 0))


key(184, 1); key(184, 0)            # G4: anti-AFK on
key(185, 1); key(185, 0)            # NumLk: Click & Hold on
time.sleep(0.5)

import versebind_window as vw
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from PySide6.QtGui import QPalette, QColor
app = QApplication([]); app.setDesktopFileName("versebind")
dark = QPalette()
for r, c in ((QPalette.Window, "#202326"), (QPalette.WindowText, "#fcfcfc"), (QPalette.Base, "#141618"),
             (QPalette.Text, "#fcfcfc"), (QPalette.Button, "#292c30"), (QPalette.ButtonText, "#fcfcfc")):
    dark.setColor(r, QColor(c))
app.setPalette(dark)
vw.use_own_colours(app)
w = vw.MainWindow(vw.EngineClient(), False); w.show()
steps = []


def snap(name, page=None, big=False, topic=None):
    def do():
        if page:
            w.go(page)
        if big:
            w.resize(960, 760)
        if topic is not None:
            w.pages["Help"].show_topic(topic)
        w.refresh()
        app.processEvents()
        w.grab().save(os.path.join(OUT, name))
        print("saved", name, w.width(), "x", w.height(), flush=True)
    steps.append(do)


snap("1_status_fitted.png")
snap("2_status_full.png", big=True)
snap("3_settings.png", "Settings")
snap("4_keys.png", "Keys and buttons")
snap("5_test.png", "Test screen")


def press_tests():
    for code in (29, 42, 50):
        key(code, 1)
    for code in (50, 42, 29):
        key(code, 0)
    os.write(fds["event4"], struct.pack("llHHi", 0, 0, 1, 13, 1) + struct.pack("llHHi", 0, 0, 0, 0, 0))
    os.write(fds["event4"], struct.pack("llHHi", 0, 0, 1, 13, 0) + struct.pack("llHHi", 0, 0, 0, 0, 0))
    time.sleep(0.03)
    os.write(fds["event4"], struct.pack("llHHi", 0, 0, 1, 13, 1) + struct.pack("llHHi", 0, 0, 0, 0, 0))
    os.write(fds["event4"], struct.pack("llHHi", 0, 0, 1, 13, 0) + struct.pack("llHHi", 0, 0, 0, 0, 0))


steps.append(press_tests)
steps.append(lambda: time.sleep(0.6))
snap("6_test_after_presses.png", "Test screen")
steps.append(lambda: (w.pages["Test screen"].hold.setChecked(True), w.pages["Test screen"].set_hold(True)))
snap("6b_test_held.png", "Test screen")
snap("7_help_antiafk.png", "Help", topic=2)
snap("8_help_commands.png", "Help", topic=6, big=True)
snap("8b_help_about.png", "Help", topic=8)
snap("9_activity_log.png", "Activity log")
steps.append(lambda: w.client.set("scroll_buttons", [8, 10]))
snap("11_keys_scroll_8_10.png", "Keys and buttons", big=True)
snap("12_settings_scroll_8_10.png", "Settings", big=True)
snap("13_help_keys_8_10.png", "Help", topic=1)
steps.append(lambda: w.client.set("scroll_buttons", [9, 12]))


def dialogs():
    for what, cur, name in (("sprint", [103, 54], "14_dialog_sprint.png"), ("click", 272, "15_dialog_click.png"),
                            ("scroll", [9, 12], "16_dialog_scroll.png")):
        d = vw.KeysDialog(w, what, cur)
        d.show()
        app.processEvents()
        d.adjustSize()
        app.processEvents()
        d.grab().save(os.path.join(OUT, name))
        d.close()


steps.append(dialogs)
snap("10_status_back.png", "Status")


def run_steps(i=[0]):
    if i[0] < len(steps):
        steps[i[0]]()
        i[0] += 1
        QTimer.singleShot(900, run_steps)
    else:
        app.quit()


QTimer.singleShot(1500, run_steps)
app.exec()
eng.terminate(); fk.kill()
