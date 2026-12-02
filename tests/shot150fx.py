"""1.5.0: render the theme effects off-screen, frame by frame, to look at them.
Usage: QT_QPA_PLATFORM=offscreen python3 tests/shot150fx.py OUTDIR [effect ...]
Effects: gaming planetfall supernova kde scifi hangar cosmos blackhole widget"""
import copy
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots150fx"
ONLY = sys.argv[2:]
sys.argv = ["shot140", OUT]
sys.path.insert(0, HERE)
import shot140 as S  # noqa: E402

vw, core, themes, app = S.vw, S.core, S.themes, S.app
fx = vw.fx
FX = themes.FX
os.makedirs(OUT, exist_ok=True)


def make(theme, size=(1000, 930), st_fix=None, page="Status"):
    st = copy.deepcopy(S.STATUS)
    st["settings"]["theme"] = theme
    st["game"] = "in background"                    # effects run only while the game isn't focused
    st["mouse"]["message"] = None
    if st_fix:
        st_fix(st)
    win = vw.MainWindow(S.FakeClient(st), False)
    win.resize(*size)
    win.show()
    S.settle(win)
    win.go(page)
    S.settle(win)
    return win


def pump(sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def save(win, name):
    win.grab().save(os.path.join(OUT, name + ".png"))
    print("saved", name)


def close(win):
    win.timer.stop()
    win.fx.overlay.timer.stop()
    win.close()
    win.deleteLater()
    from PySide6.QtCore import QEvent
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()
    FX["shocks"].clear()
    FX["star_t0"] = None


def gaming():
    win = make("Gaming")
    save(win, "gaming-sc")
    st = win.client.st
    st["profile"] = "Desktop"
    st["app_page"] = {"id": "desktop", "name": "Desktop"}
    S.settle(win)
    pump(1.2)
    S.settle(win)
    save(win, "gaming-desktop")
    close(win)


def planetfall():
    for mins in (5, 30, 60, 100, 118, 150):
        def fix(st, m=mins):
            st["game_running_since"] = st["now"] - m * 60
        win = make("Planetfall", st_fix=fix)
        pump(0.3)
        win.update()
        pump(0.2)
        save(win, "planetfall-%03dmin" % mins)
        close(win)
    p = themes.THEMES["Planetfall"]["paint"]
    win = make("Planetfall", st_fix=lambda st: st.__setitem__("game_running_since", st["now"] - 60 * 60))
    p.ufo_next = 0
    pump(4.0)
    win.update()
    pump(0.1)
    save(win, "planetfall-ufo")
    close(win)
    win = make("Planetfall", st_fix=lambda st: st.__setitem__("game_running_since", st["now"] - 150 * 60))
    p.star_next = 0
    p.star = None
    pump(0.45)
    win.update()
    pump(0.05)
    save(win, "planetfall-star")
    close(win)


def supernova():
    win = make("Supernova", size=(1000, 1000), page="General")
    for size, wait in (("small", 0.4), ("medium", 0.6), ("large", 0.9), ("big", 0.5)):
        FX["shocks"].clear()
        win.fx.shock(size)
        pump(wait)
        win.update()
        pump(0.05)
        save(win, "supernova-%s" % size)
    close(win)


def kde():
    path = themes.KDEGLOBALS
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for name, text in (("light-default", ""),
                       ("dark-blue", "[General]\nAccentColor=61,174,233\n[Colors:Window]\nBackgroundNormal=32,35,38\n"),
                       ("dark-pink", "[General]\nAccentColor=233,58,154\n[Colors:Window]\nBackgroundNormal=32,35,38\n"),
                       ("light-orange", "[General]\nAccentColor=233,100,58\n[Colors:Window]\nBackgroundNormal=239,240,241\n")):
        with open(path, "w") as f:
            f.write(text)
        os.utime(path, (time.time() + len(name), time.time() + len(name)))
        win = make("KDE native")
        save(win, "kde-%s" % name)
        win.go("General")
        S.settle(win)
        save(win, "kde-%s-general" % name)
        close(win)
    os.remove(path)


def scifi():
    win = make("Sci-fi cockpit")
    win.hide()
    app.processEvents()
    win.show()
    for at in (0.3, 0.9, 1.6, 2.4):
        pump(at - (time.monotonic() - win.fx.overlay.t0))
        save(win, "scifi-boot-%.1f" % at)
    pump(0.5)
    st = win.client.st
    st["naga"] = False
    st["ckb_running"] = False
    S.settle(win)
    save(win, "scifi-lost")
    close(win)


def hangar():
    def afk(st):
        st["afk"] = {"state": "countdown", "next_s": 12}
        st["afk_since_s"] = 40
    win = make("Hangar", st_fix=afk)
    win.hide()
    app.processEvents()
    win.show()
    for at in (0.1, 0.6, 1.0):
        pump(at - (time.monotonic() - win.fx.overlay.t0))
        save(win, "hangar-doors-%.1f" % at)
    pump(1.0)
    S.settle(win)
    save(win, "hangar-beacon")
    win.fx.estop_effect(lambda: None)
    pump(0.1)
    save(win, "hangar-estop")
    close(win)


def cosmos():
    import versebind_themes as th
    real = th.CosmosSky.day_minute
    for hh in (7, 12, 17, 22):
        th.CosmosSky.day_minute = staticmethod(lambda h=hh: h * 60 + 30)
        win = make("Cosmos")
        save(win, "cosmos-%02d30" % hh)
        if hh == 22:
            FX["star_t0"] = time.monotonic()
            pump(0.5)
            win.update()
            pump(0.05)
            save(win, "cosmos-star")
        close(win)
    th.CosmosSky.day_minute = real


def blackhole():
    def afk(st):
        st["afk"] = {"state": "countdown", "next_s": 12}
    win = make("Black Hole", st_fix=afk)
    pump(1.5)
    win.update()
    pump(0.05)
    save(win, "blackhole-afk")
    win.fx.quit_effect(lambda: print("quit called"))
    for at in (0.6, 1.3, 1.85):
        pump(at - (time.monotonic() - win.fx.overlay.t0))
        save(win, "blackhole-quit-%.2f" % at)
    pump(1.0)
    win.hide()
    app.processEvents()
    win.bring_up()
    for at in (0.3, 0.8):
        pump(at - (time.monotonic() - win.fx.overlay.t0))
        save(win, "blackhole-back-%.1f" % at)
    close(win)


def widget():
    win = make("Widget-like")
    save(win, "widget-status")
    win.fx.clear_timer.stop()
    win.fx.go_clear()
    pump(0.9)
    save(win, "widget-clear")
    print("mask", win.mask().boundingRect(), "rects", len(win.mask().rects()) if hasattr(win.mask(), "rects") else "")
    win.fx.widget_wake()
    pump(0.9)
    save(win, "widget-back")
    win.go("General")
    S.settle(win)
    save(win, "widget-general")
    close(win)


ALL = ["gaming", "planetfall", "supernova", "kde", "scifi", "hangar", "cosmos", "blackhole", "widget"]
for n in ONLY or ALL:
    globals()[n]()
print("done")
