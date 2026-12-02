"""VerseBind core rules (Stage 3).

Pure Python with no system access, so every rule here can be tested against
simulated input in the tests before a build goes to Bazzite.

Stage 2 added the Naga keypad and tilt (R14, R15, R34, R35, R36) and the hardware
tables (R53, R54): everything that depends on the exact keyboard or mouse lives in
KEYBOARD and MOUSE below; the rest works with named actions.

Stage 3 (Nov 20) adds: the nine kept themes, describable G keys, the Naga Linux
profile's colour, scroll buttons that can't take a button that already has a job,
and no pop-ups for things that are already obvious (anti-AFK on/off).
"""

import json
import math
import os
import re
import tempfile
import time

VERSION = "1.5.3 (2026-12-02)"

PROFILE_DESKTOP = "Desktop"
PROFILE_SC = "Star Citizen"

# Linux input codes used by the rules
KEY_F13, KEY_F14, KEY_F15, KEY_F16, KEY_F17 = 183, 184, 185, 186, 187
KEY_UP, KEY_RIGHTSHIFT = 103, 54
KEY_102ND, KEY_KPEQUAL = 86, 117          # 1.2.0: what the Naga's tilts send on the VerseBind profile
KEY_LEFTCTRL, KEY_LEFTSHIFT, KEY_TAB, KEY_C, KEY_V = 29, 42, 15, 46, 47
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE, BTN_SIDE, BTN_EXTRA = 0x110, 0x111, 0x112, 0x113, 0x114
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES = 0, 1, 6, 8, 11, 12

# R48: the nine themes kept on Nov 19 (theme review). Built one at a time in Stage 3.
THEMES = ["KDE native", "Gaming", "Sci-fi cockpit", "Hangar", "Cosmos", "Planetfall", "Black Hole",
          "Supernova", "Aurora Drift", "Widget-like"]          # 1.5.0: Widget-like (Nov 29)
THEMES_BUILT = list(THEMES)    # all nine built (Stage 3 done, Nov 20)
THEMES_UPGRADED = ["Gaming", "Sci-fi cockpit", "Cosmos", "Planetfall", "Black Hole", "Supernova", "Aurora Drift",
                   "Widget-like"]

# The Naga's on-board profile colours (Nov 19): only the wording uses this
NAGA_COLOURS = ["Red", "Green", "Blue", "Cyan", "Yellow", "Purple", "White"]

# The G keys set up in ckb-next, not by VerseBind: the user describes what they do (Nov 19)
G_KEYS = ["G1", "G2", "G5", "G6"]
G_KEY_DEFAULTS = {"G1": "Mute shortcut (Ctrl+Shift+M)", "G2": "Nothing yet", "G5": "Nothing yet",
                  "G6": "Switch KDE activity"}
G_KEY_MAX = 60

# Window classes that count as terminals: tilt Copy/Paste sends Ctrl+Shift+C / V there (R35)
TERMINAL_CLASSES = ["konsole", "yakuake", "terminal", "alacritty", "kitty", "xterm", "wezterm", "foot", "tilix",
                    "terminator", "ptyxis", "terminology", "rxvt", "st-256color", "ghostty", "blackbox"]

DEFAULT_SETTINGS = {
    "game_class": "starcitizen.exe",       # KWin window class of the game (Test 3)
    "game_process": "starcitizen.exe",     # process command line match
    "profile_settle_s": 0.35,              # wait after a focus change before switching (Test 5)
    "keys_up_limit_s": 1.5,                # wait at most this long for keys to be up (R43)
    "game_closed_after_s": 10.0,           # game process gone this long = closed (R18)
    "pipes": {"NumLk": "/tmp/ckbpipe001", "G3": "/tmp/ckbpipe002", "G4": "/tmp/ckbpipe003"},
    "login_activity": "Main",              # after login, switch back to this KDE activity ("" = don't)
    "window_place": {},                    # where the VerseBind window was last left (saved by the engine)
    "window_size": {},                     # its size (0.2.1); empty = fit the Status page
    # Stage 1b
    "afk_start_after_s": 15,               # R20: no input this long -> first nudge
    "afk_every_s": 30,                     # R20: then a nudge this often while idle
    "afk_move": 20,                        # R21: nudge size, units (20 from Nov 18)
    "nudge_steps": 12,                     # R19: the nudge traces a small circle in this many steps
    "nudge_step_s": 0.05,                  #      one step every 0.05 s (about 0.6 s per circle)
    "defaults_rev": 2,                     # 2 = Nov 18 defaults (movement 20)
    "jitter_units": 6,                     # R37: movement below this within 0.5 s is sensor jitter
    "sprint_keys": [KEY_UP, KEY_RIGHTSHIFT],   # R25
    "click_button": BTN_LEFT,              # R25: Click & Hold button
    "scroll_speed": 9,                     # R14: scroll clicks per second while a scroll button is held
    "scroll_buttons": [9, 12],             # R14: Naga keypad buttons for scroll up, scroll down (Nov 18)
    "stutter_ms": 50,                      # R14: a release shorter than this while held is a worn switch
    "tilt_copy_paste": True,               # R35
    "terminal_classes": TERMINAL_CLASSES,  # R35
    "bring_game_front": False,             # R52, off by default
    "pause_animation": True,               # R48: animated themes pause while Star Citizen is focused
    "start_in_tray": False,                # 1.1.0: at login the window waits in the system tray
    "tall_settings": True,                 # every page but Status stretches the window to full height (Nov 18)
    "theme": "Cosmos",                     # R48: first-run default
    # Stage 3 (Nov 19)
    "g_keys": dict(G_KEY_DEFAULTS),        # what G1, G2, G5 and G6 do (set up in ckb-next)
    "naga_profile_colour": "Red",          # the colour of the Naga's Linux profile (wording only; before 1.2.0)
    # 1.2.0 (Mouse control update, Nov 25)
    "apps": [],                            # the app pages (empty = made from the settings above at the next start)
    "mouse_keep_profile": True,            # keep the Naga on the VerseBind profile (start, replug, wake, any time)
    "mouse_integrity_check": True,         # check (and repair) the VerseBind profile's layout at every start
    "mouse_light_by_state": True,          # logo pulses amber while anti-AFK is on; emergency stop pulses red
    "mouse_show_dpi": True,                # DPI changes shown on the Status page
    "mouse_follow_focus": True,            # each page's DPI and lighting go to the mouse when its app gets focus
    "log_focus_names": False,              # every focused window's name in the Activity log
    "afk_badge": True,                     # 1.3.0: the Anti-AFK badge in the title bar (off: not there at all)
    "theme_effects": True,                 # 1.5.0: each theme's own effects (never while Star Citizen is focused)
    # 1.5.2 (public build): writing to the mouse's on-board memory is OFF until the user turns it on (with a
    # warning); a second setting allows it on a mouse whose USB ID isn't the tested 1532:008D
    "mouse_write_memory": False,
    "mouse_write_any_model": False,
}

# What the window may change, and the allowed range (R20, R21, R14, R25, R52, R48)
SETTING_RULES = {
    "afk_start_after_s": ("int", 10, 300),
    "afk_every_s": ("int", 10, 300),
    "afk_move": ("int", 1, 80),
    "scroll_speed": ("int", 1, 40),
    "scroll_buttons": ("scrollbtns", None, None),
    "sprint_keys": ("keys", 1, 2),
    "click_button": ("button", None, None),
    "tilt_copy_paste": ("bool", None, None),
    "bring_game_front": ("bool", None, None),
    "pause_animation": ("bool", None, None),
    "theme_effects": ("bool", None, None),
    "tall_settings": ("bool", None, None),
    "start_in_tray": ("bool", None, None),
    "theme": ("theme", None, None),
    "g_keys": ("gkeys", None, None),
    "naga_profile_colour": ("colour", None, None),
    "apps": ("apps", None, None),
    "mouse_keep_profile": ("bool", None, None),
    "mouse_integrity_check": ("bool", None, None),
    "mouse_light_by_state": ("bool", None, None),
    "mouse_show_dpi": ("bool", None, None),
    "mouse_follow_focus": ("bool", None, None),
    "log_focus_names": ("bool", None, None),
    "afk_badge": ("bool", None, None),
    "mouse_write_memory": ("bool", None, None),
    "mouse_write_any_model": ("bool", None, None),
}

# Keys offered for sprint (R25): the ones a Star Citizen bind is likely to use
SPRINT_KEY_CHOICES = [
    (KEY_UP, "Up arrow"), (KEY_RIGHTSHIFT, "Right Shift"), (42, "Left Shift"), (17, "W"), (30, "A"),
    (31, "S"), (32, "D"), (108, "Down arrow"), (105, "Left arrow"), (106, "Right arrow"), (97, "Right Ctrl"),
    (29, "Left Ctrl"), (100, "Right Alt"), (56, "Left Alt"), (57, "Space"), (72, "KP8"), (76, "KP5"),
]
CLICK_CHOICES = [(BTN_LEFT, "Mouse1 (left)"), (BTN_RIGHT, "Mouse2 (right)"), (BTN_MIDDLE, "Mouse3 (middle)"),
                 (BTN_SIDE, "Mouse4 (side)"), (BTN_EXTRA, "Mouse5 (extra)")]


# --------------------------------------------------------------------------
# Hardware tables (R53, R54). A new keyboard or mouse is a new table, not a rewrite.
# --------------------------------------------------------------------------

# ====================================================================================================
# HARDWARE-SPECIFIC (1 of 4 places; see CUSTOMIZING.md): the keyboard. Built for a Corsair K100 RGB run by
# ckb-next with two modes, "Desktop" and "Star Citizen". The keys below must match what you set up in ckb-next.
# ====================================================================================================
KEYBOARD = {
    "name": "Corsair K100 through ckb-next",
    "short": "K100",
    "vendor": "1b1c",                       # USB vendor (Corsair); ckb-next's virtual keyboard carries it
    "name_prefix": "ckb",                   # ... or a name starting with this
    "profiles": (PROFILE_DESKTOP, PROFILE_SC),
    "switch_command": ["ckb-next", "-m"],    # + profile name
    # key on the keyboard -> (what it sends in the Star Citizen profile, VerseBind action, light pipe name)
    "action_keys": [
        ("NumLk", KEY_F15, "click_hold", "NumLk"),
        ("G3", KEY_F13, "sprint", "G3"),
        ("G4", KEY_F14, "antiafk", "G4"),
        ("G2", KEY_F16, None, None),         # R54: reserved, no VerseBind job yet (pipe /tmp/ckbpipe004 reserved)
        ("G5", KEY_F17, None, None),         # R54: reserved, no VerseBind job yet (pipe /tmp/ckbpipe005 reserved)
    ],
    # what each special key sends, for the Test screen: (codes, tile, label)
    "chords": [
        (frozenset({29, 42, 50}), "G1", "Ctrl+Shift+M"),
        (frozenset({125, 56, 30}), "G6", "Meta+Alt+A"),
        (frozenset({183}), "G3", "F13"),
        (frozenset({184}), "G4", "F14"),
        (frozenset({186}), "G2", "F16"),
        (frozenset({187}), "G5", "F17"),
        (frozenset({185}), "NumLk", "F15"),
        (frozenset({69}), "NumLk", "Num Lock"),
        (frozenset({100, 49}), "F10", "Right Alt+N"),
        (frozenset({56, 49}), "F10", "Left Alt+N"),
        (frozenset({68}), "F10", "F10"),
        (frozenset({125}), "Windows", "Meta"),
    ],
    "tiles": ["G1", "G2", "G3", "G4", "G5", "G6", "NumLk", "F10", "Windows"],
}

# ====================================================================================================
# HARDWARE-SPECIFIC (2 of 4 places; see CUSTOMIZING.md): the mouse. Built for a Razer Naga Left-Handed
# Edition, USB 1532:008D. versebind_naga.py takes its USB ID from here; its button ids and stored layout are
# marked there too. Writing to the mouse's memory is off by default (Settings > Mouse (Naga)).
# ====================================================================================================
MOUSE = {
    "name": "Razer Naga Left-Handed, VerseBind profile",
    "short": "Naga",
    "usb": ("1532", "008d"),
    # 1.2.0 (Mouse control update): VerseBind writes its own layout onto the VerseBind profile (tested Nov 25):
    # side keypad: button number -> the key it sends (F13-F24, keys most keyboards don't have)
    "keypad": {n: 182 + n for n in range(1, 13)},
    "keypad_labels": {n: "F%d" % (12 + n) for n in range(1, 13)},
    # tilt: (modifier, key) - two keys the US K100 doesn't have (HID 0x64 and 0x67)
    "tilt": {"left": (None, KEY_102ND), "right": (None, KEY_KPEQUAL)},
    "tilt_labels": {"left": "102nd key", "right": "keypad ="},
    # what the Linux profile sent before 1.2.0 (factory keys 1-9, 0, -, =): still recognised as the keypad part
    "keypad_old": {n: c for n, c in zip(range(1, 13), range(2, 14))},
    "vb_profile": 2,                        # the VerseBind profile's number (red); identified by number + layout
    "profile_colours": {1: "white", 2: "red", 3: "green", 4: "blue", 5: "cyan"},
    "tab_button": 10,                       # gives Tab in the game (R14); can't be chosen to scroll (Nov 19)
    "profile_name": "VerseBind profile",
    # other profiles, recognised by what they send (R36; Naga slot results, Nov 11)
    "other_profiles": {"burst_s": (0.015, 0.025), "burst_count": 12,     # green: tilt = wheel bursts every 20 ms
                       "repeat_s": (0.12, 0.16), "repeat_count": 8},     # white-ish: button 12 repeat-scrolls
}

TAB_BUTTON = MOUSE["tab_button"]
# Nov 19: a button that already has a job (10 = Tab) can't be made a scroll button
SCROLL_BUTTON_CHOICES = [n for n in sorted(MOUSE["keypad"]) if n != TAB_BUTTON]
NAGA_KEYPAD_SENDS = dict(MOUSE["keypad_labels"])
NAGA_ID = MOUSE["usb"]
CORSAIR = KEYBOARD["vendor"]
OWN_NAME = "VerseBind virtual input"

FKEY_NAMES = {code: name for name, code, action, _pipe in KEYBOARD["action_keys"] if action}
FKEY_ACTIONS = {code: action for _name, code, action, _pipe in KEYBOARD["action_keys"] if action}
SENDS_NOTHING = {name for name, _code, action, _pipe in KEYBOARD["action_keys"] if not action}   # G2, G5 (R54)


def number_list(nums):
    """[1,2,3,4,5,6,7,8,11] -> "1–8 and 11"."""
    nums = sorted(nums)
    runs, start = [], None
    for i, n in enumerate(nums):
        if start is None:
            start = n
        if i + 1 == len(nums) or nums[i + 1] != n + 1:
            if start == n:
                runs.append(str(n))
            elif n == start + 1:
                runs += [str(start), str(n)]
            else:
                runs.append("%d–%d" % (start, n))
            start = None
    if len(runs) <= 1:
        return "".join(runs)
    return ", ".join(runs[:-1]) + " and " + runs[-1]


def naga_off_buttons(scroll_buttons, mouse=MOUSE):
    """The keypad buttons that do nothing in the game (all but the two scroll buttons and Tab's 10)."""
    return [n for n in sorted(mouse["keypad"]) if n not in scroll_buttons and n != mouse["tab_button"]]


def naga_button_action(n, scroll_buttons, mouse=MOUSE):
    """What keypad button n does in the game: "scroll_up", "scroll_down", "tab" or "off" (R14, R15)."""
    up, down = scroll_buttons
    if n == up:
        return "scroll_up"
    if n == down:
        return "scroll_down"
    if n == mouse["tab_button"]:
        return "tab"
    return "off"


def g_key_text(s, key):
    """What the user says a G key does (Settings > Other G keys), or the default."""
    g = (s or {}).get("g_keys") or {}
    text = str(g.get(key) or "").strip()
    return text or G_KEY_DEFAULTS.get(key, "")


def profile_colour(s):
    c = (s or {}).get("naga_profile_colour") or "Red"
    return c if c in NAGA_COLOURS else "Red"


# --------------------------------------------------------------------------
# Settings (R26): written safely; a damaged file falls back to defaults
# --------------------------------------------------------------------------

def earlier_mouse_writes():
    """True when an earlier VerseBind has written to the mouse here (it always saved a mouse backup first)."""
    folder = os.path.join(os.path.expanduser("~"), ".local", "share", "versebind", "naga-backups")
    try:
        return any(os.scandir(folder))
    except OSError:
        return False


def load_settings(path):
    """Returns (settings, note). note is a message for the log, or None."""
    s = json.loads(json.dumps(DEFAULT_SETTINGS))
    if not os.path.exists(path):
        s["apps"] = clean_apps([page_defaults("desktop", s), page_defaults("sc", s)], s)
        return s, None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("not a settings object")
    except Exception as e:  # damaged: keep it for inspection, use defaults
        bad = "%s.damaged-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
        try:
            os.replace(path, bad)
        except OSError:
            bad = "(could not move it)"
        return s, "Settings file was damaged (%s); kept as %s, using defaults" % (e, bad)
    for k, v in data.items():
        if k not in s:
            s[k] = v                                    # keep keys from later versions
        elif isinstance(s[k], float) and isinstance(v, (int, float)) and not isinstance(v, bool):
            s[k] = float(v)
        elif type(v) is type(s[k]):
            s[k] = v
    # Nov 18: the default movement went from 10 to 20; an untouched 10 from before moves with it (once)
    if data.get("defaults_rev", 1) < 2:
        if s["afk_move"] == 10:
            s["afk_move"] = 20
        s["defaults_rev"] = 2
    # 1.5.2: an install from before the setting existed that has already written to its mouse (its mouse
    # backups folder has files) keeps doing so; everyone else starts with writing switched off
    if "mouse_write_memory" not in data:
        s["mouse_write_memory"] = earlier_mouse_writes()
    # 1.2.0: the first start makes the Desktop and Star Citizen pages from the 1.1.2 settings
    if not s.get("apps"):
        s["apps"] = clean_apps([page_defaults("desktop", s), page_defaults("sc", s)], s)
    # anything out of range (edited by hand, older version) goes back to its default
    for k in SETTING_RULES:
        ok, v, _msg = check_setting(k, s[k])
        if ok:
            s[k] = v
        else:
            s[k] = json.loads(json.dumps(DEFAULT_SETTINGS[k]))
    s["apps"] = clean_apps(s["apps"], s)          # 1.4.0: Sprint / Click & Hold keys onto each page
    return s, None


def save_settings(path, s):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=d)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def check_setting(key, value):
    """Validate one setting from the window. Returns (ok, cleaned value, message)."""
    rule = SETTING_RULES.get(key)
    if rule is None:
        return False, None, "unknown setting %s" % key
    kind, lo, hi = rule
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
            return False, None, "%s must be a whole number" % key
        if not lo <= value <= hi:
            return False, None, "%s must be %d to %d" % (key, lo, hi)
        return True, int(value), "ok"
    if kind == "bool":
        if not isinstance(value, bool):
            return False, None, "%s must be true or false" % key
        return True, value, "ok"
    if kind == "keys":
        valid = {c for c, _n in SPRINT_KEY_CHOICES}
        if not isinstance(value, list) or not lo <= len(value) <= hi or \
                any(isinstance(v, bool) or v not in valid for v in value) or len(set(value)) != len(value):
            return False, None, "sprint keys must be one or two different keys from the list"
        return True, [int(v) for v in value], "ok"
    if kind == "scrollbtns":
        ok = isinstance(value, list) and len(value) == 2 and \
            all(isinstance(v, int) and not isinstance(v, bool) and v in SCROLL_BUTTON_CHOICES for v in value) and \
            value[0] != value[1]
        if not ok:
            return False, None, ("scroll buttons must be two different keypad buttons (1-12, not %d, which "
                                 "gives Tab)" % TAB_BUTTON)
        return True, [int(v) for v in value], "ok"
    if kind == "button":
        if value not in [c for c, _n in CLICK_CHOICES] or isinstance(value, bool):
            return False, None, "unknown mouse button"
        return True, int(value), "ok"
    if kind == "theme":
        if value not in THEMES:
            return False, None, "unknown theme"
        return True, value, "ok"
    if kind == "colour":
        if value not in NAGA_COLOURS:
            return False, None, "the colour must be one of: %s" % ", ".join(NAGA_COLOURS)
        return True, value, "ok"
    if kind == "apps":
        if not isinstance(value, list) or not value or len(value) > MAX_APPS:
            return False, None, "the app pages must be a list of 1 to %d pages" % MAX_APPS
        return True, clean_apps(value), "ok"
    if kind == "gkeys":
        if not isinstance(value, dict) or any(k not in G_KEYS for k in value) or \
                any(not isinstance(v, str) for v in value.values()):
            return False, None, "G key descriptions must be text for G1, G2, G5 and G6"
        out = {}
        for k in G_KEYS:
            text = " ".join(str(value.get(k, "")).split())[:G_KEY_MAX]
            out[k] = text or G_KEY_DEFAULTS[k]
        return True, out, "ok"
    return False, None, "bad rule"


def key_choice_name(code):
    for c, n in SPRINT_KEY_CHOICES + CLICK_CHOICES:
        if c == code:
            return n
    return key_label(code)


def fmt_secs(s):
    s = int(round(s))
    return "%d:%02d" % (s // 60, s % 60)


def fmt_clock(s):
    """Session clock (Stage 3): 0:00:00, 1:02:03, 10:00:00."""
    s = max(0, int(s or 0))
    return "%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60)


def is_terminal(window_class, classes=TERMINAL_CLASSES):
    """R35: is this window a terminal (where Ctrl+C stops a running command)?"""
    c = (window_class or "").strip().lower()
    return bool(c) and any(t in c for t in classes)


# --------------------------------------------------------------------------
# Focus (R5, R6, R51): reports come from the KWin script
# --------------------------------------------------------------------------

class FocusTracker:
    """Knows which window is focused. Anything uncertain counts as 'not the game'."""

    def __init__(self, game_class):
        self.set_game_classes(game_class)
        self.known = False
        self.active = None
        self.load = None
        self.awaiting_startup = True

    def set_game_classes(self, classes):
        """1.2.0: one window name, or several (every app page that allows anti-AFK counts as a game)."""
        if isinstance(classes, str) or classes is None:
            classes = [classes or ""]
        self.game_classes = {str(c).strip().lower() for c in classes if str(c or "").strip()}
        self.game_class = sorted(self.game_classes)[0] if self.game_classes else ""

    # -- script life cycle --
    def begin_load(self):
        """A (re)load of the KWin script starts: unknown until it reports."""
        self.known = False
        self.active = None
        self.awaiting_startup = True

    def lost(self):
        """KWin or the script went away."""
        self.known = False
        self.active = None
        self.load = None
        self.awaiting_startup = True

    # -- helpers --
    @staticmethod
    def window_class(w):
        return str((w or {}).get("resourceClass") or "").strip().lower()

    def is_game_window(self, w):
        return bool(w) and not w.get("none") and self.window_class(w) in self.game_classes

    @staticmethod
    def ignorable(w):
        """Plasma pop-ups during activity switching, and windows with no identity."""
        if not w or w.get("none"):
            return False
        cls = FocusTracker.window_class(w)
        if cls == "org.kde.plasmashell":       # pop-up or panel, NOT the desktop ("plasmashell")
            return True
        if not cls and w.get("pid") in (None, -1, 0):
            return True
        return False

    def game_focused(self):
        return self.known and self.is_game_window(self.active)

    def active_class(self):
        if not self.known:
            return "(unknown)"
        if not self.active:
            return "(nothing focused)"
        return self.window_class(self.active) or "(no class)"

    def desk_target(self, terminal_classes=TERMINAL_CLASSES):
        """For tilt Copy/Paste (R35): "unknown", "terminal" or "app"."""
        if not self.known:
            return "unknown"
        return "terminal" if is_terminal(self.window_class(self.active), terminal_classes) else "app"

    def snapshot(self):
        return (self.known, self.game_focused(), self.active_class())

    # -- reports --
    def on_report(self, d):
        """Apply one report from the KWin script. Returns True if the picture changed."""
        if not isinstance(d, dict):
            return False
        before = self.snapshot()
        kind = str(d.get("kind") or "")
        load = d.get("load")
        w = d.get("w") if isinstance(d.get("w"), dict) else {}
        if kind.startswith("startup"):
            self.load = load
            self.awaiting_startup = False
            self.known = True
            self.active = None if (w.get("none") or self.ignorable(w)) else w
        else:
            if self.awaiting_startup or load != self.load:
                return False                    # stale report from an old script
            if kind in ("activated", "activity"):
                if self.ignorable(w):
                    return False
                self.known = True
                self.active = None if w.get("none") else w
            elif kind == "removed":
                if self.active and w.get("id") and w.get("id") == self.active.get("id"):
                    self.active = None
            else:
                return False
        return self.snapshot() != before


def wanted_profile(focus, hold_sc=False):
    """hold_sc: the Test screen's "Test the VerseBind bound keys" switch (R27)."""
    return PROFILE_SC if (hold_sc or focus.game_focused()) else PROFILE_DESKTOP


# --------------------------------------------------------------------------
# Game process (R18): "closed" = process gone for about 10 s
# --------------------------------------------------------------------------

def is_game_cmdline(cmdline, game_process="starcitizen.exe"):
    c = (cmdline or "").lower()
    return game_process.lower() in c and "rsi launcher" not in c


class GameProcess:
    def __init__(self, closed_after_s=10.0):
        self.closed_after = float(closed_after_s)
        self.last_seen = None

    def update(self, seen, now):
        if seen:
            self.last_seen = now

    def running(self, now):
        return self.last_seen is not None and (now - self.last_seen) < self.closed_after


def game_state(focus, proc, now):
    if focus.game_focused():
        return "focused"
    if proc.running(now):
        return "in background"
    return "not running"


# --------------------------------------------------------------------------
# Keyboard profile timing (R32, R33)
# --------------------------------------------------------------------------

class ProfilePlanner:
    """Decides when the keyboard profile should be switched."""

    def __init__(self, settle_s=0.35):
        self.settle = float(settle_s)
        self.current = None          # None = not known, so the next due() is True
        self.wanted = PROFILE_DESKTOP
        self.changed_at = float("-inf")
        # 1.1.0 (Nov 24): a press of the K100's profile key is a choice for that moment.
        # VerseBind leaves it alone until the next click into or out of the game (or the Test
        # screen's switch), then takes over again.
        self.manual = False

    def want(self, profile, now):
        if profile != self.wanted:
            self.wanted = profile
            self.changed_at = now
            self.manual = False

    def due(self, now):
        return not self.manual and self.wanted != self.current and (now - self.changed_at) >= self.settle

    def done(self, profile):
        self.current = profile
        self.manual = False

    def force(self):
        self.current = None
        self.manual = False

    def seen(self, profile):
        """The keyboard was seen in `profile` without VerseBind switching it (the profile key).
        True if that changes what VerseBind knew."""
        if self.current is None or profile == self.current:
            return False
        self.current = profile
        self.manual = profile != self.wanted
        return True


def version_lines(version=None):
    """Help > About (Nov 24): ("1.1", "1.1.0", "11-24-2026") from VERSION "1.1.0 (2026-11-24)"."""
    m = re.match(r"^\s*(\d+)\.(\d+)(\.\d+)?\s*\((\d{4})-(\d{2})-(\d{2})\)", version or VERSION)
    if not m:
        return (version or VERSION), (version or VERSION), ""
    build = "%s.%s%s" % (m.group(1), m.group(2), m.group(3) or ".0")
    return "%s.%s" % (m.group(1), m.group(2)), build, "%s-%s-%s" % (m.group(5), m.group(6), m.group(4))


def build_number(version=None):
    """"1.1.0" from VERSION: what the installer's file name carries."""
    return version_lines(version)[1]


INSTALLER_NAME = "versebind_install_%s.py" % build_number()     # 1.1.0: the version is in the name 
# 1.3.0 (Nov 26): each build comes in ~/VerseBind/Version x.y.z/ (installer and source; the installer adds
# User Documentation there), so commands point at that folder
INSTALLER_DIR = '~/VerseBind/"Version %s"/' % build_number()
INSTALLER_CMD = "python3 " + INSTALLER_DIR + INSTALLER_NAME

# Help > Terminal commands, and the "Terminal commands" document the installer puts in the user documents
# folder (1.1.0), so the commands are at hand even when the window won't open. (Text may hold &amp; and <code>.)
TERMINAL_COMMANDS = [
    ("Everyday", [
        ("versebind status", "What VerseBind sees right now: game, keyboard profile, Click &amp; Hold, sprint, "
                             "anti-AFK, devices, Naga keypad, screen lock and sleep, theme, version."),
        ("versebind start", "Start VerseBind and open its window (also after an emergency stop, or after it gave up "
                            "restarting)."),
        ("versebind stop", "Emergency stop, same as Ctrl+Shift+Esc: lets go of everything and puts the keyboard back "
                           "in the Desktop profile."),
        ("versebind quit", "Stop VerseBind normally, like the Quit VerseBind button."),
        ("versebind window", "Open the VerseBind window (same as the KDE menu entry)."),
        ("versebind antiafk on", "Turn anti-AFK on, like the button on the Status page."),
        ("versebind antiafk off", "Turn anti-AFK off."),
    ]),
    ("Mouse (Naga)", [
        ("versebind mouse", "The Naga: the profiles stored on it, which one is active, the mouse profile integrity "
                            "check, and the DPI and lighting VerseBind sent for the app in front."),
        ("versebind mouse check", "Runs the mouse profile integrity check now: if the VerseBind profile's layout "
                                  "was changed (by Synapse, for example), VerseBind puts it back when writing to the "
                                  "mouse's memory is allowed (Settings > Mouse (Naga)); otherwise it reports the "
                                  "difference."),
        ("versebind mouse backup", "Saves everything stored on the mouse to a file in "
                                   "~/.local/share/versebind/naga-backups."),
    ]),
    ("Backups", [
        ("versebind backup", "Makes a full backup now (every app page, VerseBind's settings, ckb-next's profiles and "
                             "a copy of the Naga's own memory) in ~/VerseBind/Backups. Restoring is done in the "
                             "window: Settings › General › Backup and restore."),
        ("versebind backup list", "The backups in ~/VerseBind/Backups, newest first."),
        ("versebind backup undo", "Undoes the last restore (puts things back as they were just before it)."),
    ]),
    ("Checking and fixing", [
        ("versebind log 200", "The last 200 lines of the log. Change the number for more or fewer; leave it out for "
                              "40."),
        ("versebind check", "Checks the PC setup and prints PASS, FAIL or CHECK BY EYE for each part, with the "
                            "rebuild-guide step to redo. Saves a report you can include in a help request."),
        ("versebind check --fix", "The same check, then each problem explained step by step, with the safe fixes "
                                  "offered (it asks before changing anything)."),
        ("versebind check --full", "After a rebuild: the check, then a guided test of every K100 key in both "
                                   "profiles, the key lights, the Naga keypad and tilt (about 5 minutes)."),
        ("versebind reload-focus", "Reloads the focus script into KDE, if the game isn't being recognised."),
        ("versebind help", "The list of commands."),
    ]),
    ("Tests (used while building VerseBind)", [
        ("versebind notify-test", "A test notification after 10 seconds (add a number for another delay)."),
        ("versebind crash-test", "Kills the engine, like a real crash; it restarts by itself (add a number of "
                                 "seconds to wait first)."),
        ("versebind window-crash-test", "Force-closes the window; the engine keeps running."),
        ("versebind freeze-test", "Freezes the engine on purpose; the watchdog closes and restarts it."),
        ("versebind restart-limit-test", "Crashes it repeatedly until it stops restarting (then use the "
                                         "<code>versebind start</code> command to start it again)."),
    ]),
    ("Installing", [
        (INSTALLER_CMD, "Install or update (settings are kept). Each version's installer has its version in its "
                        "name and comes in its own Version folder (if you copied it into Downloads instead, use "
                        "~/Downloads/ in front of its name)."),
        (INSTALLER_CMD + " --check", "Check the setup only."),
        (INSTALLER_CMD + " --uninstall", "Remove VerseBind completely."),
    ]),
]


def terminal_markdown():
    """The Terminal commands document (Markdown), from the same list as Help > Terminal commands."""
    def plain(t):
        return re.sub(r"</?code>", "`", t).replace("&amp;", "&")
    out = ["# VerseBind %s: terminal commands" % version_lines()[0], "",
           "The same commands as Help > Terminal commands in the VerseBind window, kept here so you have them "
           "even when the window won't open. Type them in a terminal (Konsole). If `versebind` isn't found, "
           "use `~/.local/bin/versebind` instead.", "",
           "If VerseBind won't start at all: try `versebind start`, then `versebind check --fix`, and keep "
           "`versebind log 200` for a help request.", ""]
    for head, rows in TERMINAL_COMMANDS:
        out += ["## " + head, "", "| Command | What it does |", "|---|---|"]
        for cmd, desc in rows:
            out.append("| `%s` | %s |" % (cmd, plain(desc).replace("|", "\\|")))
        out.append("")
    out.append("Version %s, build %s, %s." % version_lines())
    return "\n".join(out) + "\n"


CKB_KEY_WORDS = {"lctrl": "Ctrl", "rctrl": "Right Ctrl", "lshift": "Shift", "rshift": "Right Shift", "lalt": "Alt",
                 "ralt": "Right Alt", "lwin": "Meta", "rwin": "Right Meta", "numlock": "NumLk", "enter": "Enter",
                 "space": "Space", "esc": "Esc", "tab": "Tab", "up": "Up", "down": "Down", "left": "Left",
                 "right": "Right"}


def ckb_key_word(k):
    k = k.strip()
    if k in CKB_KEY_WORDS:
        return CKB_KEY_WORDS[k]
    if re.match(r"^f\d+$", k) or re.match(r"^g\d$", k):
        return k.upper()
    return k.upper() if len(k) == 1 else k.capitalize()


def ckb_bindings(text):
    """1.4.0 (Nov 27): what ckb-next makes each special key do, read (never written) from ckb-next.conf.
    Returns {profile name: {key ("G1".."G6", "NumLk", "F10"): {"kind": "macro"|"key", "name", "keys"}}}.
    A key ckb-next leaves alone isn't listed. Macro text: "$macro:<presses>:<?>:<name>:<presses>"."""
    names, binds = {}, {}
    for line in (text or "").splitlines():
        m = re.match(r"^(.*)\\(\d+)\\Name=(.*?)\s*$", line)
        if m:
            names[(m.group(1), m.group(2))] = m.group(3)
            continue
        m = re.match(r"^(.*)\\(\d+)\\Binding\\Keys\\(\w+)=(.*?)\s*$", line)
        if m:
            binds.setdefault((m.group(1), m.group(2)), {})[m.group(3)] = m.group(4).strip('"')
    out = {}
    for mode, keys in binds.items():
        prof = names.get(mode, "?")
        d = out.setdefault(prof, {})
        for k, v in keys.items():
            nice = {"numlock": "NumLk", "f10": "F10"}.get(k, k.upper() if re.match(r"^g\d$", k) else None)
            if not nice:
                continue
            if v.startswith("$macro:"):
                parts = v[len("$macro:"):].split(":")
                seq = parts[0] if parts else ""
                name = parts[2] if len(parts) > 2 else ""
                down = [ckb_key_word(s[1:].split("=")[0]) for s in seq.split(",") if s.startswith("+")]
                d[nice] = {"kind": "macro", "name": name, "keys": " + ".join(down)}
            else:
                d[nice] = {"kind": "key", "name": "", "keys": ckb_key_word(v)}
    return out


COLOUR_WORDS = [("white", (255, 255, 255)), ("black", (0, 0, 0)), ("red", (255, 0, 0)), ("orange", (255, 140, 0)),
                ("yellow", (255, 220, 0)), ("green", (0, 200, 0)), ("cyan", (0, 220, 255)),
                ("light blue", (85, 170, 255)), ("blue", (0, 70, 255)), ("purple", (150, 60, 255)),
                ("pink", (255, 80, 200))]


def colour_word(hex_colour):
    """The nearest plain colour name for #rrggbb (for the Status keyboard Lighting line)."""
    h = (hex_colour or "").lstrip("#")[-6:]
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return ""
    return min(COLOUR_WORDS, key=lambda w: sum((a - c) ** 2 for a, c in zip(w[1], (r, g, b))))[0]


def ckb_lighting(text):
    """1.5.0 (Nov 29): each ckb-next profile's lighting, read from ckb-next.conf.
    {profile name: {"effect": "Static" or the animation names, "colour": "#rrggbb" (most keys)}}.
    VerseBind's own NumLk/G3/G4 light animations ("Pipe") don't count as an effect."""
    names, colours, anims = {}, {}, {}
    for line in (text or "").splitlines():
        m = re.match(r"^(.*)\\(\d+)\\Name=(.*?)\s*$", line)
        if m:
            names[(m.group(1), m.group(2))] = m.group(3)
            continue
        m = re.match(r"^(.*)\\(\d+)\\Lighting\\Keys\\\w+=\"?(#[0-9a-fA-F]{6,8})\"?\s*$", line)
        if m:
            colours.setdefault((m.group(1), m.group(2)), []).append(m.group(3)[-6:].lower())
            continue
        m = re.match(r"^(.*)\\(\d+)\\Lighting\\Animations\\[^\\]+\\Name=(.*?)\s*$", line)
        if m:
            anims.setdefault((m.group(1), m.group(2)), []).append(m.group(3))
    out = {}
    for mode, prof in names.items():
        own = [a for a in anims.get(mode, []) if a.lower() != "pipe"]
        seen = []
        for a in own:
            if a not in seen:
                seen.append(a)
        cols = colours.get(mode, [])
        top = max(set(cols), key=cols.count) if cols else ""
        out[prof] = {"effect": ", ".join(seen) if seen else "Static", "colour": ("#" + top) if top else ""}
    return out


def ckb_current_mode(text):
    """The active profile (mode) name in ckb-next.conf's text, or None. ckb-next saves it about
    5 to 7 s after a change (probe, Nov 24), so this is only the back-up sign."""
    guids, names, current = {}, {}, None
    for line in (text or "").splitlines():
        m = re.match(r"^(.*)\\(\d+)\\GUID=(\{.*\})\s*$", line)
        if m:
            guids[(m.group(1), m.group(2))] = m.group(3).upper()
            continue
        m = re.match(r"^(.*)\\(\d+)\\Name=(.*?)\s*$", line)
        if m:
            names[(m.group(1), m.group(2))] = m.group(3)
            continue
        m = re.match(r"^.*\\CurrentMode=(\{.*\})\s*$", line)
        if m:
            current = m.group(1).upper()
    if current is None:
        return None
    for k, g in guids.items():
        if g == current:
            return names.get(k)
    return None


# --------------------------------------------------------------------------
# Toggles and anti-AFK (R5-R8, R11, R12, R16-R19, R23, R37, R44)
#
# The Controller never touches a device. Every method returns a list of
# "effects" that the engine carries out:
#   ("press", [codes])  ("release", [codes])   virtual keyboard/mouse
#   ("move", dx, dy)                            virtual mouse, one small step (R19)
#   ("light", "NumLk"|"G3"|"G4", on)            key light (only in the Star Citizen profile)
#   ("notify", title, body[, urgency])          KDE notification
#   ("log", text)
#   ("sleep_block", on)                         R23
#   ("persist",)                                anti-AFK state changed: save it for a restart (R44)
#   ("event", text)                             a pop-up line for the window
# Stage 2 (NagaKeypad) adds:
#   ("pass", code, value)                       the Naga's own key, passed on unchanged (R15)
#   ("scroll", n)                               virtual mouse wheel, n clicks (R14)
#   ("tap", [codes])                            press in order, release in reverse (Copy/Paste, R35)
#   ("slot", kind or None)                      the "wrong profile" warning (R36)
#
# Stage 3 (Nov 19): no notification for things already obvious (held click,
# sprint, anti-AFK turned on or off by him). The non-obvious ones stay: the game closed
# so anti-AFK turned off, restarted after a problem, emergency stop, wrong Naga profile.
# --------------------------------------------------------------------------

class Controller:
    def __init__(self, settings):
        self.s = settings
        self.held = False                # NumLk: Click & Hold
        self.held_button = None
        self.sprint = False              # G3
        self.sprint_keys = []
        self.afk = False                 # G4
        self.armed = False               # the game has run since anti-AFK went on (R18)
        self.last_input = 0.0
        self.last_nudge = None
        self.nudging = None              # {"start", "plan", "i"} while a nudge is under way
        self.nudges = 0
        self.motion = []                 # (time, units) for the jitter filter
        self.afk_since = None

    # ---------- helpers ----------
    def _lights(self, which=None):
        out = []
        for name, on in (("NumLk", self.held), ("G3", self.sprint), ("G4", self.afk)):
            if which is None or name == which:
                out.append(("light", name, on))
        return out

    def light_states(self):
        return {"NumLk": self.held, "G3": self.sprint, "G4": self.afk}

    def _release_held(self, why):
        if not self.held:
            return []
        self.held = False
        b = self.held_button
        self.held_button = None
        return [("release", [b]), ("log", "Click & Hold off (%s)" % why)] + self._lights("NumLk")

    def _release_sprint(self, why):
        if not self.sprint:
            return []
        self.sprint = False
        keys = self.sprint_keys
        self.sprint_keys = []
        return [("release", list(reversed(keys))), ("log", "Sprint off (%s)" % why)] + self._lights("G3")

    def _abort_nudge(self, now, why):
        """R19: a nudge that is out stays out (the move back is skipped)."""
        if not self.nudging:
            return []
        self.nudging = None
        self.last_nudge = now
        return [("log", "Nudge stopped (%s); the move back was skipped" % why)]

    # ---------- the action keys (R5, R10, R17; R53: named actions) ----------
    def on_fkey(self, code, focused, now):
        action = FKEY_ACTIONS.get(code)
        name = FKEY_NAMES.get(code)
        if action is None:
            return []
        if not focused:
            return [("log", "%s pressed while the game is not focused: ignored (R5)" % name)]
        return self.do_action(action, now)

    def do_action(self, action, now, opts=None):
        """opts (1.4.0): the app page's binding, which says what Sprint holds ("keys") and what Click & Hold
        holds ("button"); the old one-for-all settings are the fallback."""
        opts = opts or {}
        if action == "click_hold":
            if self.held:
                return self._release_held("NumLk")
            self.held = True
            self.held_button = int(opts.get("button") or self.s["click_button"])
            return [("press", [self.held_button]),
                    ("log", "Click & Hold on (%s)" % key_choice_name(self.held_button))] + self._lights("NumLk")
        if action == "sprint":
            if self.sprint:
                return self._release_sprint("G3")
            self.sprint = True
            self.sprint_keys = [int(k) for k in (opts.get("keys") or self.s["sprint_keys"])]
            return [("press", list(self.sprint_keys)),
                    ("log", "Sprint on (%s)" % " + ".join(key_choice_name(k) for k in self.sprint_keys))] + \
                self._lights("G3")
        if action == "antiafk":
            return self.set_afk(not self.afk, now, "G4", game_running=None)
        return []

    # ---------- anti-AFK on/off (R16-R18, R22, R23) ----------
    def set_afk(self, on, now, source, game_running=None, quiet=False):
        """Turning anti-AFK on or off by hand sends no notification (Stage 3): the title-bar badge, the
        G4 light and the card already show it. Callers with a non-obvious reason send their own."""
        if on == self.afk:
            return []
        out = []
        if on:
            self.afk = True
            self.afk_since = now
            self.last_input = now
            self.last_nudge = None
            self.nudging = None
            self.nudges = 0
            if game_running:
                self.armed = True
            out += [("sleep_block", True), ("log", "Anti-AFK on (%s)" % source)]
        else:
            out += self._abort_nudge(now, "anti-AFK turned off")
            self.afk = False
            self.armed = False
            self.afk_since = None
            out += [("sleep_block", False), ("log", "Anti-AFK off (%s)" % source)]
        return out + self._lights("G4") + [("persist",)]

    def restore_afk(self, armed, now):
        """R44: after an automatic restart anti-AFK comes back on (held click and sprint stay off)."""
        out = self.set_afk(True, now, "restored after the restart", quiet=True)
        self.armed = bool(armed)
        return out + [("notify", "Anti-AFK is still on", "VerseBind restarted after a problem and turned "
                       "anti-AFK back on. Held click and sprint are off.", 2)]   # critical: shows over the game

    # ---------- the game (R7, R8, R18) ----------
    def on_focus(self, focused, now):
        if focused:
            return []
        return (self._release_held("left the game") + self._release_sprint("left the game") +
                self._abort_nudge(now, "left the game"))

    def on_game_running(self, running, now):
        if running:
            if self.afk and not self.armed:
                self.armed = True
                return [("persist",)]
            return []
        if self.afk and self.armed:
            out = self.set_afk(False, now, "Star Citizen closed", quiet=True)
            return out + [("notify", "Anti-AFK off", "Star Citizen closed, so anti-AFK turned off. "
                           "The PC may lock and sleep normally again.")]
        return []

    # ---------- my own input (R11, R12, R19, R37) ----------
    def on_input(self, kind, code, value, now):
        """kind: "k100" (ckb-next virtual keyboard), "naga-key", "naga-button", "naga-wheel", "naga-move".
        value: for keys/buttons 1 press, 0 release, 2 repeat; for moves the amount."""
        out = []
        if kind == "naga-move":
            self.motion = [(t, v) for t, v in self.motion if now - t < 0.5]
            self.motion.append((now, abs(value)))
            if sum(v for _t, v in self.motion) < self.s["jitter_units"]:
                return []                                    # tiny sensor jitter (R37)
            self.motion = []
        elif kind in ("k100", "naga-key", "naga-button"):
            if value == 1:
                if kind == "naga-button" and self.held and code == self.held_button:
                    out += self._release_held("a real click")          # R11
                if kind == "k100" and self.sprint and code in self.sprint_keys:
                    out += self._release_sprint("a real %s tap" % key_choice_name(code))   # R12
        self.last_input = now                                # R37: the countdown starts again
        if self.nudging:
            out += self._abort_nudge(now, "your input")
        self.last_nudge = None
        return out

    # ---------- the clock (R19, R20) ----------
    def nudge_plan(self):
        """R19 (Nov 18): the nudge traces a small circle, as wide as the nudge amount, and ends
        exactly where it started (the steps add up to zero, so the view doesn't drift).
        Returns [(seconds after the start, dx, dy), ...]."""
        move = int(self.s["afk_move"])
        n = max(4, int(self.s["nudge_steps"]))
        step = float(self.s["nudge_step_s"])
        r = move / 2.0
        pts = []
        for i in range(n + 1):                    # start on the circle's left edge, go round once
            a = 2 * math.pi * i / n
            pts.append((round(r - r * math.cos(a)), round(-r * math.sin(a))))
        pts[-1] = (0, 0)
        plan = []
        for i in range(1, n + 1):
            dx, dy = pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]
            if dx or dy:
                plan.append(((i - 1) * step, dx, dy))
        return plan

    def tick(self, focused, now):
        if not self.afk:
            return []
        if self.nudging:
            if not focused:
                return self._abort_nudge(now, "left the game")
            n = self.nudging
            out = []
            while n["i"] < len(n["plan"]) and now - n["start"] >= n["plan"][n["i"]][0] - 1e-9:
                out.append(("move", n["plan"][n["i"]][1], n["plan"][n["i"]][2]))
                n["i"] += 1
            if n["i"] >= len(n["plan"]):
                self.nudging = None
                self.last_nudge = now
            return out
        if not focused:
            return []
        if self.next_nudge_in(now) <= 0:
            self.nudging = {"start": now, "plan": self.nudge_plan(), "i": 0}
            self.nudges += 1
            return [("log", "Anti-AFK nudge %d (a circle %d units across)" % (self.nudges, self.s["afk_move"]))] + \
                self.tick(focused, now)
        return []

    def next_nudge_in(self, now):
        if self.last_nudge is None:
            return self.s["afk_start_after_s"] - (now - self.last_input)
        return self.s["afk_every_s"] - (now - self.last_nudge)

    def afk_status(self, focused, now):
        if not self.afk:
            return {"state": "off"}
        if self.nudging:
            return {"state": "nudging", "nudges": self.nudges}
        if not focused:
            return {"state": "waiting", "nudges": self.nudges}
        first = self.last_nudge is None
        return {"state": "countdown", "next_s": max(0, round(self.next_nudge_in(now), 1)),
                "of_s": self.s["afk_start_after_s"] if first else self.s["afk_every_s"],
                "first": first, "nudges": self.nudges}

    def release_all(self, why):
        return self._release_held(why) + self._release_sprint(why)


# --------------------------------------------------------------------------
# Stage 2's NagaKeypad (the Linux profile's 1-9, 0, -, =) and SlotWatch (guessing the profile from what the
# mouse sent) were replaced in 1.2.0 by NagaMapper (the app pages) and by reading the profile from the mouse.
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# 1.2.0 (Mouse control update, Nov 25): app pages and the Naga's buttons
#
# The Naga stays on its VerseBind profile. VerseBind writes its own layout onto that profile
# (thumbs F13-F24, tilts 102nd key / keypad =), takes over the mouse's keypad part, and turns
# each button into what the focused app's page says. Each app page also has DPI and lighting,
# which the engine sends to the mouse's live settings when the app gets focus.
# --------------------------------------------------------------------------

# (id, name, short name for the button grid)
# ====================================================================================================
# HARDWARE-SPECIFIC (3 of 4 places; see CUSTOMIZING.md): the buttons and keys the app pages offer, for the
# Naga (NAGA_BTNS) and the K100 (K100_BTNS, K100_CKB_KEYS). The Keyboard page's key list is KBD_KEYS / KBD_CKB
# in versebind_window.py (class AppPage).
# ====================================================================================================
NAGA_BTNS = [("t%d" % n, "Thumb %d" % n, str(n)) for n in range(1, 13)] + [
    ("tl", "Tilt left", "Tilt L"), ("tr", "Tilt right", "Tilt R"), ("wc", "Wheel click", "Wheel"),
    ("wu", "Wheel up", "Wheel up"), ("wd", "Wheel down", "Wheel down"), ("d1", "DPI button 1", "DPI +"),
    ("d2", "DPI button 2", "DPI −"), ("lb", "Left button", "Left"), ("rb", "Right button", "Right")]
# 1.3.0 (Nov 26): the K100 keys ckb-next makes send a spare F key; each app page says what they do.
# (id, name, short name, the F key ckb-next sends). The key also reaches the app itself (VerseBind only listens
# to the K100), which is harmless: games don't use F13-F17.
K100_BTNS = [("kNumLk", "NumLk", "NumLk", KEY_F15), ("kG2", "G2", "G2", KEY_F16), ("kG3", "G3", "G3", KEY_F13),
             ("kG4", "G4", "G4", KEY_F14), ("kG5", "G5", "G5", KEY_F17)]
K100_CODE = {b: c for b, _n, _s, c in K100_BTNS}
K100_BY_CODE = {c: b for b, _n, _s, c in K100_BTNS}
K100_KINDS = ["key", "keylock", "keyrepeat", "sequence", "click", "hold", "toggle", "taphold", "media", "action",
              "off", "pass"]
# Set inside ckb-next (macros the keyboard types by itself): shown on the Keyboard page, not changeable there
K100_CKB_KEYS = ["G1", "G6", "F10"]
BTN_NAME = {b: n for b, n, _s in NAGA_BTNS}
BTN_NAME.update({b: "K100 %s" % n for b, n, _s, _c in K100_BTNS})
BTN_NAME["pb"] = "Profile button (underneath)"
BTN_SHORT = {b: s for b, _n, s in NAGA_BTNS}
BTN_SHORT.update({b: s for b, _n, s, _c in K100_BTNS})
KEYPAD_BTNS = ["t%d" % n for n in range(1, 13)] + ["tl", "tr"]         # on the mouse's keyboard part
POINTER_BTNS = ["wc", "wu", "wd", "lb", "rb"]                          # on its pointer part (with the movement)
MOUSE_ONLY_BTNS = ["d1", "d2"]                                         # handled inside the mouse (DPI)
BTN_CODES = {"lb": BTN_LEFT, "rb": BTN_RIGHT, "wc": BTN_MIDDLE}


def code_to_btn(code, mouse=MOUSE):
    """A key from the Naga's keyboard part -> button id (VerseBind layout), or None."""
    for n, c in mouse["keypad"].items():
        if c == code:
            return "t%d" % n
    for side, (_mod, key) in mouse["tilt"].items():
        if key == code:
            return "tl" if side == "left" else "tr"
    return None


def btn_sends(bid, mouse=MOUSE):
    """What the mouse itself sends for a button on the VerseBind profile (or ckb-next for a K100 key)."""
    if bid in K100_CODE:
        return key_label(K100_CODE[bid])
    if bid.startswith("t") and bid[1:].isdigit():
        return mouse["keypad_labels"][int(bid[1:])]
    return {"tl": mouse["tilt_labels"]["left"], "tr": mouse["tilt_labels"]["right"], "wc": "middle click",
            "wu": "wheel up", "wd": "wheel down", "d1": "DPI up (inside the mouse)",
            "d2": "DPI down (inside the mouse)", "lb": "left click", "rb": "right click",
            "pb": "a profile switch (inside the mouse)"}.get(bid, "?")


BTN_CHOICES = [(BTN_LEFT, "Left button"), (BTN_RIGHT, "Right button"), (BTN_MIDDLE, "Middle button"),
               (BTN_SIDE, "Side button (Mouse4)"), (BTN_EXTRA, "Extra button (Mouse5)")]
BTN_WORD = {BTN_LEFT: "Left", BTN_RIGHT: "Right", BTN_MIDDLE: "Middle", BTN_SIDE: "Mouse4", BTN_EXTRA: "Mouse5"}
MEDIA_KEYS = [("volup", "Volume up", 115), ("voldown", "Volume down", 114), ("mute", "Mute", 113),
              ("playpause", "Play / pause", 164), ("next", "Next track", 163), ("prev", "Previous track", 165),
              ("stop", "Stop", 166)]
MEDIA_CODE = {k: c for k, _n, c in MEDIA_KEYS}
MEDIA_NAME = {k: n for k, n, _c in MEDIA_KEYS}
VB_ACTIONS = [("copy", "Copy (terminal-safe)"), ("paste", "Paste (terminal-safe)"),
              ("antiafk", "Anti-AFK on / off"), ("click_hold", "Click & Hold on / off"),
              ("sprint", "Sprint on / off"), ("estop", "Emergency stop")]
VB_ACTION_NAME = dict(VB_ACTIONS)

# The app page's "In this app the button…" list (mockup, Nov 25), in order
# 1.4.0 (Nov 27): four more kinds ckb-next can't do, for K100 keys and Naga buttons alike, so every
# option is there when a new app or game comes along: keylock, keyrepeat, sequence, taphold.
ACTION_KINDS = [("key", "Presses a key or key combination"),
                ("keylock", "Holds a key or combination down until pressed again"),
                ("keyrepeat", "Repeats a key or combination while held"),
                ("sequence", "Types a sequence of keys, with pauses"),
                ("click", "Clicks a mouse button"),
                ("repeat", "Repeats a mouse button or wheel while held"), ("hold", "Holds a mouse button while held"),
                ("toggle", "Toggles a hold"),
                ("taphold", "One thing on a quick tap, another when held"),
                ("dpi", "Changes DPI"), ("media", "Media key"),
                ("action", "VerseBind action (anti-AFK, sprint, emergency stop…)"), ("off", "Does nothing (blocked)"),
                ("pass", "Passes through unchanged")]
NEW_KINDS_140 = ["keylock", "keyrepeat", "sequence", "taphold"]
TAPHOLD_KINDS = ["key", "keylock", "click", "media", "action"]     # what a tap or a hold can do
SEQ_MAX_STEPS = 12
SEQ_MAX_WAIT_MS = 5000
ACTION_KIND_NAME = dict(ACTION_KINDS)
REPEAT_WHAT = [("wheel_up", "Wheel up"), ("wheel_down", "Wheel down"), ("btn_left", "Left button"),
               ("btn_right", "Right button"), ("btn_middle", "Middle button")]
REPEAT_CODE = {"btn_left": BTN_LEFT, "btn_right": BTN_RIGHT, "btn_middle": BTN_MIDDLE}
LIGHT_ZONES = [("logo", "Logo"), ("scroll", "Scroll wheel"), ("side", "Right side")]
LIGHT_EFFECTS = [("static", "Static colour"), ("spectrum", "Spectrum cycling"), ("off", "Off")]
POLLING_CHOICES = [1000, 500, 250, 125]
MAX_APPS = 20
APP_NAME_MAX = 40

# Keys offered for "Presses a key or key combination": modifiers, then the key
MOD_KEYS = [(29, "Ctrl"), (42, "Shift"), (56, "Alt"), (125, "Meta")]


def btn_kinds(bid):
    """Which kinds of binding a button can have."""
    if bid in MOUSE_ONLY_BTNS:
        return ["onmouse"]
    if bid in K100_CODE:
        return list(K100_KINDS)
    if bid in ("wu", "wd"):
        return ["key", "click", "dpi", "media", "action", "off", "pass"]
    return [k for k, _n in ACTION_KINDS]


def keys_text(keys):
    return "+".join({29: "Ctrl", 42: "Shift", 56: "Alt", 125: "Meta", 97: "Right Ctrl", 54: "Right Shift",
                     100: "Right Alt"}.get(k, key_label(k)) for k in keys)


def binding_text(b, short=False):
    """What a binding does, in words. short: the app page's button grid (Blocked, Scroll up, Tab ...)."""
    b = b or {}
    do = b.get("do")
    if do == "key":
        return keys_text(b.get("keys") or [])
    if do == "keylock":
        k = keys_text(b.get("keys") or [])
        return "%s lock" % k if short else "%s held down until pressed again" % k
    if do == "keyrepeat":
        k = keys_text(b.get("keys") or [])
        return "%s rpt" % k if short else "%s repeated while held (%d a second)" % (k, b.get("rate", 9))
    if do == "sequence":
        steps = b.get("steps") or []
        if short:
            return "Sequence"
        return "Sequence: " + ", ".join(keys_text(s.get("keys") or []) + (
            " (wait %s)" % fmt_ms(s["wait_ms"]) if s.get("wait_ms") else "") for s in steps)
    if do == "taphold":
        if short:
            return "Tap / hold"
        return "Tap: %s \u00b7 hold %s: %s" % (binding_text(b.get("tap")), fmt_ms(b.get("hold_ms", 500)),
                                              binding_text(b.get("hold")))
    if do == "click":
        w = BTN_WORD.get(b.get("button"), "?")
        return w if short else "%s click" % w
    if do == "repeat":
        what = b.get("what")
        rate = b.get("rate", 9)
        if what in ("wheel_up", "wheel_down"):
            d = "up" if what == "wheel_up" else "down"
            return "Scroll %s" % d if short else "Scroll %s while held (%d a second)" % (d, rate)
        w = dict(REPEAT_WHAT).get(what, "?")
        return "%s rpt" % w.split()[0] if short else "%s clicks while held (%d a second)" % (w, rate)
    if do == "hold":
        w = BTN_WORD.get(b.get("button"), "?")
        return w if short else "%s click, held while pressed" % w
    if do == "toggle":
        w = BTN_WORD.get(b.get("button"), "?")
        return "%s lock" % w if short else "%s held on / off (press again to let go)" % w
    if do == "dpi":
        nxt = b.get("step") != "prev"
        return ("Next stage" if nxt else "Prev stage") if short else "DPI: %s stage" % ("next" if nxt else "previous")
    if do == "media":
        return MEDIA_NAME.get(b.get("media"), "Media")
    if do == "action":
        a = b.get("action")
        if short:
            return {"copy": "Copy", "paste": "Paste", "antiafk": "Anti-AFK", "click_hold": "Click&Hold",
                    "sprint": "Sprint", "estop": "E-stop"}.get(a, "Action")
        if a == "copy":
            return "Copy (one per press; Ctrl+Shift+C in terminals)"
        if a == "paste":
            return "Paste (one per press; Ctrl+Shift+V in terminals)"
        if a == "sprint" and b.get("keys"):
            return "Sprint on / off (holds %s)" % keys_text(b["keys"])
        if a == "click_hold" and b.get("button"):
            return "Click & Hold on / off (holds %s)" % BTN_WORD.get(b["button"], "?")
        return VB_ACTION_NAME.get(a, "VerseBind action")
    if do == "off":
        return "Blocked" if short else "Off"
    if do == "onmouse":
        return "On mouse" if short else "Changes DPI (inside the mouse)"
    return "Normal" if short else "Normal (passes through)"


def page_defaults(kind, s=None):
    """The two pages every install starts with, built from the 1.1.2 settings so nothing changes for an existing install:
    "desktop" (thumbs type 1-9, 0, -, =; tilts Copy / Paste) and "sc" (scroll buttons, 10 = Tab, the rest
    blocked; tilts a held middle click)."""
    s = s or DEFAULT_SETTINGS
    up, down = (s.get("scroll_buttons") or [9, 12])[:2]
    rate = int(s.get("scroll_speed") or 9)
    b = {}
    if kind == "desktop":
        for n in range(1, 13):
            b["t%d" % n] = {"do": "key", "keys": [n + 1]}
        if s.get("tilt_copy_paste", True):
            b["tl"] = {"do": "action", "action": "copy"}
            b["tr"] = {"do": "action", "action": "paste"}
        else:
            b["tl"] = {"do": "key", "keys": [KEY_LEFTCTRL, KEY_C]}
            b["tr"] = {"do": "key", "keys": [KEY_LEFTCTRL, KEY_V]}
    else:
        for n in range(1, 13):
            if n == up:
                b["t%d" % n] = {"do": "repeat", "what": "wheel_up", "rate": rate}
            elif n == down:
                b["t%d" % n] = {"do": "repeat", "what": "wheel_down", "rate": rate}
            elif n == MOUSE["tab_button"]:
                b["t%d" % n] = {"do": "key", "keys": [KEY_TAB]}
            else:
                b["t%d" % n] = {"do": "off"}
        b["tl"] = {"do": "hold", "button": BTN_MIDDLE}
        b["tr"] = {"do": "hold", "button": BTN_MIDDLE}
    for bid in POINTER_BTNS:
        b[bid] = {"do": "pass"}
    for bid in MOUSE_ONLY_BTNS:
        b[bid] = {"do": "onmouse"}
    keys = k100_defaults(kind)
    if kind == "desktop":
        return {"id": "desktop", "name": "Desktop", "window": "", "k100": PROFILE_DESKTOP, "antiafk": False,
                "bindings": b, "keys": keys,
                "dpi": {"stages": [400, 800, 1600, 3200, 6400], "active": 2, "polling": 1000},
                "light": {z: {"effect": "spectrum", "colour": "#ffffff", "bright": 255} for z, _n in LIGHT_ZONES}}
    return {"id": "sc", "name": "Star Citizen", "window": (s.get("game_class") or "starcitizen.exe").lower(),
            "k100": PROFILE_SC, "antiafk": True, "bindings": b, "keys": keys,
            "dpi": {"stages": [400, 800, 1600, 3200, 6400], "active": 2, "polling": 1000},
            "light": {z: {"effect": "static", "colour": "#4d9bff", "bright": 200} for z, _n in LIGHT_ZONES}}


def k100_defaults(kind):
    """The K100 keys on the two first pages, the same as before 1.3.0: in the game NumLk = Click & Hold,
    G3 = sprint, G4 = anti-AFK; G2 and G5 do nothing yet; on the desktop all of them are left alone."""
    k = {bid: {"do": "pass"} for bid, _n, _s, _c in K100_BTNS}
    if kind != "desktop":
        k["kNumLk"] = {"do": "action", "action": "click_hold"}
        k["kG3"] = {"do": "action", "action": "sprint"}
        k["kG4"] = {"do": "action", "action": "antiafk"}
    return k


def blank_page(name, window, page_id, unset=False):
    """"None (start clean)": every button passes through, factory DPI, spectrum lighting. unset (1.3.0,
    Nov 26): a page made from "None (start clean)" in the window starts with every button "not chosen yet",
    which works like "pass" until something is chosen."""
    p = page_defaults("desktop")
    p.update(id=page_id, name=name, window=window, k100=PROFILE_DESKTOP, antiafk=False)
    p["bindings"] = {bid: ({"do": "onmouse"} if bid in MOUSE_ONLY_BTNS else
                           dict({"do": "pass"}, **({"unset": True} if unset else {}))) for bid, _n, _s in NAGA_BTNS}
    p["keys"] = {bid: dict({"do": "pass"}, **({"unset": True} if unset else {})) for bid, _n, _s, _c in K100_BTNS}
    return p


def _clean_int(v, lo, hi, default):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return default
    return max(lo, min(hi, int(v)))


def _clean_colour(v, default="#ffffff"):
    v = str(v or "").strip().lower()
    if re.match(r"^#[0-9a-f]{6}$", v):
        return v
    return default


def clean_binding(bid, b):
    """A binding as the engine can use it, or None if it makes no sense. Every binding keeps a "layer" field
    (normal / hypershift) for a later Hypershift page (Nov 25: no UI for it yet)."""
    if not isinstance(b, dict):
        return None
    do = b.get("do")
    if do not in btn_kinds(bid):
        return None
    out = {"do": do, "layer": "hypershift" if b.get("layer") == "hypershift" else "normal"}
    if do == "pass" and b.get("unset") is True:
        out["unset"] = True                          # 1.3.0: "not chosen yet" (works like pass)
    desc = " ".join(str(b.get("desc") or "").split())[:60]
    if desc:
        out["desc"] = desc
    if do == "key":
        keys = [int(k) for k in (b.get("keys") or []) if isinstance(k, int) and not isinstance(k, bool) and 0 < k < 256]
        if not keys or len(keys) > 4:
            return None
        out["keys"] = keys
    elif do in ("click", "hold", "toggle"):
        if b.get("button") not in BTN_WORD:
            return None
        out["button"] = int(b["button"])
    elif do == "repeat":
        if b.get("what") not in dict(REPEAT_WHAT):
            return None
        out["what"] = b["what"]
        out["rate"] = _clean_int(b.get("rate"), 1, 40, 9)
    elif do == "dpi":
        out["step"] = "prev" if b.get("step") == "prev" else "next"
    elif do == "media":
        if b.get("media") not in MEDIA_CODE:
            return None
        out["media"] = b["media"]
    elif do == "action":
        if b.get("action") not in VB_ACTION_NAME:
            return None
        out["action"] = b["action"]
        # 1.4.0 (Nov 27): what Sprint and Click & Hold hold is set here, per app page (was one setting)
        # (a page from before 1.4.0 gets them from the old settings in clean_apps)
        if b["action"] == "sprint" and _clean_keys(b.get("keys")):
            out["keys"] = _clean_keys(b.get("keys"))
        elif b["action"] == "click_hold" and b.get("button") in BTN_WORD:
            out["button"] = int(b["button"])
    elif do in ("keylock", "keyrepeat"):
        keys = _clean_keys(b.get("keys"))
        if not keys:
            return None
        out["keys"] = keys
        if do == "keyrepeat":
            out["rate"] = _clean_int(b.get("rate"), 1, 40, 9)
    elif do == "sequence":
        steps = []
        for s in (b.get("steps") or [])[:SEQ_MAX_STEPS]:
            keys = _clean_keys((s or {}).get("keys")) if isinstance(s, dict) else None
            if keys:
                steps.append({"keys": keys, "wait_ms": _clean_int(s.get("wait_ms"), 0, SEQ_MAX_WAIT_MS, 0)})
        if not steps:
            return None
        out["steps"] = steps
    elif do == "taphold":
        subs = {}
        for part in ("tap", "hold"):
            sb = b.get(part)
            if not isinstance(sb, dict) or sb.get("do") not in TAPHOLD_KINDS:
                return None
            c = clean_binding("kG3", sb)            # checked as a K100 key would be (no wheel, no DPI)
            if not c:
                return None
            c.pop("layer", None)
            subs[part] = c
        out.update(subs)
        out["hold_ms"] = _clean_int(b.get("hold_ms"), 200, 1500, 500)
    return out


def _clean_keys(keys):
    keys = [int(k) for k in (keys or []) if isinstance(k, int) and not isinstance(k, bool) and 0 < k < 256]
    return keys if 0 < len(keys) <= 4 else None


def fmt_ms(ms):
    """1.4.0: a pause in words, seconds spelled out (Nov 27)."""
    s = int(ms or 0) / 1000
    return "%s second%s" % (("%g" % s), "" if s == 1 else "s")


def clean_page(p, fallback):
    """One app page, every field checked; anything missing or wrong comes from `fallback`."""
    if not isinstance(p, dict):
        return None
    out = {"id": re.sub(r"[^a-z0-9_-]", "", str(p.get("id") or "").lower())[:24] or None}
    out["name"] = " ".join(str(p.get("name") or "").split())[:APP_NAME_MAX] or fallback["name"]
    out["window"] = str(p.get("window") or "").strip().lower()[:120]
    out["k100"] = p.get("k100") if p.get("k100") in KEYBOARD["profiles"] else fallback["k100"]
    out["antiafk"] = bool(p.get("antiafk")) if isinstance(p.get("antiafk"), bool) else fallback["antiafk"]
    if out.get("id") == "sc":
        out["antiafk"] = True             # 1.5.0 (Nov 29): the game always allows it
    binds = p.get("bindings") if isinstance(p.get("bindings"), dict) else {}
    out["bindings"] = {}
    for bid, _n, _s in NAGA_BTNS:
        c = clean_binding(bid, binds.get(bid))
        out["bindings"][bid] = c if c else dict(fallback["bindings"].get(bid) or {"do": "pass"})
    keys = p.get("keys") if isinstance(p.get("keys"), dict) else None
    fk = fallback.get("keys") or {}
    if keys is None:
        # a page from before 1.3.0: its K100 keys did what the game page's do now if it was a game page
        fk = k100_defaults("desktop" if not out["antiafk"] else "sc")
        keys = {}
    out["keys"] = {}
    for bid, _n, _s, _c in K100_BTNS:
        c = clean_binding(bid, keys.get(bid))
        out["keys"][bid] = c if c else dict(fk.get(bid) or {"do": "pass"})
    d = p.get("dpi") if isinstance(p.get("dpi"), dict) else {}
    stages = [_clean_int(x, 100, 20000, 800) for x in (d.get("stages") or [])][:5]
    if not stages:
        stages = list(fallback["dpi"]["stages"])
    out["dpi"] = {"stages": stages, "active": _clean_int(d.get("active"), 1, len(stages), min(2, len(stages))),
                  "polling": d.get("polling") if d.get("polling") in POLLING_CHOICES else 1000}
    lt = p.get("light") if isinstance(p.get("light"), dict) else {}
    out["light"] = {}
    for z, _n in LIGHT_ZONES:
        e = lt.get(z) if isinstance(lt.get(z), dict) else {}
        f = fallback["light"][z]
        out["light"][z] = {"effect": e.get("effect") if e.get("effect") in dict(LIGHT_EFFECTS) else f["effect"],
                           "colour": _clean_colour(e.get("colour"), f["colour"]),
                           "bright": _clean_int(e.get("bright"), 0, 255, f["bright"])}
    return out


def clean_apps(apps, s=None, migrate=None):
    """The app pages: the Desktop page always first (id "desktop", no window name); ids unique; at most
    MAX_APPS pages. Returns the cleaned list (never empty)."""
    migrate = (s is not None) if migrate is None else migrate
    s = s or DEFAULT_SETTINGS
    desk_d, sc_d = page_defaults("desktop", s), page_defaults("sc", s)
    out, seen = [], set()
    for p in apps if isinstance(apps, list) else []:
        fb = desk_d if (isinstance(p, dict) and p.get("id") == "desktop") else sc_d if (
            isinstance(p, dict) and p.get("id") == "sc") else blank_page("App", "", "app")
        c = clean_page(p, fb)
        if not c:
            continue
        if c["id"] == "desktop":
            if "desktop" in seen:
                continue
            c["window"] = ""
        if not c["id"] or c["id"] in seen:
            c["id"] = new_page_id([x["id"] for x in out] + list(seen), c["name"])
        if c["id"] != "desktop" and not c["window"]:
            pass                                     # a page with no window name is never used (shown so)
        seen.add(c["id"])
        out.append(c)
    # 1.4.0 (Nov 27): what Sprint and Click & Hold hold lives on each page now; a page from before
    # takes it from the old one-for-all settings (sprint_keys, click_button), so nothing changes for an existing install
    for c in (out if migrate else []):
        for store in (c.get("keys") or {}, c.get("bindings") or {}):
            for b in store.values():
                if b.get("do") == "action" and b.get("action") == "sprint" and not b.get("keys"):
                    b["keys"] = [int(k) for k in s.get("sprint_keys") or [KEY_UP, KEY_RIGHTSHIFT]]
                if b.get("do") == "action" and b.get("action") == "click_hold" and not b.get("button"):
                    b["button"] = int(s.get("click_button") or BTN_LEFT)
    if "desktop" not in seen:
        out.insert(0, desk_d)
    else:
        out.sort(key=lambda p: p["id"] != "desktop")
    return out[:MAX_APPS]


def new_page_id(taken, name):
    base = re.sub(r"[^a-z0-9]+", "-", (name or "app").lower()).strip("-")[:16] or "app"
    i, pid = 1, base
    while pid in taken or pid == "desktop":
        i += 1
        pid = "%s-%d" % (base, i)
    return pid


def page_for(apps, window_class):
    """The page used while `window_class` has focus: the first page with that window name, else Desktop."""
    c = (window_class or "").strip().lower()
    desk = None
    for p in apps:
        if p["id"] == "desktop":
            desk = p
        elif c and p.get("window") and p["window"] == c:
            return p
    return desk or apps[0]


def apps_status(apps, open_classes, focused_id, last_used, sc_running=False):
    """1.5.1 (Dec 1): Status > Right now > Application. One entry per app page (Desktop is not an app):
    {"id", "name", "state"} with state "in use" (its window has focus), "running" (a window of it is open; for
    the Star Citizen page also while the game's process runs) or "not running". The app in use comes first, then
    the others, most recently used first (apps not used since VerseBind started keep their page order)."""
    open_classes = {str(c).strip().lower() for c in (open_classes or ()) if str(c or "").strip()}
    rows = []
    for i, p in enumerate(apps or []):
        if p.get("id") == "desktop":
            continue
        cls = (p.get("window") or "").strip().lower()
        if p.get("id") == focused_id:
            state = "in use"
        elif (cls and cls in open_classes) or (p.get("id") == "sc" and sc_running):
            state = "running"
        else:
            state = "not running"
        rows.append((0 if state == "in use" else 1, -(last_used or {}).get(p["id"], float("-inf")), i,
                     {"id": p["id"], "name": p.get("name") or p["id"], "state": state}))
    rows.sort(key=lambda r: r[:3])
    return [r[3] for r in rows]


def dpi_toast_text(dpi, *_ignored):
    """1.5.0 (Nov 29): the DPI message, without the stage."""
    return "MOUSE DPI %d" % int(dpi)


def afk_not_allowed_page(s, page_id):
    """1.5.0 (Nov 29): the focused app's page when it is an app page that doesn't allow anti-AFK
    (for the dimmed Anti-AFK card on Status), else None. Desktop and the Star Citizen page never count."""
    if page_id in (None, "desktop", "sc"):
        return None
    for p in s.get("apps") or []:
        if p.get("id") == page_id:
            return None if p.get("antiafk") else p
    return None


def game_classes(s):
    """Window names that count as "the game" for Click & Hold, sprint and anti-AFK: the game's own
    (Star Citizen) plus every page with "Anti-AFK is allowed while this app runs" ticked."""
    out = {(s.get("game_class") or "").strip().lower()}
    for p in s.get("apps") or []:
        if p.get("antiafk") and p.get("window"):
            out.add(p["window"])
    out.discard("")
    return out


def pointer_grab_needed(apps):
    """The pointer part (which also carries the movement) is taken over only while some page changes
    the left, right or middle button or the wheel. Otherwise movement never passes through VerseBind."""
    for p in apps:
        for bid in POINTER_BTNS:
            if (p["bindings"].get(bid) or {}).get("do") != "pass":
                return True
    return False


def export_pages(pages):
    return {"versebind": VERSION, "kind": "VerseBind app settings", "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
            "apps": pages}


def import_pages(data):
    """Pages from an export file: ([pages], message). The caller merges them in."""
    if not isinstance(data, dict) or not isinstance(data.get("apps"), list):
        return [], "That file isn't a VerseBind app settings file."
    out = []
    for p in data["apps"]:
        fb = page_defaults("desktop") if isinstance(p, dict) and p.get("id") == "desktop" else blank_page("App", "", "app")
        c = clean_page(p, fb)
        if c:
            out.append(c)
    if not out:
        return [], "That file holds no app pages."
    return out, "ok"


def merge_pages(apps, pages):
    """Imported pages into the current ones: a page with the same id or name (any case) is replaced, the
    Desktop page replaces the Desktop page, the rest are added at the end."""
    out = [dict(p) for p in apps]
    for p in pages:
        hit = None
        for i, q in enumerate(out):
            if q["id"] == p["id"] or q["name"].lower() == p["name"].lower() or \
                    (p["id"] == "desktop" and q["id"] == "desktop"):
                hit = i
                break
        if hit is None:
            q = dict(p)
            if q["id"] == "desktop" or q["id"] in [x["id"] for x in out]:
                q["id"] = new_page_id([x["id"] for x in out], q["name"])
            out.append(q)
        else:
            q = dict(p)
            q["id"] = out[hit]["id"]
            if q["id"] == "desktop":
                q["window"] = ""
            out[hit] = q
    return clean_apps(out)


def log_name(bid):
    """A button's name in the log: "Naga Thumb 9", "K100 G3"."""
    return BTN_NAME.get(bid, bid) if bid in K100_CODE else "Naga %s" % BTN_NAME.get(bid, bid)


class NagaMapper:
    """Turns each Naga button into what the focused app's page says (1.2.0; replaces Stage 2's NagaKeypad).
    A button belongs to the page it was pressed on until it is let go; switching pages lets go of everything
    at once and ignores buttons still held (R8, R51). Repeats keep R14's worn-switch smoothing: a release
    shorter than stutter_ms while held is a blip, not a new press."""

    def __init__(self, settings):
        self.s = settings
        self.page = None
        self.owner = {}                  # bid -> what its press did, until it is let go
        self.holds = {}                  # button code -> set of bids holding it
        self.toggled = set()             # button codes held by a toggle
        self.rep = {}                    # bid -> {"what", "rate", "pending"[, "keys"]}
        self.klocks = {}                 # 1.4.0: bid -> keys held down until pressed again
        self.seqs = {}                   # 1.4.0: bid -> {"steps", "i", "at"} a sequence being typed
        self.th = {}                     # 1.4.0: bid -> {"b", "start", "fired", "own"} tap-or-hold, while held
        self.next_at = {}                # repeat target -> next time it fires
        self.wheel_dir = None
        self.clicks = 0
        self.stutters = 0
        self.last = None
        self.seq = 0

    def _stutter_s(self):
        return float(self.s.get("stutter_ms", 50)) / 1000.0

    def set_page(self, page, now, why):
        if self.page is not None and page is not None and page.get("id") == self.page.get("id"):
            self.page = page                     # the same page, maybe with new bindings
            return []
        out = self.release_all(why) if self.page is not None else []
        self.page = page
        return out

    def binding(self, bid):
        if bid in K100_CODE:                     # 1.3.0: a K100 key (its spare F key from ckb-next)
            return ((self.page or {}).get("keys") or {}).get(bid) or {"do": "pass"}
        return ((self.page or {}).get("bindings") or {}).get(bid) or {"do": "pass"}

    def release_all(self, why):
        out, stopped = [], []
        for bid, own in list(self.owner.items()):
            out += self._undo(bid, own)
            self.owner[bid] = ("ignore",)
        for code in sorted(self.toggled):
            out.append(("release", [code]))
            stopped.append("%s lock" % BTN_WORD.get(code, "button").lower())
        self.toggled.clear()
        for bid, keys in list(self.klocks.items()):
            out.append(("release", list(reversed(keys))))
            stopped.append("%s held" % keys_text(keys))
        self.klocks.clear()
        if self.seqs:
            stopped.append("key sequence")
        self.seqs.clear()
        for bid, th in list(self.th.items()):
            out += self._undo(bid, th.get("own") or ("done",))
        self.th.clear()
        if self.rep:
            stopped.append("repeats")
        self.rep.clear()
        self.wheel_dir = None
        for code, who in list(self.holds.items()):
            if who:
                out.append(("release", [code]))
                stopped.append("%s click" % BTN_WORD.get(code, "button").lower())
        self.holds.clear()
        if stopped:
            out.append(("log", "Naga: %s let go (%s)" % (", ".join(stopped), why)))
        return out

    def _undo(self, bid, own):
        kind = own[0]
        if kind == "key":
            return [("release", list(reversed(own[1])))]
        if kind == "pass":
            return [("pass", own[1], 0)]
        if kind == "mpass":
            return [("mpass", own[1], 0)]
        return []

    def forget(self):
        out = self.release_all("Naga unplugged")
        self.owner.clear()
        return out

    def seen(self, bid, result, sends=None):
        """1.3.0 (Nov 26): a mouse button VerseBind only watched (passed on by itself, or handled inside
        the mouse), so Status > Mouse > Last button shows every button."""
        self._note(bid, sends or btn_sends(bid), result)

    def _note(self, bid, sends, result):
        if bid in K100_CODE:
            return                               # "Last button" is the mouse's; K100 keys aren't shown there
        self.seq += 1
        self.last = {"bid": bid, "name": BTN_NAME.get(bid, bid), "sends": sends, "result": result, "seq": self.seq,
                     "page": (self.page or {}).get("name", "")}

    # ---------- a button ----------
    def button(self, bid, value, now, src_code=None, desk_target="app", focused=False):
        """value 1 press, 0 release, 2 auto-repeat (ignored: one action per press). src_code: what the mouse
        sent (passed on unchanged for "pass"). Returns effects."""
        if value == 2:
            return []
        if value == 1:
            out = self._press(bid, now, src_code, desk_target)
        else:
            out = self._release(bid, now)
        return out + self._repeat_out(now)

    def _press(self, bid, now, src, desk_target):
        b = self.binding(bid)
        do = b.get("do")
        sends = btn_sends(bid)
        out = []
        if bid in self.rep and self.rep[bid]["pending"] is not None:
            self.rep[bid]["pending"] = None          # re-pressed within ~50 ms: a worn-switch blip (R14)
            self.stutters += 1
            self.owner[bid] = ("rep",)
            return [("log", "%s: switch blip smoothed over (R14)" % log_name(bid))]
        if do == "key":
            keys = list(b["keys"])
            self.owner[bid] = ("key", keys)
            out = [("press", keys)]
        elif do == "click":
            self.owner[bid] = ("done",)
            out = [("mtap", b["button"])]
        elif do == "hold":
            code = b["button"]
            who = self.holds.setdefault(code, set())
            if not who:
                out = [("press", [code])]
            who.add(bid)
            self.owner[bid] = ("hold", code)
        elif do == "toggle":
            code = b["button"]
            self.owner[bid] = ("done",)
            if code in self.toggled:
                self.toggled.discard(code)
                out = [("release", [code]), ("log", "%s: %s lock off" % (log_name(bid), BTN_WORD[code]))]
            else:
                self.toggled.add(code)
                out = [("press", [code]), ("log", "%s: %s lock on" % (log_name(bid), BTN_WORD[code]))]
        elif do == "repeat":
            self.rep[bid] = {"what": b["what"], "rate": int(b.get("rate", 9)), "pending": None}
            self.owner[bid] = ("rep",)
            if not b["what"].startswith("wheel"):
                self.next_at[bid] = now
        elif do == "dpi":
            self.owner[bid] = ("done",)
            out = [("dpi", b.get("step", "next"))]
        elif do == "media":
            self.owner[bid] = ("done",)
            out = [("tap", [MEDIA_CODE[b["media"]]])]
        elif do == "action":
            a = b["action"]
            self.owner[bid] = ("done",)
            if a in ("copy", "paste"):
                letter = KEY_C if a == "copy" else KEY_V
                chord = [KEY_LEFTCTRL] + ([KEY_LEFTSHIFT] if desk_target == "terminal" else []) + [letter]
                out = [("tap", chord), ("log", "%s: %s%s" % (log_name(bid), a.capitalize(),
                                                                   " (terminal: Ctrl+Shift)" if desk_target ==
                                                                   "terminal" else ""))]
            else:
                out = [("vb", a, b)]
        elif do in ("keylock", "keyrepeat", "sequence", "taphold"):
            out = self._press_140(bid, b, now)
        elif do == "off":
            self.owner[bid] = ("off",)
        else:                                            # pass (or onmouse): the mouse's own key or button
            if bid in K100_CODE:
                self.owner[bid] = ("done",)              # the K100 key already reached the app by itself
            elif bid in BTN_CODES:
                self.owner[bid] = ("mpass", BTN_CODES[bid])
                out = [("mpass", BTN_CODES[bid], 1)]
            elif src is not None:
                self.owner[bid] = ("pass", src)
                out = [("pass", src, 1)]
            else:
                self.owner[bid] = ("done",)
        self._note(bid, sends, binding_text(b))
        return out

    # ---------- 1.4.0 (Nov 27): four kinds ckb-next can't do ----------
    def _press_140(self, bid, b, now):
        do = b["do"]
        if do == "keylock":
            self.owner[bid] = ("done",)
            return self._keylock(bid, b["keys"])
        if do == "keyrepeat":
            self.rep[bid] = {"what": "key", "keys": list(b["keys"]), "rate": int(b.get("rate", 9)), "pending": None}
            self.owner[bid] = ("rep",)
            self.next_at[bid] = now
            return []
        if do == "sequence":
            self.owner[bid] = ("done",)
            if bid in self.seqs:
                return []                        # still typing: pressing again is ignored
            self.seqs[bid] = {"steps": [dict(s) for s in b["steps"]], "i": 0, "at": now}
            return self._seq_out(now)
        if do == "taphold":
            self.owner[bid] = ("th",)
            self.th[bid] = {"b": b, "start": now, "fired": False, "own": None}
            return []
        return []

    def _keylock(self, key_id, keys):
        """Hold keys down until pressed again (the same key or button presses it again)."""
        if key_id in self.klocks:
            held = self.klocks.pop(key_id)
            return [("release", list(reversed(held))), ("log", "%s: %s let go" % (log_name(key_id.split(":")[0]),
                                                                                 keys_text(held)))]
        for other, held in self.klocks.items():
            if set(held) & set(keys):
                return [("log", "%s: %s is already held by %s" % (log_name(key_id.split(":")[0]), keys_text(keys),
                                                                log_name(other.split(":")[0])))]
        self.klocks[key_id] = list(keys)
        return [("press", list(keys)), ("log", "%s: %s held down until pressed again" % (
            log_name(key_id.split(":")[0]), keys_text(keys)))]

    def real_key(self, code):
        """A real key press on the keyboard: tapping a key a key-lock holds lets it go (as with Sprint, R12)."""
        out = []
        for key_id, held in list(self.klocks.items()):
            if code in held:
                del self.klocks[key_id]
                out += [("release", list(reversed(held))), ("log", "%s: %s let go (a real %s tap)" % (
                    log_name(key_id.split(":")[0]), keys_text(held), key_label(code)))]
        return out

    def _seq_out(self, now):
        out = []
        for bid, s in list(self.seqs.items()):
            while s["i"] < len(s["steps"]) and now >= s["at"] - 1e-9:
                step = s["steps"][s["i"]]
                out.append(("tap", list(step["keys"])))
                s["i"] += 1
                s["at"] = now + step.get("wait_ms", 0) / 1000.0
            if s["i"] >= len(s["steps"]):
                del self.seqs[bid]
        return out

    def _sub(self, bid, sb, now, tap):
        """What a tap or a hold does. tap: done at once (press and let go); else held until the key is let go.
        Returns (effects, what to undo on release)."""
        do = sb.get("do")
        if do == "key":
            if tap:
                return [("tap", list(sb["keys"]))], ("done",)
            return [("press", list(sb["keys"]))], ("key", list(sb["keys"]))
        if do == "keylock":
            return self._keylock(bid + ":" + ("tap" if tap else "hold"), sb["keys"]), ("done",)
        if do == "click":
            return [("mtap", sb["button"])], ("done",)
        if do == "media":
            return [("tap", [MEDIA_CODE[sb["media"]]])], ("done",)
        if do == "action":
            return [("vb", sb["action"], sb)], ("done",)
        return [], ("done",)

    def _th_tick(self, now):
        out = []
        for bid, th in self.th.items():
            if not th["fired"] and now - th["start"] >= th["b"].get("hold_ms", 500) / 1000.0 - 1e-9:
                th["fired"] = True
                eff, own = self._sub(bid, th["b"]["hold"], now, tap=False)
                th["own"] = own
                out += eff + [("log", "%s: held (%s)" % (log_name(bid), binding_text(th["b"]["hold"])))]
        return out

    def _release(self, bid, now):
        own = self.owner.pop(bid, None)
        if own is None:
            return []
        kind = own[0]
        if kind == "th":
            th = self.th.pop(bid, None)
            if th is None:
                return []
            if th["fired"]:
                return self._undo(bid, th["own"] or ("done",))
            eff, _own = self._sub(bid, th["b"]["tap"], now, tap=True)
            return eff
        if kind == "key":
            return [("release", list(reversed(own[1])))]
        if kind in ("pass", "mpass"):
            return [(kind, own[1], 0)]
        if kind == "hold":
            code = own[1]
            who = self.holds.get(code, set())
            who.discard(bid)
            if not who:
                self.holds.pop(code, None)
                return [("release", [code])]
            return []
        if kind == "rep" and bid in self.rep:
            self.rep[bid]["pending"] = now               # stop now; really let go after ~50 ms (R14)
        return []

    def wheel(self, bid, now, desk_target="app"):
        """One wheel notch on a bound wheel (not "pass"): a press and a release."""
        return self.button(bid, 1, now, None, desk_target) + self.button(bid, 0, now, None, desk_target)

    # ---------- repeats ----------
    def _repeat_out(self, now):
        out = []
        live = {bid: r for bid, r in self.rep.items() if r["pending"] is None}
        # held, or just let go (a possible blip): both directions held cancel out (R14)
        ups = [bid for bid, r in self.rep.items() if r["what"] == "wheel_up"]
        downs = [bid for bid, r in self.rep.items() if r["what"] == "wheel_down"]
        want = "up" if ups and not downs else "down" if downs and not ups else None
        if want != self.wheel_dir:
            self.wheel_dir = want
            if want:
                self.next_at["wheel"] = now
        ups = [b for b in ups if b in live]
        downs = [b for b in downs if b in live]
        if want and (ups or downs):
            rate = max(1, live[(ups or downs)[0]]["rate"])
            if now - self.next_at["wheel"] > 0.25:        # long stall: don't burst to catch up
                self.next_at["wheel"] = now
            while now >= self.next_at["wheel"] - 1e-9:
                out.append(("scroll", 1 if want == "up" else -1))
                self.clicks += 1
                self.next_at["wheel"] += 1.0 / rate
        for bid, r in live.items():
            if r["what"].startswith("wheel"):
                continue
            t = self.next_at.get(bid, now)
            if now - t > 0.25:
                t = now
            while now >= t - 1e-9:
                out.append(("tap", list(r["keys"])) if r["what"] == "key" else ("mtap", REPEAT_CODE[r["what"]]))
                t += 1.0 / max(1, r["rate"])
            self.next_at[bid] = t
        return out

    def tick(self, now):
        for bid in list(self.rep):
            p = self.rep[bid]["pending"]
            if p is not None and now - p >= self._stutter_s() - 1e-9:
                del self.rep[bid]
                self.next_at.pop(bid, None)
        return self._repeat_out(now) + self._seq_out(now) + self._th_tick(now)

    def status(self):
        held = []
        for r in self.rep.values():
            if r["what"] == "key":
                continue
            if r["what"] == "wheel_up" and "up" not in held:
                held.append("up")
            if r["what"] == "wheel_down" and "down" not in held:
                held.append("down")
        return {"page": (self.page or {}).get("name"), "scrolling": self.wheel_dir, "held": held,
                "clicks": self.clicks, "stutters": self.stutters, "last": self.last,
                "toggled": sorted(self.toggled), "key_locks": [keys_text(k) for k in self.klocks.values()]}


def scroll_thumbs(page):
    """(thumb that scrolls up, thumb that scrolls down) on a page, for the Status page's Scroll meter."""
    up = down = None
    for n in range(1, 13):
        b = (page or {}).get("bindings", {}).get("t%d" % n) or {}
        if b.get("do") == "repeat" and b.get("what") == "wheel_up" and up is None:
            up = n
        if b.get("do") == "repeat" and b.get("what") == "wheel_down" and down is None:
            down = n
    return up, down


def game_page(s):
    """The page shown in the "In Star Citizen" column: the page with the game's window name."""
    apps = s.get("apps") or []
    return page_for(apps, s.get("game_class") or "starcitizen.exe") if apps else page_defaults("sc", s)


def desktop_page(s):
    apps = s.get("apps") or []
    return next((p for p in apps if p["id"] == "desktop"), None) or page_defaults("desktop", s)


# --------------------------------------------------------------------------
# Test screen (R27): which tile a press belongs to (built from the hardware tables, R53)
# --------------------------------------------------------------------------

K100_CHORDS = list(KEYBOARD["chords"])


def mouse_chords(mouse=MOUSE):
    out = [(frozenset({c}), str(n), mouse["keypad_labels"][n]) for n, c in sorted(mouse["keypad"].items())]
    for side, (mod, key) in mouse["tilt"].items():
        codes = {key} if mod is None else {mod, key}
        out.append((frozenset(codes), "Tilt " + side, mouse["tilt_labels"][side]))
    return out


NAGA_KEY_CHORDS = mouse_chords(MOUSE)
NAGA_BUTTONS = {BTN_LEFT: ("Left button", "left click"), BTN_RIGHT: ("Right button", "right click"),
                BTN_MIDDLE: ("Wheel click", "middle click")}

TEST_TILES = {
    "K100 special keys": list(KEYBOARD["tiles"]),
    "Naga side keypad": [str(n) for n in sorted(MOUSE["keypad"])],
    "Naga buttons and wheel": ["Left button", "Right button", "Wheel up", "Wheel down", "Wheel click",
                               "Tilt left", "Tilt right"],
}


def classify_chord(device, keys):
    table = K100_CHORDS if device == "K100" else NAGA_KEY_CHORDS
    for chord, tile, sends in table:
        if keys == chord:
            return tile, sends
    return None, None


class TestScreen:
    """Turns raw presses into tile events: device, tile, what it sent, how long, stutter (R27).
    A release and re-press within stutter_s while held counts as a stutter, not a new press."""

    def __init__(self, stutter_s=0.05):
        self.stutter = stutter_s
        self.chord = {}          # device -> {"down": set, "keys": set, "start": t, "last_up": t}
        self.last = {}           # (device, tile) -> (end time, event)
        self.buttons = {}        # code -> press time

    def _finish(self, device, keys, start, end):
        tile, sends = classify_chord(device, frozenset(keys))
        if tile is None:
            # 1.4.0 (Nov 27): show the real key or combination (e.g. Shift+A). Only on the Test screen;
            # ordinary keys are never written to the log file.
            mods = [k for k in (29, 97, 42, 54, 56, 100, 125) if k in keys]
            rest = sorted(k for k in keys if k not in mods)
            return {"device": device, "tile": None, "sends": keys_text(mods + rest) or "a key",
                    "held_ms": int((end - start) * 1000), "stutter": False}
        return self._event(device, tile, sends, start, end)

    def _event(self, device, tile, sends, start, end):
        prev = self.last.get((device, tile))
        stutter = prev is not None and 0 <= start - prev < self.stutter
        self.last[(device, tile)] = end
        return {"device": device, "tile": tile, "sends": sends, "held_ms": int((end - start) * 1000),
                "stutter": stutter}

    def key(self, device, code, value, now):
        """device "K100" or "Naga"; value 1 press, 0 release, 2 repeat. Returns an event or None."""
        c = self.chord.setdefault(device, {"down": set(), "keys": set(), "start": now})
        if value == 1:
            if not c["down"]:
                c["keys"] = set()
                c["start"] = now
            c["down"].add(code)
            c["keys"].add(code)
            return None
        if value == 0:
            c["down"].discard(code)
            if not c["down"] and c["keys"]:
                ev = self._finish(device, c["keys"], c["start"], now)
                c["keys"] = set()
                return ev
        return None

    def button(self, code, value, now):
        if code not in NAGA_BUTTONS:
            return None
        if value == 1:
            self.buttons[code] = now
            return None
        if value == 0 and code in self.buttons:
            tile, sends = NAGA_BUTTONS[code]
            return self._event("Naga", tile, sends, self.buttons.pop(code), now)
        return None

    def wheel(self, amount, now):
        if amount > 0:
            return {"device": "Naga", "tile": "Wheel up", "sends": "scroll up", "held_ms": 0, "stutter": False}
        if amount < 0:
            return {"device": "Naga", "tile": "Wheel down", "sends": "scroll down", "held_ms": 0, "stutter": False}
        return None


# --------------------------------------------------------------------------
# Keys and buttons table (R53, R54): the Keys page and Help are built from this
# --------------------------------------------------------------------------

def hold_keys(s, page=None):
    """1.4.0: (keys Sprint holds, button Click & Hold holds) on the game page (or `page`), from its bindings;
    the old one-for-all settings if the page has none."""
    page = page or game_page(s)
    sk, cb = None, None
    for store in ((page or {}).get("keys") or {}, (page or {}).get("bindings") or {}):
        for b in store.values():
            if b.get("do") == "action" and b.get("action") == "sprint" and b.get("keys") and sk is None:
                sk = list(b["keys"])
            if b.get("do") == "action" and b.get("action") == "click_hold" and b.get("button") and cb is None:
                cb = b["button"]
    return sk or list(s["sprint_keys"]), cb or s["click_button"]


def key_rows(s, mouse=MOUSE):
    """[(key or button, in Star Citizen, on the desktop, where it's set up), ...]"""
    sprint = " + ".join(key_choice_name(k) for k in hold_keys(s)[0])
    click = key_choice_name(hold_keys(s)[1]).split(" (")[0]
    g = {k: g_key_text(s, k) for k in G_KEYS}
    sc, desk = game_page(s), desktop_page(s)

    def ktxt(page, bid, on_desk):
        """1.3.0: a K100 key's job on an app page (Keyboard (K100))."""
        b = (page.get("keys") or {}).get(bid) or {"do": "pass"}
        name = bid[1:]
        if b.get("do") == "action" and b.get("action") == "sprint":
            t = "Sprint on / off (%s)" % sprint
        elif b.get("do") == "action" and b.get("action") == "click_hold":
            t = "Click & Hold on / off (%s)" % click
        elif b.get("do") == "pass":
            t = "Num Lock" if (name == "NumLk" and on_desk) else g.get(name) or (
                "Nothing (Desktop profile)" if on_desk else "Nothing")
        else:
            t = binding_text(b)
        return t + (" \u2014 %s" % b["desc"] if b.get("desc") else "")

    where = "ckb-next sends %s; VerseBind decides (Settings \u203a Apps \u203a %s \u203a Keyboard)"
    rows = [
        ("G1", g["G1"], g["G1"], "ckb-next (both profiles); describe it under Settings > Other G keys"),
        ("G2", ktxt(sc, "kG2", False), ktxt(desk, "kG2", True),
         "Not set up in ckb-next yet: once it sends F16, VerseBind decides (Settings \u203a Apps \u203a %s \u203a "
         "Keyboard)" % sc["name"]),
        ("G3", ktxt(sc, "kG3", False), ktxt(desk, "kG3", True), where % ("F13", sc["name"])),
        ("G4", ktxt(sc, "kG4", False), ktxt(desk, "kG4", True), where % ("F14", sc["name"])),
        ("G5", ktxt(sc, "kG5", False), ktxt(desk, "kG5", True),
         "Not set up in ckb-next yet: once it sends F17, VerseBind decides (Settings \u203a Apps \u203a %s \u203a "
         "Keyboard)" % sc["name"]),
        ("G6", g["G6"], g["G6"], "ckb-next (both profiles) and the KDE activity shortcut"),
        ("NumLk", ktxt(sc, "kNumLk", False), ktxt(desk, "kNumLk", True), where % ("F15", sc["name"])),
        ("F10", "Call for Landing (Right Alt+N)", "F10", "ckb-next (Star Citizen profile)"),
        ("Windows key", "Off", "Windows key (KDE menu)", "ckb-next (Star Citizen profile)"),
    ]
    return rows + naga_rows(s)


def naga_rows(s):
    """1.2.0: the Naga's rows, from the Star Citizen and Desktop app pages. Thumbs that do the same on both
    pages share a row ("Naga 1-8 and 11")."""
    sc, desk = game_page(s), desktop_page(s)

    def txt(page, bid):
        b = page["bindings"].get(bid) or {"do": "pass"}
        t = binding_text(b)
        if b.get("do") == "pass" and bid in KEYPAD_BTNS:
            t = "%s (passes through)" % btn_sends(bid)
        return t + (" \u2014 %s" % b["desc"] if b.get("desc") else "")
    where_sc = "VerseBind (Settings \u203a Apps \u203a %s)" % sc["name"]
    rows, groups = [], {}
    order = []
    def own_number(page, n):              # thumb n types the key printed on it (1-9, 0, -, =)
        b = page["bindings"].get("t%d" % n) or {}
        return b.get("do") == "key" and b.get("keys") == [n + 1] and not b.get("desc")
    for n in range(1, 13):
        key = tuple("\x00num" if own_number(p, n) else txt(p, "t%d" % n) for p in (sc, desk))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(n)
    for key in order:
        nums = groups[key]
        shown = [("Number keys" if len(nums) > 1 else key_label(nums[0] + 1)) if k == "\x00num" else k for k in key]
        rows.append(("Naga %s" % number_list(nums), shown[0], shown[1], where_sc))
    up, down = scroll_thumbs(sc)
    if up and down:
        rows.append(("%d and %d together" % (up, down), "Cancel out: no scrolling", "As above", "VerseBind"))
    for bid in ["tl", "tr", "wc", "wu", "wd", "lb", "rb"]:
        a, b = txt(sc, bid), txt(desk, bid)
        if bid in POINTER_BTNS and a.startswith("Normal") and b.startswith("Normal"):
            continue                                   # the main buttons and the wheel, untouched
        rows.append((BTN_NAME[bid], a, b, where_sc + (" and Desktop" if a != b else "")))
    rows.append(("DPI buttons", "DPI up / down (inside the mouse)", "DPI up / down (inside the mouse)",
                 "The mouse; each app page has its own DPI stages"))
    return rows


# --------------------------------------------------------------------------
# Input devices (/proc/bus/input/devices)
# --------------------------------------------------------------------------

def parse_input_devices(text):
    devices = []
    for block in (text or "").strip().split("\n\n"):
        d = {"name": "", "vendor": "", "product": "", "handlers": [], "events": [], "bits": {}}
        for line in block.splitlines():
            if line.startswith("I:"):
                m = re.search(r"Vendor=(\w+)\s+Product=(\w+)", line)
                if m:
                    d["vendor"], d["product"] = m.group(1).lower(), m.group(2).lower()
            elif line.startswith("N:"):
                m = re.search(r'Name="(.*)"', line)
                if m:
                    d["name"] = m.group(1)
            elif line.startswith("H:"):
                d["handlers"] = line.split("=", 1)[-1].split()
            elif line.startswith("B:"):
                m = re.match(r"B:\s*(\w+)=(.*)$", line)
                if m:
                    d["bits"][m.group(1).upper()] = m.group(2).split()
        d["events"] = [h for h in d["handlers"] if h.startswith("event")]
        if d["name"] or d["events"]:
            devices.append(d)
    return devices


def has_bit(words, bit, word_bits=64):
    """A capability bitmap from /proc/bus/input/devices: hex words, the highest first."""
    if not words:
        return False
    idx = bit // word_bits
    if idx >= len(words):
        return False
    try:
        return bool(int(words[len(words) - 1 - idx], 16) >> (bit % word_bits) & 1)
    except ValueError:
        return False


def make_bits(bits, word_bits=64):
    """The other way round (for tests): bit numbers -> hex words, the highest first."""
    if not bits:
        return ["0"]
    n = max(bits) // word_bits + 1
    words = [0] * n
    for b in bits:
        words[b // word_bits] |= 1 << (b % word_bits)
    out = ["%x" % w for w in reversed(words)]
    while len(out) > 1 and out[0] == "0":
        out.pop(0)
    return out


def device_role(d, mouse=MOUSE):
    """Sort a Naga part by what it sends, never by its position (Device setup table):
    "keys" (keypad and tilt: may be taken over), "pointer" (never taken over), "mixed"
    (both on one part: not taken over, so the pointer is never touched), "other" or "unknown"."""
    bits = d.get("bits") or {}
    if "KEY" not in bits and "REL" not in bits:
        return "unknown"
    key, rel = bits.get("KEY", []), bits.get("REL", [])
    keypad = [c for c in mouse["keypad"].values() if has_bit(key, c)]
    old = [c for c in (mouse.get("keypad_old") or {}).values() if has_bit(key, c)]
    pointer = has_bit(rel, REL_X) or has_bit(key, BTN_LEFT)
    if (keypad or old) and pointer:
        return "mixed"
    if max(len(keypad), len(old)) >= len(mouse["keypad"]) // 2:
        return "keys"
    if pointer or has_bit(rel, REL_WHEEL):
        return "pointer"
    return "other"


def ckb_keyboard_nodes(devices, kb=KEYBOARD):
    """Event nodes of ckb-next's virtual keyboard (not its virtual mouse)."""
    out = []
    for d in devices:
        if not d["events"]:
            continue
        name = d["name"].strip().lower()
        if not (d["vendor"] == kb["vendor"] or name.startswith(kb["name_prefix"])):
            continue
        if name.endswith("vm") or "mouse" in name:     # "... vM" is ckb-next's virtual mouse
            continue
        out.extend("/dev/input/" + e for e in d["events"])
    return sorted(set(out))


def naga_present(devices, mouse=MOUSE):
    return any(d["vendor"] == mouse["usb"][0] and d["product"] == mouse["usb"][1] for d in devices)


def naga_parts(devices, mouse=MOUSE):
    """{event node: role} for every part of the Naga (by USB ID and name, never by event number)."""
    out = {}
    for d in devices:
        if d["vendor"] == mouse["usb"][0] and d["product"] == mouse["usb"][1] and d["name"] != OWN_NAME:
            role = device_role(d, mouse)
            for e in d["events"]:
                out["/dev/input/" + e] = role
    return out


def naga_nodes(devices, mouse=MOUSE):
    """Every event node of the Naga."""
    return sorted(naga_parts(devices, mouse))


# --------------------------------------------------------------------------
# KDE config files (kglobalshortcutsrc)
# --------------------------------------------------------------------------

def parse_kde_ini(text):
    """Very small INI reader that keeps KDE's [a][b] group names as 'a][b'."""
    out, sec = {}, None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            sec = line[1:-1]
            out.setdefault(sec, {})
        elif "=" in line and sec is not None:
            k, v = line.split("=", 1)
            out[sec][k.strip()] = v
    return out


def find_shortcut_launchers(ini, shortcut):
    """Desktop files under [services] whose _launch shortcut includes `shortcut`."""
    hits = []
    for sec, kv in ini.items():
        if sec.startswith("services]["):
            launch = kv.get("_launch", "")
            if shortcut.lower() in [s.strip().lower() for s in launch.split("\t")]:
                hits.append(sec.split("][", 1)[1])
    return hits


def fkey_shortcut_conflicts(ini):
    """Any KDE shortcut whose CURRENT key is F13 to F17 or the Tools/Launch keys (R42, R54)."""
    bad = re.compile(r"^(F13|F14|F15|F16|F17|Tools|Launch \(?[567]\)?)$", re.I)
    hits = []
    for sec, kv in ini.items():
        for k, v in kv.items():
            if k.startswith("_k_friendly"):
                continue
            current = v.split(",")[0] if not sec.startswith("services][") else v
            for key in current.split("\t"):
                if bad.match(key.strip()):
                    hits.append("[%s] %s=%s" % (sec, k, v[:80]))
    return hits


KEY_NAMES = {
    1: "Esc", 14: "Backspace", 15: "Tab", 28: "Enter", 29: "Left Ctrl", 42: "Left Shift",
    54: "Right Shift", 56: "Left Alt", 57: "Space", 58: "Caps Lock", 69: "Num Lock",
    97: "Right Ctrl", 100: "Right Alt", 103: "Up", 105: "Left", 106: "Right", 108: "Down",
    125: "Left Meta", 126: "Right Meta", 183: "F13", 184: "F14", 185: "F15", 186: "F16", 187: "F17",
}


for _code, _name in zip(range(2, 12), "1234567890"):
    KEY_NAMES.setdefault(_code, _name)
for _row, _start in (("QWERTYUIOP", 16), ("ASDFGHJKL", 30), ("ZXCVBNM", 44)):
    for _i, _ch in enumerate(_row):
        KEY_NAMES.setdefault(_start + _i, _ch)
for _i in range(10):
    KEY_NAMES.setdefault(59 + _i, "F%d" % (_i + 1))
KEY_NAMES.update({12: "-", 13: "=", 87: "F11", 88: "F12", 71: "KP7", 72: "KP8", 73: "KP9", 75: "KP4",
                  76: "KP5", 77: "KP6", 79: "KP1", 80: "KP2", 81: "KP3", 82: "KP0"})
# 1.2.0: the rest of the keys an app page can press
for _i in range(12):
    KEY_NAMES.setdefault(183 + _i, "F%d" % (13 + _i))
KEY_NAMES.update({26: "[", 27: "]", 39: ";", 40: "'", 41: "`", 43: "\\", 51: ",", 52: ".", 53: "/",
                  55: "KP*", 74: "KP-", 78: "KP+", 83: "KP.", 96: "KP Enter", 98: "KP/", 86: "102nd key",
                  117: "KP=", 102: "Home", 104: "Page Up", 107: "End", 109: "Page Down", 110: "Insert",
                  111: "Delete", 99: "Print Screen", 70: "Scroll Lock", 119: "Pause", 127: "Menu",
                  113: "Mute", 114: "Volume down", 115: "Volume up", 163: "Next track", 164: "Play/pause",
                  165: "Previous track", 166: "Stop"})
# keys offered by an app page's key picker, in a sensible order
KEY_CHOICES = [c for c in [1, 15, 28, 57, 14, 111, 110, 102, 107, 104, 109, 103, 108, 105, 106] +
               list(range(16, 26)) + list(range(30, 39)) + list(range(44, 51)) + list(range(2, 14)) +
               [26, 27, 39, 40, 41, 43, 51, 52, 53] + list(range(59, 69)) + [87, 88] + list(range(183, 195)) +
               [71, 72, 73, 75, 76, 77, 79, 80, 81, 82, 83, 55, 74, 78, 96, 98, 117, 86, 99, 70, 119, 127, 58, 69]]


def key_label(code):
    return KEY_NAMES.get(code, "key %d" % code)


# --------------------------------------------------------------------------
# 1.4.0 (Nov 27): full backups. One file (JSON) with everything; restore asks what to bring back.
# Automatic: a minute after a change, when ckb-next's profiles change, when VerseBind is upgraded (the
# newest 10 kept); made by hand: never deleted; "before a restore": the newest 5 kept (for Undo).
# --------------------------------------------------------------------------

BACKUP_DIR = os.path.join(os.path.expanduser("~"), "VerseBind", "Backups")
BACKUP_EXT = ".vbbackup"
BACKUP_KEEP_AUTO = 10
BACKUP_KEEP_UNDO = 5
BACKUP_KINDS = {"auto": "automatic", "manual": "made by you", "undo": "before a restore"}
CKB_CONF = os.path.join(os.path.expanduser("~"), ".config", "ckb-next", "ckb-next.conf")
# what a page holds for the keyboard and for the mouse (a restore can bring back either part)
PAGE_KBD_KEYS = ["keys", "k100"]
PAGE_MOUSE_KEYS = ["bindings", "dpi", "stages", "stage", "polling", "light"]


def ckb_conf_fingerprint(text):
    """ckb-next's settings without what changes by itself (the current profile on every switch, the
    "modified" stamps, its window state), so only a real change in ckb-next counts."""
    import hashlib
    keep, section = [], ""
    for line in (text or "").splitlines():
        if line.startswith("["):
            section = line.strip()
            continue
        if section != "[Devices]":
            continue
        if re.search(r"\\(CurrentMode|CurrentProfile|HwModified|Modified)=", line):
            continue
        keep.append(line)
    return hashlib.sha256("\n".join(keep).encode("utf-8", "replace")).hexdigest() if keep else None


def backup_name(kind, when):
    return "VerseBind backup %s (%s)%s" % (time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(when)),
                                           BACKUP_KINDS.get(kind, kind), BACKUP_EXT)


def make_backup(settings, kind, why, ckb_text=None, naga_backup=None, when=None, folder=BACKUP_DIR):
    """Write one full backup; returns its path. settings: the whole settings (app pages included)."""
    when = when or time.time()
    data = {"versebind_backup": 1, "version": VERSION, "made": time.strftime("%Y-%m-%dT%H:%M:%S",
                                                                           time.localtime(when)),
            "kind": kind, "why": why, "settings": settings, "ckb_next_conf": ckb_text,
            "naga_backup": naga_backup}
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, backup_name(kind, when))
    n = 2
    while os.path.exists(path):              # two in the same second
        path = os.path.join(folder, backup_name(kind, when)[:-len(BACKUP_EXT)] + " %d%s" % (n, BACKUP_EXT))
        n += 1
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)
    prune_backups(folder)
    return path


def read_backup(path):
    """(data, None) or (None, why it can't be used)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return None, "couldn't read it (%s)" % e
    if not isinstance(data, dict) or data.get("versebind_backup") != 1 or not isinstance(data.get("settings"), dict):
        return None, "it isn't a VerseBind backup"
    return data, None


def list_backups(folder=BACKUP_DIR):
    """Newest first: [{"path", "kind", "made", "why", "version"}]. Reads only each file's first lines' worth."""
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for n in names:
        if not n.endswith(BACKUP_EXT):
            continue
        p = os.path.join(folder, n)
        m = re.search(r"\((automatic|made by you|before a restore)\)", n)
        kind = {v: k for k, v in BACKUP_KINDS.items()}.get(m.group(1) if m else "", "manual")
        try:
            mt = os.path.getmtime(p)
        except OSError:
            continue
        out.append({"path": p, "name": n, "kind": kind, "mtime": mt})
    out.sort(key=lambda b: b["mtime"], reverse=True)
    return out


def prune_backups(folder=BACKUP_DIR):
    """Keep the newest 10 automatic and 5 before-restore backups; never delete one made by hand."""
    seen = {"auto": 0, "undo": 0}
    for b in list_backups(folder):
        k = b["kind"]
        if k in seen:
            seen[k] += 1
            if seen[k] > (BACKUP_KEEP_AUTO if k == "auto" else BACKUP_KEEP_UNDO):
                try:
                    os.remove(b["path"])
                except OSError:
                    pass


def restore_plan(backup, settings, parts):
    """What a restore would do, without doing it. parts: {"settings": bool, "kbd": bool, "mouse": bool,
    "pages": [page names]}. Returns (new settings, changes [text], ckb text or None)."""
    old = backup["settings"]
    new = json.loads(json.dumps(settings))
    changes = []
    if parts.get("settings"):
        for k, v in old.items():
            if k in ("apps",) or k not in SETTING_RULES:
                continue
            if new.get(k) != v:
                new[k] = v
                changes.append("Setting <b>%s</b> back to %s" % (k, json.dumps(v)[:60]))
    cur = {p["id"]: p for p in new.get("apps") or []}
    want_pages = set(parts.get("pages") or [])
    for bp in old.get("apps") or []:
        whole = bp["name"] in want_pages
        kb, ms = parts.get("kbd") or whole, parts.get("mouse") or whole
        if not (kb or ms):
            continue
        p = cur.get(bp["id"])
        if p is None:
            if whole:
                cur[bp["id"]] = json.loads(json.dumps(bp))
                changes.append("<b>%s</b> page added back" % bp["name"])
            continue
        for part, keys, on in (("keyboard", PAGE_KBD_KEYS, kb), ("mouse", PAGE_MOUSE_KEYS, ms)):
            if not on:
                continue
            diff = []
            for k in keys:
                if k in bp and p.get(k) != bp[k]:
                    if k in ("keys", "bindings"):
                        for bid in sorted(set(bp[k]) | set(p.get(k) or {})):
                            a, b2 = (p.get(k) or {}).get(bid), bp[k].get(bid)
                            if a != b2:
                                diff.append("%s back to <i>%s</i> (now: %s)" % (
                                    BTN_NAME.get(bid, bid), binding_text(b2, True), binding_text(a, True)))
                    else:
                        diff.append("%s back to %s" % (k, json.dumps(bp[k])[:40]))
                    p[k] = json.loads(json.dumps(bp[k]))
            if diff:
                changes.append("<b>%s</b> page, %s: %s" % (bp["name"], part, ", ".join(diff[:6]) +
                                                            (" and %d more" % (len(diff) - 6) if len(diff) > 6 else "")))
        if whole:
            for k in ("name", "window", "antiafk"):
                if p.get(k) != bp.get(k):
                    p[k] = bp.get(k)
                    changes.append("<b>%s</b> page: %s back to %s" % (bp["name"], k, json.dumps(bp.get(k))))
    new["apps"] = list(cur.values())
    ckb = None
    if parts.get("kbd") and backup.get("ckb_next_conf"):
        try:
            with open(CKB_CONF, encoding="utf-8", errors="replace") as f:
                now_text = f.read()
        except OSError:
            now_text = ""
        if ckb_conf_fingerprint(now_text) != ckb_conf_fingerprint(backup["ckb_next_conf"]):
            ckb = backup["ckb_next_conf"]
            changes.append("ckb-next's profiles (macros, key colours) back as they were in the backup")
    return new, changes, ckb
