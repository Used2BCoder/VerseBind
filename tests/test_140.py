"""1.4.0 (the owner's list, Nov 27): new binding kinds, Sprint / Click & Hold keys per page, backups and restore,
ckb-next reading, real keys on the Test screen, window pieces.
Run: QT_QPA_PLATFORM=offscreen python3 tests/test_140.py"""
import json
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
TMP = tempfile.mkdtemp()
os.environ["HOME"] = TMP

import versebind_core as core  # noqa: E402

S, _ = core.load_settings("/nonexistent")


def page(bindings=None, keys=None):
    return core.clean_page({"id": "x", "name": "X", "window": "x.exe", "bindings": bindings or {}, "keys": keys or {}},
                           core.page_defaults("sc", S))


class Kinds(unittest.TestCase):
    def setUp(self):
        self.m = core.NagaMapper(S)

    def test_keylock_press_again_and_real_tap(self):
        self.m.set_page(page({"t1": {"do": "keylock", "keys": [17]}}), 0, "t")
        self.assertEqual(self.m.button("t1", 1, 0)[0], ("press", [17]))
        self.m.button("t1", 0, 0.1)
        self.assertEqual(self.m.button("t1", 1, 1)[0], ("release", [17]))
        self.m.button("t1", 0, 1.1)
        self.m.button("t1", 1, 2)
        self.assertEqual(self.m.real_key(17)[0], ("release", [17]))
        self.assertEqual(self.m.klocks, {})

    def test_keylock_let_go_on_page_change(self):
        self.m.set_page(page({"t1": {"do": "keylock", "keys": [17]}}), 0, "t")
        self.m.button("t1", 1, 0)
        out = self.m.set_page(core.page_defaults("desktop", S), 1, "Desktop page")
        self.assertIn(("release", [17]), out)

    def test_keyrepeat(self):
        self.m.set_page(page({"t2": {"do": "keyrepeat", "keys": [33], "rate": 10}}), 0, "t")
        out = self.m.button("t2", 1, 1.0) + self.m.tick(1.15) + self.m.tick(1.25)
        self.assertEqual(out.count(("tap", [33])), 3)
        self.m.button("t2", 0, 1.3)
        self.assertEqual(self.m.tick(1.5), [])

    def test_sequence_with_pauses_and_repress_ignored(self):
        self.m.set_page(page({"t3": {"do": "sequence", "steps": [{"keys": [29, 46], "wait_ms": 300},
                                                                  {"keys": [47], "wait_ms": 0}]}}), 0, "t")
        self.assertEqual(self.m.button("t3", 1, 2.0), [("tap", [29, 46])])
        self.m.button("t3", 0, 2.05)
        self.assertEqual(self.m.button("t3", 1, 2.1), [])      # still typing
        self.assertEqual(self.m.tick(2.2), [])
        self.assertEqual(self.m.tick(2.31), [("tap", [47])])

    def test_taphold(self):
        b = {"do": "taphold", "tap": {"do": "key", "keys": [30]}, "hold": {"do": "key", "keys": [31]}, "hold_ms": 500}
        self.m.set_page(page({"t4": b}), 0, "t")
        self.m.button("t4", 1, 3.0)
        self.assertEqual(self.m.button("t4", 0, 3.2), [("tap", [30])])
        self.m.button("t4", 1, 4.0)
        self.assertEqual(self.m.tick(4.3), [])
        self.assertEqual(self.m.tick(4.51)[0], ("press", [31]))
        self.assertEqual(self.m.button("t4", 0, 5.0), [("release", [31])])

    def test_k100_keys_get_the_new_kinds(self):
        for k in core.NEW_KINDS_140:
            self.assertIn(k, core.btn_kinds("kG3"))
            self.assertIn(k, core.btn_kinds("t1"))

    def test_bad_new_bindings_are_refused(self):
        self.assertIsNone(core.clean_binding("t1", {"do": "keylock", "keys": []}))
        self.assertIsNone(core.clean_binding("t1", {"do": "sequence", "steps": []}))
        self.assertIsNone(core.clean_binding("t1", {"do": "taphold", "tap": {"do": "dpi"}, "hold": {"do": "key",
                                                                                                    "keys": [1]}}))
        b = core.clean_binding("t1", {"do": "sequence", "steps": [{"keys": [30], "wait_ms": 99999}]})
        self.assertEqual(b["steps"][0]["wait_ms"], core.SEQ_MAX_WAIT_MS)

    def test_texts(self):
        self.assertEqual(core.binding_text({"do": "keylock", "keys": [17]}), "W held down until pressed again")
        self.assertIn("0.3 seconds", core.binding_text({"do": "sequence", "steps": [
            {"keys": [29, 46], "wait_ms": 300}, {"keys": [47]}]}))


class HoldKeys(unittest.TestCase):
    def test_old_settings_move_onto_the_pages(self):
        s = json.loads(json.dumps(S))
        s["sprint_keys"] = [42]
        s["click_button"] = core.BTN_RIGHT
        path = os.path.join(TMP, "s.json")
        for p in s["apps"]:
            for b in p["keys"].values():
                b.pop("keys", None)
                b.pop("button", None)
        with open(path, "w") as f:
            json.dump(s, f)
        s2, _ = core.load_settings(path)
        sc = core.game_page(s2)
        self.assertEqual(sc["keys"]["kG3"]["keys"], [42])
        self.assertEqual(sc["keys"]["kNumLk"]["button"], core.BTN_RIGHT)
        self.assertEqual(core.hold_keys(s2), ([42], core.BTN_RIGHT))

    def test_controller_uses_the_page(self):
        ctl = core.Controller(S)
        out = ctl.do_action("sprint", 0, {"keys": [42]})
        self.assertEqual(out[0], ("press", [42]))
        out = ctl.do_action("click_hold", 0, {"button": core.BTN_RIGHT})
        self.assertEqual(out[0], ("press", [core.BTN_RIGHT]))

    def test_mapper_passes_the_binding_to_the_action(self):
        m = core.NagaMapper(S)
        m.set_page(page(keys={"kG3": {"do": "action", "action": "sprint", "keys": [42]}}), 0, "t")
        out = m.button("kG3", 1, 0)
        self.assertEqual(out[0][:2], ("vb", "sprint"))
        self.assertEqual(out[0][2]["keys"], [42])


class Ckb(unittest.TestCase):
    TEXT = open(os.path.join(HERE, "ckb-next-sample.conf")).read()

    def test_bindings(self):
        b = core.ckb_bindings(self.TEXT)
        self.assertEqual(b["Desktop"]["G1"]["name"], "Mute")
        self.assertEqual(b["Desktop"]["G1"]["keys"], "Ctrl + Shift + M")
        self.assertEqual(b["Star Citizen"]["G3"], {"kind": "key", "name": "", "keys": "F13"})
        self.assertNotIn("G2", b["Star Citizen"])

    def test_fingerprint_ignores_profile_switches(self):
        a = "[Devices]\nX\\CurrentMode={1}\nX\\0\\Name=Desktop\nX\\0\\Modified=aa\n[UI]\nw=1\n"
        b = "[Devices]\nX\\CurrentMode={2}\nX\\0\\Name=Desktop\nX\\0\\Modified=bb\n[UI]\nw=2\n"
        c = "[Devices]\nX\\CurrentMode={2}\nX\\0\\Name=Desktops\n"
        self.assertEqual(core.ckb_conf_fingerprint(a), core.ckb_conf_fingerprint(b))
        self.assertNotEqual(core.ckb_conf_fingerprint(a), core.ckb_conf_fingerprint(c))


class Backups(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def test_make_read_and_keep_10(self):
        for i in range(13):
            core.make_backup(S, "auto", "after test %d" % i, when=1e9 + i, folder=self.dir)
            os.utime(os.path.join(self.dir, core.backup_name("auto", 1e9 + i)), (1e9 + i, 1e9 + i))
        core.make_backup(S, "manual", "made by you", when=1e9 - 100, folder=self.dir)
        core.prune_backups(self.dir)
        bs = core.list_backups(self.dir)
        self.assertEqual(sum(b["kind"] == "auto" for b in bs), 10)
        self.assertEqual(sum(b["kind"] == "manual" for b in bs), 1)       # never deleted
        data, err = core.read_backup(bs[0]["path"])
        self.assertIsNone(err)
        self.assertEqual(data["version"], core.VERSION)

    def test_same_second_gets_its_own_file(self):
        a = core.make_backup(S, "manual", "x", when=1e9, folder=self.dir)
        b = core.make_backup(S, "manual", "x", when=1e9, folder=self.dir)
        self.assertNotEqual(a, b)

    def test_not_a_backup(self):
        p = os.path.join(self.dir, "x.vbbackup")
        with open(p, "w") as f:
            f.write("{}")
        self.assertIsNone(core.read_backup(p)[0])

    def test_restore_plan_parts(self):
        old = json.loads(json.dumps(S))
        now = json.loads(json.dumps(S))
        sc = core.game_page(now)
        sc["bindings"]["t5"] = {"do": "sequence", "layer": "normal", "steps": [{"keys": [30], "wait_ms": 0}]}
        sc["keys"]["kG4"] = {"do": "off", "layer": "normal"}
        now["theme"] = "Aurora" if now["theme"] != "Aurora" else "Cosmos"
        data = {"settings": old, "ckb_next_conf": None}
        new, ch, ckb = core.restore_plan(data, now, {"mouse": True})
        self.assertEqual(core.game_page(new)["bindings"]["t5"], core.game_page(old)["bindings"]["t5"])
        self.assertEqual(core.game_page(new)["keys"]["kG4"], {"do": "off", "layer": "normal"})   # keyboard kept
        self.assertEqual(new["theme"], now["theme"])
        self.assertTrue(any("Thumb 5" in c for c in ch))
        new, ch, ckb = core.restore_plan(data, now, {"pages": ["Star Citizen"]})
        self.assertEqual(core.game_page(new)["keys"]["kG4"], core.game_page(old)["keys"]["kG4"])
        new, ch, ckb = core.restore_plan(data, now, {"settings": True})
        self.assertEqual(new["theme"], old["theme"])
        new, ch, ckb = core.restore_plan(data, now, {})
        self.assertEqual(ch, [])


class TestScreenKeys(unittest.TestCase):
    def test_real_key_shown(self):
        ts = core.TestScreen()
        ts.key("K100", 42, 1, 0.0)
        ts.key("K100", 30, 1, 0.01)
        ts.key("K100", 30, 0, 0.1)
        ev = ts.key("K100", 42, 0, 0.12)
        self.assertEqual(ev["sends"], "Shift+A")


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(sys.argv)
        import versebind_window as vw
        cls.vw = vw

    def make(self):
        sys.path.insert(0, HERE)
        import shot140 as sh
        st = json.loads(json.dumps(sh.STATUS, default=str))
        w = self.vw.MainWindow(sh.FakeClient(st), False)
        w.refresh()
        return w, sh

    def test_menu_closes_on_status(self):
        w, _sh = self.make()
        w.go("General")
        self.assertEqual(w.open_group, "Settings")
        w.go("Status")
        self.assertIsNone(w.open_group)
        w.close()

    def test_no_tab_lit_on_another_page(self):
        w, sh = self.make()
        sh.new_page(w.client.st)
        w.refresh()
        w.go("App", "sc")
        w.pages["App"].show_tab("kbd")
        w.go("App", "elite")
        self.assertFalse(any(b.isChecked() for b in w.pages["App"].top_btns.values()))
        w.close()

    def test_desktop_page_never_jumps(self):
        w, _sh = self.make()
        w.go("App", "desktop")
        ap = w.pages["App"]
        ap.show_tab("bind")
        ap.select("t3")
        st = w.client.st
        st["app_page"] = {"id": "desktop", "name": "Desktop"}
        st["naga_live"]["last"] = {"bid": "lb", "name": "Left button", "sends": "left click", "result": "Normal",
                                   "seq": 99, "page": "Desktop"}
        ap.update_from(w.client.status())
        self.assertEqual(ap.sel, "t3")
        w.close()

    def test_help_has_the_new_topics(self):
        names = [n for n, _h in self.vw.help_topics(S)]
        for n in ("Backups", "What a key or button can do", "If something goes wrong", "Log file"):
            self.assertIn(n, names)
        self.assertNotIn("Backing up app settings", names)


if __name__ == "__main__":
    unittest.main()
