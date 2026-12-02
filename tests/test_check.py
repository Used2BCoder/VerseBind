"""Setup checker tests (R47, R55), with a fake PC: every check, the fixes, the report, login mode
and the guided key test. Run: python3 tests/test_check.py"""
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import versebind_core as core   # noqa: E402
import versebind_check as vc    # noqa: E402

H = vc.HOME
KEYPAD_BITS = list(core.MOUSE["keypad"].values()) + [core.KEY_LEFTCTRL, core.KEY_C, core.KEY_V]


def dev_block(name, vendor, product, event, key=(), rel=()):
    return ('I: Bus=0003 Vendor=%s Product=%s Version=0111\nN: Name="%s"\nH: Handlers=sysrq kbd %s\n'
            'B: KEY=%s\nB: REL=%s\n' % (vendor, product, name, event, " ".join(core.make_bits(key)),
                                         " ".join(core.make_bits(rel))))


DEVICES = "\n".join([
    dev_block("Razer Razer Naga Left-Handed Edition", "1532", "008d", "event4", key=KEYPAD_BITS),
    dev_block("Razer Razer Naga Left-Handed Edition", "1532", "008d", "event3",
              key=[core.BTN_LEFT, core.BTN_RIGHT], rel=[core.REL_X, core.REL_Y, core.REL_WHEEL]),
    dev_block("ckb1: Corsair K100 RGB Optical-Mechanical Gaming Keyboard vKB", "1b1c", "1bc5", "event7",
              key=[30, 31, 183, 184, 185]),
])

SHORTCUTS_OK = ("[services][net.local.vbstop.desktop]\n_launch=Ctrl+Shift+Esc\n"
                "[kwin]\nWalk Through Activities=Meta+Alt+A,Meta+Tab,Walk through activities\n")
CKB_CONF = ("[Profiles]\n{a}\\Modes\\{d}\\Name=Desktop\n{a}\\Modes\\{s}\\Name=Star Citizen\n")
ACTIVITIES = "[activities]\n1111=Main\n2222=Gaming\n"
STATUS = {"version": "0.12.0", "kwin_script": True, "virtual": "ready", "naga": True,
          "naga_keypad": {"taken_over": True, "note": ""}, "naga_slot_warning": "",
          "settings": {"naga_profile_colour": "Red", "mouse_integrity_check": True}, "profile": "Desktop",
          "test_events": [],
          # 1.2.0: the mouse over USB
          "mouse": {"state": "connected", "active": 2, "vb_profile": 2, "firmware": "1.0",
                    "integrity": {"state": "ok", "text": "VerseBind profile matches", "at": "15:02"}}}
HIDRAW_UEVENT = "DRIVER=razermouse\nHID_ID=0003:00001532:0000008D\nHID_NAME=Razer Razer Naga Left Handed Edition\n"
KCMINPUT = ("[Libinput][5426][141][Razer Razer Naga Left Handed Edition]\nPointerAcceleration=0.000\n"
            "PointerAccelerationProfile=1\nScrollFactor=5\n")


class FakePC(vc.Probe):
    def __init__(self, **kw):
        self.files = {
            "/proc/bus/input/devices": DEVICES,
            os.path.join(H, ".config", "kglobalshortcutsrc"): SHORTCUTS_OK,
            os.path.join(vc.APPS, "net.local.vbstop.desktop"): "[Desktop Entry]\nExec=%s\n" % vc.ESTOP,
            os.path.join(H, ".config", "ckb-next", "ckb-next.conf"): CKB_CONF,
            os.path.join(H, ".config", "kactivitymanagerdrc"): ACTIVITIES,
            "/etc/group": "input:x:104:player\n",
            "/etc/os-release": 'NAME="Bazzite"\nVERSION="45.20261117.1 (Kinoite)"\n',
            "/sys/class/hidraw/hidraw2/device/uevent": HIDRAW_UEVENT,
            os.path.join(H, ".config", "kcminputrc"): KCMINPUT,
        }
        self.present = {os.path.join(vc.APPS, "versebind.desktop"), vc.ICON,
                        os.path.join(H, ".local", "bin", "versebind"), vc.INSTALLER}
        self.missing_modules = set()
        self.groups = {"player", "wheel", "input"}
        self.running = {"ckb-next", "ckb-next-daemon"}
        self.systemctl = {"ckb-next-daemon": "active", "input-remapper": "inactive"}
        self.user_units = {}
        self.status = dict(STATUS)
        self.unreadable = set()
        self.autostart = [os.path.join(H, ".config", "autostart", "ckb-next.autostart.desktop")]
        self.rule = True
        self.commands = []
        self.ran = []
        for k, v in kw.items():
            setattr(self, k, v)

    def run(self, cmd, timeout=10):
        self.ran.append(cmd)
        if cmd[0] == "pgrep":
            name = cmd[-1]
            return (0, "123") if any(name == r or (cmd[1] == "-f" and name in r) for r in self.running) else (1, "")
        if cmd[:2] == ["systemctl", "--user"]:
            if cmd[2] == "is-enabled":
                return 0, self.user_units.get(cmd[3], "enabled")
            if cmd[2] == "is-active":
                return 0, "inactive"
            return 0, ""
        if cmd[0] == "systemctl":
            return 0, self.systemctl.get(cmd[2], "inactive")
        if cmd[0] == "kreadconfig6":
            group, key = cmd[cmd.index("--group") + 1], cmd[cmd.index("--key") + 1]
            if group == "General" and key == "rules":
                return 0, "r1" if self.rule else ""
            if group == "r1" and key == "wmclass":
                return 0, "versebind"
            return 1, ""
        if cmd[0] == "gdbus":
            return 0, "(uint32 77,)"
        return 0, ""

    def read(self, path):
        return self.files.get(path)

    def exists(self, path):
        return path in self.present or path in self.files or path.endswith((".py", ".sh", ".js")) \
            or path.startswith("/tmp/ckbpipe")

    def glob(self, pattern):
        if "hidraw" in pattern:
            return sorted(f for f in self.files if f.startswith("/sys/class/hidraw/"))
        if "autostart" in pattern:
            return self.autostart
        if pattern.endswith("*.ttf"):
            return ["f%d.ttf" % i for i in range(37)]
        return []

    def access(self, path, mode):
        return path not in self.unreadable

    def which(self, cmd):
        return "/usr/bin/" + cmd

    def can_import(self, mod):
        return (False, "ModuleNotFoundError: No module named '%s'" % mod) if mod in self.missing_modules \
            else (True, "")

    def user(self):
        return "player"

    def process_groups(self):
        return self.groups

    def engine_status(self, timeout=2.0):
        return self.status

    def engine_command(self, cmd, timeout=3.0):
        self.commands.append(cmd)
        return "ok" if self.status else None


def results_of(pc):
    return {c.id: (s, d) for c, s, d in vc.run_checks(pc)}


class QuickCheck(unittest.TestCase):
    def test_a_good_pc_passes(self):
        r = results_of(FakePC())
        fails = {k: v for k, v in r.items() if v[0] == vc.FAIL}
        self.assertEqual(fails, {})
        self.assertEqual(r["lights"][0], vc.EYE)
        self.assertEqual(r["ckb_auto"][0], vc.EYE)

    def test_pyside6_missing(self):
        """The November 17 case: the window's toolkit gone; fix = rpm-ostree, restart needed."""
        r = vc.run_checks(FakePC(missing_modules={"PySide6"}))
        c, s, d = [x for x in r if x[0].id == "pyside6"][0]
        self.assertEqual(s, vc.FAIL)
        self.assertIn("PySide6", d)
        self.assertEqual(c.step, "3")
        self.assertEqual(c.fix["cmds"], [["rpm-ostree", "install", "--idempotent", "python3-pyside6"]])
        self.assertTrue(c.fix["reboot"])

    def test_wrong_profile_name(self):
        r = results_of(FakePC(files={**FakePC().files, os.path.join(H, ".config", "ckb-next", "ckb-next.conf"):
                                     "x\\Name=Desktop\ny\\Name=Star citizen\n"}))
        self.assertEqual(r["profiles"][0], vc.FAIL)
        self.assertIn('"Star Citizen"', r["profiles"][1])

    def test_f13_shortcut(self):
        pc = FakePC()
        pc.files[os.path.join(H, ".config", "kglobalshortcutsrc")] = SHORTCUTS_OK + \
            "[org.kde.systemsettings]\nLaunch Tools=Tools,Tools,Open System Settings\n"
        r = results_of(pc)
        self.assertEqual(r["fkeys"][0], vc.FAIL)
        self.assertIn("Tools", r["fkeys"][1])

    def test_input_group(self):
        r = results_of(FakePC(groups={"player"}, files={**FakePC().files, "/etc/group": "input:x:104:\n"}))
        self.assertEqual(r["input_group"], (vc.FAIL, "player is not in the input group"))
        r = results_of(FakePC(groups={"player"}))           # in /etc/group, not yet restarted
        self.assertEqual(r["input_group"][0], vc.FAIL)
        self.assertIn("restart", r["input_group"][1])

    def test_input_remapper_on(self):
        r = results_of(FakePC(systemctl={"ckb-next-daemon": "active", "input-remapper": "enabled"}))
        self.assertEqual(r["remapper"][0], vc.FAIL)

    def test_systemd_error_text_is_tidied(self):
        pc = FakePC(systemctl={"ckb-next-daemon": "Failed to connect to bus:\nHost is down"}, running={"ckb-next"})
        r = results_of(pc)
        self.assertEqual(r["ckb_daemon"], (vc.FAIL, "ckb-next-daemon is unknown"))

    def test_engine_not_running_skips_its_checks(self):
        r = results_of(FakePC(status=None))
        self.assertEqual(r["engine"][0], vc.FAIL)
        for cid in ("kwin", "virtual", "takeover", "naga_profile"):
            self.assertEqual(r[cid][0], vc.SKIP)

    def test_naga_profile_warning_and_unplugged(self):
        st = dict(STATUS, mouse=dict(STATUS["mouse"], active=1))        # 1.2.0: read from the mouse
        self.assertEqual(results_of(FakePC(status=st))["naga_profile"][0], vc.FAIL)
        r = results_of(FakePC(files={**FakePC().files, "/proc/bus/input/devices": DEVICES.split("\n\n")[-1]}))
        self.assertEqual(r["naga"][0], vc.FAIL)
        self.assertEqual(r["naga_parts"][0], vc.SKIP)

    def test_no_gaming_activity_and_no_estop(self):
        pc = FakePC()
        pc.files[os.path.join(H, ".config", "kactivitymanagerdrc")] = "[activities]\n1=Main\n"
        pc.files[os.path.join(H, ".config", "kglobalshortcutsrc")] = ""
        r = results_of(pc)
        self.assertEqual(r["activities"][0], vc.FAIL)
        self.assertEqual(r["estop"][0], vc.FAIL)

    def test_services_and_parts(self):
        r = results_of(FakePC(user_units={vc.CHECK_UNIT: "disabled"}, present=set()))
        self.assertEqual(r["services"][0], vc.FAIL)
        self.assertIn("versebind-check", r["services"][1])
        self.assertEqual(r["parts"][0], vc.FAIL)

    def test_a_broken_check_doesnt_stop_the_rest(self):
        class Bad(FakePC):
            def which(self, cmd):
                raise RuntimeError("boom")
        r = results_of(Bad())
        self.assertEqual(r["ckb_installed"][0], vc.FAIL)
        self.assertIn("boom", r["ckb_installed"][1])
        self.assertEqual(r["profiles"][0], vc.PASS)

    def test_every_check_explains_itself(self):
        ids = set()
        for c in vc.CHECKS:
            self.assertNotIn(c.id, ids)
            ids.add(c.id)
            self.assertTrue(c.title and c.step and c.why and c.how, c.id)
            if c.fix:
                self.assertIn("does", c.fix)
                self.assertIn("reboot", c.fix)
                self.assertTrue(c.fix.get("cmds") or c.fix.get("write") or c.fix.get("engine_cmd"), c.id)


class Report(unittest.TestCase):
    def test_report_has_steps_and_fixes(self):
        pc = FakePC(missing_modules={"PySide6"}, systemctl={"ckb-next-daemon": "active",
                                                            "input-remapper": "active"})
        text = vc.report_text(vc.run_checks(pc), "quick", pc)
        self.assertIn("Problem 1 of 2: Python part PySide6", text)
        self.assertIn("(guide step 3)", text)
        self.assertIn("How to fix it (step 4 of the VerseBind rebuild guide)", text)
        self.assertIn("45.20261117.1", text)
        self.assertIn("help", text)

    def test_saved_and_bazzite_update_noticed(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.multiple(vc, STATE=d, REPORT=os.path.join(d, "r.txt"),
                                     REPORTS=os.path.join(d, "rs"), STATE_FILE=os.path.join(d, "s.json"),
                                     LOG_FILE=os.path.join(d, "log")):
                pc = FakePC()
                vc.finish(vc.run_checks(pc), "login", pc)
                pc.files["/etc/os-release"] = 'VERSION="45.20261201.0 (Kinoite)"\n'
                text, path = vc.finish(vc.run_checks(pc), "login", pc)
                self.assertIn("updated since the last check; it was 45.20261117.1", text)
                self.assertTrue(os.path.exists(path))
                self.assertIn("Bazzite updated", open(os.path.join(d, "log")).read())
                for _ in range(25):
                    vc.save_report("x")
                self.assertLessEqual(len(os.listdir(os.path.join(d, "rs"))), vc.KEEP_REPORTS)

    def test_gdbus_reply(self):
        self.assertEqual(vc.parse_gdbus_string("('{\"a\": \"it\\'s\"}',)"), '{"a": "it\'s"}')
        self.assertIsNone(vc.parse_gdbus_string("Error: GDBus.Error:..."))
        self.assertEqual(vc.gvariant_string("it's"), "'it\\'s'")


class LoginAndFix(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.p = mock.patch.multiple(vc, STATE=d, REPORT=os.path.join(d, "r.txt"), REPORTS=os.path.join(d, "rs"),
                                     STATE_FILE=os.path.join(d, "s.json"), LOG_FILE=os.path.join(d, "log"))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_login_quiet_when_all_pass(self):
        pc = FakePC()
        with mock.patch.object(vc, "wait_for_click") as w:
            self.assertEqual(vc.cmd_login(pc), 0)
        w.assert_not_called()
        self.assertFalse([c for c in pc.ran if c[0] == "gdbus"])

    def test_login_notifies_critical_and_waits_for_the_click(self):
        pc = FakePC(missing_modules={"PySide6"})
        with mock.patch.object(vc, "wait_for_click") as w:
            self.assertEqual(vc.cmd_login(pc), 1)
        w.assert_called_once_with(77)
        call = [c for c in pc.ran if c[0] == "gdbus"][0]
        self.assertIn("<byte 2>", call[-2])                       # critical: shows over the game
        self.assertIn("PySide6", call[13])
        self.assertIn("1 setup problem", call[12])
        self.assertIn("Show me how to fix it", call[14])

    def test_fix_asks_first_and_does_nothing_without_yes(self):
        pc = FakePC(systemctl={"ckb-next-daemon": "active", "input-remapper": "enabled"})
        with mock.patch.object(vc, "ask_yes", return_value=False), \
                mock.patch.object(vc.subprocess, "call") as call, \
                mock.patch("builtins.input", return_value=""), mock.patch("sys.stdout", new=io.StringIO()) as out:
            vc.cmd_fix(pc)
        call.assert_not_called()
        self.assertIn("I can do this for you", out.getvalue())
        self.assertIn("Skipped", out.getvalue())

    def test_fix_runs_the_fix_when_you_say_yes(self):
        pc = FakePC(systemctl={"ckb-next-daemon": "active", "input-remapper": "enabled"})
        with mock.patch.object(vc, "ask_yes", side_effect=[True, False]), \
                mock.patch.object(vc.subprocess, "call", return_value=0) as call, \
                mock.patch("builtins.input", return_value=""), mock.patch("sys.stdout", new=io.StringIO()):
            vc.cmd_fix(pc)
        call.assert_called_once_with(["sudo", "systemctl", "disable", "--now", "input-remapper"])

    def test_engine_command_fix(self):
        st = dict(STATUS, kwin_script=False)
        pc = FakePC(status=st)
        c = [x for x in vc.CHECKS if x.id == "kwin"][0]
        with mock.patch("sys.stdout", new=io.StringIO()):
            self.assertTrue(vc.do_fix(c, pc))
        self.assertIn("reload-focus", pc.commands)


class SlowMousePC(FakePC):
    """1.3.0: the engine answers but is still talking to the Naga for the first few status reads (Nov 26)."""

    def __init__(self, settle_after=3, **kw):
        super().__init__(**kw)
        self.reads = 0
        self.settle_after = settle_after

    def engine_status(self, timeout=2.0):
        self.reads += 1
        st = dict(self.status)
        if self.reads <= self.settle_after:
            st["mouse"] = {"state": "starting", "active": None, "vb_profile": 2,
                           "integrity": {"state": "not checked"}}
        return st


class BootCheck130(unittest.TestCase):
    """1.3.0 (Nov 26): the login check ran one second before the mouse finished connecting."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.p = mock.patch.multiple(vc, STATE=d, REPORT=os.path.join(d, "r.txt"), REPORTS=os.path.join(d, "rs"),
                                     STATE_FILE=os.path.join(d, "s.json"), LOG_FILE=os.path.join(d, "log"))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_mouse_settled(self):
        self.assertFalse(vc.mouse_settled(dict(STATUS, mouse={"state": "starting"})))
        self.assertFalse(vc.mouse_settled(dict(STATUS, mouse={"state": "connected", "active": None})))
        self.assertFalse(vc.mouse_settled(dict(STATUS, mouse={"state": "connected", "active": 2,
                                                                "integrity": {"state": "not checked"}})))
        self.assertTrue(vc.mouse_settled(STATUS))
        self.assertTrue(vc.mouse_settled(dict(STATUS, mouse={"state": "no access"})))
        self.assertTrue(vc.mouse_settled(dict(STATUS, naga=False)))

    def test_login_waits_for_the_mouse_and_stays_quiet(self):
        pc = SlowMousePC(settle_after=3)
        slept = []
        with mock.patch.object(vc, "wait_for_click") as w:
            self.assertEqual(vc.cmd_login(pc, sleep=slept.append), 0)
        w.assert_not_called()
        self.assertFalse([c for c in pc.ran if c[0] == "gdbus"])
        self.assertNotIn(vc.RETRY_S, slept)                     # no second try needed

    def test_login_tries_again_before_a_notice(self):
        pc = SlowMousePC(settle_after=10 ** 6)                  # still "starting" after the 20 s wait
        slept = []
        with mock.patch.object(vc, "wait_for_click"), \
                mock.patch.object(vc, "wait_ready", side_effect=lambda probe, sleep: probe.engine_status()):
            self.assertEqual(vc.cmd_login(pc, sleep=slept.append), 1)
        self.assertIn(vc.RETRY_S, slept)

    def test_notice_says_what_is_wrong(self):
        pc = FakePC(status=dict(STATUS, mouse={"state": "no access", "text": "permission denied",
                                               "vb_profile": 2}))
        title, body = vc.failure_text(vc.run_checks(pc))
        self.assertIn("1 setup problem", title)
        self.assertTrue(body.startswith("Naga mouse: VerseBind can't talk to the mouse over USB"), body)
        self.assertNotIn("Naga is on its VerseBind profile", body)

    def test_starting_is_worded_as_still_connecting(self):
        pc = FakePC(status=dict(STATUS, mouse={"state": "starting", "vb_profile": 2}))
        r = results_of(pc)
        self.assertEqual(r["naga_profile"][1], "VerseBind was still connecting to the mouse over USB")


class FakeTerm:
    def __init__(self, keys=None):
        self.keys = list(keys or [])

    def flush(self):
        pass

    def key(self, timeout):
        return self.keys.pop(0) if self.keys else ""


class FakeEngine:
    """Hands out one queued event per key prompt."""

    def __init__(self, events):
        self.queue = list(events)

    def mark(self):
        pass

    def new_events(self):
        if not self.queue:
            return []
        e = self.queue.pop(0)
        return [e] if e else []


def ev(tile, sends, device="K100"):
    return {"device": device, "tile": tile, "sends": sends, "seq": 1}


class GuidedTest(unittest.TestCase):
    def run_round(self, table, events, keys=None):
        out = []
        with mock.patch("sys.stdout", new=io.StringIO()), mock.patch.object(vc.time, "sleep"), \
                mock.patch.object(vc, "wait_enter"):
            with mock.patch.object(vc, "wait_nothing", side_effect=lambda e, t, d, tile, seconds=5:
                                   e.new_events()):
                vc.key_round(FakeEngine(events), FakeTerm(keys), table, "Star Citizen", out)
        return out

    def test_star_citizen_keys(self):
        events = [ev("NumLk", "F15"), ev("G3", "F13"), ev("G4", "F14"), ev("G1", "Ctrl+Shift+M"),
                  ev("F10", "Left Alt+N"), None, ev("G5", "F17"), ev("Windows", "Meta"), ev("G6", "Meta+Alt+A")]
        out = self.run_round(vc.K100_SC, events)
        states = {t.split()[1]: (s, d) for s, t, d in out}
        for k in ("NumLk", "G3", "G4", "G1", "G2", "G5", "G6"):
            self.assertEqual(states[k][0], vc.PASS, k)
        self.assertEqual(states["F10"][0], vc.FAIL)
        self.assertIn("Right Alt", states["F10"][1])
        self.assertEqual(states["Windows"][0], vc.FAIL)          # should be off in the game profile

    def test_desktop_key_sending_f13_fails(self):
        out = self.run_round([("G3", None, "")], [ev("G3", "F13")])
        self.assertEqual(out[0][0], vc.FAIL)
        self.assertIn("F13", out[0][2])

    def test_wrong_key_and_skip(self):
        with mock.patch.object(vc.time, "time", side_effect=[0, 0, 0, 100, 0, 0]):
            out = self.run_round([("G1", "Ctrl+Shift+M", "")], [ev("G6", "Meta+Alt+A")])
        self.assertEqual(out[0][0], vc.FAIL)
        self.assertIn("nothing arrived from G1 (got: G6)", out[0][2])
        out = self.run_round([("G1", "Ctrl+Shift+M", "")], [], keys=["\r"])
        self.assertEqual(out[0][0], vc.SKIP)


class Installer(unittest.TestCase):
    def test_installer_sets_up_the_login_check(self):
        tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "installer_template.py")).read()
        self.assertIn("versebind_check.py --login", tpl)
        self.assertIn("ENGINE_UNIT, WINDOW_UNIT, CHECK_UNIT])", tpl)
        self.assertIn("WantedBy=graphical-session.target", tpl.split("CHECK_SERVICE")[1])

    def test_checker_needs_no_pyside6(self):
        src = open(vc.__file__).read() + open(core.__file__).read()
        self.assertNotIn("import PySide6", src.replace('"import %s" % mod', ""))
        self.assertNotIn("from PySide6", src)


class MouseChecks(unittest.TestCase):
    """1.2.0: the Naga's settings channel, KDE's acceleration, the profile and the integrity check."""

    def results(self, pc):
        return {c.id: (st, d) for c, st, d in vc.run_checks(pc, pc.status, True)}

    def test_acceleration_on_is_information_only(self):
        # 1.5.0 (Nov 29): acceleration is his to set; the check reports it and passes
        pc = FakePC()
        pc.files[os.path.join(H, ".config", "kcminputrc")] = "[Mouse]\nX=1\n"
        st, d = self.results(pc)["kde_mouse"]
        self.assertEqual(st, vc.PASS)
        self.assertIn("acceleration ON", d)

    def test_acceleration_off_passes(self):
        st, d = self.results(FakePC())["kde_mouse"]
        self.assertEqual(st, vc.PASS)
        self.assertIn("scroll 5", d)

    def test_no_hidraw_access(self):
        pc = FakePC(unreadable={"/dev/hidraw2"})
        st, d = self.results(pc)["naga_access"]
        self.assertEqual(st, vc.FAIL)
        self.assertIn("/dev/hidraw2", d)

    def test_wrong_profile_and_failed_integrity(self):
        pc = FakePC()
        pc.status = dict(STATUS, mouse={"state": "connected", "active": 3, "vb_profile": 2,
                                        "integrity": {"state": "failed", "text": "the layout didn't stick"}})
        r = self.results(pc)
        self.assertEqual(r["naga_profile"][0], vc.FAIL)
        self.assertIn("green", r["naga_profile"][1])
        self.assertEqual(r["naga_integrity"][0], vc.FAIL)

    def test_openrgb_running(self):
        pc = FakePC(running={"ckb-next", "ckb-next-daemon", "openrgb"})
        self.assertEqual(self.results(pc)["openrgb"][0], vc.FAIL)



if __name__ == "__main__":
    unittest.main(verbosity=1)
