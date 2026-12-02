"""1.5.0 (the owner's list of Nov 29 and the theme effects). Run: QT_QPA_PLATFORM=offscreen python3 tests/test_150.py"""
import copy
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_ARGV = sys.argv[:]
sys.argv = [sys.argv[0], "/tmp/shots150test"]
sys.path.insert(0, HERE)
import shot140 as S  # noqa: E402
sys.argv = _ARGV

vw, core, themes, app = S.vw, S.core, S.themes, S.app
fx = vw.fx
FX = themes.FX
SRC = os.path.join(HERE, "..", "src")


def make(theme, fix=None, page="Status"):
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
    FX["shocks"].clear()


def pump(sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


class ListItems(unittest.TestCase):
    def test_version(self):
        self.assertTrue(core.VERSION.startswith("1.5"))

    def test_ten_themes(self):
        self.assertIn("Widget-like", core.THEMES)
        self.assertIn("Widget-like", themes.THEMES)
        self.assertEqual(len(core.THEMES), 10)

    def test_dpi_message(self):
        self.assertEqual(core.dpi_toast_text(1600, 3, 5), "MOUSE DPI 1600")

    def test_star_citizen_always_allows_antiafk(self):
        s = copy.deepcopy(S.STATUS["settings"])
        sc = next(p for p in s["apps"] if p["id"] == "sc")
        sc = dict(sc, antiafk=False)
        out = core.clean_page(sc, sc)
        self.assertTrue(out["antiafk"])

    def test_afk_not_allowed_page(self):
        s = {"apps": [{"id": "elite", "antiafk": False}, {"id": "x", "antiafk": True}]}
        self.assertIsNotNone(core.afk_not_allowed_page(s, "elite"))
        self.assertIsNone(core.afk_not_allowed_page(s, "x"))
        self.assertIsNone(core.afk_not_allowed_page(s, "sc"))
        self.assertIsNone(core.afk_not_allowed_page(s, "desktop"))

    def test_ckb_lighting(self):
        text = ("[Devices]\nA\\0\\Name=Desktop\nA\\0\\Lighting\\Keys\\a=\"#ffffff\"\nA\\0\\Lighting\\Keys\\b=\"#ffffff\"\n"
                "A\\1\\Name=Star Citizen\nA\\1\\Lighting\\Keys\\a=\"#55aaff\"\n"
                "A\\1\\Lighting\\Animations\\x\\Name=Pipe\n")
        li = core.ckb_lighting(text)
        self.assertEqual(li["Desktop"], {"effect": "Static", "colour": "#ffffff"})
        self.assertEqual(li["Star Citizen"]["colour"], "#55aaff")
        self.assertEqual(li["Star Citizen"]["effect"], "Static")

    def test_theme_effects_setting(self):
        self.assertTrue(core.DEFAULT_SETTINGS["theme_effects"])
        ok, v, _m = core.check_setting("theme_effects", False)
        self.assertTrue(ok)
        self.assertFalse(v)


class Effects(unittest.TestCase):
    def test_change_size(self):
        a = {"afk_move": 20, "tall_settings": True, "apps": [{"id": "a"}], "theme": "Cosmos"}
        self.assertIsNone(fx.change_size(a, dict(a)))
        self.assertEqual(fx.change_size(a, dict(a, tall_settings=False)), "small")
        self.assertEqual(fx.change_size(a, dict(a, afk_move=21)), "medium")
        self.assertEqual(fx.change_size(a, dict(a, apps=[{"id": "a"}, {"id": "b"}])), "large")
        self.assertEqual(fx.change_size(a, dict(a, apps=[{"id": "a", "x": 1}])), "small")
        self.assertIsNone(fx.change_size(a, dict(a, theme="Hangar")))

    def test_kde_scheme(self):
        self.assertEqual(themes.kde_scheme_from_text(""), (False, None))
        dark, acc = themes.kde_scheme_from_text(
            "[General]\nAccentColor=233,58,154\n[Colors:Window]\nBackgroundNormal=32,35,38\n")
        self.assertTrue(dark)
        self.assertEqual(acc, "#e93a9a")
        dark, acc = themes.kde_scheme_from_text("[Colors:Selection]\nBackgroundNormal=61,174,233\n"
                                                "[Colors:Window]\nBackgroundNormal=239,240,241\n")
        self.assertFalse(dark)
        self.assertEqual(acc, "#3daee9")

    def test_kde_variant(self):
        self.assertIs(themes.kde_variant(False, None), themes.KDE_NATIVE)
        d = themes.kde_variant(True, "#e93a9a")
        self.assertFalse(d["light"])
        self.assertIn("#e93a9a", d["qss"])
        self.assertIn("QDialog { background: #202326; }", d["qss"])
        self.assertNotIn("#f2c4c9", d["qss"].lower())
        self.assertEqual(d["palette"]["window"], "#202326")
        lt = themes.kde_variant(False, "#e9643a")
        self.assertTrue(lt["light"])
        self.assertNotEqual(lt["c"]["accent"], "#e9643a")       # too pale for text on light: darker

    def test_kde_follows_only_with_effects_on(self):
        FX["kde_follow"] = False
        try:
            self.assertIs(themes.get("KDE native"), themes.KDE_NATIVE)
        finally:
            FX["kde_follow"] = True

    def test_planetfall_day(self):
        p = themes.PlanetfallSky()
        FX["effects"] = True
        for mins, day in ((0, True), (60, True), (119, True), (121, False), (239, False), (241, True)):
            FX["session_s"] = mins * 60
            self.assertEqual(p.day()[0] >= 0, day, mins)
        FX["session_s"] = 60 * 60
        self.assertAlmostEqual(p.day()[1], 1.0, places=3)        # noon

    def test_black_hole_spins_faster_with_afk(self):
        b = themes.BlackHoleSky()
        FX["on"] = True
        FX["afk"] = False
        b.spin(0.0)
        d0 = b.spin(1.0)[0]
        b2 = themes.BlackHoleSky()
        FX["afk"] = True
        b2.spin(0.0)
        for i in range(1, 31):
            b2.spin(i * 0.1)
        a1 = b2.disk_deg
        b2.spin(3.1)
        self.assertGreater(b2.boost, 0.9)
        turn_fast = (a1 - b2.disk_deg) % 360
        self.assertGreater(turn_fast, 2.5 * ((360 - d0) % 360 if d0 > 180 else 360 / 14) * 0.1)
        FX["afk"] = False

    def test_cosmos_sky(self):
        self.assertTrue(themes.CosmosSky.sky_at(12 * 60)[0])
        self.assertFalse(themes.CosmosSky.sky_at(23 * 60)[0])
        self.assertAlmostEqual(themes.CosmosSky.sky_at(12 * 60)[2], 1.0)

    def test_supernova_shock_and_expiry(self):
        win = make("Supernova")
        win.fx.shock("small")
        self.assertEqual(len(FX["shocks"]), 1)
        win.fx.shock("big")
        self.assertEqual(len(FX["shocks"]), 3)
        FX["shocks"][0]["t0"] -= 10
        themes.SupernovaSky.live_shocks()
        self.assertEqual(len(FX["shocks"]), 2)
        close(win)

    def test_supernova_settings_change_makes_a_wave(self):
        win = make("Supernova")
        FX["shocks"].clear()
        win.client.st["settings"]["afk_move"] = 33
        S.settle(win, 1)
        self.assertTrue(FX["shocks"])
        self.assertEqual(FX["shocks"][-1]["r"], fx.SHOCK_SIZES["medium"][0])
        close(win)

    def test_no_waves_while_the_game_is_focused(self):
        win = make("Supernova")
        FX["shocks"].clear()
        win.client.st["game"] = "focused"
        S.settle(win, 1)
        win.client.st["settings"]["afk_move"] = 34
        S.settle(win, 1)
        self.assertFalse(FX["shocks"])
        self.assertFalse(FX["on"])
        close(win)

    def test_effects_off_switch(self):
        win = make("Supernova")
        FX["shocks"].clear()
        win.client.st["settings"]["theme_effects"] = False
        S.settle(win, 1)
        win.client.st["settings"]["afk_move"] = 35
        S.settle(win, 1)
        self.assertFalse(FX["shocks"])
        self.assertFalse(FX["effects"])
        close(win)
        FX["effects"] = True

    def test_cosmos_backup_star(self):
        win = make("Cosmos")
        FX["star_t0"] = None
        win.client.st["events"] = [{"seq": 99, "text": "Backup saved (after a settings change)", "time": "x"}]
        S.settle(win, 1)
        self.assertIsNotNone(FX["star_t0"])
        close(win)

    def test_gaming_glow_colours(self):
        st = copy.deepcopy(S.STATUS)
        k, n = vw.gaming_glow_colours(st)
        sc = next(p for p in st["settings"]["apps"] if p["id"] == "sc")
        self.assertEqual(n, vw.QColor(sc["light"]["logo"]["colour"]).name())
        win = make("Gaming")
        self.assertTrue(win.fx.overlay.isVisible())
        self.assertEqual(win.fx.overlay.glow_to, vw.gaming_glow_colours(win.last))
        close(win)

    def test_overlay_hidden_when_nothing_to_draw(self):
        win = make("Cosmos")
        self.assertFalse(win.fx.overlay.isVisible())
        close(win)

    def test_scifi_signal_lost(self):
        win = make("Sci-fi cockpit")
        pump(3.0)
        self.assertIsNone(win.fx.overlay.mode)                  # the boot-up has finished
        win.client.st["naga"] = False
        win.client.st["ckb_running"] = False
        S.settle(win, 1)
        texts = [t for _r, t, _c in win.fx.overlay.lost]
        self.assertIn("SIGNAL LOST · NAGA NOT FOUND", texts)
        self.assertIn("NO SIGNAL FROM ckb-next", texts)
        win.client.st["naga"] = True
        win.client.st["ckb_running"] = True
        S.settle(win, 1)
        self.assertEqual(win.fx.overlay.lost, [])
        close(win)

    def test_boot_on_show_not_on_page_change(self):
        win = make("Sci-fi cockpit")
        pump(3.0)
        win.go("General")
        self.assertIsNone(win.fx.overlay.mode)
        win.hide()
        app.processEvents()
        win.show()
        app.processEvents()
        self.assertEqual(win.fx.overlay.mode, "boot")
        close(win)

    def test_hangar_doors_beacon_estop(self):
        def afk(st):
            st["afk"] = {"state": "countdown", "next_s": 10}
        win = make("Hangar", afk)
        win.hide()
        app.processEvents()
        win.show()
        app.processEvents()
        self.assertEqual(win.fx.overlay.mode, "doors")
        pump(2.0)
        self.assertIsNone(win.fx.overlay.mode)
        self.assertIsNotNone(win.fx.overlay.beacon)
        done = []
        win.fx.estop_effect(lambda: done.append(1))
        self.assertFalse(done)
        pump(fx.ESTOP_FLASH_S + 0.4)
        self.assertEqual(done, [1])
        close(win)

    def test_estop_other_theme_is_instant(self):
        win = make("Cosmos")
        done = []
        win.fx.estop_effect(lambda: done.append(1))
        self.assertEqual(done, [1])
        close(win)

    def test_black_hole_quit_and_back(self):
        win = make("Black Hole")
        done = []
        win.fx.quit_effect(lambda: done.append(1))
        self.assertEqual(win.fx.overlay.mode, "bh_in")
        self.assertFalse(done)
        pump(fx.BH_IN_S + 1.0)
        self.assertEqual(done, [1])
        win.hide()
        app.processEvents()
        win.bring_up()
        app.processEvents()
        self.assertEqual(win.fx.overlay.mode, "bh_out")
        pump(fx.BH_OUT_S + 0.4)
        self.assertIsNone(win.fx.overlay.mode)
        win.hide()                                  # hidden to the tray: no effect then
        app.processEvents()
        self.assertIsNone(win.fx.overlay.mode)
        close(win)

    def test_other_theme_quits_at_once(self):
        win = make("Hangar")
        pump(2.0)
        done = []
        win.fx.quit_effect(lambda: done.append(1))
        self.assertEqual(done, [1])
        close(win)

    def test_widget_clear_and_back(self):
        win = make("Widget-like")
        self.assertIsNotNone(FX["widget_page"])
        self.assertTrue(win.fx.clear_timer.isActive())
        win.fx.clear_timer.stop()
        win.fx.go_clear()
        pump(fx.WIDGET_FADE_S + 0.3)
        self.assertTrue(win.fx.clear)
        self.assertLess(FX["widget_chrome"], 0.01)
        self.assertIsNotNone(win.titlebar.graphicsEffect())
        win.fx.widget_wake()
        pump(fx.WIDGET_FADE_S + 0.3)
        self.assertFalse(win.fx.clear)
        self.assertGreater(FX["widget_chrome"], 0.99)
        self.assertIsNone(win.titlebar.graphicsEffect())
        win.go("General")                                  # other pages: normal look, no timer
        self.assertIsNone(FX["widget_page"])
        self.assertFalse(win.fx.clear_timer.isActive())
        close(win)

    def test_widget_click_restarts_the_timer(self):
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        win = make("Widget-like")
        win.fx.clear_timer.start(50)
        QTest.mouseClick(win.pages["Status"].g4, vw.Qt.LeftButton, pos=QPoint(10, 10))
        self.assertGreater(win.fx.clear_timer.remainingTime(), 1000)
        close(win)

    def test_estop_script_tells_the_window(self):
        with open(os.path.join(SRC, "versebind_estop.sh")) as f:
            text = f.read()
        self.assertIn("pkill -USR1 -f versebind_window.py", text)
        self.assertLess(text.index("stop versebind-engine.service"), text.index("USR1"))

    def test_theme_effects_box_on_themes_page(self):
        win = make("Cosmos", page="Themes")
        cb = win.pages["Themes"].opt.get("theme_effects")
        self.assertIsNotNone(cb)
        self.assertTrue(cb.isChecked())
        close(win)


if __name__ == "__main__":
    unittest.main()
