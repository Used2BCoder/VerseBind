#!/usr/bin/env python3
"""VerseBind engine (Stage 3).

Runs as a systemd user service (versebind-engine.service). It follows which window
is focused (KWin script), switches the K100 between its Desktop and Star Citizen
profiles (ckb-next), sets the NumLk/G3/G4 lights, and carries the safety net:
watchdog pings, fail-safe focus, clean release, wake-from-sleep re-check.

Stage 1b added the three toggles (NumLk Click & Hold, G3 sprint, G4 anti-AFK), which
go out through VerseBind's own virtual mouse and keyboard.

Stage 2 takes over ONE thing: the Naga's keyboard part (side keypad and tilt, which
the Linux profile sends as keystrokes). The pointer, the main buttons and the wheel are
never taken over, and the K100 is only listened to. If the engine stops for any
reason, Linux gives the keypad straight back to the mouse (R9, R15).

Stage 3 (themes) changes little here: notifications carry the VerseBind icon, the
Naga warning names the Linux profile's colour, and the obvious on/off pop-ups are gone.

1.2.0 (Mouse control update, Nov 25): the Naga stays on its VerseBind profile, which carries
VerseBind's own layout (thumbs F13-F24, tilts 102nd key / keypad =). Every Naga button goes
through the focused app's page (core.NagaMapper). The mouse's pointer part, which also carries
the movement, is taken over only while some page changes the left, right or middle button or
the wheel; the movement itself is passed straight on. A worker thread talks to the mouse over
USB (versebind_naga.py): it keeps the mouse on the VerseBind profile, checks that profile's
layout at every start (mouse profile integrity check), and sends each page's DPI and lighting
to the mouse's live settings when its app gets focus.
"""

import collections
import errno
import fcntl
import functools
import json
import logging
import logging.handlers
import os
import queue
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import versebind_core as core  # noqa: E402

BUS_NAME = "org.versebind.Engine"
OBJ_PATH = "/Engine"
IFACE = "org.versebind.Engine"
KWIN_SCRIPT_NAME = "versebind_focus"
KWIN_SCRIPT_FILE = os.path.join(HERE, "versebind_focus.js")
APP_ICON = "versebind"                # the Orbit V icon, installed by the installer (Stage 3)

HOME = os.path.expanduser("~")
STATE_DIR = os.path.join(HOME, ".local", "state", "versebind")
K100_SEEN_FILE = os.path.join(STATE_DIR, "k100-keys-seen.json")   # 1.3.0: K100 keys seen sending their F key
LOG_FILE = os.path.join(STATE_DIR, "versebind.log")
SETTINGS_FILE = os.path.join(HOME, ".config", "versebind", "settings.json")
RUNTIME_DIR = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "versebind")
RUN_MARKER = os.path.join(RUNTIME_DIR, "engine.running")
LOGIN_MARKER = os.path.join(RUNTIME_DIR, "login.done")      # gone after logout/reboot
AFK_STATE = os.path.join(RUNTIME_DIR, "antiafk.json")       # R44: survives a crash, not a logout (R16)
INPUT_DEVICES = os.environ.get("VERSEBIND_INPUT_DEVICES", "/proc/bus/input/devices")
UINPUT = os.environ.get("VERSEBIND_UINPUT", "/dev/uinput")
# Claude's tests only: fake device nodes, a file that records what the virtual devices send,
# and a file that records take-overs (grabs) instead of doing them
DEV_DIR = os.environ.get("VERSEBIND_DEV_DIR")
FAKE_UINPUT = os.environ.get("VERSEBIND_FAKE_UINPUT")
FAKE_GRAB = os.environ.get("VERSEBIND_FAKE_GRAB")

EV_FMT = "llHHi"
EV_SIZE = struct.calcsize(EV_FMT)
EV_SYN, EV_KEY, EV_REL = 0, 1, 2
KEY_BYTES = 96
EVIOCGKEY = 0x80000000 | (KEY_BYTES << 16) | (ord("E") << 8) | 0x18
EVIOCGRAB = 0x40044590
WATCHED_KEYS = {code: "%s (%s)" % (core.FKEY_NAMES[code], core.key_label(code)) for code in core.FKEY_ACTIONS}

UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
UI_DEV_SETUP = 0x405C5503
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
BUS_VIRTUAL = 0x06

RECENT = collections.deque(maxlen=200)
log = logging.getLogger("versebind")


# --------------------------------------------------------------------------
# Logging (R41): plain text, rotated; ordinary typing is never logged
# --------------------------------------------------------------------------

class _Recent(logging.Handler):
    def emit(self, record):
        RECENT.append(self.format(record))


def setup_logging():
    os.makedirs(STATE_DIR, exist_ok=True)
    log.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    rh = _Recent()
    rh.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(logging.Formatter("%(message)s"))
    for h in (fh, rh, sh):
        log.addHandler(h)


def safe(fn):
    """GLib callbacks: log any exception instead of losing it; keep timers alive."""
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except Exception:
            log.exception("Internal error in %s", fn.__name__)
            return True
    return wrapper


# --------------------------------------------------------------------------
# systemd notify (Type=notify, WatchdogSec)
# --------------------------------------------------------------------------

class SdNotify:
    def __init__(self):
        addr = os.environ.get("NOTIFY_SOCKET")
        self.sock = None
        if addr:
            if addr.startswith("@"):
                addr = "\0" + addr[1:]
            try:
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC)
                self.sock.connect(addr)
            except OSError as e:
                log.warning("Could not reach systemd's notify socket: %s", e)
                self.sock = None

    @property
    def under_systemd(self):
        return self.sock is not None

    def send(self, msg):
        if self.sock:
            try:
                self.sock.send(msg.encode())
            except OSError:
                pass


# --------------------------------------------------------------------------
# VerseBind's own virtual mouse and keyboards (as in Test 4)
# --------------------------------------------------------------------------

class VirtualDevice:
    """A virtual input device made directly through /dev/uinput. When the engine dies for
    any reason the kernel removes it, and KDE lets go of anything it was holding (R9)."""

    def __init__(self, name, keys=(), rels=()):
        self.name = name
        self.down = set()
        if FAKE_UINPUT:
            self.fd = None
            self.fake = open(FAKE_UINPUT, "a", buffering=1)
            self.fake.write("create %s\n" % name)
            return
        self.fake = None
        self.fd = os.open(UINPUT, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            if keys:
                fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
                for k in keys:
                    fcntl.ioctl(self.fd, UI_SET_KEYBIT, k)
            if rels:
                fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)
                for r in rels:
                    fcntl.ioctl(self.fd, UI_SET_RELBIT, r)
            setup = struct.pack("HHHH80sI", BUS_VIRTUAL, 0x1234, 0x5678, 1, name.encode()[:79], 0)
            fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
            fcntl.ioctl(self.fd, UI_DEV_CREATE)
        except OSError:
            os.close(self.fd)
            raise

    def emit(self, events):
        if self.fake:
            for t, c, v in events:
                self.fake.write("%s %d %d %d\n" % (self.name.split()[-1], t, c, v))
            return
        data = b"".join(struct.pack(EV_FMT, 0, 0, t, c, v) for t, c, v in events)
        data += struct.pack(EV_FMT, 0, 0, EV_SYN, 0, 0)
        os.write(self.fd, data)

    def press(self, codes):
        self.emit([(EV_KEY, c, 1) for c in codes])
        self.down.update(codes)

    def release(self, codes):
        codes = [c for c in codes if c in self.down]
        if codes:
            self.emit([(EV_KEY, c, 0) for c in codes])
            self.down.difference_update(codes)

    def tap(self, codes):
        """Press in order, then let go in reverse, one key per frame (Copy/Paste, R35)."""
        for c in codes:
            self.press([c])
        for c in reversed(codes):
            self.release([c])

    def move(self, dx, dy=0):
        ev = []
        if dx:
            ev.append((EV_REL, core.REL_X, dx))
        if dy:
            ev.append((EV_REL, core.REL_Y, dy))
        if ev:
            self.emit(ev)                            # one small step of the nudge circle (R19)

    def scroll(self, n):
        """n wheel clicks (R14), with the high-resolution value that goes with them."""
        self.emit([(EV_REL, core.REL_WHEEL, n), (EV_REL, core.REL_WHEEL_HI_RES, 120 * n)])

    def close(self):
        try:
            self.release(list(self.down))
        except OSError:
            pass
        if self.fake:
            self.fake.write("destroy %s\n" % self.name)
            self.fake.close()
            return
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        except OSError:
            pass
        try:
            os.close(self.fd)
        except OSError:
            pass


# --------------------------------------------------------------------------
# Small system helpers
# --------------------------------------------------------------------------

def read_text(path, limit=65536):
    try:
        with open(path, "rb") as f:
            return f.read(limit).decode(errors="replace")
    except OSError:
        return ""


def scan_processes(game_process):
    """One pass over /proc: is the game running, is ckb-next (the GUI/controller) running."""
    game, ckb = False, False
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        comm = read_text("/proc/%s/comm" % name, 64).strip()
        if comm == "ckb-next":
            ckb = True
        if not game:
            cmd = read_text("/proc/%s/cmdline" % name, 4096).replace("\0", " ")
            if core.is_game_cmdline(cmd, game_process):
                game = True
    return game, ckb


def daemon_running():
    """ckb-next's background part (ckb-next-daemon, a system service)."""
    for name in os.listdir("/proc"):
        if name.isdigit() and read_text("/proc/%s/comm" % name, 64).strip() == "ckb-next-daemon":
            return True
    return False


def seconds_since_login():
    """Seconds since this desktop session's graphical-session.target came up, or None if unknown."""
    try:
        out = subprocess.run(["systemctl", "--user", "show", "graphical-session.target", "-p",
                              "ActiveEnterTimestampMonotonic", "--value"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, timeout=3).stdout.strip()
        usec = int(out or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if usec <= 0:
        return None
    return time.clock_gettime(time.CLOCK_MONOTONIC) - usec / 1e6


def start_ckb_next(why):
    """Start ckb-next as its own login entry does, in its own scope so it never belongs to VerseBind
    (1.4.0: only at login if just the daemon came up, and after a restore of its profiles)."""
    cmd = ["ckb-next", "--background"]
    for full in (["systemd-run", "--user", "--scope", "--quiet", "--collect"] + cmd, cmd):
        try:
            subprocess.Popen(full, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            log.info("ckb-next started (%s)", why)
            return True
        except OSError:
            continue
    log.warning("ckb-next could not be started (%s)", why)
    return False


def ckb_is_running():
    for name in os.listdir("/proc"):
        if name.isdigit() and read_text("/proc/%s/comm" % name, 64).strip() == "ckb-next":
            return True
    return False


def pipe_send(path, text):
    """Write one command to a ckb-next Pipe effect without ever blocking."""
    if not os.path.exists(path):
        return "pipe missing"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as e:
        return "not open (%s)" % e.strerror
    try:
        os.write(fd, (text + "\n").encode())
        return "ok"
    except OSError as e:
        return "write failed (%s)" % e.strerror
    finally:
        os.close(fd)


def pipe_reader(path):
    """Does ckb-next have this light pipe open? "reader", "none" or "missing". Writes nothing.
    ckb-next keeps the pipes open only while the Star Citizen profile is active (probe, Nov 24)."""
    try:
        st = os.stat(path)
    except OSError:
        return "missing"
    if not stat.S_ISFIFO(st.st_mode):
        return "missing"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as e:
        return "none" if e.errno == errno.ENXIO else "missing"
    os.close(fd)
    return "reader"


def keys_down(fd):
    """Keys held on an input node right now, or None if the node can't say."""
    buf = bytearray(KEY_BYTES)
    try:
        fcntl.ioctl(fd, EVIOCGKEY, buf, True)
    except OSError:
        return None
    out = []
    for byte_i, b in enumerate(buf):
        if b:
            for bit in range(8):
                if b & (1 << bit):
                    out.append(byte_i * 8 + bit)
    return out


GREEN, RED = "rgb 00ff00ff", "rgb ff0000ff"
AMBER = "#ff9a1f"                       # 1.2.0: the logo's pulse while anti-AFK is on (light by state)
ALT_KEYS = {56, 100}                    # Left Alt, Right Alt


# --------------------------------------------------------------------------
# 1.2.0: the Naga over USB (Mouse control update). One worker thread does every USB job, so the
# main loop (and the pointer, while it is taken over) never waits for the mouse. Each job opens the
# mouse fresh (hand-back: never by port or hidraw number) and hands its result back to the main loop.
# --------------------------------------------------------------------------

class MouseLink:
    POLL_S = 3.0                    # check the active profile (and the DPI stage) this often
    POLL_MISSING_S = 10.0           # ... and look for the mouse this often while it isn't there
    SETTLE_S = 0.35                 # after a focus change, as for the keyboard (Test 5)

    def __init__(self, engine):
        self.e = engine
        self.q = queue.Queue()
        self.thread = None
        self.pending = set()
        self.vn = None
        self.vb = core.MOUSE["vb_profile"]
        self.checked = False                    # integrity check done since the engine started
        self.poll_at = 0.0
        self.apply_due = None
        self.afk_shown = None
        self.selftest_until = 0.0
        self.seq = 0
        self.st = {"state": "starting", "text": "", "firmware": None, "profiles": [], "names": {}, "active": None,
                   "integrity": {"state": "not checked", "text": "", "at": None},
                   "live": {"dpi": None, "stage": None, "stages": [], "polling": None, "light": {}, "page": None},
                   "stored_stage": None, "message": None, "result": None, "detail": None, "changed_at": None}

    # ---------------- the worker ----------------
    def start(self):
        try:
            import versebind_naga
            self.vn = versebind_naga
        except Exception as e:                 # never stops the engine: keypad and keyboard still work
            self.st.update(state="error", text="VerseBind's mouse part could not load (%s)" % e)
            log.error("Mouse: %s", self.st["text"])
            return
        self.thread = threading.Thread(target=self.worker, name="naga-usb", daemon=True)
        self.thread.start()
        self.connect("engine start")

    def stop(self):
        if self.thread:
            self.q.put(None)

    def worker(self):
        while True:
            job = self.q.get()
            if job is None:
                return
            name, fn, cb = job
            res, err = None, None
            try:
                # 1.5.2 (public build): writing to the mouse's memory only when Settings allow it
                s = self.e.settings
                self.vn.set_write_permission(s.get("mouse_write_memory"), s.get("mouse_write_any_model"))
                # OpenRazer / OpenRGB are looked for when connecting, not on every 3-second check
                with self.vn.open_mouse(check_conflicts=name in ("connect", "read")) as m:
                    res = fn(m)
            except self.vn.MouseError as ex:
                err = ex
            except Exception as ex:
                log.exception("Mouse job %s failed", name)
                err = self.vn.MouseError("internal error (%s)" % ex)
            self.e.GLib.idle_add(self.done, name, res, err, cb)

    def submit(self, name, fn, cb=None, again=False):
        if self.thread is None:
            return False
        if name in self.pending and not again:
            return False
        self.pending.add(name)
        self.q.put((name, fn, cb))
        return True

    @safe
    def done(self, name, res, err, cb):
        self.pending.discard(name)
        before = self.st["state"]
        if err is not None:
            code = getattr(err, "code", 4)
            state = {2: "not found", 3: "no access", 5: "conflict", 6: "conflict"}.get(code, "error")
            if code in (1, 7):                   # 7: writing to the mouse is switched off (not a fault)
                state = before if before not in ("starting",) else "connected"
            self.st["text"] = str(err)
            if state != before or (state == "error" and self.st.get("last_err") != str(err)):
                if state == "not found":
                    log.info("Mouse (USB): not found")
                else:
                    log.warning("Mouse (USB): %s", err)
            self.st["state"] = state
            self.st["last_err"] = str(err)
        else:
            self.st["state"] = "connected"
            self.st["text"] = ""
            if before != "connected":
                log.info("Mouse (USB): connected")
        if cb:
            cb(res, err)
        return False

    # ---------------- jobs ----------------
    def page_snapshot(self):
        p = self.e.page or {}
        s = self.e.settings
        return {"name": p.get("name"), "dpi": json.loads(json.dumps(p.get("dpi") or {})),
                "light": json.loads(json.dumps(p.get("light") or {})), "follow": bool(s.get("mouse_follow_focus")),
                "afk": bool(self.e.ctl.afk and s.get("mouse_light_by_state"))}

    def keep_wanted(self):
        return bool(self.e.settings.get("mouse_keep_profile")) and time.monotonic() >= self.selftest_until

    def connect(self, why, force_check=False):
        """At start, after a replug and after waking up: the profile, the layout, the page's DPI and lighting."""
        vn, vb = self.vn, self.vb
        if vn is None:
            return
        keep = self.keep_wanted()
        check = bool(self.e.settings.get("mouse_integrity_check")) and (force_check or not self.checked)
        page = self.page_snapshot()

        def job(m):
            out = vn.info(m)
            out["why"] = why
            out["switched_from"] = None
            if keep and out["active"] != vb and vb in out["profiles"]:
                out["switched_from"] = out["active"]
                vn.set_active(m, vb)
                out["active"] = vb
            if check:
                if vb not in out["profiles"]:
                    out["integrity"] = ("no profile", "the mouse has no profile %d" % vb)
                else:
                    try:
                        bad = vn.check_layout(m, vb)
                        if bad and not vn.writes_allowed(m):
                            # 1.5.2: report only; nothing is written while writing is switched off
                            out["integrity"] = ("not written", "%d button%s differ%s from VerseBind's layout; writing "
                                                "to the mouse is off (Settings \u203a Mouse (Naga))"
                                                % (len(bad), "" if len(bad) == 1 else "s", "s" if len(bad) == 1 else ""))
                        elif bad:
                            vn.apply_layout(m, vb)
                            out["integrity"] = ("repaired", "VerseBind's layout put back on %d button%s"
                                                % (len(bad), "" if len(bad) == 1 else "s"))
                        else:
                            out["integrity"] = ("ok", "VerseBind profile matches")
                    except vn.MouseError as ex:
                        out["integrity"] = ("failed", str(ex))
            if page["follow"] and vb in out["profiles"]:
                out["live"] = self.apply_page(m, page)
            try:
                out["stored_stage"] = vn.read_stages(m, vb)[0]
            except vn.MouseError:
                pass
            return out
        self.submit("connect", job, self.connected, again=force_check)

    def connected(self, res, err):
        if err is not None:
            return
        st = self.st
        st.update(firmware=res["firmware"], profiles=res["profiles"], names=res["names"], active=res["active"])
        if res.get("stored_stage") is not None:
            st["stored_stage"] = res["stored_stage"]
        log.info("Mouse (USB, %s): firmware %s, profiles %s, active %s (%s)", res["why"], res["firmware"],
                 ", ".join("%d%s" % (p, " \"%s\"" % res["names"][p] if res["names"].get(p) else "")
                           for p in res["profiles"]), res["active"], self.colour(res["active"]))
        if res.get("switched_from") is not None:
            self.switched_back(res["switched_from"])
        if "integrity" in res:
            self.checked = True
            state, text = res["integrity"]
            st["integrity"] = {"state": state, "text": text, "at": time.strftime("%Y-%m-%d %H:%M")}   # 1.5.1: with the date
            (log.info if state in ("ok", "repaired") else log.warning)("Mouse profile integrity check: %s", text)
            if state == "repaired":
                self.e.add_event("Mouse: VerseBind's layout put back on its profile")
        if res.get("live"):
            self.lived(res["live"], None)

    def apply_page(self, m, page):
        """In the worker: the page's DPI stages and polling on the VerseBind profile (written only when they
        differ), then its DPI and lighting on the live profile (nothing saved)."""
        vn, vb = self.vn, self.vb
        d = page["dpi"]
        stages = d.get("stages") or [800]
        act = max(1, min(len(stages), int(d.get("active", 1))))
        out = {"page": page["name"], "stages": stages, "stage": act, "polling": d.get("polling"), "light": {},
               "flash": []}
        if vn.writes_allowed(m):            # 1.5.2: stored DPI stages and polling only when writing is allowed
            if vn.set_stages(m, vb, stages, act):
                out["flash"].append("DPI stages")
            if vn.set_polling(m, vb, d.get("polling", 1000)):
                out["flash"].append("polling rate")
        out["dpi"] = vn.live_dpi(m, stages[act - 1])
        for z, l in (page.get("light") or {}).items():
            if z == "logo" and page.get("afk"):
                out["light"][z] = {"effect": vn.live_light(m, z, "breathing", AMBER, 255), "colour": AMBER}
            else:
                out["light"][z] = {"effect": vn.live_light(m, z, l["effect"], l["colour"], l["bright"]),
                                   "colour": l["colour"]}
        return out

    def lived(self, res, err):
        if err is not None or not res:
            return
        live = self.st["live"]
        if res.get("page") != live.get("page") or res.get("dpi") != live.get("dpi"):
            log.info("Mouse: %s page: %s DPI (stage %d of %d), %s Hz, lighting %s%s", res["page"], res["dpi"],
                     res["stage"], len(res["stages"]), res["polling"],
                     ", ".join("%s %s" % (z, v["effect"]) for z, v in res["light"].items()),
                     ("; written to the VerseBind profile: " + ", ".join(res["flash"])) if res["flash"] else "")
        live.update(res)
        self.st["stored_stage"] = res["stage"]
        self.afk_shown = bool(self.e.ctl.afk and self.e.settings.get("mouse_light_by_state"))

    def page_changed(self, at_once=False):
        if self.e.settings.get("mouse_follow_focus") or at_once:
            self.apply_due = time.monotonic() + (0 if at_once else self.SETTLE_S)

    def dpi_step(self, step):
        """A Naga button bound to "Changes DPI": the next or previous stage of the page, live (nothing saved)."""
        vn = self.vn
        if vn is None:
            return
        stages = (self.e.page.get("dpi") or {}).get("stages") or [800]
        cur = self.st["live"].get("stage") or (self.e.page.get("dpi") or {}).get("active", 1)
        new = max(1, min(len(stages), cur + (1 if step == "next" else -1)))
        dpi = stages[new - 1]

        def job(m):
            return vn.live_dpi(m, dpi)

        def cb(res, err):
            if err is None:
                self.st["live"].update(dpi=res, stage=new)
                if self.e.settings.get("mouse_show_dpi"):
                    self.e.add_event(core.dpi_toast_text(res))
        self.submit("dpi", job, cb, again=True)

    def on_tick(self, now):
        if self.apply_due is not None and now >= self.apply_due and self.vn is not None:
            if "apply" in self.pending:
                self.apply_due = now + 0.2
            else:
                self.apply_due = None
                page = self.page_snapshot()
                if page["follow"] or page["afk"] or self.afk_shown:
                    vn, vb = self.vn, self.vb

                    def job(m):
                        if not page["follow"]:            # only the anti-AFK pulse comes and goes
                            l = page["light"].get("logo") or {"effect": "spectrum", "colour": "#ffffff", "bright": 255}
                            eff = vn.live_light(m, "logo", "breathing", AMBER, 255) if page["afk"] else \
                                vn.live_light(m, "logo", l["effect"], l["colour"], l["bright"])
                            return {"page": page["name"], "light_only": eff}
                        if vb not in m.rm.profile_list():
                            raise vn.MouseError("the mouse has no profile %d" % vb, 1)
                        return self.apply_page(m, page)

                    def cb(res, err):
                        if err is None and res and "light_only" not in res:
                            self.lived(res, None)
                        elif err is None:
                            self.afk_shown = page["afk"]
                    self.submit("apply", job, cb)
        want = bool(self.e.ctl.afk and self.e.settings.get("mouse_light_by_state"))
        if self.afk_shown is not None and want != self.afk_shown and self.apply_due is None:
            self.afk_shown = want
            self.apply_due = now

    @safe
    def timer(self):
        now = time.monotonic()
        if self.vn is None or now < self.poll_at:
            return True
        here = self.st["state"] == "connected"
        fast = now < self.selftest_until             # the self-test watches the profile change
        self.poll_at = now + (1.0 if fast else self.POLL_S if here or self.e.naga else self.POLL_MISSING_S)
        if not here:
            if self.e.naga or self.st["state"] == "starting":
                self.connect("found again")
            return True
        vn, vb = self.vn, self.vb
        keep = self.keep_wanted()

        def job(m):
            out = {"active": vn.active(m), "switched_from": None}
            if keep and out["active"] != vb:
                ids = m.rm.profile_list()
                if vb in ids:
                    out["switched_from"] = out["active"]
                    vn.set_active(m, vb)
                    out["active"] = vb
            if out["active"] == vb:
                try:
                    out["stored"] = vn.read_stages(m, vb)
                except vn.MouseError:
                    pass
            return out
        self.submit("poll", job, self.polled)
        return True

    def polled(self, res, err):
        if err is not None:
            return
        st = self.st
        if res["active"] != st["active"] and res.get("switched_from") is None:
            log.info("Mouse: now on profile %s (%s)", res["active"], self.colour(res["active"]))
            if st["active"] is not None:
                self.e.mapper.seen("pb", "Now on profile %s (%s)" % (res["active"], self.colour(res["active"])))
        st["active"] = res["active"]
        if res.get("switched_from") is not None:
            self.switched_back(res["switched_from"])
            self.e.mapper.seen("pb", "Profile %s; VerseBind switched back" % self.colour(res["switched_from"]))
        if "stored" in res:
            act, stages = res["stored"]
            if st.get("stored_stage") is not None and act != st["stored_stage"] and 1 <= act <= len(stages):
                # the DPI buttons behind the wheel (handled inside the mouse) changed the stage
                old = st["stored_stage"]
                st["live"].update(stage=act, dpi=stages[act - 1], stages=stages)
                log.info("Mouse: DPI %d (stage %d of %d, DPI button)", stages[act - 1], act, len(stages))
                self.e.mapper.seen("d1" if act > old else "d2", "DPI %d" % stages[act - 1])
                if self.e.settings.get("mouse_show_dpi"):
                    self.e.add_event(core.dpi_toast_text(stages[act - 1]))
            st["stored_stage"] = act

    def switched_back(self, was):
        name = self.st["names"].get(was) if was else None
        what = "its %s profile" % ("\"%s\"" % name if name else self.colour(was)) if was else "its live profile"
        text = "The mouse was on %s. VerseBind switched it back to the VerseBind profile." % what
        log.info("Mouse: %s", text)
        self.seq += 1
        self.st["message"] = {"seq": self.seq, "text": text}

    def colour(self, p):
        return core.MOUSE["profile_colours"].get(p, "live" if p == 0 else "?")

    def warning(self):
        """The yellow message when the mouse is on another profile and VerseBind is told not to move it."""
        st = self.st
        if st["state"] != "connected" or st["active"] in (None, self.vb) or self.keep_wanted() or \
                time.monotonic() < self.selftest_until:
            return ""
        c = core.MOUSE["profile_colours"][self.vb]
        return ("The Naga is on its %s profile, not the VerseBind profile. The keypad and tilt won't work properly. "
                "Press the button under the mouse until its light is %s." % (self.colour(st["active"]), c))

    def status(self):
        st = dict(self.st)
        st.pop("last_err", None)
        st["vb_profile"] = self.vb
        st["colours"] = core.MOUSE["profile_colours"]
        st["busy"] = sorted(self.pending)
        st["selftest"] = time.monotonic() < self.selftest_until
        st["names"] = {str(k): v for k, v in st["names"].items()}
        return st

    # ---------------- commands (versebind mouse ..., the window's buttons) ----------------
    def result(self, job, ok, text):
        self.seq += 1
        self.st["result"] = {"seq": self.seq, "job": job, "ok": ok, "text": text, "at": time.strftime("%H:%M:%S")}
        (log.info if ok else log.warning)("Mouse %s: %s", job, text)

    def command(self, args):
        vn, vb = self.vn, self.vb
        if vn is None:
            return "error: VerseBind's mouse part isn't working (%s)" % self.st["text"]
        c = args[0].lower() if args else "status"
        rest = " ".join(args[1:]).split()
        if c == "status":
            return json.dumps(self.status())
        if c == "check":
            self.connect("asked for", force_check=True)
            return "ok: checking the VerseBind profile"
        if c == "read":
            def job(m):
                out = vn.info(m)
                out["summary"] = {p: vn.read_profile_summary(m, p) for p in out["profiles"]}
                try:
                    out["layout_bad"] = vn.check_layout(m, vb) if vb in out["profiles"] else None
                except vn.MouseError:
                    out["layout_bad"] = None
                return out

            def cb(res, err):
                if err is not None:
                    self.result("read", False, str(err))
                    return
                self.st.update(profiles=res["profiles"], names=res["names"], active=res["active"],
                               firmware=res["firmware"])
                self.st["detail"] = {"summary": {str(k): v for k, v in res["summary"].items()},
                                     "layout_ok": None if res["layout_bad"] is None else not res["layout_bad"],
                                     "at": time.strftime("%H:%M:%S")}
                self.result("read", True, "profiles %s read" % ", ".join(map(str, res["profiles"])))
            self.submit("read", job, cb, again=True)
            return "ok: reading the mouse"
        if c == "selftest":
            secs = float(rest[0]) if rest and rest[0].replace(".", "").isdigit() else 60.0
            self.selftest_until = time.monotonic() + max(0.0, min(secs, 300.0))
            self.poll_at = 0.0
            return "ok: the mouse may leave the VerseBind profile for %d s (self-test)" % secs
        if c == "set" and rest and rest[0].isdigit():
            n = int(rest[0])

            def job(m):
                t = time.monotonic()
                vn.set_active(m, n)
                return n, time.monotonic() - t

            def cb(res, err):
                if err is not None:
                    self.result("set", False, str(err))
                    return
                self.st["active"] = res[0]
                self.result("set", True, "profile %d (%s) in %.2f s" % (res[0], self.colour(res[0]), res[1]))
            self.submit("set", job, cb, again=True)
            return "ok: switching to profile %d" % n
        if c in ("remove-windows", "factory-reset", "add-profile"):
            def job(m):
                if c == "add-profile":
                    p = vn.create_profile(m)
                    return "no free place on the mouse" if p is None else "profile %d added (%s, factory " \
                        "settings)" % (p, self.colour(p))
                if c == "factory-reset":
                    return "; ".join(vn.factory_reset(m, vb))
                gone = [p for p in m.rm.profile_list() if p != vb]
                for p in gone:
                    vn.delete_profile(m, p, vb)
                return "deleted profile%s %s" % ("" if len(gone) == 1 else "s", ", ".join(map(str, gone))) \
                    if gone else "only the VerseBind profile is stored; nothing to remove"

            def cb(res, err):
                self.result(c, err is None, str(err) if err is not None else res)
                self.connect("after %s" % c)
            self.submit(c, job, cb, again=True)
            return "ok: started (a backup is saved first)"
        return "error: mouse status | read | check | set N | selftest [seconds] | add-profile | remove-windows | " \
               "factory-reset"


# --------------------------------------------------------------------------
# The engine
# --------------------------------------------------------------------------

class Engine:
    def __init__(self):
        self.settings, note = core.load_settings(SETTINGS_FILE)
        if note:
            log.warning(note)
        s = self.settings
        self.focus = core.FocusTracker(core.game_classes(s))
        self.game = core.GameProcess(s["game_closed_after_s"])
        self.planner = core.ProfilePlanner(s["profile_settle_s"])
        self.ctl = core.Controller(s)
        self.mapper = core.NagaMapper(s)      # 1.2.0: every Naga button through the focused app's page
        self.page = core.page_for(s["apps"], "")
        self.mouse = MouseLink(self)          # 1.2.0: the Naga over USB (worker thread)
        self.tests = core.TestScreen()
        self.notifier = SdNotify()
        self.watchdog_usec = os.environ.get("WATCHDOG_USEC")    # set by systemd (WatchdogSec)
        self.sleep_delay_fd = None
        self.fkey_warned = set()
        self.fkey_warning = ""
        self.ckb_running = False
        self.ckb_ready_at = 0.0
        self.ckb_missing_since = time.monotonic()   # 1.1.0: the window warns after about a minute
        # 1.1.0: seeing the keyboard's real profile (the profile key, Nov 24)
        self.profile_check_at = 0.0
        self.observe_after = 0.0            # not right after VerseBind's own switch (pipes still settling)
        self.pipes_work = False             # a reader was seen on a light pipe since the engine started
        self.ckb_conf_cache = (None, None)  # (mtime, mode name)
        self.seen_last = None               # a change counts after two readings in a row (0.5 s apart)
        self.switch_state = "idle"
        self.switch_since = 0.0
        self.switch_target = None
        self.switch_proc = None
        self.switch_serial = 0
        self.inputs = {}                    # path -> (fd, watch id, "K100" | "Naga" | "NagaKeys")
        self.k100 = False
        self.naga = False
        self.naga_roles = {}                # Naga event node -> what it sends (R15)
        self.grabbed = set()                # the Naga parts VerseBind has taken over (keypad parts; the pointer part
                                            # only while a page changes its buttons, 1.2.0)
        self.pointer_wanted = core.pointer_grab_needed(s["apps"])
        self.pointer_frames = {}            # pointer part -> movement waiting for its SYN (forwarded unchanged)
        self.pointer_down = {}              # pointer part -> buttons held on it before it is taken over
        self.unknown_keys_at = -1e9
        self.grab_note = "not taken over yet"
        self.grab_tried_at = -1e9
        self.grab_warned = set()
        self.naga_down = {}                 # node -> keys seen held on it (before it is taken over)
        self.k100_down = set()              # K100 keys held now (only used to spot Alt+Tab)
        self.wheel_seen = (None, 0.0)       # 1.3.0: last wheel direction noted for Last button, and when
        # 1.3.0: the K100 keys seen sending their spare F key (so set up in ckb-next); NumLk, G3, G4 always are
        self.k100_seen = {"kNumLk", "kG3", "kG4"}
        try:
            with open(K100_SEEN_FILE) as f:
                self.k100_seen |= {b for b in json.load(f) if b in core.K100_CODE}
        except (OSError, ValueError, TypeError):
            pass
        self.vmouse = None
        self.vkbd = None
        self.vpad = None
        self.virtual_note = "not made yet"
        self.kwin_ok = False
        self.kwin_loaded_at = -1e9
        self.window_tall = False        # the window is stretched to full height on every page but Status (0.2.14)
        self.kwin_attempts = 0
        self.inhibit = None
        self.inhibit_notes = []
        self.started_wall = time.time()
        self.started = time.monotonic()
        self.restarted_after_problem = False
        self.game_was_running = False
        self.game_running_now = False
        self.open_classes = set()              # 1.5.1: window names of the open windows (from the focus script)
        self.last_used = {}                    # 1.5.1: app page id -> when its app last had focus
        self.was_focused = False
        self.scans = 0
        self.quitting = False
        self.exit_code = 0
        self.events = collections.deque(maxlen=30)      # pop-ups for the window
        self.event_seq = 0
        self.test_until = 0.0               # the Test screen is open (heartbeat)
        self.test_hold_sc = False           # "Test the VerseBind bound keys" (R27)
        self.test_events = collections.deque(maxlen=60)
        self.test_seq = 0
        self.flashing = False
        self.flash_stop = False
        self.k100_last = None             # 1.4.0: the last special key and what it did (Settings > Keyboard)
        self.backup_due = None            # 1.4.0: automatic backup a minute after the last change
        self.backup_why = []
        self.backup_last = None           # {"when", "why", "kind", "path"}
        self.backup_busy = False
        self.ckb_fp = None                # fingerprint of ckb-next's profiles (a real change => a backup)
        self.ckb_fp_at = 0.0
        self.ckb_login_tried = False      # 1.4.0: start ckb-next once if only its daemon came up at login
        self.notify_test_at = -1e9
        self.session_game_started = None    # for the window's session clock

    # ---------------- start-up ----------------
    def start(self):
        try:
            import dbus
            import dbus.service
            from dbus.mainloop.glib import DBusGMainLoop
            from gi.repository import GLib
        except Exception as e:
            log.error("A Python part VerseBind needs is missing (%s). Run: versebind check", e)
            return 1
        self.dbus, self.GLib = dbus, GLib
        DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SessionBus()
        reply = self.bus.request_name(BUS_NAME, dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
        if reply not in (dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER, dbus.bus.REQUEST_NAME_REPLY_ALREADY_OWNER):
            log.error("Another VerseBind engine is already running; this one stops.")
            return 1
        engine = self

        class Obj(dbus.service.Object):
            @dbus.service.method(IFACE, in_signature="s", out_signature="")
            def Report(self, s):
                engine.on_report(str(s))

            @dbus.service.method(IFACE, in_signature="", out_signature="s")
            def WindowTall(self):
                return "1" if engine.window_tall else "0"

            @dbus.service.method(IFACE, in_signature="", out_signature="s")
            def WindowPlace(self):
                return json.dumps(engine.settings.get("window_place") or {})

            @dbus.service.method(IFACE, in_signature="s", out_signature="s",
                                 async_callbacks=("reply", "error"))
            def BringFront(self, activity, reply, error):
                engine.bring_front(str(activity), reply)

            @dbus.service.method(IFACE, in_signature="", out_signature="s")
            def GetStatus(self):
                return json.dumps(engine.status())

            @dbus.service.method(IFACE, in_signature="s", out_signature="s")
            def Command(self, c):
                return engine.command(str(c))

        self.obj = Obj(self.bus, OBJ_PATH)

        os.makedirs(RUNTIME_DIR, exist_ok=True)
        if os.path.exists(RUN_MARKER):
            self.restarted_after_problem = True
        with open(RUN_MARKER, "w") as f:
            f.write(str(os.getpid()))

        first_of_session = not os.path.exists(LOGIN_MARKER)
        open(LOGIN_MARKER, "w").close()
        log.info("Engine started, version %s (pid %d)%s%s", core.VERSION, os.getpid(),
                 "" if self.notifier.under_systemd else " - not under systemd",
                 " - first start since login" if first_of_session else "")
        log.info("Hardware: keyboard \"%s\", mouse \"%s\" (VerseBind profile: %d, %s)", core.KEYBOARD["name"],
                 core.MOUSE["name"], core.MOUSE["vb_profile"], core.MOUSE["profile_colours"][core.MOUSE["vb_profile"]])
        log.info("App pages: %s", ", ".join("%s%s" % (p["name"], " (%s)" % p["window"] if p["window"] else "")
                                            for p in self.settings["apps"]))
        if self.restarted_after_problem:
            log.warning("The engine restarted after a problem (crash or watchdog).")
            self.notify("VerseBind restarted", "VerseBind restarted itself after a problem. "
                        "Held click and sprint were let go; details are in the log.", urgency=2)

        # KWin coming and going; sleep and wake
        self.bus.add_signal_receiver(self.on_name_owner, "NameOwnerChanged", "org.freedesktop.DBus",
                                     arg0="org.kde.KWin")
        try:
            self.sysbus = dbus.SystemBus()
            self.sysbus.add_signal_receiver(self.on_prepare_for_sleep, "PrepareForSleep",
                                            "org.freedesktop.login1.Manager", "org.freedesktop.login1",
                                            "/org/freedesktop/login1")
            self.take_sleep_delay()
        except Exception as e:
            self.sysbus = None
            log.warning("Can't watch for sleep and wake (%s)", e)

        self.make_virtual_devices()
        self.restore_afk()                      # after the system bus, so the sleep block is complete
        self.mouse.start()                      # 1.2.0: connect to the Naga (profile, integrity check, page)

        self.scan()            # also loads the KWin focus script (no report yet)

        target = str(self.settings.get("login_activity") or "").strip()
        if first_of_session and target:
            # KDE leaves you on the activity where VerseBind's window opened (Gaming).
            # Twice: KDE may still be restoring the last activity on the first try.
            GLib.timeout_add(5000, self.login_activity, target, False)
            GLib.timeout_add(12000, self.login_activity, target, True)

        GLib.timeout_add(20, self.tick)
        GLib.timeout_add(20000, safe(self.upgrade_backup))   # 1.4.0: a backup when a new version first starts
        GLib.timeout_add(2000, self.scan)
        GLib.timeout_add(1000, self.mouse.timer)
        GLib.timeout_add(1000, self.watchdog_ping)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, self.on_signal, "stop signal")
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGINT, self.on_signal, "Ctrl+C")
        self.notifier.send("READY=1\nSTATUS=Running")
        self.watchdog_ping()
        self.loop = GLib.MainLoop()
        self.loop.run()
        return self.exit_code

    def make_virtual_devices(self):
        try:
            self.vmouse = VirtualDevice("VerseBind virtual mouse",
                                        keys=[c for c, _n in core.CLICK_CHOICES],
                                        rels=(core.REL_X, core.REL_Y, core.REL_WHEEL, core.REL_HWHEEL,
                                              core.REL_WHEEL_HI_RES, core.REL_HWHEEL_HI_RES))
            self.vkbd = VirtualDevice("VerseBind virtual keyboard", keys=range(1, 256))
            # the Naga's own keys, passed on while its keypad is taken over (R15)
            self.vpad = VirtualDevice("VerseBind Naga keypad", keys=range(1, 256))
            self.virtual_note = "ready"
            log.info("Virtual mouse and keyboards ready (VerseBind's own output, and the Naga keypad's keys, "
                     "go out through them)")
        except OSError as e:
            for d in (self.vmouse, self.vkbd, self.vpad):
                if d:
                    d.close()
            self.vmouse = self.vkbd = self.vpad = None
            self.virtual_note = "could not be made (%s)" % e.strerror
            log.error("Could not make VerseBind's virtual mouse and keyboard (%s): held click, sprint, "
                      "anti-AFK nudges and the Naga keypad can't work. Run: versebind check", e.strerror)

    # ---------------- anti-AFK after a restart (R16, R44) ----------------
    def restore_afk(self):
        state = {}
        try:
            with open(AFK_STATE, encoding="utf-8") as f:
                state = json.load(f)
        except (OSError, ValueError):
            pass
        if self.restarted_after_problem and state.get("on"):
            log.info("Anti-AFK was on before the restart: turning it back on (R44)")
            self.apply(self.ctl.restore_afk(state.get("armed"), time.monotonic()), notify_ok=True)
        else:
            self.save_afk_state()           # a normal start: anti-AFK off (R16)

    def save_afk_state(self):
        try:
            if self.ctl.afk:
                tmp = AFK_STATE + ".new"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"on": True, "armed": self.ctl.armed}, f)
                os.replace(tmp, AFK_STATE)
            elif os.path.exists(AFK_STATE):
                os.remove(AFK_STATE)
        except OSError as e:
            log.warning("Could not save the anti-AFK state (%s)", e)

    # ---------------- effects from the rules ----------------
    def apply(self, effects, notify_ok=True):
        for e in effects:
            kind = e[0]
            try:
                if kind == "press":
                    dev = self.device_for(e[1])
                    if dev:
                        dev.press(e[1])
                elif kind == "release":
                    for dev in (self.vmouse, self.vkbd):
                        if dev:
                            dev.release(e[1])
                elif kind == "pass":
                    if self.vpad:
                        if e[2]:
                            self.vpad.press([e[1]])
                        else:
                            self.vpad.release([e[1]])
                elif kind == "tap":
                    if self.vkbd:
                        self.vkbd.tap(e[1])
                elif kind == "scroll":
                    if self.vmouse:
                        self.vmouse.scroll(e[1])
                elif kind == "move":
                    if self.vmouse:
                        self.vmouse.move(e[1], e[2] if len(e) > 2 else 0)
                elif kind == "mpass":
                    if self.vmouse:
                        if e[2]:
                            self.vmouse.press([e[1]])
                        else:
                            self.vmouse.release([e[1]])
                elif kind == "mtap":
                    if self.vmouse:
                        self.vmouse.press([e[1]])
                        self.vmouse.release([e[1]])
                elif kind == "vb":
                    self.vb_action(e[1], e[2] if len(e) > 2 else None)
                elif kind == "dpi":
                    self.mouse.dpi_step(e[1])
                elif kind == "light":
                    self.light(e[1], e[2])
                elif kind == "notify":
                    self.add_event("%s: %s" % (e[1], e[2]))
                    if notify_ok:
                        self.notify(e[1], e[2], e[3] if len(e) > 3 else 1)
                elif kind == "event":
                    self.add_event(e[1])
                elif kind == "log":
                    log.info(e[1])
                elif kind == "sleep_block":
                    self.set_sleep_block(e[1])
                elif kind == "persist":
                    self.save_afk_state()
            except OSError as ex:
                log.error("Could not send VerseBind's output (%s); releasing everything", ex.strerror)
                for dev in (self.vmouse, self.vkbd, self.vpad):
                    if dev:
                        try:
                            dev.release(list(dev.down))
                        except OSError:
                            pass

    def device_for(self, codes):
        if all(c >= 0x100 for c in codes):
            return self.vmouse
        return self.vkbd

    def add_event(self, text):
        self.event_seq += 1
        self.events.append({"seq": self.event_seq, "text": text, "time": time.strftime("%H:%M:%S")})

    def light(self, name, on):
        if self.planner.current != core.PROFILE_SC or self.flashing:
            return
        path = self.settings["pipes"].get(name)
        if path:
            r = pipe_send(path, GREEN if on else RED)
            if r != "ok":
                log.warning("Key light %s: %s", name, r)

    def sync_focus(self):
        """Called after anything that can change the focus picture; releases at once (R8, R51)."""
        f = self.focus.game_focused()
        now = time.monotonic()
        if f != self.was_focused:
            self.was_focused = f
            self.apply(self.ctl.on_focus(f, now))
        cls = self.focus.active_class() if self.focus.known else ""
        page = core.page_for(self.settings["apps"], cls)
        if page is not self.page:
            changed = page["id"] != self.page["id"]
            self.page = page
            if page["id"] != "desktop":
                self.last_used[page["id"]] = time.time()       # 1.5.1: most recently used order on Status
            self.apply(self.mapper.set_page(page, now, "%s page" % page["name"]))
            if changed:
                log.info("App page -> %s%s", page["name"], " (%s)" % cls if cls and page["window"] else "")
                self.mouse.page_changed()
        elif self.mapper.page is None:
            self.apply(self.mapper.set_page(page, now, "start"))

    def save_k100_seen(self):
        try:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(K100_SEEN_FILE, "w") as f:
                json.dump(sorted(self.k100_seen), f)
        except OSError:
            pass

    def vb_action(self, name, opts=None):
        """A Naga button or K100 key bound to a VerseBind action (1.2.0; K100 keys 1.3.0). opts (1.4.0): the
        binding, which says what Sprint and Click & Hold hold on this app page."""
        now = time.monotonic()
        if name == "estop":
            log.warning("Emergency stop from a Naga button")
            subprocess.Popen(["/bin/sh", os.path.join(HERE, "versebind_estop.sh")], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        if name == "antiafk":
            self.apply(self.ctl.set_afk(not self.ctl.afk, now, "Naga button", game_running=self.game_running_now))
            return
        if not self.focus.game_focused():
            log.info("%s pressed while the game is not focused: ignored (R5)", core.VB_ACTION_NAME.get(name, name))
            return
        self.apply(self.ctl.do_action(name, now, opts))

    def reload_pages(self):
        """The app pages changed (window or import): new bindings, game windows and pointer take-over."""
        s = self.settings
        self.focus.set_game_classes(core.game_classes(s))
        want = core.pointer_grab_needed(s["apps"])
        if want != self.pointer_wanted:
            self.pointer_wanted = want
            log.info("Naga pointer part: %s", "taken over (a page changes its buttons or the wheel); the movement "
                     "is passed on unchanged" if want else "given back (no page changes its buttons or the wheel)")
            if not want:
                for path, (fd, _w, src) in list(self.inputs.items()):
                    if src == "Naga" and path in self.grabbed:
                        self.apply(self.mapper.release_all("pointer part given back"))
                        self.ungrab(fd, path)
                        self.grabbed.discard(path)
        cls = self.focus.active_class() if self.focus.known else ""
        old = self.page
        self.page = core.page_for(s["apps"], cls)
        self.apply(self.mapper.set_page(self.page, time.monotonic(), "pages changed"))
        if old["id"] != self.page["id"] or old.get("dpi") != self.page.get("dpi") or \
                old.get("light") != self.page.get("light"):
            self.mouse.page_changed(at_once=True)

    # ---------------- after login: back to the chosen activity ----------------
    @safe
    def login_activity(self, name, final):
        iface = "org.kde.ActivityManager.Activities"
        try:
            o = self.bus.get_object("org.kde.ActivityManager", "/ActivityManager/Activities", introspect=False)
            current = str(o.CurrentActivity(dbus_interface=iface, timeout=2))
            names = {str(a): str(o.ActivityName(a, dbus_interface=iface, timeout=2))
                     for a in o.ListActivities(dbus_interface=iface, timeout=2)}
            want = [a for a, n in names.items() if n.strip().lower() == name.lower()]
            if not want:
                if final:
                    log.warning("Login: no KDE activity named \"%s\" (setting login_activity)", name)
            elif current != want[0]:
                o.SetCurrentActivity(want[0], dbus_interface=iface, timeout=2)
                log.info("Login: switched from the %s activity back to %s", names.get(current, "?"), name)
            elif final:
                log.info("Login: on the %s activity", name)
        except Exception as e:
            log.warning("Login: could not check the activity (%s)", str(e).splitlines()[0][:150])
        return False

    # ---------------- watchdog (R30) ----------------
    def watchdog_ping(self):
        # Sent from the main loop itself, so a frozen loop can't hide behind another thread.
        self.notifier.send("WATCHDOG=1")
        return True

    # ---------------- KWin focus script ----------------
    def kwin(self, path):
        return self.bus.get_object("org.kde.KWin", path, introspect=False)

    def load_kwin_script(self):
        self.kwin_loaded_at = time.monotonic()
        self.kwin_attempts += 1
        self.kwin_ok = False
        self.focus.begin_load()
        self.sync_focus()
        try:
            scripting = self.kwin("/Scripting")
            try:
                scripting.unloadScript(KWIN_SCRIPT_NAME, dbus_interface="org.kde.kwin.Scripting", timeout=3)
            except self.dbus.DBusException:
                pass
            sid = int(scripting.loadScript(KWIN_SCRIPT_FILE, KWIN_SCRIPT_NAME,
                                           dbus_interface="org.kde.kwin.Scripting", timeout=3))
            if sid < 0:
                raise RuntimeError("KWin refused the script (id %d)" % sid)
            try:
                self.kwin("/Scripting/Script%d" % sid).run(dbus_interface="org.kde.kwin.Script", timeout=3)
            except self.dbus.DBusException:
                scripting.start(dbus_interface="org.kde.kwin.Scripting", timeout=3)
            if self.kwin_attempts <= 5 or self.kwin_attempts % 10 == 0:
                log.info("Focus script loaded into KWin (attempt %d)", self.kwin_attempts)
        except Exception as e:
            if self.kwin_attempts <= 5 or self.kwin_attempts % 10 == 0:
                log.warning("Could not load the focus script into KWin (%s); the game counts as "
                            "not focused until it works", str(e).splitlines()[0][:200])
        return False

    def unload_kwin_script(self):
        try:
            self.kwin("/Scripting").unloadScript(KWIN_SCRIPT_NAME, dbus_interface="org.kde.kwin.Scripting",
                                                 timeout=1)
        except Exception:
            pass

    @safe
    def on_report(self, s):
        try:
            d = json.loads(s)
        except ValueError:
            return
        kind = str(d.get("kind", ""))
        if kind in ("place", "placed", "place-offscreen"):
            self.on_place(kind, d.get("place"))
            return
        if kind == "tall-debug":              # full-height stretch: only problems are reported (0.2.15)
            log.info("Window stretch: %s", " ".join("%s=%s" % (k, d[k]) for k in
                                                     ("step", "on", "g", "a", "saved", "startY", "to", "err") if k in d))
            return
        if kind == "windows":                 # 1.5.1: the open windows' names (for Status > Right now > Application)
            lst = d.get("list")
            if isinstance(lst, list):
                self.open_classes = {str(c).strip().lower() for c in lst[:500] if str(c or "").strip()}
            return
        if kind == "brought-front":
            log.info("Brought Star Citizen to the front after the activity switch (R52)")
            return
        if kind == "bring-front-none":
            log.info("Activity switch: the game's window isn't in this activity; nothing brought forward (R52)")
            return
        startup = kind.startswith("startup")
        changed = self.focus.on_report(d)
        if startup:
            self.kwin_ok = True
            log.info("Focus script is reporting; focused now: %s%s", self.focus.active_class(),
                     "  <- Star Citizen" if self.focus.game_focused() else "")
        elif changed and (self.settings.get("log_focus_names") or self.focus.game_focused() or self.was_focused):
            log.info("Focus: %s%s", self.focus.active_class(),
                     "  <- Star Citizen" if self.focus.game_focused() else "")
        self.sync_focus()

    def bring_front(self, activity, reply):
        """R52: answer the focus script after an activity switch (reply after a short pause)."""
        want = bool(self.settings.get("bring_game_front")) and self.game_running_now
        answer = self.settings["game_class"] if want else ""

        def send():
            try:
                reply(answer)
            except Exception:
                pass
            return False
        self.GLib.timeout_add(250, send)

    def on_place(self, kind, p):
        """The VerseBind window was moved (saved) or put back at login (logged)."""
        if not isinstance(p, dict) or not all(isinstance(p.get(k), int) for k in ("x", "y")):
            return
        if kind == "placed":
            log.info("Window put back where it was left (%d, %d)", p["x"], p["y"])
        elif kind == "place-offscreen":
            log.info("Saved window spot (%d, %d) is on no connected screen; left where KDE put it", p["x"], p["y"])
        elif self.window_tall:
            return          # stretched to full height: keep the normal size and spot as they were saved
        else:
            place = {k: int(p[k]) for k in ("x", "y", "w", "h") if isinstance(p.get(k), int)}
            size = {"w": place["w"], "h": place["h"]} if "w" in place and "h" in place else None
            if place != self.settings.get("window_place") or (size and size != self.settings.get("window_size")):
                self.settings["window_place"] = place
                if size:
                    self.settings["window_size"] = size     # from 0.2.1: the window opens at this size
                self.save_settings("Window position and size saved (%d, %d, %d x %d)" % (
                    place["x"], place["y"], place.get("w", 0), place.get("h", 0)))

    # ---------------- 1.4.0 (Nov 27): backups ----------------
    def change_words(self, key, old, new):
        if key == "apps":
            olds = {p["id"]: p for p in old or []}
            names = [p["name"] for p in new if olds.get(p["id"]) != p]
            names += [p["name"] for p in old or [] if p["id"] not in {q["id"] for q in new}]
            return "your changes to %s" % (", ".join(names) or "the app pages")
        if key in ("window_place", "window_size"):
            return None
        return "a settings change"

    def backup_soon(self, why):
        if not why:
            return
        if why not in self.backup_why:
            self.backup_why.append(why)
        self.backup_due = time.monotonic() + 60

    def backup_tick(self, now):
        if self.backup_due is not None and now >= self.backup_due:
            why = "after " + " and ".join(self.backup_why[:3])
            self.backup_due, self.backup_why = None, []
            self.do_backup("auto", why)
        if now - self.ckb_fp_at >= 30:
            self.ckb_fp_at = now
            fp = core.ckb_conf_fingerprint(read_text(core.CKB_CONF, 4 << 20))
            if fp and self.ckb_fp and fp != self.ckb_fp:
                self.backup_soon("a ckb-next profile change")
            if fp:
                self.ckb_fp = fp

    def newest_naga_backup(self):
        import glob
        files = sorted(glob.glob(os.path.join(HOME, ".local", "share", "versebind", "naga-backups",
                                              "naga_backup_*.json")), reverse=True)
        for f in files[:1]:
            try:
                with open(f, encoding="utf-8") as fh:
                    return {"file": os.path.basename(f), "data": json.load(fh)}
            except (OSError, ValueError):
                return None
        return None

    def do_backup(self, kind, why, extra_undo=None):
        try:
            data_settings = json.loads(json.dumps(self.settings))
            path = core.make_backup(data_settings, kind, why, read_text(core.CKB_CONF, 4 << 20) or None,
                                    self.newest_naga_backup())
            if extra_undo is not None:
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                d["undo_parts"] = extra_undo
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(d, f, indent=1)
        except (OSError, TypeError, ValueError) as e:
            log.warning("Backup not saved (%s)", e)
            self.add_event("Backup not saved: %s" % e)
            return "error: %s" % e
        self.backup_last = {"when": time.time(), "why": why, "kind": kind, "path": path}
        log.info("Backup saved (%s, %s): %s", core.BACKUP_KINDS.get(kind, kind), why, path)
        if kind != "undo":
            self.add_event("Backup saved (%s)" % why)
        return "ok: %s" % path

    def backup_status(self):
        bs = core.list_backups()
        newest = next((b for b in bs if b["kind"] != "undo"), None)
        n = {"auto": 0, "manual": 0, "undo": 0}
        for b in bs:
            n[b["kind"]] = n.get(b["kind"], 0) + 1
        return {"folder": core.BACKUP_DIR, "auto": n["auto"], "manual": n["manual"], "undo": n["undo"] > 0,
                "newest": {"when": time.strftime("%Y-%m-%d %H:%M", time.localtime(newest["mtime"])),
                           "name": newest["name"], "path": newest["path"]} if newest else None,
                "last": self.backup_last, "busy": self.backup_busy, "pending": self.backup_due is not None}

    def restore(self, path, parts, undo=False):
        data, err = core.read_backup(path)
        if not data:
            return "error: that backup can't be used: %s" % err
        new, changes, ckb = core.restore_plan(data, self.settings, parts)
        mouse_prof = bool(parts.get("mouse_profile"))
        if not changes and not mouse_prof:
            return "ok: nothing to change (it's all the same as now)"
        if not undo:
            r = self.do_backup("undo", "before restoring %s" % os.path.basename(path),
                               extra_undo=dict(parts, mouse_profile=False))
            if r.startswith("error"):
                return "error: no backup of how things are now could be made, so nothing was restored (%s)" % r
        self.settings = new
        self.reload_pages()
        self.save_settings("Restored from %s: %s" % (os.path.basename(path), "; ".join(
            c.replace("<b>", "").replace("</b>", "").replace("<i>", "").replace("</i>", "") for c in changes)))
        self.mouse.page_changed(at_once=True)
        if ckb:
            self.restore_ckb(ckb)
        if mouse_prof:
            self.mouse.connect("restore: put VerseBind's profile back", force_check=True)
        self.backup_due, self.backup_why = None, []          # the restore itself is not a change to back up
        self.add_event("Restored %d change%s from the backup" % (len(changes), "" if len(changes) == 1 else "s"))
        return "ok: %d change%s restored" % (len(changes), "" if len(changes) == 1 else "s")

    def undo_restore(self):
        undo = next((b for b in core.list_backups() if b["kind"] == "undo"), None)
        if not undo:
            return "error: there's no restore to undo"
        data, err = core.read_backup(undo["path"])
        if not data:
            return "error: %s" % err
        parts = data.get("undo_parts") or {"settings": True, "kbd": True, "mouse": True}
        parts["pages"] = [p["name"] for p in data["settings"].get("apps") or []] if parts.get("pages") else []
        r = self.restore(undo["path"], parts, undo=True)
        if r.startswith("ok"):
            try:
                os.replace(undo["path"], undo["path"].replace("(before a restore)", "(before a restore, undone)")
                           .replace(core.BACKUP_EXT, ".undone"))
            except OSError:
                pass
        return r

    def restore_ckb(self, text):
        """ckb-next's settings can only be replaced while ckb-next (its window part) is closed: close it, write,
        start it again, without blocking the engine."""
        self.backup_busy = True
        was = ckb_is_running()
        if was:
            subprocess.run(["pkill", "-x", "ckb-next"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        waited = [0]

        def step():
            if ckb_is_running() and waited[0] < 25:
                waited[0] += 1
                return True                              # every 0.2 s, at most 5 s
            try:
                if os.path.exists(core.CKB_CONF):
                    os.replace(core.CKB_CONF, core.CKB_CONF + ".before-restore")
                tmp = core.CKB_CONF + ".part"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(text)
                os.replace(tmp, core.CKB_CONF)
                log.info("ckb-next's profiles restored (the old file is ckb-next.conf.before-restore)")
            except OSError as e:
                log.warning("ckb-next's profiles couldn't be restored (%s)", e)
                self.add_event("ckb-next's profiles couldn't be restored: %s" % e)
            start_ckb_next("restore")                    # started again (or for the first time)
            self.backup_busy = False
            self.ckb_fp = None
            return False
        self.GLib.timeout_add(200, safe(step))

    def upgrade_backup(self):
        """A backup the first time a new VerseBind version starts (1.4.0)."""
        path = os.path.join(STATE_DIR, "last_version")
        last = read_text(path, 64).strip()
        if last != core.VERSION:
            self.do_backup("auto", "VerseBind %s started for the first time%s" % (
                core.VERSION.split()[0], (" (was %s)" % last.split()[0]) if last else ""))
            try:
                os.makedirs(STATE_DIR, exist_ok=True)
                with open(path, "w") as f:
                    f.write(core.VERSION + "\n")
            except OSError:
                pass
        return False

    def ckb_login_start(self, ckb, now):
        """1.4.0 (Nov 26 issue): after a Windows session ckb-next once didn't start at login (only its daemon ran;
        it thought it was already running). About 30 seconds after login, if only the daemon is running,
        VerseBind starts ckb-next once and logs it."""
        if ckb or self.ckb_login_tried or now - self.started < 30:
            return
        self.ckb_login_tried = True
        since = seconds_since_login()
        if since is None or since > 300:
            return
        if not daemon_running():
            log.info("ckb-next isn't running 30 seconds after login, and neither is its daemon: not started "
                     "(the daemon must run first)")
            return
        log.warning("ckb-next wasn't running 30 seconds after login (only its daemon was): VerseBind started it")
        start_ckb_next("login")

    def save_settings(self, ok_line=None):
        try:
            core.save_settings(SETTINGS_FILE, self.settings)
            if ok_line:
                log.info(ok_line)
            return True
        except OSError as e:
            log.warning("Could not save the settings (%s)", e)
            return False

    @safe
    def on_name_owner(self, name, old, new):
        if not new:
            log.warning("KWin went away; treating the game as not focused (R51)")
            self.focus.lost()
            self.kwin_ok = False
            self.sync_focus()
        else:
            log.info("KWin is back; reloading the focus script")
            self.kwin_attempts = 0
            self.kwin_loaded_at = time.monotonic()      # so the scan doesn't load it a second time
            self.GLib.timeout_add(2000, self.load_kwin_script)

    # ---------------- sleep and wake (R51) ----------------
    def take_sleep_delay(self):
        """Ask logind for a moment's notice before the PC sleeps (a "delay" lock, not a block)."""
        if self.sleep_delay_fd is not None or self.sysbus is None:
            return
        try:
            o = self.sysbus.get_object("org.freedesktop.login1", "/org/freedesktop/login1", introspect=False)
            fd = o.Inhibit("sleep", "VerseBind", "Pause the watchdog before the PC sleeps", "delay",
                           dbus_interface="org.freedesktop.login1.Manager", timeout=3)
            self.sleep_delay_fd = fd.take()
        except Exception as e:
            log.warning("Can't get notice before sleep (%s)", str(e).splitlines()[0][:150])

    def release_sleep_delay(self):
        if self.sleep_delay_fd is not None:
            try:
                os.close(self.sleep_delay_fd)
            except OSError:
                pass
            self.sleep_delay_fd = None

    @safe
    def on_prepare_for_sleep(self, going):
        if going:
            # The watchdog clock keeps running while the PC sleeps; without this, systemd
            # kills the engine on waking as if it had frozen (seen Nov 12, 0.1.6).
            if self.watchdog_usec:
                self.notifier.send("WATCHDOG=1\nWATCHDOG_USEC=%d" % (7 * 24 * 3600 * 1000000))
            self.apply(self.ctl.release_all("the PC is going to sleep"))
            self.apply(self.mapper.release_all("the PC is going to sleep"))
            log.info("PC is going to sleep (watchdog paused)")
            self.release_sleep_delay()          # let the sleep go ahead
            return
        if self.watchdog_usec:
            self.notifier.send("WATCHDOG=1\nWATCHDOG_USEC=%s" % self.watchdog_usec)
        log.info("PC woke up: re-checking devices, keyboard profile and lights")
        self.take_sleep_delay()
        self.planner.force()
        self.ckb_ready_at = time.monotonic() + 2.0
        for path in list(self.inputs):
            self.close_input(path)
        self.scan()
        self.kwin_attempts = 0
        self.GLib.timeout_add(1500, self.load_kwin_script)
        self.mouse.connect("woke up")

    # ---------------- periodic scan (devices, processes) ----------------
    @safe
    def scan(self):
        now = time.monotonic()
        self.scans += 1
        game_seen, ckb = scan_processes(self.settings["game_process"])
        self.game.update(game_seen, now)

        if ckb and not self.ckb_running:
            log.info("ckb-next is running")
            self.planner.force()
            self.ckb_ready_at = now + (0.5 if self.scans == 1 else 2.0)
            self.ckb_missing_since = None
        elif self.ckb_running and not ckb:
            log.warning("ckb-next is not running; waiting for it (VerseBind starts it only once after login, "
                        "if just its daemon came up)")
            self.planner.force()
            self.ckb_missing_since = now
        elif not ckb and self.ckb_missing_since is None:
            self.ckb_missing_since = now
        self.ckb_running = ckb
        self.ckb_login_start(ckb, now)

        devices = core.parse_input_devices(read_text(INPUT_DEVICES, 1 << 20))
        wanted = {p: "K100" for p in core.ckb_keyboard_nodes(devices)}
        roles = core.naga_parts(devices)
        for p, role in roles.items():
            wanted[p] = "NagaKeys" if role == "keys" else "Naga"
            if role in ("mixed", "unknown") and p not in self.grab_warned:
                self.grab_warned.add(p)
                why = ("sends keypad keys and moves the pointer" if role == "mixed" else
                       "doesn't say what it sends")
                log.warning("Naga part %s %s, so VerseBind leaves it alone (the pointer is never taken over)",
                            os.path.basename(p), why)
        if DEV_DIR:
            wanted = {p.replace("/dev/input", DEV_DIR, 1): v for p, v in wanted.items()}
        self.naga_roles = {(p.replace("/dev/input", DEV_DIR, 1) if DEV_DIR else p): r for p, r in roles.items()}
        for path in list(self.inputs):
            if path not in wanted or self.inputs[path][2] != wanted[path]:
                self.close_input(path)
        for path, src in wanted.items():
            if path not in self.inputs:
                self.open_input(path, src)
        k100 = any(v[2] == "K100" for v in self.inputs.values())
        if k100 != self.k100:
            log.info("K100 (ckb-next virtual keyboard): %s", "connected" if k100 else "not found")
        self.k100 = k100
        naga = core.naga_present(devices)
        if naga != self.naga:
            log.info("Naga: %s", "connected" if naga else "not found")
            if naga and self.scans > 1:
                self.mouse.connect("plugged in")
        self.naga = naga
        if naga and not any(r == "keys" for r in roles.values()):
            self.grab_note = "the Naga's keypad part wasn't found (keypad and tilt send the mouse's own keys)"
        elif not naga:
            self.grab_note = "Naga not connected"

        running = self.game.running(now) or (self.focus.known and self.focus.active_class() ==
                                             self.settings["game_class"].lower())
        if self.scans > 1 and running != self.game_was_running:
            if running:
                log.info("Star Citizen is running")
                self.session_game_started = time.time()
            else:
                log.info("Star Citizen closed (process gone for %.0f s)", self.game.closed_after)
                self.session_game_started = None
        elif self.scans == 1 and running:
            self.session_game_started = time.time()
        self.game_was_running = running
        self.game_running_now = running
        self.apply(self.ctl.on_game_running(running, now))

        # No report from the focus script: try again every 10 s
        if not self.kwin_ok and now - self.kwin_loaded_at > 10:
            self.load_kwin_script()
        return True

    # ---------------- K100 and Naga ----------------
    # The K100 and the Naga's pointer are only listened to. The Naga's keyboard part (keypad
    # and tilt) is taken over once every key on it is up, and held for as long as the engine runs.
    def open_input(self, path, src):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError as e:
            log.warning("Can't read %s (%s, %s). Is your user in the input group?", path, src, e.strerror)
            return
        GLib = self.GLib
        wid = GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR,
                                self.on_input_event, path)
        self.inputs[path] = (fd, wid, src)
        if src == "NagaKeys":
            self.naga_down[path] = set()
            self.try_grab(path)
        elif src == "Naga" and self.naga_roles.get(path) == "pointer":
            self.pointer_down[path] = set()
            if self.pointer_wanted:
                self.try_grab(path)

    def close_input(self, path):
        fd, wid, _src = self.inputs.pop(path, (None, None, None))
        if wid:
            try:
                self.GLib.source_remove(wid)
            except Exception:
                pass
        self.lost_input(path, fd)
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    def lost_input(self, path, fd):
        self.naga_down.pop(path, None)
        self.pointer_down.pop(path, None)
        self.pointer_frames.pop(path, None)
        if path in self.grabbed:
            self.ungrab(fd, path)
            self.grabbed.discard(path)
            self.apply(self.mapper.forget())
            self.grab_note = "the Naga's keypad part went away; taken over again when it's back"
            log.info("Naga keypad and tilt let go (%s went away)", os.path.basename(path))

    def try_grab(self, path):
        """R15: take over the Naga's keyboard part, only once every key on it is up."""
        if path in self.grabbed or path not in self.inputs or self.virtual_note != "ready":
            if self.virtual_note != "ready":
                self.grab_note = "not taken over: VerseBind's virtual devices %s" % self.virtual_note
            return
        fd, _w, src = self.inputs[path]
        pointer = src == "Naga"
        if pointer and not self.pointer_wanted:
            return
        held = keys_down(fd)
        if held is None:
            held = sorted((self.pointer_down if pointer else self.naga_down).get(path, ()))
        if held:
            if not pointer:
                self.grab_note = "waiting for every keypad key to be up"
            return
        try:
            if FAKE_GRAB:
                with open(FAKE_GRAB, "a") as f:
                    f.write("grab %s\n" % path)
            else:
                fcntl.ioctl(fd, EVIOCGRAB, 1)
        except OSError as e:
            note = "not taken over (%s); is input-remapper or another program holding it?" % e.strerror
            if note != self.grab_note:
                log.warning("Naga keypad: %s", note)
            self.grab_note = note
            return
        self.grabbed.add(path)
        if pointer:
            log.info("Naga pointer part taken over (%s): its buttons and wheel go through the app pages, the "
                     "movement is passed on unchanged", os.path.basename(path))
            return
        self.grab_note = "taken over (keypad and tilt)"
        self.sync_focus()
        log.info("Naga keypad and tilt taken over (%s)%s", os.path.basename(path),
                 "" if self.pointer_wanted else "; the pointer, buttons and wheel are untouched (R15)")

    def ungrab(self, fd, path):
        try:
            if FAKE_GRAB:
                with open(FAKE_GRAB, "a") as f:
                    f.write("ungrab %s\n" % path)
            elif fd is not None:
                fcntl.ioctl(fd, EVIOCGRAB, 0)
        except OSError:
            pass                        # closing the node lets go anyway

    def pointer_taken_over(self):
        return any(src == "Naga" and p in self.grabbed for p, (_fd, _w, src) in self.inputs.items())

    def keypad_taken_over(self):
        """Every keys part of the Naga is taken over (R15)."""
        keys = [p for p, (_fd, _w, src) in self.inputs.items() if src == "NagaKeys"]
        return bool(keys) and all(p in self.grabbed for p in keys)

    def test_screen_open(self):
        return time.monotonic() < self.test_until

    @safe
    def on_input_event(self, fd, cond, path):
        try:
            data = os.read(fd, EV_SIZE * 64)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        src = self.inputs.get(path, (None, None, "?"))[2]
        if not data or cond & (self.GLib.IO_HUP | self.GLib.IO_ERR):
            self.inputs.pop(path, None)
            self.lost_input(path, fd)
            try:
                os.close(fd)
            except OSError:
                pass
            return False
        now = time.monotonic()
        focused = self.focus.game_focused()
        testing = self.test_screen_open()
        if src == "Naga" and path in self.grabbed:
            self.on_pointer_events(path, data, now, testing)
            return True
        for i in range(0, len(data) - EV_SIZE + 1, EV_SIZE):
            sec, usec, typ, code, val = struct.unpack(EV_FMT, data[i:i + EV_SIZE])
            if typ == EV_KEY:
                if src == "K100":
                    self.apply(self.ctl.on_input("k100", code, val, now))
                    if val == 1 and code not in core.K100_BY_CODE:
                        self.apply(self.mapper.real_key(code))       # 1.4.0: a real tap lets a key lock go
                    self.on_k100_key(code, val)
                    if code in core.K100_BY_CODE and val in (0, 1):
                        self.on_toggle_key(code, val, focused, now, testing)
                    if testing:
                        self.test_event(self.tests.key("K100", code, val, now))
                elif code >= 0x100:
                    self.apply(self.ctl.on_input("naga-button", code, val, now))
                    if src == "Naga" and path in self.pointer_down:
                        (self.pointer_down[path].add if val else self.pointer_down[path].discard)(code)
                    if src == "Naga" and val == 1:
                        # 1.3.0: watched only (not taken over), so Status > Mouse > Last button shows it too
                        bid = {core.BTN_LEFT: "lb", core.BTN_RIGHT: "rb", core.BTN_MIDDLE: "wc"}.get(code)
                        if bid:
                            self.mapper.seen(bid, "Normal (passed on)")
                    if testing:
                        self.test_event(self.tests.button(code, val, now))
                else:
                    self.apply(self.ctl.on_input("naga-key", code, val, now))
                    if testing:
                        self.test_event(self.tests.key("Naga", code, val, now))
                    if src == "NagaKeys":
                        self.on_keypad_key(path, code, val, now, focused)
            elif typ == EV_REL and src in ("Naga", "NagaKeys"):
                if code in (core.REL_X, core.REL_Y):
                    self.apply(self.ctl.on_input("naga-move", code, val, now))
                elif code in (core.REL_WHEEL, core.REL_HWHEEL):
                    self.apply(self.ctl.on_input("naga-wheel", code, val, now))
                    if src == "Naga" and code == core.REL_WHEEL and val:
                        bid = "wu" if val > 0 else "wd"
                        if bid != self.wheel_seen[0] or now - self.wheel_seen[1] > 0.6:
                            self.mapper.seen(bid, "Normal (passed on)")      # once per turn of the wheel
                        self.wheel_seen = (bid, now)
                    if testing and code == core.REL_WHEEL:
                        self.test_event(self.tests.wheel(val, now))
        return True

    def on_pointer_events(self, path, data, now, testing):
        """1.2.0: the Naga's pointer part while it is taken over. Movement goes straight on, unchanged, one
        frame at a time; the buttons and the wheel go through the focused app's page."""
        frame = self.pointer_frames.setdefault(path, [])
        target = self.focus.desk_target(self.settings.get("terminal_classes") or core.TERMINAL_CLASSES)
        binds = (self.page or {}).get("bindings") or {}
        for i in range(0, len(data) - EV_SIZE + 1, EV_SIZE):
            _sec, _usec, typ, code, val = struct.unpack(EV_FMT, data[i:i + EV_SIZE])
            if typ == EV_SYN:
                if frame and self.vmouse:
                    try:
                        self.vmouse.emit(frame)
                    except OSError:
                        pass
                frame.clear()
            elif typ == EV_REL:
                if code in (core.REL_X, core.REL_Y):
                    frame.append((typ, code, val))
                    self.apply(self.ctl.on_input("naga-move", code, val, now))
                elif code in (core.REL_WHEEL, core.REL_WHEEL_HI_RES):
                    bid = "wu" if val > 0 else "wd"
                    if (binds.get(bid) or {}).get("do", "pass") == "pass":
                        frame.append((typ, code, val))
                    elif code == core.REL_WHEEL:
                        for _n in range(min(abs(val), 10)):
                            self.flush_pointer(path)
                            self.apply(self.mapper.wheel(bid, now, target))
                    if code == core.REL_WHEEL:
                        self.apply(self.ctl.on_input("naga-wheel", code, val, now))
                        if testing:
                            self.test_event(self.tests.wheel(val, now))
                else:
                    frame.append((typ, code, val))
            elif typ == EV_KEY:
                self.apply(self.ctl.on_input("naga-button", code, val, now))
                if testing:
                    self.test_event(self.tests.button(code, val, now))
                bid = {core.BTN_LEFT: "lb", core.BTN_RIGHT: "rb", core.BTN_MIDDLE: "wc"}.get(code)
                self.flush_pointer(path)
                if bid:
                    self.apply(self.mapper.button(bid, val, now, code, target))
                elif val in (0, 1):
                    self.apply([("mpass", code, val)])

    def flush_pointer(self, path):
        frame = self.pointer_frames.get(path)
        if frame and self.vmouse:
            try:
                self.vmouse.emit(frame)
            except OSError:
                pass
        if frame:
            frame.clear()

    def on_k100_key(self, code, val):
        """Alt+Tab (Nov 19, check 2-12): KDE keeps the game focused while its window switcher is open,
        so a held Naga scroll button would scroll through the switcher. Let go of the keypad's game
        actions the moment Alt+Tab is pressed, and ignore keypad buttons still held."""
        if val == 1:
            self.k100_down.add(code)
            if code == core.KEY_TAB and self.k100_down & ALT_KEYS:
                self.apply(self.mapper.release_all("Alt+Tab"))
        elif val == 0:
            self.k100_down.discard(code)

    def on_keypad_key(self, path, code, val, now, focused):
        """A key from the Naga's keyboard part (Stage 2, R14, R15, R34, R35)."""
        down = self.naga_down.setdefault(path, set())
        if val == 1:
            down.add(code)
        elif val == 0:
            down.discard(code)
        if path not in self.grabbed:
            if not down:
                self.try_grab(path)         # listened to only, until every key is up
            return
        target = self.focus.desk_target(self.settings.get("terminal_classes") or core.TERMINAL_CLASSES)
        bid = core.code_to_btn(code)
        if bid is None:
            # not a key of VerseBind's layout (the factory 1-9, 0, -, =?): passed on as it is, and the
            # mouse profile integrity check runs again to put the layout back
            if val == 1 and now - self.unknown_keys_at > 30:
                self.unknown_keys_at = now
                log.warning("Naga keypad sent %s, which VerseBind's layout never sends: checking the VerseBind "
                            "profile's layout", core.key_label(code))
                self.mouse.connect("the keypad sent an unexpected key", force_check=True)
            if val in (0, 1):
                self.apply([("pass", code, val)])
            return
        self.apply(self.mapper.button(bid, val, now, code, target, focused))

    def on_toggle_key(self, code, val, focused, now, testing):
        """1.3.0: a K100 key's spare F key (F13-F17 from ckb-next) does what the focused app's page says
        (Keyboard (K100)); before 1.3.0 NumLk, G3 and G4 had fixed jobs. Only these keys are ever logged by
        name (R41: no ordinary typing)."""
        bid = core.K100_BY_CODE[code]
        if val == 1 and bid not in self.k100_seen:
            self.k100_seen.add(bid)               # it sends its F key, so it's set up in ckb-next
            self.save_k100_seen()
            log.info("K100 %s sends %s: set up in ckb-next", bid[1:], core.key_label(code))
        if self.test_hold_sc and testing and not focused:
            return                               # Test screen with the Star Citizen profile held: test only
        target = self.focus.desk_target(self.settings.get("terminal_classes") or core.TERMINAL_CLASSES)
        self.apply(self.mapper.button(bid, val, now, None, target, focused))
        if val == 1:
            self.k100_last = {"key": bid[1:], "did": core.binding_text(self.mapper.binding(bid)),
                              "page": (self.page or {}).get("name", "")}
        if val != 1 or code not in WATCHED_KEYS:
            return
        if self.planner.current == core.PROFILE_DESKTOP and not focused and self.switch_state == "idle":
            self.observe_profile(now, at_once=True)    # the profile key may have changed it (1.1.0)
        if self.planner.current == core.PROFILE_DESKTOP and not focused \
                and self.switch_state == "idle" and code not in self.fkey_warned:
            self.fkey_warned.add(code)
            key = WATCHED_KEYS[code].split()[0]
            should = "Num Lock" if key == "NumLk" else "unassigned"
            self.fkey_warning = ("%s sent its Star Citizen key while you were on the desktop. In ckb-next's "
                                 "Desktop profile, %s should be %s." % (key, key, should))
            log.warning("%s sent its Star Citizen key in the Desktop profile: check ckb-next's "
                        "Desktop profile (%s should be %s there)", key, key, should)
            self.notify("Check ckb-next's Desktop profile", self.fkey_warning)

    def test_event(self, ev):
        if ev:
            self.test_seq += 1
            ev["seq"] = self.test_seq
            ev["profile"] = self.planner.current or "unknown"
            self.test_events.append(ev)

    def held_keys(self):
        held = []
        for fd, _w, src in self.inputs.values():
            if src != "K100":
                continue
            for code in keys_down(fd) or []:
                held.append(core.key_label(code))
        return sorted(set(held))

    # ---------------- keyboard profile switching (R32, R33, R43) ----------------
    @safe
    def tick(self):
        now = time.monotonic()
        if self.test_hold_sc and not self.test_screen_open():
            self.test_hold_sc = False
            log.info("Test screen closed: the Star Citizen profile is no longer held")
        self.sync_focus()
        self.apply(self.ctl.tick(self.focus.game_focused(), now))
        self.apply(self.mapper.tick(now))
        self.mouse.on_tick(now)
        self.backup_tick(now)
        if now - self.grab_tried_at > 0.5:
            self.grab_tried_at = now
            for path, (_fd, _w, src) in list(self.inputs.items()):
                if path not in self.grabbed and (src == "NagaKeys" or (src == "Naga" and self.pointer_wanted and
                                                                       path in self.pointer_down)):
                    self.try_grab(path)
        wanted = core.PROFILE_SC if self.test_hold_sc else (self.page or {}).get("k100", core.PROFILE_DESKTOP)
        self.planner.want(wanted, now)
        if self.switch_state == "running":
            self.check_switch(now)
            return True
        if not self.ckb_running or now < self.ckb_ready_at:
            return True
        if self.switch_state == "idle" and now >= self.profile_check_at:
            self.profile_check_at = now + 0.5
            self.observe_profile(now)
        if self.switch_state == "idle" and self.planner.due(now):
            self.switch_state = "waiting"
            self.switch_since = now
        if self.switch_state == "waiting":
            target = self.planner.wanted
            if target == self.planner.current:
                self.switch_state = "idle"
                return True
            # R43: switch only once every key is up, at most keys_up_limit_s later
            held = self.held_keys()
            if held and now - self.switch_since < self.settings["keys_up_limit_s"]:
                return True
            if held:
                log.info("Keys still down after %.1f s (%s); switching anyway",
                         now - self.switch_since, ", ".join(held))
            self.launch_switch(target, now)
        return True

    def observe_profile(self, now, at_once=False):
        """Which profile the keyboard is really in, when VerseBind didn't switch it (1.1.0).
        Main sign: ckb-next has the light pipes open only in the Star Citizen profile (instant).
        Back-up sign, until a pipe has been seen open: CurrentMode in ckb-next.conf (5 to 7 s late)."""
        if not self.ckb_running or self.planner.current is None or now < self.observe_after:
            return
        states = [pipe_reader(p) for p in self.settings["pipes"].values()]
        if "reader" in states:
            self.pipes_work = True
            seen = core.PROFILE_SC
        elif self.pipes_work:
            seen = core.PROFILE_DESKTOP
        else:
            seen = self.conf_mode()
            if seen not in core.KEYBOARD["profiles"]:
                return
        if seen == self.planner.current:
            self.seen_last = None
            return
        if self.seen_last != seen and not at_once:
            self.seen_last = seen
            return
        self.seen_last = None
        before = self.planner.current
        if not self.planner.seen(seen):
            return
        log.info("Keyboard profile changed by hand: %s -> %s (VerseBind leaves it until you next click "
                 "into or out of the game)", before, seen)
        self.after_profile_change(seen, now)

    def conf_mode(self):
        path = os.path.join(os.path.expanduser("~"), ".config", "ckb-next", "ckb-next.conf")
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            return None
        if self.ckb_conf_cache[0] != mtime:
            self.ckb_conf_cache = (mtime, core.ckb_current_mode(read_text(path, 1 << 22)))
        return self.ckb_conf_cache[1]

    def after_profile_change(self, target, now):
        """The keyboard is now in `target` (VerseBind's switch or the profile key)."""
        self.switch_serial += 1
        self.observe_after = now + 2.0
        self.seen_last = None
        serial = self.switch_serial
        if target == core.PROFILE_SC:
            self.clear_fkey_warning()
            # R13: switching resets the lights; send them again a few times while ckb-next settles
            for ms in (400, 1200, 2500):
                self.GLib.timeout_add(ms, self.send_lights, serial, ms == 2500)
        return serial

    def clear_fkey_warning(self):
        if self.fkey_warning:
            log.info("Desktop-profile warning cleared (the keyboard is in the Star Citizen profile)")
        self.fkey_warning = ""
        self.fkey_warned = set()

    def launch_switch(self, target, now):
        # Never start ckb-next from here (it would end up inside VerseBind's service).
        if not ckb_is_running():
            self.ckb_running = False
            self.switch_state = "idle"
            return
        try:
            self.switch_proc = subprocess.Popen(core.KEYBOARD["switch_command"] + [target], stdin=subprocess.DEVNULL,
                                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                start_new_session=True)
        except OSError as e:
            log.error("Could not run ckb-next (%s)", e)
            self.switch_state = "idle"
            self.ckb_ready_at = now + 5
            return
        self.switch_target = target
        self.switch_since = now
        self.switch_state = "running"

    def check_switch(self, now):
        rc = self.switch_proc.poll()
        if rc is None:
            if now - self.switch_since > 5:
                self.switch_proc.kill()
                log.error("ckb-next did not answer within 5 s; will try again")
                self.switch_state = "idle"
                self.planner.force()
                self.ckb_ready_at = now + 2
            return
        try:
            out = (self.switch_proc.communicate(timeout=0.2)[0] or b"").decode(errors="replace").strip()
        except Exception:
            out = ""
        self.switch_state = "idle"
        target = self.switch_target
        if rc != 0:
            log.error("ckb-next -m \"%s\" failed (exit %d) %s", target, rc, out[:200])
            self.planner.force()
            self.ckb_ready_at = now + 2
            return
        self.planner.done(target)
        log.info("Keyboard profile -> %s (%.2f s)", target, now - self.switch_since)
        serial = self.after_profile_change(target, now)
        self.GLib.timeout_add(2000, self.check_stuck, serial, target)

    @safe
    def send_lights(self, serial, final):
        if serial != self.switch_serial or self.planner.current != core.PROFILE_SC or self.flashing:
            return False
        states = self.ctl.light_states()
        results = {k: pipe_send(p, GREEN if states.get(k) else RED) for k, p in self.settings["pipes"].items()}
        if any(r == "ok" for r in results.values()):
            self.pipes_work = True              # ckb-next reads the pipes in the Star Citizen profile
        if final:
            if all(r == "ok" for r in results.values()):
                log.info("Key lights set: %s", ", ".join("%s %s" % (k, "green" if states.get(k) else "red")
                                                        for k in self.settings["pipes"]))
            else:
                log.warning("Key lights: %s", ", ".join("%s %s" % kv for kv in results.items()))
        return False

    @safe
    def check_stuck(self, serial, target):
        held = self.held_keys()
        if held:
            log.info("2 s after switching to %s these keys were still down: %s (fine if you were still "
                     "holding them, e.g. Alt while Alt+Tabbing)", target, ", ".join(held))
        return False

    # ---------------- key-light flash check (R27, Test screen) ----------------
    def flash_lights(self, on=True):
        """1.4.0 (Nov 27): NumLk, G3 and G4 flash green together until turned off (the Test screen's
        button, lit meanwhile). Also stops when the keyboard leaves the Star Citizen profile, the Test screen
        closes, or after 10 minutes."""
        if not on:
            if self.flashing:
                self.flash_stop = True
            return "ok"
        if self.planner.current != core.PROFILE_SC:
            return "The keyboard isn't in the Star Citizen profile: turn on \"Test the VerseBind bound keys\" first"
        if self.flashing:
            return "ok: already flashing"
        self.flashing = True
        self.flash_stop = False
        names = [n for n in ("NumLk", "G3", "G4") if n in self.settings["pipes"]]
        started = time.monotonic()
        log.info("Key-light flash on (NumLk, G3, G4 together, until stopped)")

        def step(i=[0]):
            why = ("stopped" if self.flash_stop else "keyboard left the Star Citizen profile"
                   if self.planner.current != core.PROFILE_SC else "Test screen closed"
                   if not self.test_screen_open() else "10 minutes" if time.monotonic() - started > 600 else None)
            if why:
                self.flashing = False
                self.flash_stop = False
                states = self.ctl.light_states()
                for k, p in self.settings["pipes"].items():
                    pipe_send(p, GREEN if states.get(k) else RED)
                log.info("Key-light flash off (%s)", why)
                return False
            col, ms = (GREEN, 400) if i[0] % 2 == 0 else (RED, 300)
            i[0] += 1
            for name in names:
                pipe_send(self.settings["pipes"][name], col)
            self.GLib.timeout_add(ms, safe(step))
            return False
        self.GLib.timeout_add(50, safe(step))
        return "ok: NumLk, G3 and G4 flash green together until you stop them"

    # ---------------- sleep block (R23) ----------------
    def set_sleep_block(self, on):
        dbus = self.dbus
        if on and not self.inhibit:
            inh, notes = {}, []
            try:
                o = self.bus.get_object("org.freedesktop.ScreenSaver", "/ScreenSaver", introspect=False)
                inh["screensaver"] = (o, int(o.Inhibit("VerseBind", "Anti-AFK is on",
                                                       dbus_interface="org.freedesktop.ScreenSaver", timeout=3)))
                notes.append("screen lock: blocked")
            except Exception as e:
                notes.append("screen lock: FAILED (%s)" % str(e).splitlines()[0][:80])
            try:
                o = self.bus.get_object("org.freedesktop.PowerManagement",
                                        "/org/freedesktop/PowerManagement/Inhibit", introspect=False)
                inh["power"] = (o, int(o.Inhibit("VerseBind", "Anti-AFK is on",
                                                 dbus_interface="org.freedesktop.PowerManagement.Inhibit",
                                                 timeout=3)))
                notes.append("KDE power management: blocked")
            except Exception as e:
                notes.append("KDE power management: FAILED (%s)" % str(e).splitlines()[0][:80])
            try:
                if getattr(self, "sysbus", None) is None:
                    raise RuntimeError("no system bus")
                o = self.sysbus.get_object("org.freedesktop.login1", "/org/freedesktop/login1", introspect=False)
                fd = o.Inhibit("idle", "VerseBind", "Anti-AFK is on", "block",
                               dbus_interface="org.freedesktop.login1.Manager", timeout=3)
                inh["logind"] = fd.take()
                notes.append("system idle: blocked")
            except Exception as e:
                notes.append("system idle: FAILED (%s)" % str(e).splitlines()[0][:80])
            self.inhibit = inh
            self.inhibit_notes = notes
            log.info("Screen lock and sleep blocked while anti-AFK is on: %s", "; ".join(notes))
        elif not on and self.inhibit:
            inh = self.inhibit
            for key, iface in (("screensaver", "org.freedesktop.ScreenSaver"),
                               ("power", "org.freedesktop.PowerManagement.Inhibit")):
                if key in inh:
                    o, cookie = inh[key]
                    try:
                        o.UnInhibit(dbus.UInt32(cookie), dbus_interface=iface, timeout=2)
                    except Exception:
                        pass
            if "logind" in inh:
                try:
                    os.close(inh["logind"])
                except OSError:
                    pass
            self.inhibit = None
            self.inhibit_notes = []
            log.info("Screen lock and sleep allowed again")

    # ---------------- notifications ----------------
    def notify(self, title, body, urgency=1):
        dbus = self.dbus
        try:
            o = self.bus.get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                                    introspect=False)
            hints = dbus.Dictionary({"urgency": dbus.Byte(urgency), "desktop-entry": dbus.String("versebind")},
                                    signature="sv")
            o.Notify("VerseBind", dbus.UInt32(0), APP_ICON, title, body,
                     dbus.Array([], signature="s"), hints,
                     dbus.Int32(8000), dbus_interface="org.freedesktop.Notifications",
                     reply_handler=lambda *a: None,
                     error_handler=lambda e: log.warning("Notification failed: %s", e))
        except Exception as e:
            log.warning("Notification failed: %s", e)

    # ---------------- window and test commands ----------------
    def status(self):
        now = time.monotonic()
        focused = self.focus.game_focused()
        s = self.settings
        return {
            "version": core.VERSION,
            "pid": os.getpid(),
            "uptime_s": round(now - self.started),
            "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.started_wall)),
            "under_systemd": self.notifier.under_systemd,
            "restarted_after_problem": self.restarted_after_problem,
            "game": core.game_state(self.focus, self.game, now),
            "game_running_since": self.session_game_started,
            "now": time.time(),
            "focus_known": self.focus.known,
            "focused_class": self.focus.active_class(),
            "profile": self.planner.current or "unknown",
            "profile_wanted": self.planner.wanted,
            "profile_manual": self.planner.manual,
            "ckb_missing_s": round(now - self.ckb_missing_since) if self.ckb_missing_since is not None else 0,
            "ckb_running": self.ckb_running,
            "k100": self.k100,
            "naga": self.naga,
            "naga_keypad": {"taken_over": self.keypad_taken_over(), "note": self.grab_note,
                            "taken": sorted(os.path.basename(p) for p in self.grabbed),
                            "parts": {os.path.basename(p): r for p, r in self.naga_roles.items()}},
            "naga_slot_warning": self.mouse.warning(),
            "naga_live": self.mapper.status(),
            "naga_pointer": self.pointer_taken_over(),
            "app_page": {"id": self.page["id"], "name": self.page["name"]},
            # 1.5.1 (Dec 1): every app page with its state, the one in use first, then most recently used
            "apps_state": core.apps_status(s["apps"], self.open_classes | ({self.focus.active_class()}
                                                                           if self.focus.known else set()),
                                           self.page["id"] if self.focus.known else None, self.last_used,
                                           self.game_running_now),
            "mouse": self.mouse.status(),
            "hardware": {"keyboard": core.KEYBOARD["name"], "mouse": core.MOUSE["name"]},
            "virtual": self.virtual_note,
            "kwin_script": self.kwin_ok,
            "sleep_block": bool(self.inhibit),
            "sleep_block_detail": list(self.inhibit_notes) if self.inhibit else [],
            "held_click": self.ctl.held,
            "sprint": self.ctl.sprint,
            "afk": self.ctl.afk_status(focused, now),
            "afk_since_s": round(now - self.ctl.afk_since) if self.ctl.afk_since is not None else None,
            "lights": self.ctl.light_states(),
            "k100_seen": sorted(self.k100_seen),          # 1.3.0
            "k100_last": self.k100_last,                  # 1.4.0
            "flashing": self.flashing,
            "backups": self.backup_status(),
            "settings": {k: s[k] for k in core.SETTING_RULES},
            "fkey_warning": self.fkey_warning,
            "test_hold_sc": self.test_hold_sc,
            "test_events": list(self.test_events),
            "events": list(self.events),
            "log_file": LOG_FILE,
            "recent": list(RECENT)[-60:],
        }

    def command(self, cmd):
        GLib = self.GLib
        parts = cmd.split(None, 2)
        c = parts[0].lower() if parts else ""
        now = time.monotonic()
        if c == "antiafk":
            arg = parts[1].lower() if len(parts) > 1 else "toggle"
            on = (not self.ctl.afk) if arg == "toggle" else arg in ("on", "1", "true")
            self.apply(self.ctl.set_afk(on, now, "window button", game_running=self.game_running_now))
            return "ok: anti-AFK %s" % ("on" if self.ctl.afk else "off")
        if c == "set":
            if len(parts) < 3:
                return "error: set <name> <value>"
            try:
                value = json.loads(parts[2])
            except ValueError:
                return "error: the value must be JSON"
            ok, v, msg = core.check_setting(parts[1], value)
            if not ok:
                return "error: " + msg
            if self.settings.get(parts[1]) != v:
                old_v = self.settings.get(parts[1])
                self.settings[parts[1]] = v
                self.backup_soon(self.change_words(parts[1], old_v, v))
                if parts[1] == "apps":
                    self.reload_pages()
                    self.save_settings("App pages changed (%s)" % ", ".join(p["name"] for p in v))
                else:
                    self.save_settings("Setting changed: %s = %s" % (parts[1], json.dumps(v)))
                if parts[1] in ("mouse_light_by_state", "mouse_follow_focus"):
                    self.mouse.page_changed(at_once=True)
            return "ok"
        if c == "testscreen":                 # heartbeat from the window's Test screen
            secs = float(parts[1]) if len(parts) > 1 else 3.0
            self.test_until = now + max(0.0, min(secs, 10.0))
            if secs <= 0:
                self.test_hold_sc = False
            return "ok"
        if c == "test-profile":
            on = len(parts) > 1 and parts[1].lower() in ("on", "1", "true")
            if on and not self.test_screen_open():
                return "error: only while the Test screen is open"
            if on != self.test_hold_sc:
                self.test_hold_sc = on
                log.info("Test screen: Star Citizen profile %s", "held (R27)" if on else "no longer held")
            return "ok"
        if c == "backup":                     # 1.4.0: backup now | restore <json> | undo
            sub = parts[1].lower() if len(parts) > 1 else "now"
            if sub == "now":
                return self.do_backup("manual", "made by you")
            if sub == "restore":
                try:
                    req = json.loads(parts[2]) if len(parts) > 2 else {}
                except ValueError:
                    return "error: the restore request must be JSON"
                return self.restore(req.get("file") or "", req.get("parts") or {})
            if sub == "undo":
                return self.undo_restore()
            return "error: backup now | restore <json> | undo"
        if c == "flash-lights":
            return self.flash_lights(not (len(parts) > 1 and parts[1].lower() in ("off", "0", "false")))
        if c == "mouse":                      # 1.2.0: versebind mouse ..., the Settings and Test screen buttons
            return self.mouse.command(parts[1:] if len(parts) > 1 else [])
        if c == "window-tall":                # the window's Settings page stretches it to full height
            on = len(parts) > 1 and parts[1].lower() in ("on", "1", "true")
            self.window_tall = on
            return "ok"
        if c == "freeze":
            log.warning("Freeze test: the engine stops responding on purpose; the watchdog should "
                        "close it within about 5 s and restart it")
            GLib.timeout_add(300, self._freeze)
            return "ok: freezing in 0.3 s"
        if c == "crash":
            delay = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            delay = min(delay, 120)
            log.warning("Crash test: the engine is killed on purpose in %d s; systemd should restart it", delay)
            GLib.timeout_add(300 + delay * 1000, lambda: os.kill(os.getpid(), signal.SIGKILL))
            return "ok: crashing in %d s" % delay
        if c == "quit":
            log.info("Quit VerseBind requested")
            GLib.timeout_add(100, self.shutdown, "Quit VerseBind")
            return "ok"
        if c == "notify-test":
            if now - self.notify_test_at < 10:
                return "ignored: a test notification is already on its way"
            self.notify_test_at = now
            delay = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 10
            log.info("Test notification in %d s", delay)
            GLib.timeout_add_seconds(delay, self._test_notify)
            return "ok: notification in %d s" % delay
        if c == "reload-focus":
            self.kwin_attempts = 0
            GLib.timeout_add(100, self.load_kwin_script)
            return "ok"
        return "unknown command: %s" % cmd

    def _freeze(self):
        time.sleep(120)
        return False

    @safe
    def _test_notify(self):
        log.info("Test notification sent (game state: %s)", core.game_state(self.focus, self.game, time.monotonic()))
        self.notify("VerseBind test notification",
                    "If you can read this over the game, notifications work in full screen.")
        return False

    # ---------------- shutting down ----------------
    @safe
    def on_signal(self, why):
        self.shutdown(why)
        return False

    def shutdown(self, why):
        if self.quitting:
            return False
        self.quitting = True
        try:
            self.apply(self.ctl.release_all("VerseBind stopping"), notify_ok=False)
            self.apply(self.mapper.release_all("VerseBind stopping"), notify_ok=False)
            if self.ctl.afk:
                self.apply(self.ctl.set_afk(False, time.monotonic(), "VerseBind stopping", quiet=True),
                           notify_ok=False)
        except Exception:
            pass
        try:
            if self.inhibit:
                self.set_sleep_block(False)
        except Exception:
            pass
        try:
            if os.path.exists(AFK_STATE):
                os.remove(AFK_STATE)
        except OSError:
            pass
        self.mouse.stop()
        for path in list(self.inputs):
            self.close_input(path)            # gives the Naga keypad back to the mouse (R15)
        for d in (self.vmouse, self.vkbd, self.vpad):
            if d:
                d.close()
        self.unload_kwin_script()
        self.release_sleep_delay()
        if not self.notifier.under_systemd and self.ckb_running:
            # Under systemd, ExecStopPost does this (R33); by hand, do it here.
            subprocess.run(core.KEYBOARD["switch_command"] + [core.PROFILE_DESKTOP], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5, check=False)
        try:
            os.remove(RUN_MARKER)
        except OSError:
            pass
        log.info("Engine stopped (%s)", why)
        self.notifier.send("STOPPING=1")
        self.loop.quit()
        return False


def main():
    if os.geteuid() == 0 and not os.environ.get("VERSEBIND_TEST_AS_ROOT"):
        print("Run VerseBind as your normal user, not root.", file=sys.stderr)
        return 1
    setup_logging()
    try:
        return Engine().start()
    except Exception:
        log.exception("The engine failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
