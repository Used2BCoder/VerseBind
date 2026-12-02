"""Acceptance checks 1a-1, 1b-1 and 2-1 (Sim).
1a-1: focus rules R5, R6, R51 and profile timing R32/R43.
1b-1: toggle and anti-AFK rules R5-R8, R11, R12, R16-R19, R37 (plus R18 game closed, R25, R27 test screen).
2-1:  Naga keypad and tilt rules R14, R15, R34, R35, R36 (stuttering button 12 included), and the hardware
      tables R53, R54 (a made-up second keyboard and mouse work with only a new table).
"""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import versebind_core as c

GAME = {"resourceClass": "starcitizen.exe", "caption": "Star Citizen", "pid": 4242, "id": "{g}"}
LAUNCHER = {"resourceClass": "rsi launcher.exe", "caption": "RSI Launcher", "pid": 4000, "id": "{l}"}
KONSOLE = {"resourceClass": "org.kde.konsole", "caption": "~", "pid": 100, "id": "{k}"}
DESKTOP = {"resourceClass": "plasmashell", "caption": "Desktop", "pid": 50, "desktopWindow": True, "id": "{d}"}
POPUP = {"resourceClass": "org.kde.plasmashell", "caption": "Activity switcher", "pid": 50, "id": "{p}"}
NOID = {"resourceClass": "", "caption": "", "pid": None, "id": "{x}"}


def rep(kind, w, load=1, seq=1):
    return {"load": load, "seq": seq, "kind": kind, "w": w if w is not None else {"none": True}}


class Focus(unittest.TestCase):
    def setUp(self):
        self.f = c.FocusTracker("starcitizen.exe")

    def test_unknown_at_start_counts_as_not_focused(self):          # R51
        self.assertFalse(self.f.game_focused())
        self.assertEqual(c.wanted_profile(self.f), c.PROFILE_DESKTOP)

    def test_startup_with_game_in_front(self):                       # R44 startup query
        self.f.on_report(rep("startup-plasma6", GAME))
        self.assertTrue(self.f.game_focused())
        self.assertEqual(c.wanted_profile(self.f), c.PROFILE_SC)

    def test_alt_tab_out_and_back(self):                             # R5, R6
        self.f.on_report(rep("startup-plasma6", KONSOLE))
        for w, exp in ((GAME, True), (LAUNCHER, False), (GAME, True), (KONSOLE, False), (GAME, True)):
            self.f.on_report(rep("activated", w))
            self.assertEqual(self.f.game_focused(), exp, w["resourceClass"])

    def test_launcher_never_counts(self):                            # R5
        self.f.on_report(rep("startup-plasma6", LAUNCHER))
        self.assertFalse(self.f.game_focused())

    def test_class_match_is_exact_not_caption(self):
        self.f.on_report(rep("startup-plasma6", {"resourceClass": "firefox", "caption": "starcitizen.exe wiki"}))
        self.assertFalse(self.f.game_focused())
        self.f.on_report(rep("activated", {"resourceClass": "StarCitizen.exe", "pid": 1}))
        self.assertTrue(self.f.game_focused())                       # case-insensitive

    def test_plasma_popup_during_activity_switch_is_ignored(self):
        self.f.on_report(rep("startup-plasma6", GAME))
        self.f.on_report(rep("activated", POPUP))
        self.assertTrue(self.f.game_focused())

    def test_desktop_means_not_the_game(self):                       # Test 5 redo
        self.f.on_report(rep("startup-plasma6", GAME))
        self.f.on_report(rep("activated", DESKTOP))
        self.assertFalse(self.f.game_focused())

    def test_activity_switch_report(self):
        self.f.on_report(rep("startup-plasma6", KONSOLE))
        self.f.on_report(rep("activity", GAME))
        self.assertTrue(self.f.game_focused())
        self.f.on_report(rep("activity", None))
        self.assertFalse(self.f.game_focused())

    def test_nothing_focused(self):
        self.f.on_report(rep("startup-plasma6", GAME))
        self.f.on_report(rep("activated", None))
        self.assertFalse(self.f.game_focused())

    def test_window_without_identity_ignored(self):
        self.f.on_report(rep("startup-plasma6", GAME))
        self.f.on_report(rep("activated", NOID))
        self.assertTrue(self.f.game_focused())

    def test_game_window_closed(self):
        self.f.on_report(rep("startup-plasma6", GAME))
        self.f.on_report(rep("removed", LAUNCHER))
        self.assertTrue(self.f.game_focused())
        self.f.on_report(rep("removed", GAME))
        self.assertFalse(self.f.game_focused())

    def test_kwin_lost_is_unknown(self):                             # R51
        self.f.on_report(rep("startup-plasma6", GAME))
        self.f.lost()
        self.assertFalse(self.f.game_focused())
        self.f.on_report(rep("activated", GAME))                     # stray report before new startup
        self.assertFalse(self.f.game_focused())

    def test_reload_ignores_old_script(self):
        self.f.on_report(rep("startup-plasma6", KONSOLE, load=1))
        self.f.begin_load()
        self.assertFalse(self.f.known)
        self.f.on_report(rep("startup-plasma6", KONSOLE, load=2))
        self.f.on_report(rep("activated", GAME, load=1))             # late report from the old script
        self.assertFalse(self.f.game_focused())
        self.f.on_report(rep("activated", GAME, load=2))
        self.assertTrue(self.f.game_focused())

    def test_startup_on_popup_is_not_focused(self):
        self.f.on_report(rep("startup-plasma6", POPUP))
        self.assertTrue(self.f.known)
        self.assertFalse(self.f.game_focused())

    def test_garbage_reports(self):
        for d in (None, "x", {}, {"kind": "activated"}, {"kind": "weird", "load": 1}):
            self.f.on_report(d)
        self.assertFalse(self.f.game_focused())

    def test_test_screen_holds_star_citizen_profile(self):           # R27
        self.f.on_report(rep("startup-plasma6", KONSOLE))
        self.assertEqual(c.wanted_profile(self.f, hold_sc=True), c.PROFILE_SC)
        self.assertEqual(c.wanted_profile(self.f, hold_sc=False), c.PROFILE_DESKTOP)

    def test_desk_target_for_tilt(self):                             # R35
        self.assertEqual(self.f.desk_target(), "unknown")
        self.f.on_report(rep("startup-plasma6", KONSOLE))
        self.assertEqual(self.f.desk_target(), "terminal")
        self.f.on_report(rep("activated", {"resourceClass": "org.kde.dolphin", "pid": 7}))
        self.assertEqual(self.f.desk_target(), "app")
        for cls in ("org.kde.yakuake", "Alacritty", "kitty", "org.gnome.Ptyxis", "XTerm"):
            self.assertTrue(c.is_terminal(cls), cls)
        for cls in ("firefox", "org.kde.kate", "steam", ""):
            self.assertFalse(c.is_terminal(cls), cls)


class GameState(unittest.TestCase):
    def test_states_and_10s_closed_rule(self):                       # R18
        f, p = c.FocusTracker("starcitizen.exe"), c.GameProcess(10)
        self.assertEqual(c.game_state(f, p, 0), "not running")
        p.update(True, 0)
        self.assertEqual(c.game_state(f, p, 1), "in background")
        f.on_report(rep("startup-plasma6", GAME))
        self.assertEqual(c.game_state(f, p, 1), "focused")
        f.on_report(rep("activated", KONSOLE))
        p.update(False, 5)
        self.assertEqual(c.game_state(f, p, 9.9), "in background")
        self.assertEqual(c.game_state(f, p, 10.1), "not running")

    def test_cmdline(self):
        self.assertTrue(c.is_game_cmdline("Z:\\...\\Bin64\\StarCitizen.exe -no_login_dialog"))
        self.assertFalse(c.is_game_cmdline("C:\\Program Files\\Roberts Space Industries\\RSI Launcher\\RSI Launcher.exe --starcitizen.exe"))
        self.assertFalse(c.is_game_cmdline(""))


class Planner(unittest.TestCase):
    def test_settle_and_flapping(self):                              # R32 debounce 0.35 s
        pl = c.ProfilePlanner(0.35)
        self.assertTrue(pl.due(0))                                   # unknown at start: set Desktop
        pl.done(c.PROFILE_DESKTOP)
        pl.want(c.PROFILE_SC, 10.0)
        self.assertFalse(pl.due(10.2))
        pl.want(c.PROFILE_DESKTOP, 10.25)                            # flicked back out
        self.assertFalse(pl.due(11))                                 # already Desktop: nothing to do
        pl.want(c.PROFILE_SC, 12.0)
        self.assertTrue(pl.due(12.36))
        pl.done(c.PROFILE_SC)
        self.assertFalse(pl.due(13))
        pl.force()                                                   # ckb-next restarted / woke up
        self.assertTrue(pl.due(13))


KEYS_BITS = " ".join(c.make_bits(list(range(1, 128))))
MOUSE_KEY_BITS = " ".join(c.make_bits([c.BTN_LEFT, c.BTN_RIGHT, c.BTN_MIDDLE, c.BTN_SIDE, c.BTN_EXTRA]))
MOUSE_REL_BITS = " ".join(c.make_bits([c.REL_X, c.REL_Y, c.REL_WHEEL, c.REL_WHEEL_HI_RES]))


class Devices(unittest.TestCase):
    TEXT = """I: Bus=0003 Vendor=1532 Product=008d Version=0111
N: Name="Razer Razer Naga Left-Handed Edition"
H: Handlers=sysrq kbd leds event4
B: EV=120013
B: KEY=%(keys)s

I: Bus=0003 Vendor=1532 Product=008d Version=0111
N: Name="Razer Razer Naga Left-Handed Edition"
H: Handlers=mouse2 event3
B: EV=17
B: KEY=%(mkeys)s
B: REL=%(mrel)s

I: Bus=0003 Vendor=1b1c Product=1b7d Version=0001
N: Name="ckb1: CORSAIR K100 RGB Optical-Mechanical Gaming Keyboard vKB"
H: Handlers=sysrq kbd leds event12

I: Bus=0003 Vendor=1b1c Product=1b7d Version=0001
N: Name="ckb1: CORSAIR K100 RGB Optical-Mechanical Gaming Keyboard vM"
H: Handlers=mouse4 event13

I: Bus=0006 Vendor=1234 Product=5678 Version=0001
N: Name="VerseBind virtual mouse"
H: Handlers=mouse5 event20

I: Bus=0006 Vendor=1234 Product=5678 Version=0001
N: Name="VerseBind virtual keyboard"
H: Handlers=sysrq kbd leds event21

I: Bus=0006 Vendor=1234 Product=5678 Version=0001
N: Name="VerseBind Naga keypad"
H: Handlers=sysrq kbd leds event22
""" % {"keys": KEYS_BITS, "mkeys": MOUSE_KEY_BITS, "mrel": MOUSE_REL_BITS}

    def test_nodes(self):
        d = c.parse_input_devices(self.TEXT)
        self.assertEqual(c.ckb_keyboard_nodes(d), ["/dev/input/event12"])
        self.assertTrue(c.naga_present(d))
        self.assertFalse(c.naga_present(d[2:]))

    def test_naga_nodes_and_own_devices_never_watched(self):         # R37: own output doesn't count
        d = c.parse_input_devices(self.TEXT)
        self.assertEqual(c.naga_nodes(d), ["/dev/input/event3", "/dev/input/event4"])
        watched = c.naga_nodes(d) + c.ckb_keyboard_nodes(d)
        for own in ("event20", "event21", "event22"):
            self.assertNotIn("/dev/input/" + own, watched)

    def test_parts_sorted_by_what_they_send(self):                   # R15, Device setup table
        d = c.parse_input_devices(self.TEXT)
        self.assertEqual(c.naga_parts(d), {"/dev/input/event4": "keys", "/dev/input/event3": "pointer"})
        # the event numbers swapped (they change between boots): still sorted by what they send
        swapped = self.TEXT.replace("event4", "eventX").replace("event3", "event4").replace("eventX", "event3")
        self.assertEqual(c.naga_parts(c.parse_input_devices(swapped)),
                         {"/dev/input/event3": "keys", "/dev/input/event4": "pointer"})

    def test_a_part_that_also_moves_the_pointer_is_never_taken_over(self):
        mixed = {"bits": {"KEY": c.make_bits(list(range(1, 20)) + [c.BTN_LEFT]), "REL": c.make_bits([0, 1])}}
        self.assertEqual(c.device_role(mixed), "mixed")
        self.assertEqual(c.device_role({"bits": {}}), "unknown")
        self.assertEqual(c.device_role({"bits": {"KEY": c.make_bits([113, 114, 115])}}), "other")   # volume keys

    def test_bitmaps(self):
        words = c.make_bits([0, 63, 64, 272])
        for b in (0, 63, 64, 272):
            self.assertTrue(c.has_bit(words, b), b)
        for b in (1, 65, 271, 999):
            self.assertFalse(c.has_bit(words, b), b)
        # a real line from /proc (Naga keyboard part, 64-bit words)
        real = "1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe".split()
        self.assertTrue(all(c.has_bit(real, k) for k in range(2, 14)))
        self.assertFalse(c.has_bit(real, c.BTN_LEFT))


class Kde(unittest.TestCase):
    INI = """[services][net.local.estop-test.sh.desktop]
_launch=Ctrl+Shift+Esc

[services][org.kde.konsole.desktop]
_launch=Ctrl+Alt+T

[kwin]
Walk Through Activities=Meta+Alt+A,Meta+Tab,Walk through activities
[org.kde.plasma.emojier.desktop]
_launch=Meta+.\tMeta+Ctrl+Alt+Shift+Space,Meta+.\tMeta+Ctrl+Alt+Shift+Space,Emoji Selector
[org.kde.kded6]
Tools=none,Tools,Tools
"""

    def test_shortcuts(self):
        ini = c.parse_kde_ini(self.INI)
        self.assertEqual(c.find_shortcut_launchers(ini, "Ctrl+Shift+Esc"), ["net.local.estop-test.sh.desktop"])
        self.assertEqual(c.fkey_shortcut_conflicts(ini), [])        # "none,Tools" = removed
        ini2 = c.parse_kde_ini(self.INI.replace("Tools=none,Tools", "Tools=Tools,Tools"))
        self.assertEqual(len(c.fkey_shortcut_conflicts(ini2)), 1)

    def test_f16_f17_reserved_for_g2_g5(self):                       # R54
        ini = c.parse_kde_ini("[kwin]\nSomething=F16,none,Something\nOther=F17,none,Other\n")
        self.assertEqual(len(c.fkey_shortcut_conflicts(ini)), 2)


class Settings(unittest.TestCase):
    def test_damaged_and_roundtrip(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "settings.json")
        s, note = c.load_settings(p)
        self.assertIsNone(note)
        s["game_class"] = "other.exe"
        s["future_key"] = 1
        c.save_settings(p, s)
        s2, _ = c.load_settings(p)
        self.assertEqual(s2["game_class"], "other.exe")
        self.assertEqual(s2["future_key"], 1)
        open(p, "w").write("{broken")
        s3, note = c.load_settings(p)
        self.assertEqual(s3["game_class"], "starcitizen.exe")
        self.assertIn("damaged", note)
        self.assertFalse(os.path.exists(p))
        json.dumps(s3)

    def test_defaults_match_the_spec(self):                          # R20, R21, R25, R52, R48, R14, R35
        s = c.DEFAULT_SETTINGS
        self.assertEqual((s["afk_start_after_s"], s["afk_every_s"], s["afk_move"]), (15, 30, 20))
        self.assertEqual(s["sprint_keys"], [c.KEY_UP, c.KEY_RIGHTSHIFT])
        self.assertEqual(s["click_button"], c.BTN_LEFT)
        self.assertFalse(s["bring_game_front"])
        self.assertEqual(s["theme"], "Cosmos")
        self.assertEqual(s["scroll_speed"], 9)
        self.assertTrue(s["tilt_copy_paste"])
        self.assertEqual(s["stutter_ms"], 50)

    def test_ranges(self):                                           # R20, R21, R14
        for key, lo, hi in (("afk_start_after_s", 10, 300), ("afk_every_s", 10, 300), ("afk_move", 1, 80),
                            ("scroll_speed", 1, 40)):
            self.assertTrue(c.check_setting(key, lo)[0], key)
            self.assertTrue(c.check_setting(key, hi)[0], key)
            self.assertFalse(c.check_setting(key, lo - 1)[0], key)
            self.assertFalse(c.check_setting(key, hi + 1)[0], key)
            self.assertFalse(c.check_setting(key, True)[0], key)
            self.assertFalse(c.check_setting(key, 12.5)[0], key)
        self.assertTrue(c.check_setting("sprint_keys", [103])[0])
        self.assertFalse(c.check_setting("sprint_keys", [])[0])
        self.assertFalse(c.check_setting("sprint_keys", [103, 103])[0])
        self.assertFalse(c.check_setting("sprint_keys", [103, 54, 17])[0])
        self.assertFalse(c.check_setting("sprint_keys", [999])[0])
        self.assertTrue(c.check_setting("click_button", c.BTN_RIGHT)[0])
        self.assertFalse(c.check_setting("click_button", 30)[0])
        self.assertFalse(c.check_setting("bring_game_front", 1)[0])
        self.assertFalse(c.check_setting("theme", "Nope")[0])
        self.assertFalse(c.check_setting("game_class", "x")[0])         # not changeable from the window

    def test_out_of_range_file_values_go_back_to_default(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "settings.json")
        json.dump({"afk_move": 500, "afk_every_s": 45}, open(p, "w"))
        s, _ = c.load_settings(p)
        self.assertEqual(s["afk_move"], 20)
        self.assertEqual(s["afk_every_s"], 45)

    def test_scroll_buttons(self):                                   # R14 (Nov 18): buttons can be changed
        self.assertEqual(c.DEFAULT_SETTINGS["scroll_buttons"], [9, 12])
        self.assertTrue(c.check_setting("scroll_buttons", [9, 8])[0])
        self.assertTrue(c.check_setting("scroll_buttons", [1, 11])[0])
        self.assertTrue(c.check_setting("scroll_buttons", [10, 12])[0])          # any button (Nov 18)
        self.assertEqual(c.number_list(c.naga_off_buttons([10, 12])), "1–9 and 11")
        for bad in ([9, 9], [0, 12], [9, 13], [9], [9, 12, 1], "9,12", [True, 12]):
            self.assertFalse(c.check_setting("scroll_buttons", bad)[0], bad)
        self.assertEqual(c.number_list(c.naga_off_buttons([9, 12])), "1–8 and 11")
        self.assertEqual(c.number_list(c.naga_off_buttons([9, 8])), "1–7, 11 and 12")
        self.assertEqual(c.number_list(c.naga_off_buttons([11, 12])), "1–9")

    def test_old_default_movement_moves_to_20_once(self):            # Nov 18
        d = tempfile.mkdtemp()
        p = os.path.join(d, "settings.json")
        json.dump({"afk_move": 10, "window_place": {"x": 1, "y": 2}}, open(p, "w"))
        s, _ = c.load_settings(p)
        self.assertEqual((s["afk_move"], s["defaults_rev"]), (20, 2))
        c.save_settings(p, s)
        s["afk_move"] = 10                                               # the user sets 10 again later
        c.save_settings(p, s)
        self.assertEqual(c.load_settings(p)[0]["afk_move"], 10)          # and it stays
        json.dump({"afk_move": 33}, open(p, "w"))
        self.assertEqual(c.load_settings(p)[0]["afk_move"], 33)          # a chosen value is kept


def kinds(effects, kind):
    return [e for e in effects if e[0] == kind]


class Toggles(unittest.TestCase):
    """R5-R8, R10-R12: NumLk Click & Hold and G3 sprint."""

    def setUp(self):
        self.s = json.loads(json.dumps(c.DEFAULT_SETTINGS))
        self.k = c.Controller(self.s)

    def test_numlk_holds_and_releases_with_lights(self):            # 1b-2
        e = self.k.on_fkey(c.KEY_F15, True, 1)
        self.assertIn(("press", [c.BTN_LEFT]), e)
        self.assertIn(("light", "NumLk", True), e)
        self.assertTrue(self.k.held)
        e = self.k.on_fkey(c.KEY_F15, True, 2)
        self.assertIn(("release", [c.BTN_LEFT]), e)
        self.assertIn(("light", "NumLk", False), e)
        self.assertFalse(self.k.held)

    def test_real_left_click_ends_held_click_and_no_other_button(self):   # R11, 1b-3
        self.k.on_fkey(c.KEY_F15, True, 1)
        for code in (c.BTN_RIGHT, c.BTN_MIDDLE, c.BTN_SIDE):
            self.assertEqual(kinds(self.k.on_input("naga-button", code, 1, 2), "release"), [])
        self.assertEqual(kinds(self.k.on_input("k100", 30, 1, 2), "release"), [])          # a key
        self.assertTrue(self.k.held)
        self.assertEqual(kinds(self.k.on_input("naga-button", c.BTN_LEFT, 0, 3), "release"), [])  # release only
        e = self.k.on_input("naga-button", c.BTN_LEFT, 1, 3)
        self.assertEqual(kinds(e, "release"), [("release", [c.BTN_LEFT])])
        self.assertFalse(self.k.held)
        self.assertEqual(kinds(self.k.on_input("naga-button", c.BTN_LEFT, 1, 4), "release"), [])  # once only

    def test_sprint_starts_stops_and_real_tap_ends_it(self):        # R12, 1b-4
        e = self.k.on_fkey(c.KEY_F13, True, 1)
        self.assertIn(("press", [c.KEY_UP, c.KEY_RIGHTSHIFT]), e)
        self.assertIn(("light", "G3", True), e)
        e = self.k.on_fkey(c.KEY_F13, True, 2)
        self.assertIn(("release", [c.KEY_RIGHTSHIFT, c.KEY_UP]), e)
        for tap in (c.KEY_UP, c.KEY_RIGHTSHIFT):
            self.k.on_fkey(c.KEY_F13, True, 3)
            self.assertEqual(kinds(self.k.on_input("k100", 17, 1, 4), "release"), [])        # W: no
            self.assertEqual(kinds(self.k.on_input("naga-key", tap, 1, 4), "release"), [])   # not the K100: no
            e = self.k.on_input("k100", tap, 1, 5)
            self.assertEqual(len(kinds(e, "release")), 1, tap)
            self.assertFalse(self.k.sprint)

    def test_toggles_only_in_the_game(self):                        # R5
        for code in (c.KEY_F13, c.KEY_F14, c.KEY_F15):
            e = self.k.on_fkey(code, False, 1)
            self.assertEqual(kinds(e, "press"), [])
        self.assertFalse(self.k.held or self.k.sprint or self.k.afk)

    def test_g2_g5_reserved_do_nothing(self):                       # R54
        for code in (c.KEY_F16, c.KEY_F17):
            self.assertEqual(self.k.on_fkey(code, True, 1), [])
        self.assertEqual(c.SENDS_NOTHING, {"G2", "G5"})

    def test_leaving_the_game_releases_both_at_once_and_they_stay_off(self):   # R7, R8, 1b-5
        self.k.on_fkey(c.KEY_F15, True, 1)
        self.k.on_fkey(c.KEY_F13, True, 1)
        e = self.k.on_focus(False, 2)
        self.assertIn(("release", [c.BTN_LEFT]), e)
        self.assertIn(("release", [c.KEY_RIGHTSHIFT, c.KEY_UP]), e)
        self.assertIn(("light", "NumLk", False), e)
        self.assertIn(("light", "G3", False), e)
        self.assertEqual(self.k.on_focus(True, 3), [])                # coming back: nothing pressed again
        self.assertFalse(self.k.held or self.k.sprint)

    def test_changed_output_keys_are_used(self):                    # R25
        self.s["sprint_keys"] = [17]
        self.s["click_button"] = c.BTN_RIGHT
        self.assertIn(("press", [17]), self.k.on_fkey(c.KEY_F13, True, 1))
        self.assertIn(("press", [c.BTN_RIGHT]), self.k.on_fkey(c.KEY_F15, True, 1))
        self.assertEqual(kinds(self.k.on_input("naga-button", c.BTN_LEFT, 1, 2), "release"), [])
        self.assertEqual(len(kinds(self.k.on_input("naga-button", c.BTN_RIGHT, 1, 2), "release")), 1)
        self.assertEqual(len(kinds(self.k.on_input("k100", 17, 1, 2), "release")), 1)

    def test_a_setting_change_while_held_releases_what_was_pressed(self):
        self.k.on_fkey(c.KEY_F13, True, 1)
        self.s["sprint_keys"] = [17]
        e = self.k.on_fkey(c.KEY_F13, True, 2)
        self.assertIn(("release", [c.KEY_RIGHTSHIFT, c.KEY_UP]), e)

    def test_release_all(self):                                      # shutdown, sleep
        self.k.on_fkey(c.KEY_F15, True, 1)
        self.k.on_fkey(c.KEY_F13, True, 1)
        self.assertEqual(len(kinds(self.k.release_all("stop"), "release")), 2)
        self.assertEqual(self.k.release_all("stop"), [])


class AntiAfk(unittest.TestCase):
    """R16-R19, R22, R23, R37, R44."""

    def setUp(self):
        self.s = json.loads(json.dumps(c.DEFAULT_SETTINGS))
        self.k = c.Controller(self.s)

    def run_clock(self, start, end, focused=True, step=0.05):
        moves, t = [], start
        while t <= end + 1e-9:
            for e in self.k.tick(focused, t):
                if e[0] == "move":
                    moves.append((round(t, 2), e[1], e[2]))
            t += step
        return moves

    def test_off_by_default(self):                                   # R16, 1b-15
        self.assertFalse(self.k.afk)
        self.assertEqual(self.run_clock(0, 120), [])
        self.assertEqual(self.k.afk_status(True, 0), {"state": "off"})

    def test_g4_and_window_switch_it_with_light_sleep_block_and_notification(self):   # R17, R22, R23, 1b-6
        e = self.k.on_fkey(c.KEY_F14, True, 0)
        self.assertTrue(self.k.afk)
        self.assertIn(("light", "G4", True), e)
        self.assertIn(("sleep_block", True), e)
        self.assertEqual(len(kinds(e, "notify")), 1)
        self.assertIn(("persist",), e)
        e = self.k.set_afk(False, 5, "window button")
        self.assertIn(("light", "G4", False), e)
        self.assertIn(("sleep_block", False), e)
        self.assertEqual(len(kinds(e, "notify")), 1)
        e = self.k.set_afk(True, 6, "window button")                # from the window, game not focused
        self.assertTrue(self.k.afk)

    def nudges_in(self, moves):
        """Group moves into nudges: a nudge starts with a move out after a quiet second."""
        groups, last = [], None
        for t, dx, dy in moves:
            if last is None or t - last > 1.0:
                groups.append([])
            groups[-1].append((t, dx, dy))
            last = t
        return groups

    def test_timing_first_after_start_then_every_interval(self):    # R19, R20, 1b-7
        self.k.set_afk(True, 0, "G4")
        moves = self.run_clock(0, 100)
        groups = self.nudges_in(moves)
        starts = [g[0][0] for g in groups]
        self.assertEqual(len(groups), 3)                             # 15, ~45, ~75
        self.assertAlmostEqual(starts[0], 15, delta=0.06)
        self.assertAlmostEqual(starts[1] - starts[0], 30, delta=0.8)
        self.assertAlmostEqual(starts[2] - starts[1], 30, delta=0.8)
        for g in groups:                                             # a small circle, back to the start
            self.assertEqual(len(g), 12)
            self.assertEqual((sum(m[1] for m in g), sum(m[2] for m in g)), (0, 0))
            self.assertAlmostEqual(g[-1][0] - g[0][0], 0.55, delta=0.06)    # about 0.6 s per circle
            xs, ys, x, y = [0], [0], 0, 0
            for _t, dx, dy in g:
                x, y = x + dx, y + dy
                xs.append(x)
                ys.append(y)
            self.assertEqual(max(xs) - min(xs), 20)                  # as wide as the nudge amount
            self.assertEqual(max(ys) - min(ys), 20)

    def test_circle_closes_for_every_size(self):                    # R19, R21
        for move in range(1, 81):
            self.s["afk_move"] = move
            plan = self.k.nudge_plan()
            self.assertTrue(plan, move)
            self.assertEqual((sum(p[1] for p in plan), sum(p[2] for p in plan)), (0, 0), move)
            x = 0
            far = 0
            for _t, dx, _dy in plan:
                x += dx
                far = max(far, x)
            self.assertEqual(far, move, move)                        # reaches the full nudge amount

    def test_countdown_shown_matches(self):                         # R22, 1b-7
        self.k.set_afk(True, 0, "G4")
        st = self.k.afk_status(True, 5)
        self.assertEqual(st["state"], "countdown")
        self.assertAlmostEqual(st["next_s"], 10, delta=0.01)
        self.run_clock(0, 16)                                        # the glide ends about 0.7 s after it starts
        self.assertAlmostEqual(self.k.afk_status(True, 20.7)["next_s"], 25, delta=0.2)

    def test_settings_change_takes_effect_at_once(self):            # 1b-17
        self.k.set_afk(True, 0, "G4")
        self.s["afk_start_after_s"] = 60
        self.s["afk_move"] = 40
        moves = self.run_clock(0, 59)
        self.assertEqual(moves, [])
        moves = self.run_clock(59.05, 61)
        self.assertEqual(sum(m[1] for m in moves if m[1] > 0), 40)

    def test_my_input_restarts_the_countdown_and_it_stays_on(self):  # R37, 1b-8, 2-16
        self.k.set_afk(True, 0, "G4")
        for kind, code, val in (("k100", 30, 1), ("naga-button", c.BTN_RIGHT, 1), ("naga-wheel", c.REL_WHEEL, 1),
                                ("naga-key", 2, 1), ("k100", 30, 0), ("k100", 30, 2)):
            self.run_clock(0, 10)
            self.k.on_input(kind, code, val, 10)
            self.assertEqual(self.run_clock(10.05, 24.9), [], kind)
            self.assertTrue(self.k.afk)
            self.k.on_input("k100", 1, 1, 0)       # reset the clock for the next round
            self.k.last_input = 0
            self.k.last_nudge = None

    def test_jitter_is_ignored_but_real_movement_counts(self):     # R37
        self.k.set_afk(True, 0, "G4")
        self.k.on_input("naga-move", c.REL_X, 1, 10.0)
        self.k.on_input("naga-move", c.REL_Y, -1, 10.6)
        self.k.on_input("naga-move", c.REL_X, 2, 11.2)
        self.assertEqual(self.k.last_input, 0)                       # 1-2 units now and then: jitter
        self.k.on_input("naga-move", c.REL_X, 3, 12.0)
        self.k.on_input("naga-move", c.REL_Y, 4, 12.1)
        self.assertEqual(self.k.last_input, 12.1)

    def test_touch_during_a_nudge_stops_it_and_skips_the_move_back(self):   # R19, 1b-8
        self.k.set_afk(True, 0, "G4")
        moves = self.run_clock(0, 15.1)
        self.assertEqual(len(moves), 3)                              # part-way round the circle
        e = self.k.on_input("naga-move", c.REL_X, 20, 15.13)
        self.assertEqual(kinds(e, "move"), [])
        self.assertEqual(self.run_clock(15.15, 30.1), [])            # stopped at once, rest skipped
        self.assertTrue(self.run_clock(30.15, 30.2))                 # next nudge 15 s after the touch

    def test_waits_outside_the_game_and_never_moves_the_desktop(self):   # R18, 1b-9
        self.k.set_afk(True, 0, "G4")
        self.assertEqual(self.run_clock(0, 120, focused=False), [])
        self.assertEqual(self.k.afk_status(False, 120)["state"], "waiting")
        self.assertTrue(self.k.afk)

    def test_leaving_during_a_nudge_skips_the_move_back(self):      # 1b-9
        self.k.set_afk(True, 0, "G4")
        self.run_clock(0, 15.0)
        self.assertTrue(self.k.nudging)
        self.k.on_focus(False, 15.02)
        self.assertEqual(self.run_clock(15.05, 40, focused=False), [])

    def test_alt_tab_keeps_it_on(self):                              # R7
        self.k.set_afk(True, 0, "G4")
        self.k.on_focus(False, 1)
        self.k.on_focus(True, 2)
        self.assertTrue(self.k.afk)

    def test_on_before_the_game_waits_then_nudges(self):            # R18, 1b-12
        self.k.set_afk(True, 0, "window button", game_running=False)
        self.assertEqual(self.k.on_game_running(False, 5), [])       # no game yet: stays on
        self.assertTrue(self.k.afk)
        self.assertEqual(self.run_clock(0, 60, focused=False), [])
        self.k.on_game_running(True, 60)
        self.assertTrue(self.k.armed)
        self.assertTrue(self.run_clock(60.05, 61, focused=True))     # idle long enough: nudges once in the game

    def test_game_closing_turns_it_off_with_a_notification(self):   # R18, R23, 1b-11
        self.k.set_afk(True, 0, "G4")
        self.k.on_game_running(True, 1)
        e = self.k.on_game_running(False, 20)
        self.assertFalse(self.k.afk)
        self.assertIn(("sleep_block", False), e)
        self.assertEqual(len(kinds(e, "notify")), 1)
        self.assertIn("closed", kinds(e, "notify")[0][2])

    def test_restore_after_restart(self):                            # R44, 1b-14
        e = self.k.restore_afk(True, 0)
        self.assertTrue(self.k.afk and self.k.armed)
        self.assertFalse(self.k.held or self.k.sprint)
        self.assertIn(("sleep_block", True), e)
        self.assertEqual(len(kinds(e, "notify")), 1)
        self.assertTrue(self.run_clock(0, 16))                       # and it nudges

    def test_turning_off_during_a_nudge_skips_the_move_back(self):
        self.k.set_afk(True, 0, "G4")
        self.run_clock(0, 15.0)
        self.k.set_afk(False, 15.02, "G4")
        self.assertEqual(self.run_clock(15.05, 40), [])


class TestScreenTiles(unittest.TestCase):
    """R27: what each press shows on the Test screen, and stutters."""

    def setUp(self):
        self.t = c.TestScreen()

    def chord(self, dev, codes, t0, held=0.1):
        evs = []
        for i, code in enumerate(codes):
            evs.append(self.t.key(dev, code, 1, t0 + i * 0.001))
        for i, code in enumerate(reversed(codes)):
            evs.append(self.t.key(dev, code, 0, t0 + held + i * 0.001))
        return [e for e in evs if e]

    def test_k100_tiles_both_profiles(self):
        cases = [([29, 42, 50], "G1"), ([183], "G3"), ([184], "G4"), ([185], "NumLk"), ([69], "NumLk"),
                 ([125, 56, 30], "G6"), ([100, 49], "F10"), ([68], "F10"), ([125], "Windows"),
                 ([186], "G2"), ([187], "G5")]
        for i, (codes, tile) in enumerate(cases):
            ev = self.chord("K100", codes, i * 10)
            self.assertEqual(len(ev), 1)
            self.assertEqual(ev[0]["tile"], tile, codes)
            self.assertFalse(ev[0]["stutter"])

    def test_ordinary_keys_are_not_shown(self):                      # R41 spirit: no typing shown
        ev = self.chord("K100", [30], 0)
        self.assertIsNone(ev[0]["tile"])
        self.assertNotIn("A", ev[0]["sends"])

    def test_naga_keypad_tilt_buttons_wheel(self):
        for n, code in enumerate(range(2, 14), start=1):
            self.assertEqual(self.chord("Naga", [code], n * 10)[0]["tile"], str(n))
        self.assertEqual(self.chord("Naga", [29, 46], 200)[0]["tile"], "Tilt left")
        self.assertEqual(self.chord("Naga", [29, 47], 210)[0]["tile"], "Tilt right")
        self.assertIsNone(self.t.button(c.BTN_LEFT, 1, 300))
        self.assertEqual(self.t.button(c.BTN_LEFT, 0, 300.2)["tile"], "Left button")
        self.assertEqual(self.t.wheel(1, 301)["tile"], "Wheel up")
        self.assertEqual(self.t.wheel(-1, 302)["tile"], "Wheel down")

    def test_stutter_on_button_12(self):                             # worn switch (Device setup table)
        a = self.chord("Naga", [13], 0, held=0.5)[0]
        b = self.chord("Naga", [13], 0.5 + 0.03, held=0.4)[0]        # re-pressed 30 ms after a release
        c2 = self.chord("Naga", [13], 3.0)[0]                        # a normal press later
        self.assertFalse(a["stutter"])
        self.assertTrue(b["stutter"])
        self.assertFalse(c2["stutter"])

    def test_held_time(self):
        self.assertEqual(self.chord("K100", [184], 0, held=0.25)[0]["held_ms"], 250)


# ======================================================================
# Stage 2 (2-1): the Naga keypad and tilt
# ======================================================================

KP = {n: n + 1 for n in range(1, 13)}       # keypad button -> key code from the red slot
CTRL, KC, KV = c.KEY_LEFTCTRL, c.KEY_C, c.KEY_V


class Keypad(unittest.TestCase):
    """R14, R15, R34, R35 against simulated presses."""

    def setUp(self):
        self.s = json.loads(json.dumps(c.DEFAULT_SETTINGS))
        self.k = c.NagaKeypad(self.s)
        self.out = []

    def key(self, code, value, t, focused=True, target="app"):
        e = self.k.key(code, value, t, focused, target)
        self.out += e
        return e

    def clock(self, start, end, step=0.02):
        t = start
        while t <= end + 1e-9:
            self.out += self.k.tick(t)
            t += step

    def scrolls(self, effects=None):
        return [e[1] for e in (self.out if effects is None else effects) if e[0] == "scroll"]

    def outputs(self, effects=None):
        return [e for e in (self.out if effects is None else effects) if e[0] in ("press", "release", "pass", "tap",
                                                                                 "scroll")]

    # ---- 2-2: blocked keys ----
    def test_blocked_keys_do_nothing_in_the_game(self):              # R15
        for n in (1, 2, 3, 4, 5, 6, 7, 8, 11):
            self.key(KP[n], 1, n)
            self.key(KP[n], 2, n + 0.3)                               # repeat while held
            self.key(KP[n], 0, n + 0.5)
        self.clock(0, 13)
        self.assertEqual(self.outputs(), [])

    # ---- 2-3: scrolling ----
    def test_scroll_up_while_held_at_the_set_speed(self):             # R14
        self.key(KP[9], 1, 0.0)
        self.clock(0.0, 1.0)
        n = len(self.scrolls())
        self.assertIn(n, (9, 10))                                     # 9 per second (+ the one at the press)
        self.assertTrue(all(v == 1 for v in self.scrolls()))
        self.assertEqual(self.scrolls()[0:1], [1])
        self.key(KP[9], 0, 1.01)
        before = len(self.scrolls())
        self.clock(1.01, 3.0)
        self.assertEqual(len(self.scrolls()), before)                 # stops the moment it's let go
        self.assertEqual(self.k.status()["scrolling"], None)

    def test_first_click_comes_with_the_press(self):
        e = self.key(KP[12], 1, 5.0)
        self.assertEqual(self.scrolls(e), [-1])                       # 12 scrolls down, at once

    def test_both_together_cancel_out(self):                          # R14
        self.key(KP[9], 1, 0.0)
        self.key(KP[12], 1, 0.01)
        n0 = len(self.scrolls())
        self.clock(0.02, 2.0)
        self.assertEqual(len(self.scrolls()), n0)
        self.key(KP[9], 0, 2.0)                                       # let go of 9: 12 scrolls down now
        self.clock(2.0, 2.1)
        self.assertTrue(self.scrolls()[n0:] and all(v == -1 for v in self.scrolls()[n0:]))

    def test_repeats_are_ignored(self):
        self.key(KP[9], 1, 0.0)
        for i in range(1, 20):
            self.key(KP[9], 2, i * 0.033)
        self.assertEqual(len(self.scrolls()), 1)                      # repeats add nothing; the clock scrolls

    # ---- 2-4: scroll speed ----
    def test_speed_1_and_40(self):                                    # R14
        for speed, lo, hi in ((1, 2, 3), (40, 80, 82)):
            self.s["scroll_speed"] = speed
            self.k = c.NagaKeypad(self.s)
            self.out = []
            self.key(KP[9], 1, 0.0)
            self.clock(0.0, 2.0)
            self.assertTrue(lo <= len(self.scrolls()) <= hi, (speed, len(self.scrolls())))

    def test_long_stall_does_not_burst(self):
        self.key(KP[9], 1, 0.0)
        self.clock(0.0, 0.1)
        n = len(self.scrolls())
        self.out += self.k.tick(3.0)                                  # the engine stalled for 3 s
        self.assertLessEqual(len(self.scrolls()) - n, 1)

    # ---- worn button 12: a stuttering switch (2-1) ----
    def test_stutter_on_12_is_smoothed(self):                          # R14, Device setup table
        self.key(KP[12], 1, 0.0)
        self.clock(0.0, 0.5)
        n = len(self.scrolls())
        self.key(KP[12], 0, 0.5)                                      # 30 ms blip
        self.clock(0.5, 0.52)
        self.key(KP[12], 1, 0.53)
        self.clock(0.53, 1.0)
        self.key(KP[12], 0, 1.0)                                      # really let go
        self.clock(1.0, 2.0)
        total = len(self.scrolls())
        self.assertIn(total, (9, 10))                                 # as if held 1 s without a break
        self.assertEqual(self.k.status()["stutters"], 1)
        self.assertTrue(all(v == -1 for v in self.scrolls()))

    def test_several_blips_in_a_row(self):
        self.key(KP[12], 1, 0.0)
        t = 0.0
        for _ in range(6):                                            # worn badly: a blip every 0.2 s
            t += 0.2
            self.clock(t - 0.2, t)
            self.key(KP[12], 0, t)
            self.key(KP[12], 1, t + 0.02)
        self.key(KP[12], 0, t + 0.1)
        self.clock(t, t + 1)
        self.assertEqual(self.k.status()["stutters"], 6)
        self.assertIn(len(self.scrolls()), (11, 12, 13))              # about 1.3 s of scrolling at 9/s

    def test_a_real_release_longer_than_50ms_stops_it(self):
        self.key(KP[12], 1, 0.0)
        self.key(KP[12], 0, 0.3)
        self.clock(0.3, 0.4)
        n = len(self.scrolls())
        self.key(KP[12], 1, 0.4)                                      # 100 ms later: a new press
        self.assertEqual(self.k.status()["stutters"], 0)
        self.assertEqual(len(self.scrolls()), n + 1)                  # a fresh first click

    # ---- 2-5: Tab ----
    def test_10_gives_tab_held_as_long_as_the_button(self):          # R15
        e = self.key(KP[10], 1, 0.0)
        self.assertEqual(self.outputs(e), [("press", [c.KEY_TAB])])
        self.assertEqual(self.outputs(self.key(KP[10], 2, 0.5)), [])
        self.assertEqual(self.outputs(self.key(KP[10], 0, 1.0)), [("release", [c.KEY_TAB])])

    def test_scroll_buttons_changed(self):                             # R14 (Nov 18)
        self.s["scroll_buttons"] = [9, 8]
        self.assertEqual(self.scrolls(self.key(KP[8], 1, 0)), [-1])
        self.key(KP[8], 0, 0.1)
        self.clock(0.1, 0.3)
        self.assertEqual(self.outputs(self.key(KP[12], 1, 1)), [])    # 12 is off now
        self.key(KP[12], 0, 1.1)
        self.s["scroll_buttons"] = [10, 12]                           # 10 scrolls: no Tab
        self.assertEqual(self.outputs(self.key(KP[10], 1, 2)), [("scroll", 1)])

    # ---- 2-6: tilt in the game ----
    def test_tilt_gives_a_held_middle_click_and_no_copy_or_paste(self):   # R34
        for letter in (KC, KV):
            self.out = []
            self.key(CTRL, 1, 0.0)
            self.key(letter, 1, 0.001)
            for i in range(1, 30):
                self.key(letter, 2, 0.5 + i * 0.033)                  # auto-repeat while tilted
            self.key(letter, 0, 2.0)
            self.key(CTRL, 0, 2.001)
            self.assertEqual(self.outputs(), [("press", [c.BTN_MIDDLE]), ("release", [c.BTN_MIDDLE])])

    # ---- 2-8: keypad on the desktop ----
    def test_keypad_types_its_keys_on_the_desktop(self):              # R15
        for n in range(1, 13):
            self.key(KP[n], 1, n, focused=False)
            self.key(KP[n], 2, n + 0.4, focused=False)
            self.key(KP[n], 0, n + 0.5, focused=False)
        want = []
        for n in range(1, 13):
            want += [("pass", KP[n], 1), ("pass", KP[n], 0)]
        self.assertEqual(self.outputs(), want)

    # ---- 2-9, 2-10: tilt on the desktop ----
    def tilt(self, letter, t0, target, held=2.0):
        self.key(CTRL, 1, t0, False, target)
        self.key(letter, 1, t0 + 0.001, False, target)
        t = t0 + 0.5
        while t < t0 + held:
            self.key(letter, 2, t, False, target)
            t += 0.033
        self.key(letter, 0, t0 + held, False, target)
        self.key(CTRL, 0, t0 + held + 0.001, False, target)

    def test_tilt_copies_once_and_pastes_once_even_held_2s(self):     # R35
        self.tilt(KC, 0, "app")
        self.tilt(KV, 5, "app")
        self.assertEqual(self.outputs(), [("tap", [CTRL, KC]), ("tap", [CTRL, KV])])

    def test_tilt_in_a_terminal_sends_ctrl_shift(self):               # R35, 2-10
        self.tilt(KC, 0, "terminal")
        self.tilt(KV, 5, "terminal")
        self.assertEqual(self.outputs(), [("tap", [CTRL, c.KEY_LEFTSHIFT, KC]), ("tap", [CTRL, c.KEY_LEFTSHIFT, KV])])
        self.assertNotIn(("pass", CTRL, 1), self.out)                 # a bare Ctrl never reaches Konsole

    # ---- 2-11: tilt option off ----
    def test_option_off_sends_the_mouses_own_keys(self):              # R35
        self.s["tilt_copy_paste"] = False
        self.tilt(KC, 0, "app", held=0.2)
        self.assertEqual(self.outputs(), [("pass", CTRL, 1), ("pass", KC, 1), ("pass", KC, 0), ("pass", CTRL, 0)])

    def test_focus_unknown_sends_the_mouses_own_keys(self):           # R51 spirit: don't guess
        self.tilt(KC, 0, "unknown", held=0.2)
        self.assertEqual(self.outputs(), [("pass", CTRL, 1), ("pass", KC, 1), ("pass", KC, 0), ("pass", CTRL, 0)])

    # ---- 2-12: leaving while scrolling ----
    def test_alt_tab_out_while_holding_9(self):                       # R8
        self.key(KP[9], 1, 0.0)
        self.clock(0.0, 0.5)
        n = len(self.scrolls())
        e = self.k.set_mode("desktop", 0.5, "left the game")
        self.clock(0.5, 1.5)
        self.assertEqual(len(self.scrolls()), n)                      # stopped at once
        self.key(KP[9], 2, 0.9, focused=False)
        self.key(KP[9], 0, 1.5, focused=False)                        # let go on the desktop
        self.assertNotIn(("pass", KP[9], 1), self.out)                # no stray 9 typed
        self.assertNotIn(("pass", KP[9], 0), self.out)
        self.assertIn(("log", "Naga: scrolling let go (left the game)"), e)

    def test_leaving_lets_go_of_tab_and_middle(self):                 # R8
        self.key(KP[10], 1, 0.0)
        self.key(CTRL, 1, 0.1)
        self.key(KC, 1, 0.1)
        e = self.k.set_mode("desktop", 0.2, "left the game")
        self.assertIn(("release", [c.KEY_TAB]), e)
        self.assertIn(("release", [c.BTN_MIDDLE]), e)
        for code in (KC, CTRL, KP[10]):
            self.assertEqual(self.outputs(self.key(code, 0, 1, focused=False)), [])

    def test_key_held_on_the_desktop_is_let_go_entering_the_game(self):
        self.key(KP[1], 1, 0.0, focused=False)
        e = self.k.set_mode("game", 0.2, "Star Citizen focused")
        self.assertIn(("pass", KP[1], 0), e)                          # nothing left held on the virtual keypad
        self.assertEqual(self.outputs(self.key(KP[1], 0, 0.5)), [])   # and no second release later

    def test_mode_follows_the_key_events_too(self):
        self.key(KP[9], 1, 0.0, focused=True)
        e = self.key(KP[5], 1, 0.1, focused=False)                    # focus changed between events
        self.assertEqual(self.outputs(e), [("pass", KP[5], 1)])
        self.assertEqual(self.k.status()["scrolling"], None)

    def test_release_all_and_unplug(self):                            # R9, R40
        self.key(KP[9], 1, 0.0)
        self.key(KP[10], 1, 0.0)
        e = self.k.forget()
        self.assertIn(("release", [c.KEY_TAB]), e)
        self.clock(0.0, 1.0)
        self.assertEqual(len(self.scrolls()), 1)
        self.assertEqual(self.k.owner, {})


class SlotWarnings(unittest.TestCase):
    """R36: warn when the Naga looks like it is on another slot; a red-slot tilt clears it."""

    def test_green_slot_tilt_bursts(self):
        w = c.SlotWatch()
        out = []
        for i in range(15):
            out += w.on_wheel(-1, 100 + i * 0.020)
        self.assertTrue(w.warning and "green" in w.warning)
        self.assertEqual(len([e for e in out if e[0] == "notify"]), 1)
        self.assertTrue(w.set(None))                                  # cleared
        self.assertIsNone(w.warning)

    def test_white_slot_repeat_scroll(self):
        w = c.SlotWatch()
        for i in range(9):
            w.on_wheel(-1, i * 0.14)
        self.assertTrue(w.warning and "white" in w.warning)

    def test_ordinary_wheel_use_never_warns(self):
        import random
        rnd = random.Random(4)
        w = c.SlotWatch()
        t = 0.0
        for _ in range(2000):                                         # flicks, slow notches, fast spins
            t += rnd.choice([0.004, 0.008, 0.011, 0.03, 0.06, 0.09, 0.2, 0.5, 1.5]) * rnd.uniform(0.7, 1.3)
            w.on_wheel(rnd.choice([1, 1, 1, -1]), t)
        self.assertIsNone(w.warning)

    def test_keypad_flags_an_unexpected_key_and_a_red_tilt_clears_it(self):
        s = json.loads(json.dumps(c.DEFAULT_SETTINGS))
        k = c.NagaKeypad(s)
        e = k.key(59, 1, 0, True)                                     # F1: the red slot never sends it
        self.assertIn(("pass", 59, 1), e)                             # passed on, not lost
        self.assertIn(("slot", "unexpected"), e)
        k.key(59, 0, 0.1, True)
        k.key(CTRL, 1, 1, True)
        self.assertIn(("slot", None), k.key(KC, 1, 1, True))


class HardwareTables(unittest.TestCase):
    """R53: a new keyboard or mouse is a new table. A made-up mouse whose keypad sends F1-F12 and whose
    tilt sends single keys (no modifier) works with the same rules."""

    ACME_MOUSE = {
        "name": "Acme Gamer 12, profile 1", "short": "Acme", "usb": ("abcd", "0001"),
        "keypad": {n: c_ for n, c_ in zip(range(1, 13), list(range(59, 69)) + [87, 88])},       # F1..F12
        "keypad_labels": {n: "F%d" % n for n in range(1, 13)},
        "tilt": {"left": (None, 148), "right": (None, 149)},                                   # KEY_PROG1 / PROG2
        "tilt_labels": {"left": "Prog1", "right": "Prog2"},
        "tab_button": 10, "slot_name": "profile 1",
        "other_slots": c.MOUSE["other_slots"],
    }

    def test_made_up_mouse(self):
        s = json.loads(json.dumps(c.DEFAULT_SETTINGS))
        k = c.NagaKeypad(s, self.ACME_MOUSE)
        m = self.ACME_MOUSE["keypad"]
        self.assertEqual([e for e in k.key(m[9], 1, 0, True) if e[0] == "scroll"], [("scroll", 1)])
        k.key(m[9], 0, 0.2, True)
        k.tick(0.3)
        self.assertIn(("press", [c.KEY_TAB]), k.key(m[10], 1, 1, True))
        self.assertIn(("press", [c.BTN_MIDDLE]), k.key(148, 1, 2, True))
        self.assertIn(("release", [c.BTN_MIDDLE]), k.key(148, 0, 2.5, True))
        self.assertIn(("tap", [CTRL, KV]), k.key(149, 1, 3, False, "app"))
        self.assertEqual([e for e in k.key(m[3], 1, 4, False) if e[0] == "pass"], [("pass", m[3], 1)])
        chords = c.mouse_chords(self.ACME_MOUSE)
        self.assertIn((frozenset({148}), "Tilt left", "Prog1"), chords)
        rows = c.key_rows(s, self.ACME_MOUSE)
        self.assertIn(("Naga 10", "Tab", "F10", "VerseBind"), rows)

    def test_made_up_mouse_parts(self):
        text = ('I: Bus=0003 Vendor=abcd Product=0001 Version=1\nN: Name="Acme Gamer 12"\nH: Handlers=kbd event7\n'
                'B: KEY=%s\n\nI: Bus=0003 Vendor=abcd Product=0001 Version=1\nN: Name="Acme Gamer 12"\n'
                'H: Handlers=mouse0 event8\nB: KEY=%s\nB: REL=%s\n'
                % (" ".join(c.make_bits(list(range(59, 69)) + [87, 88, 148, 149])), MOUSE_KEY_BITS, MOUSE_REL_BITS))
        parts = c.naga_parts(c.parse_input_devices(text), self.ACME_MOUSE)
        self.assertEqual(parts, {"/dev/input/event7": "keys", "/dev/input/event8": "pointer"})

    def test_made_up_keyboard(self):
        kb = dict(c.KEYBOARD, name="Acme board", vendor="beef", name_prefix="acme")
        text = 'I: Bus=0003 Vendor=beef Product=0002 Version=1\nN: Name="Acme board"\nH: Handlers=kbd event30\n'
        self.assertEqual(c.ckb_keyboard_nodes(c.parse_input_devices(text), kb), ["/dev/input/event30"])

    def test_keys_page_rows_from_the_table(self):                    # R53, R54
        s = json.loads(json.dumps(c.DEFAULT_SETTINGS))
        rows = c.key_rows(s)
        names = [r[0] for r in rows]
        for want in ("G1", "G2 and G5", "G3", "G4", "NumLk", "Naga 9", "Naga 12", "Naga 10", "Naga 1–8 and 11",
                     "Tilt left", "Tilt right"):
            self.assertIn(want, names)
        s["scroll_buttons"] = [10, 12]
        self.assertIn("Tab", [r[0] for r in c.key_rows(s)])
        s["tilt_copy_paste"] = False
        self.assertIn("option off", c.key_rows(s)[-1][2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
