#!/usr/bin/env python3
"""VerseBind setup checker (R47) and automatic system check (R55).

    versebind check            quick check: every part that can be read without you (PASS / FAIL / CHECK BY EYE)
    versebind check --full     quick check, then a guided test of every K100 key (both profiles),
                               the key lights, the Naga keypad and tilt (run after a rebuild)
    versebind check --fix      quick check, then for each problem: what's wrong, why it matters and
                               how to fix it; offers the safe, known fixes and asks before each one
    (--login                   used at login by versebind-check.service: quiet if everything passes,
                               a critical notification if anything fails)

It only reads and reports, except in --fix when you say yes to a fix.
Plain Python only (no PySide6), so it still works when the thing that broke is the window.
Every run saves a report you can include in a help request:
    ~/.local/state/versebind/check-report.txt   (the newest; older ones in check-reports/)
"""

import glob
import grp
import json
import os
import pwd
import re
import select
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import versebind_core as core  # noqa: E402  (plain Python too)

HOME = os.path.expanduser("~")
APPS = os.path.join(HOME, ".local", "share", "applications")
UNITS = os.path.join(HOME, ".config", "systemd", "user")
STATE = os.path.join(HOME, ".local", "state", "versebind")
LOG_FILE = os.path.join(STATE, "versebind.log")
REPORT = os.path.join(STATE, "check-report.txt")
REPORTS = os.path.join(STATE, "check-reports")
STATE_FILE = os.path.join(STATE, "check-state.json")
ICON = os.path.join(HOME, ".local", "share", "icons", "hicolor", "scalable", "apps", "versebind.svg")
ESTOP = os.path.join(HERE, "versebind_estop.sh")
def find_installer():
    """This version's installer: since 1.3.0 in ~/VerseBind/Version x.y.z/ (Nov 26), else in Downloads;
    else the newest VerseBind installer in either place; else this version's place."""
    vb = os.path.join(HOME, "VerseBind")
    dl = os.path.join(HOME, "Downloads")
    mine = os.path.join(vb, "Version " + core.build_number(), core.INSTALLER_NAME)
    for p in (mine, os.path.join(dl, core.INSTALLER_NAME)):
        if os.path.exists(p):
            return p
    found = sorted(glob.glob(os.path.join(vb, "Version *", "versebind_install*.py")) +
                   glob.glob(os.path.join(dl, "versebind_install*.py")), key=os.path.getmtime)
    return found[-1] if found else mine


def shell_path(p):
    """A path to type in Konsole: ~ for the home folder, quotes where there's a space."""
    if p.startswith(HOME + os.sep):
        rest = p[len(HOME) + 1:]
        return "~/" + "/".join(('"%s"' % x) if " " in x else x for x in rest.split(os.sep))
    return '"%s"' % p if " " in p else p


INSTALLER = find_installer()
BUS_NAME, OBJ_PATH, IFACE = "org.versebind.Engine", "/Engine", "org.versebind.Engine"
ENGINE_UNIT, WINDOW_UNIT, CHECK_UNIT = "versebind-engine.service", "versebind-window.service", "versebind-check.service"
PY = sys.executable or "/usr/bin/python3"

PASS, FAIL, EYE, SKIP = "PASS", "FAIL", "CHECK BY EYE", "SKIPPED"
GUIDE = "the VerseBind rebuild guide"
KEEP_REPORTS = 20


# --------------------------------------------------------------------------
# Reading the PC (one place, so the tests can swap in a fake PC)
# --------------------------------------------------------------------------

class Probe:
    """Everything the checks read from the PC goes through here."""

    def run(self, cmd, timeout=10):
        try:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
            return p.returncode, p.stdout.strip()
        except FileNotFoundError:
            return 127, "(not found: %s)" % cmd[0]
        except subprocess.TimeoutExpired:
            return 124, "(timed out)"
        except OSError as e:
            return 126, str(e)

    def read(self, path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return None

    def exists(self, path):
        return os.path.exists(path)

    def glob(self, pattern):
        return sorted(glob.glob(pattern))

    def access(self, path, mode):
        return os.access(path, mode)

    def which(self, cmd):
        return shutil.which(cmd)

    def can_import(self, mod):
        """In a separate Python, so a broken part can't take this checker down with it."""
        rc, out = self.run([PY, "-c", "import %s" % mod], timeout=40)
        return rc == 0, (out.splitlines()[-1] if out else "")

    def user(self):
        return pwd.getpwuid(os.getuid()).pw_name

    def process_groups(self):
        names = set()
        for g in [os.getgid()] + os.getgroups():
            try:
                names.add(grp.getgrgid(g).gr_name)
            except KeyError:
                pass
        return names

    def os_release(self):
        out = {}
        for line in (self.read("/etc/os-release") or "").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
        return out

    # the engine, over D-Bus: dbus-python if it's there, else gdbus (always on KDE)
    def engine_status(self, timeout=2.0):
        out = self.engine_call("GetStatus", None, timeout)
        if out is None:
            return None
        try:
            return json.loads(out)
        except ValueError:
            return None

    def engine_command(self, cmd, timeout=3.0):
        return self.engine_call("Command", cmd, timeout)

    def engine_call(self, method, arg, timeout):
        try:
            import dbus
            obj = dbus.SessionBus().get_object(BUS_NAME, OBJ_PATH, introspect=False)
            args = () if arg is None else (arg,)
            return str(getattr(obj, method)(*args, dbus_interface=IFACE, timeout=timeout))
        except ImportError:
            pass
        except Exception:
            return None
        cmd = ["gdbus", "call", "--session", "--dest", BUS_NAME, "--object-path", OBJ_PATH,
               "--method", "%s.%s" % (IFACE, method), "--timeout", str(max(1, int(timeout + 0.99)))]
        if arg is not None:
            cmd.append(gvariant_string(arg))
        rc, out = self.run(cmd, timeout=timeout + 3)
        return parse_gdbus_string(out) if rc == 0 else None


def gvariant_string(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def parse_gdbus_string(out):
    """gdbus prints a reply as a GVariant tuple: ('text',). Returns the text, or None."""
    import ast
    out = (out or "").strip()
    if not out.startswith("(") or not out.endswith(")"):
        return None
    try:
        val = ast.literal_eval(out)
    except (ValueError, SyntaxError):
        return None
    if isinstance(val, tuple) and val and isinstance(val[0], str):
        return val[0]
    return None


# --------------------------------------------------------------------------
# The checks: one per row of "Device setup the app depends on", plus VerseBind's own parts.
# Each says which rebuild-guide step to redo, and explains itself for a Linux novice.
# --------------------------------------------------------------------------

def word(out):
    """systemctl's one-word answer (active, inactive, enabled...), or "unknown" for an error message."""
    out = (out or "").strip()
    return out if re.fullmatch(r"[a-z-]+", out) else "unknown"


def tidy(detail, limit=200):
    detail = " ".join(str(detail or "").split())
    return detail if len(detail) <= limit else detail[:limit - 3] + "..."


def rpm_fix(packages, why):
    return {"does": "Ask Bazzite to add %s on top of its read-only system (%s). It goes into the next start-up, "
                    "so the PC must restart afterwards. It may ask for your password." % (" and ".join(packages), why),
            "cmds": [["rpm-ostree", "install", "--idempotent"] + list(packages)], "reboot": True}


def installer_fix():
    return {"does": "Run the VerseBind installer again (%s). It puts back VerseBind's own parts and keeps your "
                    "settings." % INSTALLER,
            "cmds": [[PY, INSTALLER]], "reboot": False, "needs_file": INSTALLER}


INSTALLER_HOW = ["Put the newest VerseBind version folder (Version <version>, with versebind_install_<version>.py) "
                 "in ~/VerseBind, or the installer in your Downloads folder (skip if it's already there).",
                 "In Konsole: python3 " + shell_path(INSTALLER),
                 "Then run: versebind check"]


class Check:
    def __init__(self, cid, title, step, fn, what, why, how, fix=None, needs_engine=False):
        self.id, self.title, self.step, self.fn = cid, title, step, fn
        self.what, self.why, self.how, self.fix = what, why, how, fix
        self.needs_engine = needs_engine

    @property
    def problem_name(self):
        """1.3.0: the name a notification uses for this check's problem."""
        return PROBLEM_NAMES.get(self.id, self.title)


# Titles that read like good news, so a notification names the part instead (1.3.0)
PROBLEM_NAMES = {"naga_profile": "Naga mouse", "naga_integrity": "Naga mouse profile check"}


class Ctx:
    """Things several checks share, read once."""

    def __init__(self, probe, status=None, status_read=False):
        self.p = probe
        self._status, self._status_read = status, status_read
        self._devices = None
        self._ini = None

    @property
    def status(self):
        if not self._status_read:
            self._status = self.p.engine_status()
            self._status_read = True
        return self._status

    @property
    def devices(self):
        if self._devices is None:
            self._devices = core.parse_input_devices(self.p.read("/proc/bus/input/devices") or "")
        return self._devices

    @property
    def shortcuts(self):
        if self._ini is None:
            self._ini = core.parse_kde_ini(self.p.read(os.path.join(HOME, ".config", "kglobalshortcutsrc")) or "")
        return self._ini


# ---- step 3: Bazzite packages ----

def c_python(ctx):
    v = sys.version_info
    ok = v >= (3, 9)
    return (PASS if ok else FAIL), "Python %d.%d.%d" % (v[0], v[1], v[2])


def c_pyside(ctx):
    ok, err = ctx.p.can_import("PySide6")
    return (PASS, "") if ok else (FAIL, err or "can't be loaded")


def c_pyparts(ctx):
    missing = []
    for mod in ("dbus", "gi"):
        ok, err = ctx.p.can_import(mod)
        if not ok:
            missing.append("%s (%s)" % (mod, err or "can't be loaded"))
    return (PASS, "") if not missing else (FAIL, "; ".join(missing))


def c_ckb_installed(ctx):
    path = ctx.p.which("ckb-next")
    return (PASS, path) if path else (FAIL, "the ckb-next command isn't there")


def c_ckb_daemon(ctx):
    rc, act = ctx.p.run(["systemctl", "is-active", "ckb-next-daemon"])
    act = word(act)
    if act == "active":
        return PASS, ""
    rc2, _ = ctx.p.run(["pgrep", "-x", "ckb-next-daemon"])
    return (PASS, "running") if rc2 == 0 else (FAIL, "ckb-next-daemon is %s" % act)


# ---- step 4: input group, input-remapper ----

def c_input_group(ctx):
    if "input" in ctx.p.process_groups():
        return PASS, ""
    user = ctx.p.user()
    for line in (ctx.p.read("/etc/group") or "").splitlines():
        parts = line.split(":")
        if len(parts) >= 4 and parts[0] == "input" and user in parts[3].split(","):
            return FAIL, "added, but it only takes effect after a restart"
    return FAIL, "%s is not in the input group" % user


def c_uinput(ctx):
    ok = ctx.p.access("/dev/uinput", os.W_OK)
    return (PASS, "") if ok else (FAIL, "/dev/uinput can't be written by your user")


def c_remapper(ctx):
    _rc, act = ctx.p.run(["systemctl", "is-active", "input-remapper"])
    _rc, en = ctx.p.run(["systemctl", "is-enabled", "input-remapper"])
    act, en = word(act), word(en)
    if act == "active" or en == "enabled":
        return FAIL, "running: %s, starts at boot: %s" % (act, en)
    return PASS, "%s / %s" % (act, en)


def c_jiggler(ctx):
    rc, _ = ctx.p.run(["pgrep", "-f", "activity_listener"])
    return (FAIL, "activity_listener.sh is running") if rc == 0 else (PASS, "")


# ---- step 5: KDE ----

def c_fkeys(ctx):
    conflicts = core.fkey_shortcut_conflicts(ctx.shortcuts)
    return (FAIL, "; ".join(conflicts)) if conflicts else (PASS, "")


def gaming_activity_names(text):
    names, section = [], None
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
        elif section == "activities" and "=" in line:
            names.append(line.split("=", 1)[1].strip())
    return names


def c_activities(ctx):
    names = gaming_activity_names(ctx.p.read(os.path.join(HOME, ".config", "kactivitymanagerdrc")))
    if not names:
        return EYE, "couldn't read the list of activities; look in System Settings > Activities"
    if "Gaming" in names:
        return PASS, ", ".join(names)
    return FAIL, "activities found: %s" % ", ".join(names)


def c_estop(ctx):
    launchers = core.find_shortcut_launchers(ctx.shortcuts, "Ctrl+Shift+Esc")
    ours = [n for n in launchers if ESTOP in (ctx.p.read(os.path.join(APPS, n)) or "")]
    if ours and len(ours) == len(launchers):
        return PASS, ", ".join(ours)
    if ours:
        return FAIL, "VerseBind's stop AND something else are on the key: %s" % ", ".join(launchers)
    return FAIL, "the key runs: %s" % (", ".join(launchers) or "nothing")


# ---- step 6: Naga ----

def c_naga(ctx):
    parts = core.naga_parts(ctx.devices)
    if not parts:
        return FAIL, "no Naga (USB %s:%s) found" % core.MOUSE["usb"]
    unreadable = [os.path.basename(n) for n in parts if not ctx.p.access(n, os.R_OK)]
    if unreadable:
        return FAIL, "found but can't be read: %s" % ", ".join(unreadable)
    return PASS, ", ".join(os.path.basename(n) for n in sorted(parts))


def c_naga_parts(ctx):
    parts = core.naga_parts(ctx.devices)
    if not parts:
        return SKIP, "no Naga"
    keys = [p for p, r in parts.items() if r == "keys"]
    mixed = [p for p, r in parts.items() if r == "mixed"]
    detail = ", ".join("%s=%s" % (os.path.basename(p), r) for p, r in sorted(parts.items()))
    return (PASS if keys and not mixed else FAIL), detail


def c_openrazer(ctx):
    rc, _ = ctx.p.run(["pgrep", "-f", "openrazer-daemon"])
    return (FAIL, "openrazer-daemon is running") if rc == 0 else (PASS, "")


# ---- step 7: K100 ----

def c_ckb_running(ctx):
    rc, _ = ctx.p.run(["pgrep", "-x", "ckb-next"])
    return (PASS, "") if rc == 0 else (FAIL, "ckb-next isn't running")


def c_ckb_autostart(ctx):
    found = ctx.p.glob(os.path.join(HOME, ".config", "autostart", "*ckb*.desktop"))
    return (PASS, ", ".join(os.path.basename(f) for f in found)) if found else (FAIL, "no autostart entry")


def ckb_profile_names(text):
    """Profile (mode) names in ckb-next.conf: any line whose key mentions "name" (same rule as before 0.12)."""
    names = set()
    for line in (text or "").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            if "name" in k.lower():
                names.add(v.strip().strip('"'))
    return names


def c_profiles(ctx):
    text = ctx.p.read(os.path.join(HOME, ".config", "ckb-next", "ckb-next.conf"))
    if text is None:
        return FAIL, "ckb-next's settings file isn't there (~/.config/ckb-next/ckb-next.conf)"
    names = ckb_profile_names(text)
    missing = [m for m in (core.PROFILE_DESKTOP, core.PROFILE_SC) if m not in names]
    if missing:
        return FAIL, "missing: %s" % ", ".join('"%s"' % m for m in missing)
    return PASS, '"%s" and "%s"' % (core.PROFILE_DESKTOP, core.PROFILE_SC)


def c_k100(ctx):
    nodes = core.ckb_keyboard_nodes(ctx.devices)
    if not nodes:
        return FAIL, "ckb-next's virtual keyboard isn't there"
    readable = [n for n in nodes if ctx.p.access(n, os.R_OK)]
    return (PASS, ", ".join(readable)) if readable else (FAIL, "found but can't be read: %s" % ", ".join(nodes))


def c_ckb_auto(ctx):
    return EYE, "look in ckb-next: neither profile is set to switch on by itself"


def c_lights(ctx):
    return EYE, "run versebind check --full to test the colours and the NumLk, G3 and G4 lights"


# ---- step 8: VerseBind ----

def c_parts(ctx):
    missing = []
    if not ctx.p.exists(os.path.join(APPS, "versebind.desktop")):
        missing.append("KDE menu entry")
    if not ctx.p.exists(ICON):
        missing.append("icon")
    if not ctx.p.exists(os.path.join(HOME, ".local", "bin", "versebind")):
        missing.append("versebind command")
    fonts = ctx.p.glob(os.path.join(HERE, "fonts", "*.ttf"))
    if len(fonts) < 5:
        missing.append("theme fonts (%d found)" % len(fonts))
    for f in ("versebind_engine.py", "versebind_window.py", "versebind_estop.sh", "versebind_focus.js"):
        if not ctx.p.exists(os.path.join(HERE, f)):
            missing.append(f)
    return (FAIL, "missing: " + ", ".join(missing)) if missing else (PASS, "")


def c_services(ctx):
    off = []
    for unit in (ENGINE_UNIT, WINDOW_UNIT, CHECK_UNIT):
        _rc, en = ctx.p.run(["systemctl", "--user", "is-enabled", unit])
        if word(en) != "enabled":
            off.append("%s (%s)" % (unit, word(en)))
    return (FAIL, "not set to start: " + ", ".join(off)) if off else (PASS, "")


def c_engine(ctx):
    if ctx.status:
        return PASS, "version %s" % ctx.status.get("version", "?")
    _rc, act = ctx.p.run(["systemctl", "--user", "is-active", ENGINE_UNIT])
    act = word(act)
    return FAIL, "not answering (systemd says the engine is %s)" % act


def c_kwin(ctx):
    return (PASS, "") if ctx.status.get("kwin_script") else (FAIL, "KDE isn't sending focus reports")


def c_virtual(ctx):
    v = ctx.status.get("virtual")
    return (PASS, "") if v == "ready" else (FAIL, str(v or "not ready"))


def c_takeover(ctx):
    if not ctx.status.get("naga"):
        return SKIP, "no Naga"
    k = ctx.status.get("naga_keypad") or {}
    return (PASS, "") if k.get("taken_over") else (FAIL, k.get("note") or "not taken over")


def c_naga_profile(ctx):
    """1.2.0: read from the mouse itself (USB), not guessed from what it sends."""
    if not ctx.status.get("naga"):
        return SKIP, "no Naga"
    m = ctx.status.get("mouse") or {}
    vb = m.get("vb_profile", core.MOUSE["vb_profile"])
    if m.get("state") in ("starting", None):
        return FAIL, "VerseBind was still connecting to the mouse over USB"
    if m.get("state") != "connected":
        return FAIL, "VerseBind can't talk to the mouse over USB (%s%s)" % (
            m.get("state", "?"), (": %s" % m["text"]) if m.get("text") else "")
    if m.get("active") != vb:
        return FAIL, "on profile %s (%s), not the VerseBind profile %d (red)" % (
            m.get("active"), core.MOUSE["profile_colours"].get(m.get("active"), "?"), vb)
    return PASS, "profile %d (red), firmware %s" % (vb, m.get("firmware"))


def c_naga_integrity(ctx):
    if not ctx.status.get("naga"):
        return SKIP, "no Naga"
    if not (ctx.status.get("settings") or {}).get("mouse_integrity_check", True):
        return EYE, "turned off in Settings > Mouse (Naga)"
    i = (ctx.status.get("mouse") or {}).get("integrity") or {}
    st = i.get("state")
    if st in ("ok", "repaired"):
        return PASS, "%s%s" % (i.get("text", ""), (" (%s)" % i["at"]) if i.get("at") else "")
    if st in ("failed", "no profile"):
        return FAIL, i.get("text") or st
    if st == "not written":                    # 1.5.2: writing to the mouse is switched off
        return EYE, i.get("text") or st
    return EYE, "not checked yet (it runs when VerseBind starts; or run: versebind mouse check)"


RAZER_RULES = [("/usr/lib/udev/rules.d/60-openrgb.rules", "OpenRGB's permission rule (part of Bazzite)"),
               ("/etc/udev/rules.d/60-openrgb.rules", "OpenRGB's permission rule"),
               ("/etc/udev/rules.d/70-razer-naga-hidraw.rules", "VerseBind's fallback rule")]


def naga_hidraw(ctx):
    """The Naga's hidraw nodes (its USB settings channel), from sysfs: [(/dev/hidrawN, readable+writable)]."""
    out = []
    want = "HID_ID=0003:00001532:0000%s" % core.MOUSE["usb"][1].upper()
    for ue in ctx.p.glob("/sys/class/hidraw/*/device/uevent"):
        text = ctx.p.read(ue) or ""
        if want in text.upper():
            node = "/dev/" + ue.split("/")[4]
            out.append((node, ctx.p.access(node, os.R_OK | os.W_OK)))
    return out


def c_naga_access(ctx):
    nodes = naga_hidraw(ctx)
    if not nodes:
        return (SKIP, "no Naga") if not core.naga_parts(ctx.devices) else (FAIL, "the Naga's settings channel "
                                                                                  "(hidraw) isn't there")
    rule = next((why for path, why in RAZER_RULES if ctx.p.exists(path)), None)
    if not any(ok for _n, ok in nodes):
        return FAIL, "no permission on %s%s" % (", ".join(n for n, _ok in nodes),
                                               "" if rule else "; no permission rule found")
    return PASS, "access OK on %d node%s, through %s" % (len(nodes), "" if len(nodes) == 1 else "s",
                                                         rule or "a permission the session gives")


def c_openrgb(ctx):
    rc, _ = ctx.p.run(["pgrep", "-ix", "openrgb"])
    return (FAIL, "the OpenRGB program is running") if rc == 0 else (PASS, "")


def kde_mouse_settings(text):
    """The Naga's settings in KDE's kcminputrc (Plasma 6: [Libinput][5426][141][name]). Missing keys are KDE's
    defaults: speed 0, acceleration on (adaptive), scroll factor 1."""
    vid, pid = int(core.MOUSE["usb"][0], 16), int(core.MOUSE["usb"][1], 16)
    want = "[Libinput][%d][%d]" % (vid, pid)
    found, cur = {}, None
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("["):
            cur = line.startswith(want)
            continue
        if cur and "=" in line:
            k, v = line.split("=", 1)
            found[k.strip()] = v.strip()
    return found


def c_kde_mouse(ctx):
    """1.2.0 (Nov 25): KDE's pointer acceleration off for the Naga; the rest is reported.
    1.5.0 (Nov 29): information only. Speed and acceleration are his to set in System Settings for the
    desktop (the game has its own sensitivity), so this never fails and never sends a login notification."""
    text = ctx.p.read(os.path.join(HOME, ".config", "kcminputrc"))
    k = kde_mouse_settings(text)
    try:
        speed = float(k.get("PointerAcceleration", "0"))
    except ValueError:
        speed = 0.0
    accel = k.get("PointerAccelerationProfile", "2") != "1"
    try:
        scroll = float(k.get("ScrollFactor", "1"))
    except ValueError:
        scroll = 1.0
    tf = lambda key: k.get(key, "false").lower() == "true"     # noqa: E731
    detail = "speed %.2f, acceleration %s, scroll %g, %s, %s, %s" % (
        speed, "ON" if accel else "off", scroll, "buttons swapped" if tf("LeftHanded") else "no swap",
        "middle-click emulation on" if tf("MiddleButtonEmulation") else "no middle-click emulation",
        "scroll-on-move on" if tf("ScrollOnButtonDown") else "no scroll-on-move")
    return PASS, detail


def c_rule(ctx):
    ids = []
    for key in ("Order", "rules"):
        rc, out = ctx.p.run(["kreadconfig6", "--file", "kwinrulesrc", "--group", "General", "--key", key])
        if rc == 0:
            ids += [r for r in out.split(",") if r]
    for rid in sorted(set(ids)):
        rc, cls = ctx.p.run(["kreadconfig6", "--file", "kwinrulesrc", "--group", rid, "--key", "wmclass"])
        if rc == 0 and cls.strip() == "versebind":
            return PASS, ""
    return FAIL, "no KDE window rule for VerseBind"


def colour(ctx):
    return core.MOUSE["profile_colours"][core.MOUSE["vb_profile"]]


CHECKS = [
    # ---- step 3 ----
    Check("python", "Python 3 works", "3", c_python,
          "Python, which VerseBind is written in, is older than 3.9.",
          "VerseBind needs a newer Python.",
          ["Make sure Bazzite is fully updated, then restart.", "If it still fails, copy this report into a help request."]),
    Check("pyside6", "Python part PySide6 (the window's toolkit)", "3", c_pyside,
          "PySide6, the part that draws VerseBind's window, is missing. A Bazzite update removed it once "
          "(November 17, 2026).",
          "Without it the VerseBind window can't open. Key binds and anti-AFK may still run, but you can't see "
          "or change anything.",
          ["In Konsole: rpm-ostree install python3-pyside6", "Restart the PC: systemctl reboot",
           "After the restart, run: versebind check"],
          rpm_fix(["python3-pyside6"], "the window's toolkit")),
    Check("pyparts", "Python parts dbus and gi", "3", c_pyparts,
          "A Python part VerseBind's engine needs (dbus or gi) is missing.",
          "Without them the engine can't talk to KDE, so key binds, key lights and anti-AFK can't run.",
          ["In Konsole: rpm-ostree install python3-dbus python3-gobject", "Restart the PC: systemctl reboot"],
          rpm_fix(["python3-dbus", "python3-gobject"], "the engine's D-Bus parts")),
    Check("ckb_installed", "ckb-next is installed", "3", c_ckb_installed,
          "ckb-next, the program that runs the K100 on Linux, isn't installed.",
          "Without it the K100 has no profiles: no Star Citizen keys, no key lights.",
          ["In Konsole: rpm-ostree install ckb-next", "Restart the PC: systemctl reboot",
           "Then do step 7 of %s." % GUIDE],
          rpm_fix(["ckb-next"], "the K100's software")),
    Check("ckb_daemon", "ckb-next's background service is running", "3", c_ckb_daemon,
          "ckb-next's background service (ckb-next-daemon), which talks to the keyboard, isn't running.",
          "ckb-next can't reach the K100 without it, so profiles and lights don't work.",
          ["In Konsole: sudo systemctl enable --now ckb-next-daemon"],
          {"does": "Turn on ckb-next's background service now and at every start-up. It asks for your password.",
           "cmds": [["sudo", "systemctl", "enable", "--now", "ckb-next-daemon"]], "reboot": False}),
    # ---- step 4 ----
    Check("input_group", "Your user is in the input group", "4", c_input_group,
          "Your user isn't in the input group yet (or was just added and the PC hasn't restarted since).",
          "VerseBind reads the K100 and the Naga through that group. Without it, nothing VerseBind does works.",
          ["In Konsole: grep -q '^input:' /etc/group || grep -E '^input:' /usr/lib/group | sudo tee -a /etc/group",
           "Then: sudo usermod -aG input $USER", "Restart the PC: systemctl reboot"],
          {"does": "Copy the input group into /etc/group if it isn't there yet, add your user to it, then you "
                   "restart. It asks for your password.",
           "cmds": [["sh", "-c", "grep -q '^input:' /etc/group || grep -E '^input:' /usr/lib/group | "
                                 "sudo tee -a /etc/group >/dev/null"],
                    ["sh", "-c", "sudo usermod -aG input \"$USER\""]], "reboot": True}),
    Check("uinput", "VerseBind may make virtual devices (/dev/uinput)", "4", c_uinput,
          "Your user can't create virtual input devices.",
          "VerseBind sends the held click, sprint, scrolling and anti-AFK nudges through a virtual mouse and "
          "keyboard. Bazzite normally allows this, so something changed.",
          ["Restart the PC once (the input group may not be active yet).",
           "If it still fails, copy this report into a help request: this needs a permissions rule."]),
    Check("remapper", "input-remapper is off", "4", c_remapper,
          "input-remapper is running or set to start.",
          "It grabs the Naga before VerseBind can, so the side keypad and tilt stop working in the game.",
          ["In Konsole: sudo systemctl disable --now input-remapper"],
          {"does": "Stop input-remapper and keep it from starting again. It asks for your password.",
           "cmds": [["sudo", "systemctl", "disable", "--now", "input-remapper"]], "reboot": False}),
    Check("jiggler", "The old Mouse Jiggler isn't running", "not in the guide", c_jiggler,
          "Your old Mouse Jiggler script (activity_listener.sh) is running again.",
          "VerseBind's anti-AFK replaces it; two jigglers at once fight each other.",
          ["In Konsole: pkill -f activity_listener",
           "Remove it from login: System Settings > Autostart, remove activity_listener."],
          {"does": "Stop activity_listener.sh now (it may come back at the next login until you remove it in "
                   "System Settings > Autostart).",
           "cmds": [["pkill", "-f", "activity_listener"]], "reboot": False}),
    # ---- step 5 ----
    Check("fkeys", "No KDE shortcut on F13 to F17", "5", c_fkeys,
          "A KDE shortcut uses one of F13 to F17.",
          "G3, G4 and NumLk send F13, F14 and F15 in the game (G2 and G5 are kept for F16 and F17). A KDE "
          "shortcut on them would open something, often System Settings, and pull you out of the game.",
          ["Open System Settings > Keyboard > Shortcuts.",
           "Search for each shortcut named above (often \"Tools\" on F13) and remove that key from it.",
           "Click Apply, then run: versebind check"]),
    Check("activities", "KDE has a Gaming activity", "5", c_activities,
          "There's no KDE activity named exactly \"Gaming\".",
          "VerseBind's window opens on the Gaming activity, and G6 switches between Main and Gaming.",
          ["Open System Settings and search for Activities.",
           "Add an activity named exactly Gaming (and keep Main).",
           "Then run the VerseBind installer again so it can point the window there: "
           "python3 " + shell_path(INSTALLER)]),
    Check("estop", "Ctrl+Shift+Esc runs VerseBind's emergency stop", "8c", c_estop,
          "Ctrl+Shift+Esc doesn't run VerseBind's emergency stop, or runs something else as well.",
          "Ctrl+Shift+Esc is how you stop VerseBind if it ever misbehaves in the game, even with the mouse stuck.",
          ["Open System Settings > Keyboard > Shortcuts > Add New > Command or Script.",
           "Command: %s" % ESTOP,
           "Give it the shortcut Ctrl+Shift+Esc, remove that key from anything else, and click Apply.",
           "Test it: press Ctrl+Shift+Esc; a notification says VerseBind stopped. Start it again from the KDE menu."]),
    # ---- step 6 ----
    Check("naga", "Naga connected and readable", "6", c_naga,
          "The Naga isn't plugged in, or can't be read.",
          "Without it VerseBind can't do the side keypad, the scrolling or the tilt.",
          ["Check the Naga's USB plug, or try another USB port.",
           "If it says \"can't be read\", do step 4 of %s (input group) and restart." % GUIDE]),
    Check("naga_parts", "Naga: keypad part found, separate from the pointer", "6", c_naga_parts,
          "The Naga's keypad doesn't show up as its own part, separate from the pointer.",
          "VerseBind takes over only the keypad and tilt and never the pointer (R15). Mixed parts usually "
          "mean another driver (OpenRazer) is in charge of the mouse.",
          ["Make sure OpenRazer isn't running (see the OpenRazer line).",
           "Unplug the Naga, wait 5 seconds, plug it back in, then run: versebind check",
           "If it still fails, copy this report into a help request."]),
    Check("openrazer", "OpenRazer isn't running", "6", c_openrazer,
          "OpenRazer's daemon is running.",
          "VerseBind expects Bazzite's built-in Naga driver. OpenRazer changes how the Naga shows up.",
          ["In Konsole: systemctl --user disable --now openrazer-daemon", "Unplug the Naga and plug it back in."],
          {"does": "Stop OpenRazer's daemon and keep it from starting at login.",
           "cmds": [["systemctl", "--user", "disable", "--now", "openrazer-daemon"]], "reboot": False}),
    # ---- step 7 ----
    Check("ckb_running", "ckb-next is running", "7", c_ckb_running,
          "The ckb-next program isn't running.",
          "VerseBind switches the K100's profiles and lights through ckb-next.",
          ["Start ckb-next from the KDE menu.",
           "In ckb-next's Settings, turn on starting at login."],
          {"does": "Start ckb-next in the background now (no password needed).",
           "cmds": [["sh", "-c", "setsid ckb-next --background >/dev/null 2>&1 &"]], "reboot": False}),
    Check("ckb_autostart", "ckb-next starts at login", "7", c_ckb_autostart,
          "ckb-next isn't set to start when you log in.",
          "After the next restart the K100 would have no profiles until you start ckb-next by hand.",
          ["Open ckb-next, go to its Settings, and turn on starting at login."],
          {"does": "Add a login entry that runs \"ckb-next --background\", like ckb-next's own setting does.",
           "write": (os.path.join(HOME, ".config", "autostart", "ckb-next.autostart.desktop"),
                     "[Desktop Entry]\nType=Application\nName=ckb-next\nExec=ckb-next --background\n"
                     "Icon=ckb-next\nX-GNOME-Autostart-enabled=true\n"),
           "cmds": [], "reboot": False}),
    Check("profiles", "ckb-next profiles named exactly \"Desktop\" and \"Star Citizen\"", "7", c_profiles,
          "ckb-next doesn't have both profiles, spelled exactly \"Desktop\" and \"Star Citizen\".",
          "VerseBind switches the K100 by profile name. A different spelling means the keyboard never changes "
          "for the game.",
          ["Put the profiles back from your backup (step 7a of %s), or" % GUIDE,
           "In ckb-next, rename them to exactly Desktop and Star Citizen (capital letters, one space).",
           "Then run: versebind check"]),
    Check("k100", "K100: ckb-next's virtual keyboard readable", "7", c_k100,
          "ckb-next's virtual keyboard isn't there, or can't be read.",
          "VerseBind hears G3, G4 and NumLk through it.",
          ["Make sure ckb-next is running (see that line).",
           "If it says \"can't be read\", do step 4 of %s (input group) and restart." % GUIDE]),
    Check("ckb_auto", "ckb-next's own automatic switching is off", "7", c_ckb_auto,
          "", "If ckb-next switches profiles by itself it fights VerseBind and can leave the game keys on the "
          "desktop.", ["In ckb-next, check each profile: no program is set to switch it on automatically."]),
    Check("lights", "Keyboard colours and the NumLk, G3, G4 lights", "7", c_lights,
          "", "The lights show what's on in the game.", ["Run: versebind check --full"]),
    # ---- step 8 ----
    Check("parts", "VerseBind's files, command, menu entry, icon and fonts", "8b", c_parts,
          "Some of VerseBind's own files are missing.",
          "VerseBind may not start, or parts of the window may be missing.", INSTALLER_HOW, installer_fix()),
    Check("services", "VerseBind starts at login (engine, window, system check)", "8b", c_services,
          "One or more of VerseBind's services isn't set to start at login.",
          "After the next restart, VerseBind (or its automatic check) wouldn't start by itself.",
          ["In Konsole: systemctl --user enable versebind-engine.service versebind-window.service "
           "versebind-check.service"],
          {"does": "Set VerseBind's engine, window and system check to start at every login (no password).",
           "cmds": [["systemctl", "--user", "enable", ENGINE_UNIT, WINDOW_UNIT, CHECK_UNIT]], "reboot": False}),
    Check("engine", "VerseBind's engine is running and answering", "8b", c_engine,
          "VerseBind's engine (the part that does the key binds and anti-AFK) isn't running.",
          "Nothing VerseBind does works without it: no binds, no anti-AFK, no key lights.",
          ["In Konsole: versebind start", "If it stops again, look at the log: versebind log 80"],
          {"does": "Clear any \"gave up\" state and start VerseBind's engine and window (no password).",
           "cmds": [["systemctl", "--user", "reset-failed", ENGINE_UNIT],
                    ["systemctl", "--user", "start", ENGINE_UNIT],
                    ["systemctl", "--user", "start", "--no-block", WINDOW_UNIT]], "reboot": False}),
    Check("kwin", "KDE's focus script is reporting", "8b", c_kwin,
          "VerseBind's small KDE script, which reports which window is in front, isn't reporting.",
          "VerseBind can't tell when Star Citizen is focused, so the binds never turn on.",
          ["In Konsole: versebind reload-focus", "If that doesn't help, log out and back in."],
          {"does": "Load VerseBind's focus script into KDE again (no password).",
           "engine_cmd": "reload-focus", "cmds": [], "reboot": False}, needs_engine=True),
    Check("virtual", "VerseBind's virtual mouse and keyboard are ready", "4", c_virtual,
          "VerseBind couldn't make its virtual mouse and keyboard.",
          "The held click, sprint, scrolling and nudges go out through them.",
          ["Check the input group and /dev/uinput lines above.", "Then: versebind start"], needs_engine=True),
    Check("takeover", "Naga keypad and tilt taken over by VerseBind", "6", c_takeover,
          "VerseBind couldn't take over the Naga's keypad and tilt.",
          "In the game the keypad would type numbers instead of scrolling, Tab and blocking.",
          ["Make sure input-remapper and OpenRazer are off (see those lines).",
           "Unplug the Naga, plug it back in, then run: versebind check"], needs_engine=True),
    Check("naga_access", "Naga: VerseBind may talk to its settings (USB, hidraw)", "6", c_naga_access,
          "VerseBind can't open the Naga's settings channel.",
          "Without it VerseBind can't keep the mouse on its VerseBind profile, check its layout, or send each "
          "app's DPI and lighting. The buttons still work.",
          ["Bazzite's OpenRGB permission rule normally allows it. If that rule is gone, copy "
           "70-razer-naga-hidraw.rules from the Razer tool folder and follow the steps inside it.",
           "Unplug the Naga, plug it back in, then run: versebind check"]),
    Check("openrgb", "OpenRGB isn't running", "6", c_openrgb,
          "The OpenRGB program is running.",
          "It talks to the Naga over the same channel and would fight VerseBind over the lighting and DPI.",
          ["Quit OpenRGB (its window, or its tray icon > Quit).",
           "If it starts at login: System Settings > Autostart > remove OpenRGB."]),
    Check("kde_mouse", "KDE pointer settings for the Naga (yours to choose; shown for information)", "6",
          c_kde_mouse,
          "KDE speeds the pointer up when you move the Naga fast (pointer acceleration).",
          "Design choice (Nov 25): the DPI on each app page is the only speed setting, so aiming feels the same "
          "everywhere.",
          ["Open System Settings > Mouse & Touchpad > Mouse.",
           "At the top, pick the Razer Naga Left Handed Edition as the device.",
           "Set Pointer acceleration to None (in some versions: untick \"Enable pointer acceleration\"; in "
           "others choose the Flat profile). Leave Pointer speed at 0.",
           "Click Apply, then run: versebind check"]),
    Check("naga_profile", "Naga is on its VerseBind profile", "6a", c_naga_profile,
          "The Naga is on another on-board profile, or VerseBind can't talk to it over USB.",
          "The buttons only send VerseBind's layout on the VerseBind profile.",
          ["VerseBind puts it back by itself while \"Keep the mouse on the VerseBind profile\" is on "
           "(Settings > Mouse (Naga)). Otherwise press the button under the mouse until the light is red.",
           "If it says VerseBind can't talk to the mouse, see the \"settings (USB, hidraw)\" and OpenRGB lines.",
           "If the profile is gone, do step 6c of %s." % GUIDE], needs_engine=True),
    Check("naga_integrity", "Naga: mouse profile integrity check", "6a", c_naga_integrity,
          "VerseBind couldn't put its layout on the VerseBind profile.",
          "Without it the thumb buttons and the tilts send the wrong keys.",
          ["VerseBind only writes its layout while Settings > Mouse (Naga) > Allow writing to the mouse's memory "
           "is ticked (off by default; tested on the Naga Left-Handed Edition only).",
           "In Konsole: versebind mouse check", "If it still fails, keep this report and versebind log 80 for a help "
           "request."], needs_engine=True),
    Check("rule", "KDE window rule: VerseBind opens on the Gaming activity", "8b", c_rule,
          "KDE has no window rule for VerseBind.",
          "The window would open on whichever activity you're on, not Gaming.",
          ["Make sure the Gaming activity exists (see that line).", "Then run the installer again."] ,
          installer_fix()),
]


def run_checks(probe=None, status=None, status_read=False, checks=None):
    """[(check, state, detail)] for every check."""
    ctx = Ctx(probe or Probe(), status, status_read)
    out = []
    for c in checks or CHECKS:
        if c.needs_engine and not ctx.status:
            out.append((c, SKIP, "the engine isn't running"))
            continue
        try:
            state, detail = c.fn(ctx)
        except Exception as e:           # a check that breaks says so, and the rest still run
            state, detail = FAIL, "the check itself failed: %s" % e
        out.append((c, state, tidy(detail)))
    return out


def counts(results):
    return {s: sum(1 for r in results if r[1] == s) for s in (PASS, FAIL, EYE, SKIP)}


def summary_line(results):
    n = counts(results)
    s = "Setup check: %d pass, %d fail, %d check by eye" % (n[PASS], n[FAIL], n[EYE])
    if n[SKIP]:
        s += ", %d skipped" % n[SKIP]
    return s


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def bazzite_version(probe):
    r = probe.os_release()
    return r.get("VERSION") or r.get("PRETTY_NAME") or "unknown"


def result_lines(results):
    lines = []
    for c, state, detail in results:
        step = "" if state == PASS else "   (guide step %s)" % c.step
        d = ("  [%s]" % detail) if detail and state != PASS else ""
        lines.append("  %-12s  %s%s%s" % (state, c.title, d, step))
    return lines


def explain(c, detail, n=None, total=None):
    head = "Problem %d of %d: %s" % (n, total, c.title) if n else c.title
    out = [head, "-" * min(len(head), 76)]
    if detail:
        out.append("Found: %s" % detail)
    if c.what:
        out.append("What's wrong: %s" % c.what)
    out.append("Why it matters: %s" % c.why)
    out.append("How to fix it (step %s of %s):" % (c.step, GUIDE) if c.step[0].isdigit() else "How to fix it:")
    for i, s in enumerate(c.how, 1):
        out.append("  %d. %s" % (i, s))
    return out


def report_text(results, mode, probe, extra=None, version_note=""):
    lines = ["VerseBind setup check (%s)" % mode,
             "Date:      %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "VerseBind: %s" % core.VERSION,
             "Bazzite:   %s%s" % (bazzite_version(probe), version_note),
             "", summary_line(results), ""]
    lines += result_lines(results)
    fails = [(c, d) for c, s, d in results if s == FAIL]
    if fails:
        lines += ["", "=" * 60, "WHAT TO DO", "=" * 60]
        for i, (c, d) in enumerate(fails, 1):
            lines += [""] + explain(c, d, i, len(fails))
    if extra:
        lines += ["", "=" * 60, "GUIDED TEST (--full)", "=" * 60] + extra
    lines += ["", "If you need help, include this whole report (project page: https://github.com/Used2BCoder/VerseBind)."]
    return "\n".join(lines) + "\n"


def save_report(text):
    try:
        os.makedirs(REPORTS, exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as f:
            f.write(text)
        stamp = time.strftime("%Y-%m-%d_%H%M%S")
        with open(os.path.join(REPORTS, "check-%s.txt" % stamp), "w", encoding="utf-8") as f:
            f.write(text)
        old = sorted(glob.glob(os.path.join(REPORTS, "check-*.txt")))
        for p in old[:-KEEP_REPORTS]:
            os.remove(p)
        return REPORT
    except OSError:
        return None


def append_log(line):
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
    except OSError:
        pass


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(d):
    try:
        os.makedirs(STATE, exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    except OSError:
        pass


def version_change(probe, state):
    now = bazzite_version(probe)
    before = state.get("bazzite")
    note = ""
    if before and before != now:
        note = "  (updated since the last check; it was %s)" % before
    return now, before, note


def finish(results, mode, probe, extra=None):
    st = load_state()
    now, before, note = version_change(probe, st)
    text = report_text(results, mode, probe, extra, note)
    path = save_report(text)
    msg = summary_line(results)
    fails = [c.title for c, s, _d in results if s == FAIL]
    if before and before != now:
        msg += " (Bazzite updated: %s -> %s)" % (before, now)
    append_log(msg + ((": FAIL " + "; FAIL ".join(fails)) if fails else ""))
    st.update({"bazzite": now, "last_check": time.strftime("%Y-%m-%d %H:%M:%S"), "last_mode": mode,
               "last_fails": fails})
    save_state(st)
    return text, path


# --------------------------------------------------------------------------
# Output helpers
# --------------------------------------------------------------------------

def say(s=""):
    print(s, flush=True)


def print_results(results):
    say("")
    say("VerseBind setup check   %s   (VerseBind %s)" % (time.strftime("%Y-%m-%d %H:%M"), core.VERSION))
    say("")
    for line in result_lines(results):
        say(line)
    say("")
    say(summary_line(results))


def ask_yes(question, default=False):
    if not sys.stdin.isatty():
        return default
    try:
        a = input("%s [%s] " % (question, "Y/n" if default else "y/N")).strip().lower()
    except EOFError:
        return default
    return default if not a else a.startswith("y")


# --------------------------------------------------------------------------
# Fixes (--fix): explain, offer the safe known fix, ask first
# --------------------------------------------------------------------------

def gui_auth(cmd):
    """1.5.0 (double-click installer): started from the installer's window, a step that needs the password asks
    in KDE's own password box (pkexec) instead of sudo's question in the terminal."""
    if not os.environ.get("VERSEBIND_GUI_AUTH") or not shutil.which("pkexec"):
        return cmd
    if cmd and cmd[0] == "sudo":
        return ["pkexec"] + cmd[1:]
    if len(cmd) == 3 and cmd[:2] == ["sh", "-c"]:
        return ["sh", "-c", cmd[2].replace("sudo ", "pkexec ")]
    return cmd


def do_fix(c, probe):
    f = c.fix
    if f.get("needs_file") and not probe.exists(f["needs_file"]):
        say("  I can't do this one: %s isn't there. Do the steps above by hand." % f["needs_file"])
        return False
    ok = True
    if f.get("write"):
        path, text = f["write"]
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            say("  wrote %s" % path)
        except OSError as e:
            say("  couldn't write %s: %s" % (path, e))
            ok = False
    if f.get("engine_cmd"):
        r = probe.engine_command(f["engine_cmd"])
        say("  engine says: %s" % (r or "no answer"))
        ok = ok and bool(r) and r.startswith("ok")
    for cmd in f.get("cmds", []):
        cmd = gui_auth(cmd)
        say("  $ " + " ".join(cmd))
        try:
            rc = subprocess.call(cmd)       # in this terminal, so sudo can ask for the password
        except OSError as e:
            say("  couldn't run it: %s" % e)
            rc = 1
        if rc != 0:
            say("  That didn't work (exit code %d). Nothing else was changed for this one." % rc)
            ok = False
            break
    return ok


def cmd_fix(probe):
    say("Checking the VerseBind setup (this takes a few seconds)...")
    results = run_checks(probe)
    print_results(results)
    fails = [(c, d) for c, s, d in results if s == FAIL]
    if not fails:
        say("\nEverything passes. Nothing to fix.")
        finish(results, "fix", probe)
        return 0
    say("\n%d thing%s to fix. I'll go through them one at a time." % (len(fails), "" if len(fails) == 1 else "s"))
    did, reboot = 0, False
    for i, (c, d) in enumerate(fails, 1):
        say("")
        for line in explain(c, d, i, len(fails)):
            say(line)
        if c.fix:
            say("")
            say("I can do this for you. It will: %s" % c.fix["does"])
            say("Restart needed afterwards: %s" % ("yes" if c.fix.get("reboot") else "no"))
            if ask_yes("Do it now?"):
                if do_fix(c, probe):
                    did += 1
                    reboot = reboot or bool(c.fix.get("reboot"))
                    say("  Done.")
            else:
                say("  Skipped. You can do the steps above by hand.")
        else:
            say("\nThis one needs doing by hand (steps above).")
        if i < len(fails):
            if sys.stdin.isatty():
                try:
                    input("\nPress Enter for the next one...")
                except EOFError:
                    pass
    say("")
    if did and not reboot:
        say("Checking again...")
        results = run_checks(probe)
        print_results(results)
    text, path = finish(results, "fix", probe)
    if path:
        say("\nReport saved: %s" % path)
    if reboot:
        say("\nA restart is needed for the changes to take effect. VerseBind checks again after it.")
        if ask_yes("Restart the PC now?"):
            subprocess.call(["systemctl", "reboot"])
    return 0 if not any(s == FAIL for _c, s, _d in results) else 1


# --------------------------------------------------------------------------
# Login mode (R55): wait for things to come up, check, stay quiet or notify
# --------------------------------------------------------------------------

MOUSE_SETTLING = ("starting", None)


def mouse_settled(status):
    """1.3.0: the engine has finished its first USB talk with the Naga (or there is no Naga). On Nov 26 the
    login check ran one second before "Mouse (USB): connected" and reported the mouse as a setup problem."""
    if not status or not status.get("naga"):
        return True
    m = status.get("mouse") or {}
    if m.get("state") in MOUSE_SETTLING:
        return False
    if m.get("state") == "connected":
        if m.get("active") is None:
            return False
        if (status.get("settings") or {}).get("mouse_integrity_check", True) and \
                (m.get("integrity") or {}).get("state") in (None, "not checked"):
            return False
    return True


def wait_ready(probe, seconds=75, mouse_seconds=20, sleep=time.sleep):
    """At login ckb-next and the engine take a little while to start; don't flag them too early. 1.3.0: then
    wait (up to mouse_seconds more) for the engine to finish talking to the mouse; normally about a second."""
    t0 = time.time()
    status = None
    while time.time() - t0 < seconds:
        status = probe.engine_status(timeout=1.0)
        rc, _ = probe.run(["pgrep", "-x", "ckb-next"])
        if status and rc == 0 and status.get("kwin_script"):
            break
        sleep(3)
    t1 = time.time()
    while status and not mouse_settled(status) and time.time() - t1 < mouse_seconds:
        sleep(1)
        status = probe.engine_status(timeout=1.0) or status
    return status


def failure_text(results):
    """1.3.0 (Nov 26): say what is wrong, not the check's title (which reads like good news:
    "Naga is on its VerseBind profile")."""
    fails = [(c, d) for c, s, d in results if s == FAIL]
    title = "VerseBind: %s" % ("1 setup problem" if len(fails) == 1 else "%d setup problems" % len(fails))
    c, d = fails[0]
    first = "%s: %s" % (c.problem_name, d) if d else c.problem_name
    first += "" if len(fails) == 1 else " (and %d more)" % (len(fails) - 1)
    body = ("%s. Click \"Show me how to fix it\" for the steps. (Or in Konsole: versebind check --fix)" % first)
    return title, body


FIX_ACTIONS = ["fix", "Show me how to fix it", "default", "Show me how to fix it"]


def notify_and_wait(title, body, hours=12):
    """Send the notification from this program and stay connected until it is clicked or closed.
    KDE takes a notification's buttons away once the program that sent it has gone, and 0.12.0 sent it
    with a gdbus command that ended at once, so the button never showed (Nov 22, check C-5).
    Returns True (clicked), False (closed or timed out), or None (couldn't send this way)."""
    try:
        import dbus
        from dbus.mainloop.glib import DBusGMainLoop
        from gi.repository import GLib
        # its own private connection, tied to a main loop: the shared one was already opened without one when
        # the checker asked the engine for its status, and can't listen for the click (0.12.2, Nov 22, C-5)
        bus = dbus.SessionBus(private=True, mainloop=DBusGMainLoop())
        iface = dbus.Interface(bus.get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications"),
                               "org.freedesktop.Notifications")
    except Exception:
        return None
    loop = GLib.MainLoop()
    state = {"id": None, "clicked": False}

    def on_action(nid, key):
        if state["id"] is not None and int(nid) == state["id"] and str(key) in ("fix", "default"):
            state["clicked"] = True
            loop.quit()

    def on_closed(nid, _reason):
        if state["id"] is not None and int(nid) == state["id"]:
            loop.quit()

    try:
        bus.add_signal_receiver(on_action, "ActionInvoked", "org.freedesktop.Notifications")
        bus.add_signal_receiver(on_closed, "NotificationClosed", "org.freedesktop.Notifications")
    except Exception:
        return None
    hints = dbus.Dictionary({"urgency": dbus.Byte(2), "desktop-entry": dbus.String("versebind")}, signature="sv")
    try:
        state["id"] = int(iface.Notify("VerseBind", dbus.UInt32(0), "versebind", title, body,
                                       dbus.Array(FIX_ACTIONS, signature="s"), hints, dbus.Int32(0)))
    except Exception:
        return None
    GLib.timeout_add_seconds(int(hours * 3600), loop.quit)
    loop.run()
    return state["clicked"]


def notify_failure(probe, results):
    """The older way (gdbus), kept as a fallback if the one above can't send."""
    title, body = failure_text(results)
    cmd = ["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
           "--object-path", "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify",
           "VerseBind", "0", "versebind", title, body,
           "['fix', 'Show me how to fix it', 'default', 'Show me how to fix it']",
           "{'urgency': <byte 2>, 'desktop-entry': <'versebind'>}", "0"]
    rc, out = probe.run(cmd)
    m = re.search(r"uint32 (\d+)", out or "")
    if rc != 0 or not m:
        probe.run(["notify-send", "-u", "critical", "-a", "VerseBind", title, body])
        return None
    return int(m.group(1))


def desktop_env():
    """The environment for a window opened from the login check. A service may lack the desktop's display
    settings; systemd's own copy of the session's environment has them."""
    env = dict(os.environ)
    if not (env.get("WAYLAND_DISPLAY") or env.get("DISPLAY")):
        try:
            out = subprocess.run(["systemctl", "--user", "show-environment"], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, timeout=5).stdout
            for line in out.splitlines():
                k, _, v = line.partition("=")
                if k in ("WAYLAND_DISPLAY", "DISPLAY", "XDG_RUNTIME_DIR", "XAUTHORITY", "XDG_SESSION_TYPE") and v:
                    env.setdefault(k, v)
        except (OSError, subprocess.SubprocessError):
            pass
    return env


def open_fixer():
    """Open Konsole with the fixer. It is started in a scope of its own (systemd-run --scope): when the login
    check (a service) ends, systemd closes everything the service started, which closed Konsole the moment it
    opened (0.12.3, Nov 22, C-5). Returns the process to wait for if it couldn't be started that way."""
    fixer = [PY, os.path.abspath(__file__), "--fix", "--wait"]
    term_cmds = [["konsole", "-e"], ["ptyxis", "--"], ["kitty"], ["xterm", "-e"]]
    env = desktop_env()
    for t in term_cmds:
        if not shutil.which(t[0]):
            continue
        cmd = t + fixer
        scoped = bool(shutil.which("systemd-run"))
        if scoped:
            cmd = ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--unit",
                   "versebind-fixer-%d" % int(time.time())] + cmd
        try:
            p = subprocess.Popen(cmd, start_new_session=True, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            append_log("Setup check: couldn't open %s for the fix (%s)" % (t[0], e))
            continue
        append_log("Setup check: \"Show me how to fix it\" clicked; opened %s with the fixer%s"
                   % (t[0], " (own scope)" if scoped else ""))
        return p
    append_log("Setup check: \"Show me how to fix it\" clicked, but no terminal program was found")
    return None


def wait_for_click(nid, hours=12):
    """Watch the notification until it's clicked or closed."""
    try:
        mon = subprocess.Popen(["gdbus", "monitor", "--session", "--dest", "org.freedesktop.Notifications",
                                "--object-path", "/org/freedesktop/Notifications"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    except OSError:
        return
    end = time.time() + hours * 3600
    try:
        while time.time() < end:
            r, _w, _x = select.select([mon.stdout], [], [], 60)
            if not r:
                continue
            line = mon.stdout.readline()
            if not line:
                break
            if "ActionInvoked" in line and "uint32 %d," % nid in line:
                p = open_fixer()
                if p is not None:
                    try:
                        p.wait(timeout=12 * 3600)
                    except subprocess.TimeoutExpired:
                        pass
                break
            if "NotificationClosed" in line and "uint32 %d," % nid in line:
                break
    finally:
        mon.terminate()


RETRY_S = 15


def cmd_login(probe, sleep=time.sleep):
    status = wait_ready(probe, sleep=sleep)
    results = run_checks(probe, status=status, status_read=True)
    if any(s == FAIL and c.needs_engine for c, s, _d in results):
        # 1.3.0: anything that depends on the engine gets one more try before a notice goes out
        sleep(RETRY_S)
        results = run_checks(probe)
    finish(results, "login", probe)
    if any(s == FAIL for _c, s, _d in results):
        clicked = notify_and_wait(*failure_text(results))
        if clicked:
            p = open_fixer()
            if p is not None:
                try:
                    p.wait(timeout=12 * 3600)       # stay until the fixer window is closed, so nothing closes it
                except subprocess.TimeoutExpired:
                    pass
        elif clicked is None:
            nid = notify_failure(probe, results)
            if nid is not None:
                wait_for_click(nid)
        return 1
    return 0


# --------------------------------------------------------------------------
# Full check (--full): press keys and buttons, the engine reports what arrived
# --------------------------------------------------------------------------

K100_DESKTOP = [
    # (key, what it should send or None for nothing, note for you)
    ("G1", "Ctrl+Shift+M", ""),
    ("NumLk", "Num Lock", "press it twice, so Num Lock ends where it was"),
    ("F10", "F10", ""),
    ("G2", None, ""),
    ("G3", None, ""),
    ("G4", None, ""),
    ("G5", None, ""),
    ("G6", "Meta+Alt+A", "it switches activity: press it again to come back here"),
]
K100_SC = [
    ("NumLk", "F15", ""),
    ("G3", "F13", ""),
    ("G4", "F14", ""),
    ("G1", "Ctrl+Shift+M", ""),
    ("F10", "Right Alt+N", ""),
    ("G2", None, "F16 is fine too, once you give G2 a job"),
    ("G5", None, "F17 is fine too, once you give G5 a job"),
    ("Windows", None, "the Windows key should do nothing in this profile"),
    ("G6", "Meta+Alt+A", "it switches activity: press it again to come back here"),
]
LATER_OK = {"G2": "F16", "G5": "F17"}


class Term:
    """Single key presses without echo, and no Ctrl+C signal: the tilt sends Ctrl+C on purpose."""

    def __enter__(self):
        import termios
        self.termios = termios
        self.fd = sys.stdin.fileno()
        self.old = termios.tcgetattr(self.fd)
        new = termios.tcgetattr(self.fd)
        new[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
        new[6][termios.VMIN] = 0
        new[6][termios.VTIME] = 0
        termios.tcsetattr(self.fd, termios.TCSADRAIN, new)
        return self

    def __exit__(self, *a):
        self.termios.tcsetattr(self.fd, self.termios.TCSADRAIN, self.old)

    def flush(self):
        self.termios.tcflush(self.fd, self.termios.TCIFLUSH)

    def key(self, timeout):
        r, _w, _x = select.select([sys.stdin], [], [], timeout)
        if not r:
            return ""
        try:
            return os.read(self.fd, 64).decode(errors="replace")
        except OSError:
            return ""


class Engine:
    """Keeps the engine's test mode open (the Test screen's heartbeat) and reads its key reports."""

    def __init__(self, probe):
        self.p = probe
        self.seq = 0
        self.alive = True
        self.thread = threading.Thread(target=self._beat, daemon=True)

    def start(self):
        if not self.p.engine_command("testscreen 6"):
            return False
        self.thread.start()
        self.mark()
        return True

    def _beat(self):
        while self.alive:
            self.p.engine_command("testscreen 6")
            time.sleep(2)

    def stop(self):
        self.alive = False
        self.p.engine_command("test-profile off")
        self.p.engine_command("testscreen 0")

    def status(self):
        return self.p.engine_status(timeout=2.0) or {}

    def mark(self):
        evs = self.status().get("test_events") or []
        self.seq = max([e.get("seq", 0) for e in evs] + [self.seq])

    def new_events(self):
        evs = [e for e in (self.status().get("test_events") or []) if e.get("seq", 0) > self.seq]
        if evs:
            self.seq = max(e["seq"] for e in evs)
        return evs

    def profile_becomes(self, name, seconds=6):
        t0 = time.time()
        while time.time() - t0 < seconds:
            if self.status().get("profile") == name:
                return True
            time.sleep(0.3)
        return False


def wait_tile(eng, term, device, tile, seconds=15):
    """The first event for this tile; (event, others, skipped)."""
    others = []
    t0 = time.time()
    while time.time() - t0 < seconds:
        k = term.key(0.2)
        if "\r" in k or "\n" in k:
            return None, others, True
        for e in eng.new_events():
            if e.get("device") == device and e.get("tile") == tile:
                return e, others, False
            others.append(e)
    return None, others, False


def wait_nothing(eng, term, device, tile, seconds=5):
    got = []
    t0 = time.time()
    while time.time() - t0 < seconds:
        remain = int(seconds - (time.time() - t0) + 0.99)
        sys.stdout.write("\r    %d s left... " % remain)
        sys.stdout.flush()
        term.key(0.2)
        got += [e for e in eng.new_events() if e.get("device") == device and e.get("tile") in (tile, None)]
    sys.stdout.write("\r" + " " * 24 + "\r")
    return got


def key_round(eng, term, table, profile, out):
    for key, want, note in table:
        term.flush()
        eng.mark()
        title = "K100 %s in the %s profile" % (key, profile)
        if want is None:
            say("  Press %s once now%s." % (key, (" (%s)" % note) if note else ""))
            got = wait_nothing(eng, term, "K100", key)
            sent = [e.get("sends") for e in got if e.get("tile") == key]
            other = [e for e in got if e.get("tile") is None]
            if not sent and not other:
                out.append((PASS, title, "sends nothing, as it should"))
            elif sent and all(s == LATER_OK.get(key) for s in sent):
                out.append((PASS, title, "sends %s (kept for a later job)" % sent[0]))
            else:
                what = sent[0] if sent else "a key"
                out.append((FAIL, title, "sends %s; it should send nothing (set it to nothing in ckb-next)" % what))
            say("    %s" % out[-1][0])
            continue
        say("  Press %s now%s.  (Enter skips)" % (key, (" (%s)" % note) if note else ""))
        ev, others, skipped = wait_tile(eng, term, "K100", key)
        if skipped:
            out.append((SKIP, title, "skipped"))
        elif ev is None:
            stray = ", ".join(sorted({o.get("tile") or "another key" for o in others if o.get("device") == "K100"}))
            out.append((FAIL, title, "nothing arrived from %s%s" % (key, (" (got: %s)" % stray) if stray else "")))
        elif ev.get("sends") == want:
            out.append((PASS, title, "sends %s" % want))
        else:
            hint = " (Left Alt doesn't reach the game: use Right Alt)" if ev.get("sends") == "Left Alt+N" else ""
            out.append((FAIL, title, "sends %s, should send %s%s" % (ev.get("sends"), want, hint)))
        say("    %s  %s" % (out[-1][0], out[-1][2]))
        time.sleep(0.4)
        if key == "G6":
            wait_enter(term, "  Once you're back in this window, press Enter.")


def wait_enter(term, text, seconds=300):
    term.flush()
    say(text)
    t0 = time.time()
    while time.time() - t0 < seconds:
        k = term.key(0.5)
        if "\r" in k or "\n" in k:
            return True
    return False


def ask_key(term, question):
    term.flush()
    say("  %s  (y / n)" % question)
    while True:
        k = term.key(120).lower()
        if not k:
            return None
        if "y" in k:
            return True
        if "n" in k:
            return False


def cmd_full(probe):
    if not sys.stdin.isatty():
        say("The full check needs you at the keyboard: run it in Konsole (versebind check --full).")
        return 2
    say("Part 1: the quick check")
    results = run_checks(probe)
    print_results(results)
    extra, out = [], []
    st = probe.engine_status()
    if not st:
        say("\nThe guided test needs VerseBind's engine running. Fix that first (versebind check --fix).")
        finish(results, "full", probe, ["Not run: the engine wasn't running."])
        return 1
    eng = Engine(probe)
    if not eng.start():
        say("\nThe engine didn't accept the test mode. Copy this into a help request.")
        return 1
    say("\nPart 2: the guided test. It takes about 5 minutes. Keep this window in front.")
    say("Each step tells you what to press. Nothing you type here is recorded except which test key "
        "arrived.")
    try:
        with Term() as term:
            # ---- K100, Desktop profile ----
            say("\nK100 in the Desktop profile")
            key_round(eng, term, K100_DESKTOP, "Desktop", out)
            # ---- switching and lights ----
            say("\nSwitching the K100 to its Star Citizen profile...")
            probe.engine_command("test-profile on")
            ok = eng.profile_becomes(core.PROFILE_SC)
            out.append((PASS if ok else FAIL, "K100 switches to the Star Citizen profile",
                        "" if ok else "the profile didn't change (check the profile names)"))
            say("    %s" % out[-1][0])
            if ok:
                time.sleep(1.5)
                pipes = ["/tmp/ckbpipe00%d" % i for i in (1, 2, 3)]
                missing = [p for p in pipes if not probe.exists(p)]
                out.append((FAIL if missing else PASS, "Pipe effects on NumLk, G3 and G4",
                            ("missing: %s" % ", ".join(missing)) if missing else "all three present"))
                a = ask_key(term, "Is the keyboard blue, with F10, the apostrophe key, G1 and G2 red?")
                out.append((PASS if a else FAIL if a is False else SKIP, "Star Citizen profile colours",
                            "as set in ckb-next" if a else "look at step 7b of %s" % GUIDE))
                probe.engine_command("flash-lights")
                a = ask_key(term, "Did NumLk, G3 and G4 each flash green, one at a time?")
                out.append((PASS if a else FAIL if a is False else SKIP, "Key lights (NumLk, G3, G4)",
                            "" if a else "check the three Pipe effects in ckb-next (step 7b)"))
                say("\nK100 in the Star Citizen profile")
                key_round(eng, term, K100_SC, "Star Citizen", out)
            probe.engine_command("test-profile off")
            ok = eng.profile_becomes(core.PROFILE_DESKTOP)
            out.append((PASS if ok else FAIL, "K100 switches back to the Desktop profile", ""))
            say("    %s" % out[-1][0])
            if ok:
                a = ask_key(term, "Is the keyboard white again, with G1 red?")
                out.append((PASS if a else FAIL if a is False else SKIP, "Desktop profile colours", ""))
            # ---- Naga ----
            say("\nNaga side keypad: press each button when asked (the numbers are the ones on the buttons).")
            stutters = []
            for n in sorted(core.MOUSE["keypad"]):
                term.flush()
                eng.mark()
                want = core.MOUSE["keypad_labels"][n]
                say("  Press button %d.  (Enter skips)" % n)
                ev, others, skipped = wait_tile(eng, term, "Naga", str(n))
                title = "Naga button %d" % n
                if skipped:
                    out.append((SKIP, title, "skipped"))
                elif ev is None:
                    got = ", ".join(sorted({o.get("tile") or "?" for o in others if o.get("device") == "Naga"}))
                    out.append((FAIL, title, "nothing arrived%s" % ((" (got button %s instead)" % got) if got else "")))
                elif ev.get("sends") == want:
                    out.append((PASS, title, "sends %s" % want))
                else:
                    out.append((FAIL, title, "sends %s, should send %s" % (ev.get("sends"), want)))
                if ev and ev.get("stutter"):
                    stutters.append(n)
                say("    %s" % out[-1][0])
            for side in ("left", "right"):
                term.flush()
                eng.mark()
                want = core.MOUSE["tilt_labels"][side]
                say("  Tilt the wheel %s once.  (Enter skips)" % side)
                ev, others, skipped = wait_tile(eng, term, "Naga", "Tilt " + side)
                title = "Naga tilt %s" % side
                if skipped:
                    out.append((SKIP, title, "skipped"))
                elif ev is None:
                    out.append((FAIL, title, "nothing arrived (is the Naga on its VerseBind profile?)"))
                else:
                    out.append((PASS if ev.get("sends") == want else FAIL, title,
                                "sends %s%s" % (ev.get("sends"), "" if ev.get("sends") == want else
                                                ", should send %s" % want)))
                say("    %s" % out[-1][0])
            warn = eng.status().get("naga_slot_warning")
            out.append((FAIL if warn else PASS, "Naga is on its VerseBind profile (%s)" % colour(Ctx(probe)),
                        warn or ""))
            if stutters:
                out.append((EYE, "Naga switch wear", "a stutter was seen on button %s; replace the switch if it "
                                                     "gets worse" % ", ".join(map(str, stutters))))
            term.flush()
    finally:
        eng.stop()
    say("")
    for state, title, detail in out:
        extra.append("  %-12s  %s%s" % (state, title, ("  [%s]" % detail) if detail else ""))
        say(extra[-1])
    fails = sum(1 for o in out if o[0] == FAIL) + sum(1 for r in results if r[1] == FAIL)
    say("")
    if fails:
        say("%d thing%s failed. Run versebind check --fix for the fixes, or keep the report for a help request."
            % (fails, "" if fails == 1 else "s"))
    else:
        say("Everything passes. VerseBind is ready.")
    _text, path = finish(results, "full", probe, extra)
    if path:
        say("Report saved: %s" % path)
    return 1 if fails else 0


# --------------------------------------------------------------------------

def cmd_quick(probe):
    results = run_checks(probe)
    print_results(results)
    fails = [c for c, s, _d in results if s == FAIL]
    if fails:
        say("\nTo fix: versebind check --fix   (explains each problem and offers the safe fixes)")
    _text, path = finish(results, "quick", probe)
    if path:
        say("Report saved: %s" % path)
    return 1 if fails else 0


def main(argv):
    probe = Probe()
    if "-h" in argv or "--help" in argv:
        say(__doc__)
        return 0
    if "--login" in argv:
        return cmd_login(probe)
    if "--fix" in argv:
        rc = cmd_fix(probe)
        if "--wait" in argv and sys.stdin.isatty():
            try:
                input("\nPress Enter to close this window.")
            except EOFError:
                pass
        return rc
    if "--full" in argv:
        return cmd_full(probe)
    return cmd_quick(probe)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
