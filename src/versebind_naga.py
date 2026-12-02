#!/usr/bin/env python3
"""VerseBind's mouse layer (1.2.0, the Mouse control update).

Talks to the Naga's on-board memory over USB (Linux hidraw), using the proven USB code in
versebind_razer.py (the Razer mouse project's razer_profile.py). Everything here was tested on
the author's Naga Left-Handed Edition on Nov 25, 2026 ("Mouse test session results 2026-11-25") unless marked UNTESTED:

  - active profile get / set (05/84, 05/04); profile list, create (05/02), delete (05/03)
  - name read (05/88, first 75-byte piece) - VerseBind reads names, it NEVER writes them
  - the VerseBind layout on the VerseBind profile (02/0C, checked with 02/8E): thumbs 1-12 send
    F13-F24, tilt left sends HID 0x64 (Linux KEY_102ND), tilt right HID 0x67 (Linux KEY_KPEQUAL)
  - live DPI (04/05 on profile 0) and live lighting (0F/02 static on profile 0): applied at once,
    nothing written to the mouse's memory
  - DPI stages and polling on a stored profile (04/06, 00/0E)

UNTESTED on the Naga (same commands, other values): spectrum / off / breathing on the live profile,
brightness on the live profile (0F/04 profile 0), reading DPI-now of the live profile.

Rules (hand-back R63): back up before any write to the mouse's memory, verify every write by reading
it back, never restore from an incomplete backup, keep backups in VerseBind's data folder.
The mouse is found fresh every time, by USB ID, on any port (never by port or hidraw number).
Nothing here calls sys.exit: problems are MouseError with the tool's exit codes.

Claude's tests: VERSEBIND_FAKE_NAGA=<state.json> uses tests/fake_naga.py instead of a real mouse.
"""

import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import versebind_razer as rp  # noqa: E402

import versebind_core as core  # noqa: E402

# HARDWARE-SPECIFIC: the mouse VerseBind looks for, by USB product ID, taken from MOUSE["usb"] in
# versebind_core.py (the vendor ID, Razer 1532, is RAZER_VID in versebind_razer.py). See CUSTOMIZING.md.
PID = int(core.MOUSE["usb"][1], 16)            # 0x008D: Razer Naga Left-Handed Edition (2020)
BACKUP_DIR = os.path.join(os.path.expanduser("~"), ".local", "share", "versebind", "naga-backups")

EXIT_NOT_FOUND, EXIT_NO_PERMISSION, EXIT_NO_ANSWER = 2, 3, 4
EXIT_OPENRAZER, EXIT_OPENRGB = 5, 6

PROFILE_COLOURS = {1: "white", 2: "red", 3: "green", 4: "blue", 5: "cyan"}     # fixed per number (proven)
COLOUR_HEX = {"white": "#f2f2f2", "red": "#ff5a5f", "green": "#46c35a", "blue": "#4d9bff", "cyan": "#3fd5e0"}

# Lighting zones (OpenRazer; proven on the Naga): name -> zone id, and the backup's setting name
ZONES = {"logo": 0x04, "scroll": 0x01, "side": 0x10}
ZONE_SETTING = {"logo": "light_logo", "scroll": "light_scroll", "side": "light_right_side"}

# HARDWARE-SPECIFIC: the Naga's button ids and the layout VerseBind stores on it (see CUSTOMIZING.md).
# The VerseBind layout (tested Nov 25): mouse button id -> HID keyboard usage, no modifier
THUMB_IDS = {n: 0x3F + n for n in range(1, 13)}                 # thumb n = button 0x40 .. 0x4B
LAYOUT = {0x3F + n: 0x67 + n for n in range(1, 13)}             # thumbs 1-12 -> F13-F24 (HID 0x68-0x73)
LAYOUT[0x34] = 0x64                                             # tilt left  -> Linux KEY_102ND (86)
LAYOUT[0x35] = 0x67                                             # tilt right -> Linux KEY_KPEQUAL (117)
LAYOUT_FLAG = 0x02                                              # what Synapse writes for keys

# Factory contents of a profile (read from a freshly created profile, Nov 25: backup 185629, profile 5)
FACTORY_BUTTONS = {
    0x01: (0x01, 0x01, [0x01, 0, 0, 0, 0]), 0x02: (0x01, 0x01, [0x02, 0, 0, 0, 0]),
    0x03: (0x01, 0x01, [0x03, 0, 0, 0, 0]), 0x09: (0x01, 0x01, [0x09, 0, 0, 0, 0]),
    0x0A: (0x01, 0x01, [0x0A, 0, 0, 0, 0]), 0x0B: (0x06, 0x01, [0x01, 0, 0, 0, 0]),
    0x0C: (0x06, 0x01, [0x02, 0, 0, 0, 0]), 0x0E: (0x07, 0x01, [0x04, 0, 0, 0, 0]),
    0x34: (0x0E, 0x01, [0x0A, 0x00, 0x14, 0, 0]), 0x35: (0x0E, 0x01, [0x09, 0x00, 0x14, 0, 0]),
}
for _n, _u in zip(range(1, 13), (0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2D, 0x2E)):
    FACTORY_BUTTONS[0x3F + _n] = (0x02, 0x01, [0x00, _u, 0, 0, 0])
FACTORY_STAGES = [400, 800, 1600, 3200, 6400]
FACTORY_STAGE = 3
FACTORY_POLLING = 1000

HZ_TO_MS = {125: 8, 250: 4, 500: 2, 1000: 1}
MS_TO_HZ = {v: k for k, v in HZ_TO_MS.items()}


class _NoWait:
    sleep = staticmethod(lambda s: None)

    def __getattr__(self, name):
        return getattr(time, name)


# --------------------------------------------------------------------------
# HARDWARE-SPECIFIC (public build 1.5.2): writing to the mouse's on-board memory
# --------------------------------------------------------------------------
# Every command that changes what is stored on the mouse (its button layout, DPI stages, polling rate,
# creating or deleting profiles, a factory reset) goes through may_write(). It is OFF by default: the
# commands were worked out on ONE mouse, a Razer Naga Left-Handed Edition (USB 1532:008D), and could damage
# a profile slot on any other model. Settings > Mouse (Naga) turns it on, after a warning ("mouse_write_memory"),
# and a second, separate setting allows it on a mouse whose USB ID isn't 1532:008D ("mouse_write_any_model").
# Reading the mouse, switching its active profile, and the live DPI and lighting (nothing stored) are not
# writes and always work.
TESTED_PID = 0x008D                            # the only model the write commands were tested on
EXIT_WRITES_OFF = 7
WRITES = {"enabled": False, "any_model": False}
WRITES_OFF_TEXT = ("writing to the mouse's memory is switched off (Settings \u203a Mouse (Naga) \u203a "
                   "Writing to the mouse's memory)")


def set_write_permission(enabled, any_model=False):
    """The engine calls this before every mouse job, from its settings."""
    WRITES["enabled"] = bool(enabled)
    WRITES["any_model"] = bool(any_model)


def mouse_pid(m):
    try:
        return int((m.info or {}).get("product_id"))
    except (TypeError, ValueError):
        return None


def writes_allowed(m):
    """True when may_write(m) would let a write through."""
    if not WRITES["enabled"]:
        return False
    return mouse_pid(m) == TESTED_PID or WRITES["any_model"]


def may_write(m):
    """Raise MouseError (EXIT_WRITES_OFF) unless writing to this mouse's memory is allowed."""
    if not WRITES["enabled"]:
        raise MouseError(WRITES_OFF_TEXT, EXIT_WRITES_OFF)
    pid = mouse_pid(m)
    if pid != TESTED_PID and not WRITES["any_model"]:
        raise MouseError("this mouse's USB ID is 1532:%04X, not 1532:%04X (the only model VerseBind's write "
                         "commands were tested on), so VerseBind won't write to it (Settings \u203a Mouse (Naga) "
                         "can allow other models, at your own risk)" % (pid or 0, TESTED_PID), EXIT_WRITES_OFF)


class MouseError(Exception):
    def __init__(self, msg, code=EXIT_NO_ANSWER):
        super().__init__(msg)
        self.code = code


# --------------------------------------------------------------------------
# Finding the mouse (hand-back §3): by USB ID, the control interface by asking it
# --------------------------------------------------------------------------

def conflicts():
    """[(exit code, plain text)] for programs that would fight VerseBind over the mouse."""
    out = []
    pids = rp.openrazer_daemon_pids()
    if pids:
        out.append((EXIT_OPENRAZER, "the OpenRazer daemon is running (stop it: %s)" % rp.OPENRAZER_STOP))
    pids = rp.openrgb_pids()
    if pids:
        out.append((EXIT_OPENRGB, "OpenRGB is running (%s)" % rp.OPENRGB_STOP))
    return out


class Mouse:
    """An open connection to the Naga's control interface. Use with `with open_mouse() as m:`."""

    def __init__(self, rm):
        self.rm = rm

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def close(self):
        try:
            self.rm.dev.close()
        except Exception:
            pass

    @property
    def info(self):
        return self.rm.info


def open_mouse(pid=PID, check_conflicts=True):
    """Find the mouse fresh (any port) and open its control interface. Raises MouseError."""
    fake = os.environ.get("VERSEBIND_FAKE_NAGA")
    if fake:
        sys.path.insert(0, os.path.join(HERE, "..", "tests"))
        import fake_naga
        dev = fake_naga.FakeHid(fake)
        rp.time = _NoWait()                       # the pretend mouse needs no pauses
        if not dev.present():
            raise MouseError("No Razer mouse found. Is it plugged in?", EXIT_NOT_FOUND)
        return Mouse(rp.RazerMouse(dev, 0x1F, {"path": "fake", "product_id": pid, "interface_number": 0,
                                                "product_string": "Razer Naga Left Handed Edition (test)"}))
    if check_conflicts:
        c = conflicts()
        if c:
            raise MouseError(c[0][1], c[0][0])
    try:
        cands = [d for d in rp.hidraw_enumerate(rp.RAZER_VID) if d["product_id"] == pid]
    except Exception as e:
        raise MouseError("Couldn't list the USB mice (%s)" % e, EXIT_NOT_FOUND)
    if not cands:
        raise MouseError("No Razer Naga found. Is it plugged in?", EXIT_NOT_FOUND)
    cands.sort(key=lambda i: (i.get("interface_number") is None, i.get("interface_number") or 0))
    denied = []
    for info in cands:
        for tid in rp.TRANSACTION_IDS:
            dev = rp.HidrawDevice()
            try:
                dev.open_path(info["path"])
                rm = rp.RazerMouse(dev, tid, info)
                rm.firmware()
                return Mouse(rm)
            except PermissionError:
                denied.append(info["path"])
                dev.close()
                break
            except (IOError, OSError, ValueError, IndexError):
                dev.close()
    if denied and len(denied) == len(cands):
        raise MouseError("No permission to use the mouse (%s). Run: versebind check --fix" % ", ".join(denied),
                         EXIT_NO_PERMISSION)
    raise MouseError("The Naga was found but didn't answer. Unplug it and plug it back in.", EXIT_NO_ANSWER)


def _cmd(m, cls, cid, size, args=b""):
    try:
        return m.rm.cmd(cls, cid, size, bytes(args))
    except rp.CommandError as e:
        raise MouseError(str(e))
    except OSError as e:
        raise MouseError("the mouse stopped answering (%s)" % (e.strerror or e))


# --------------------------------------------------------------------------
# Reading (no writes)
# --------------------------------------------------------------------------

def info(m):
    """{"firmware", "profiles": [ids], "active", "names": {id: name or None}}."""
    out = {"firmware": None, "profiles": [], "active": None, "names": {}}
    try:
        out["firmware"] = m.rm.firmware()
        out["profiles"] = sorted(m.rm.profile_list())
        out["active"] = m.rm.active_profile()
    except rp.CommandError as e:
        raise MouseError(str(e))
    except OSError as e:
        raise MouseError("the mouse stopped answering (%s)" % (e.strerror or e))
    for p in out["profiles"]:
        out["names"][p] = read_name(m, p)
    return out


def active(m):
    try:
        return m.rm.active_profile()
    except rp.CommandError as e:
        raise MouseError(str(e))
    except OSError as e:
        raise MouseError("the mouse stopped answering (%s)" % (e.strerror or e))


def read_name(m, p):
    """The name Synapse gave profile p (05/88, first piece), or None (factory profiles have none).
    VerseBind never writes names: a name write damaged the record in the Nov 25 test."""
    try:
        a = bytes(m.rm.cmd(0x05, 0x88, 0x50, bytes([p, 0, 0])))
    except (rp.CommandError, OSError):
        return None
    if a[0] != p:
        return None
    name = a[5 + 16:5 + 75].split(b"\x00")[0]
    if not name or name == b"\xff" * len(name):
        return None
    return name.decode("ascii", "replace").strip() or None


def read_buttons(m, profile, layer=0, ids=None):
    """{button id: (category, flag, data5)} from the reliable paged read (02/8E)."""
    recs, _pages, err = m.rm.read_table(profile, layer, list(ids or []))
    if err:
        raise MouseError("couldn't read profile %d's buttons: %s" % (profile, err))
    return recs


def same_function(rec, want):
    """Compare what a button does, not the flag byte (Synapse changes it: Nov 25 lesson)."""
    cat, _flag, data = rec
    wcat, _wflag, wdata = want
    if cat != wcat:
        return False
    n = rp.CATEGORY_DATA_LEN.get(cat)
    if n is None:
        n = 5
    return list(data[:n]) == list(wdata[:n])


def layout_record(button):
    return (0x02, LAYOUT_FLAG, [0x00, LAYOUT[button], 0, 0, 0])


def check_layout(m, profile):
    """Mouse profile integrity check (VerseBind profile only): the buttons whose function differs from
    the VerseBind layout. Compares category and data, never the flag byte or the name record."""
    recs = read_buttons(m, profile, 0, list(LAYOUT))
    return [b for b in sorted(LAYOUT) if not same_function(recs[b], layout_record(b))]


def read_dpi(m, profile):
    d = _cmd(m, 0x04, 0x85, 0x07, [profile])
    return (d[1] << 8) | d[2]


def read_stages(m, profile):
    """(active stage counting from 1, [dpi, ...])."""
    d = _cmd(m, 0x04, 0x86, 0x26, [profile])
    act, count = d[1], min(d[2], 5)
    return act, [(d[4 + 7 * i] << 8) | d[5 + 7 * i] for i in range(count)]


def read_polling(m, profile):
    d = _cmd(m, 0x00, 0x8E, 0x02, [profile])
    return MS_TO_HZ.get(d[1], 0)


def read_light(m, profile, zone):
    """{"effect": "static"|"spectrum"|"off"|"breathing"|..., "colour": "#rrggbb"}."""
    e = _cmd(m, 0x0F, 0x82, 0x0C, [profile, ZONES[zone]])
    eff = rp.LIGHT_EFFECTS.get(e[2], "effect %02x" % e[2])
    col = "#%02x%02x%02x" % (e[6], e[7], e[8]) if e[5] else ""
    return {"effect": eff, "colour": col}


def read_profile_summary(m, profile):
    """For the Test screen's Mouse tab: DPI stages, polling and lighting of a stored profile."""
    out = {}
    try:
        out["stage"], out["stages"] = read_stages(m, profile)
    except MouseError:
        pass
    try:
        out["polling"] = read_polling(m, profile)
    except MouseError:
        pass
    try:
        out["light"] = {z: read_light(m, profile, z) for z in ZONES}
    except MouseError:
        pass
    return out


# --------------------------------------------------------------------------
# Live settings (profile 0: applied at once, nothing saved to the mouse's memory)
# --------------------------------------------------------------------------

def live_dpi(m, dpi):
    dpi = max(100, min(20000, int(dpi)))
    _cmd(m, 0x04, 0x05, 0x07, [0, dpi >> 8, dpi & 0xFF, dpi >> 8, dpi & 0xFF, 0, 0])
    return dpi


def hex_rgb(colour):
    c = str(colour or "#ffffff").lstrip("#")
    try:
        return [int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)]
    except (ValueError, IndexError):
        return [255, 255, 255]


def light_args(zone, effect, colour):
    z = ZONES[zone]
    if effect == "static":
        return 0x09, [0, z, 0x01, 0x00, 0x00, 0x01] + hex_rgb(colour)
    if effect == "breathing":                        # UNTESTED on the Naga: OpenRazer's single-colour breathing
        return 0x09, [0, z, 0x02, 0x01, 0x00, 0x01] + hex_rgb(colour)
    if effect == "spectrum":
        return 0x06, [0, z, 0x03, 0x00, 0x28, 0x00]
    return 0x06, [0, z, 0x00, 0x00, 0x00, 0x00]      # off


def live_light(m, zone, effect, colour=None, bright=None):
    """One zone of the live profile. A breathing effect the mouse refuses falls back to static."""
    size, args = light_args(zone, effect, colour)
    try:
        _cmd(m, 0x0F, 0x02, size, args)
    except MouseError:
        if effect != "breathing":
            raise
        size, args = light_args(zone, "static", colour)
        _cmd(m, 0x0F, 0x02, size, args)
        effect = "static (breathing refused)"
    if bright is not None:
        try:
            _cmd(m, 0x0F, 0x04, 0x03, [0, ZONES[zone], max(0, min(255, int(bright)))])
        except MouseError:
            pass                                       # brightness on the live profile: untested, not vital
    return effect


# --------------------------------------------------------------------------
# Writes to the mouse's memory: backup first, verify after
# --------------------------------------------------------------------------

def backup(m, folder=BACKUP_DIR, reason="before a change"):
    """Save everything stored on the mouse, unless the newest backup in `folder` (plus the changes
    VerseBind logged in it) already explains the mouse's current state. Returns the backup's path.
    An incomplete read stops everything: nothing is written then."""
    os.makedirs(folder, exist_ok=True)
    try:
        out, failures = rp.collect_state(m.rm)
    except (rp.CommandError, OSError) as e:
        raise MouseError("couldn't read the mouse for the backup (%s), so nothing was written" % e)
    if failures:
        raise MouseError("the backup wasn't complete (%s), so nothing was written" % failures[0])
    files = sorted(glob.glob(os.path.join(folder, "naga_backup_*.json")), reverse=True)
    if files:
        try:
            with open(files[0], encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            old = None
        if old and old.get("complete") and old.get("device", {}).get("pid") == out["device"]["pid"]:
            logged = {(c["profile"], c["layer"], c["button"]): c["record"] for c in old.get("changes_after", [])}
            then, now = rp.record_map(old), rp.record_map(out)
            if not [k for k in set(then) | set(now) if then.get(k) != now.get(k) and logged.get(k) != now.get(k)]:
                return files[0]
    out["made_by"] = "VerseBind %s" % reason
    path = os.path.join(folder, time.strftime("naga_backup_%Y%m%d_%H%M%S.json"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return path


def _log(path, profile, part, item, value, description):
    try:
        rp.log_entry(path, str(profile), part, item, value, description)
    except (OSError, ValueError):
        pass


def write_button(m, bk, profile, button, rec, layer=0):
    may_write(m)
    cat, flag, data = rec
    try:
        got = m.rm.write_record(profile, button, layer, cat, flag, data)
    except rp.CommandError as e:
        raise MouseError(str(e))
    _log(bk, profile, "hypershift" if layer else "normal", "0x%02X" % button,
         bytes([got[0], got[1]] + list(got[2])).hex(" "), rp.describe_record(got))
    return got


def apply_layout(m, profile, folder=BACKUP_DIR):
    """Write the VerseBind layout onto `profile` where it differs. Returns the buttons written."""
    if profile not in m.rm.profile_list():
        raise MouseError("the mouse has no profile %d" % profile, 1)
    todo = check_layout(m, profile)
    if not todo:
        return []
    may_write(m)
    bk = backup(m, folder, "before writing its layout")
    for b in todo:
        write_button(m, bk, profile, b, layout_record(b))
    left = check_layout(m, profile)
    if left:
        raise MouseError("the layout didn't stick on %d button(s)" % len(left))
    return todo


def stage_raw(profile, stages, act):
    raw = [profile, act, len(stages)]
    for i, d in enumerate(stages):
        raw += [i + 1, d >> 8, d & 0xFF, d >> 8, d & 0xFF, 0, 0]
    return bytes(raw + [0] * (0x26 - len(raw)))


def set_stages(m, profile, stages, act, folder=BACKUP_DIR):
    """DPI stages and the active stage on a stored profile, only when they differ (a write to the
    mouse's memory). Returns True if something was written."""
    stages = [max(100, min(20000, int(d))) for d in stages][:5] or list(FACTORY_STAGES)
    act = max(1, min(len(stages), int(act)))
    now_act, now = read_stages(m, profile)
    if now == stages and now_act == act:
        return False
    may_write(m)
    bk = backup(m, folder, "before changing DPI stages")
    want = stage_raw(profile, stages, act)
    try:
        _cmd(m, 0x04, 0x06, 0x26, want)
    except MouseError:
        raise
    time.sleep(0.05)
    got_act, got = read_stages(m, profile)
    if got != stages:
        raise MouseError("DPI stages read back as %s, not %s" % (got, stages))
    _log(bk, profile, "settings", "dpi_stages", rp.norm_setting("dpi_stages", want), "dpi_stages " + want.hex(" "))
    return True


def set_polling(m, profile, hz, folder=BACKUP_DIR):
    hz = int(hz) if int(hz) in HZ_TO_MS else 1000
    if read_polling(m, profile) == hz:
        return False
    may_write(m)
    bk = backup(m, folder, "before changing the polling rate")
    raw = bytes([profile, HZ_TO_MS[hz]])
    try:
        m.rm.write_setting(profile, "polling", raw)
    except rp.CommandError as e:
        raise MouseError(str(e))
    _log(bk, profile, "settings", "polling", rp.norm_setting("polling", raw), "polling " + raw.hex(" "))
    return True


def set_active(m, n):
    try:
        return m.rm.set_profile(n)
    except rp.CommandError as e:
        raise MouseError(str(e))


def delete_profile(m, p, keep, folder=BACKUP_DIR):
    """Delete stored profile p (never the VerseBind profile `keep`)."""
    if p == keep:
        raise MouseError("VerseBind never deletes its own profile", 1)
    ids = m.rm.profile_list()
    if p not in ids:
        return False
    if len(ids) <= 1:
        raise MouseError("the last profile can't be deleted", 1)
    may_write(m)
    if m.rm.active_profile() == p:
        set_active(m, keep)
    backup(m, folder, "before deleting a profile")
    _cmd(m, 0x05, 0x03, 0x01, [p])
    time.sleep(0.3)
    if p in m.rm.profile_list():
        raise MouseError("the mouse said OK but profile %d is still there" % p)
    return True


def create_profile(m, folder=BACKUP_DIR):
    """A new profile with factory settings in the first free place (05/02). Returns its number or None."""
    ids = m.rm.profile_list()
    free = [p for p in range(1, 6) if p not in ids]
    if not free:
        return None
    may_write(m)
    backup(m, folder, "before adding a profile")
    _cmd(m, 0x05, 0x02, 0x01, [free[0]])
    time.sleep(0.1)
    if free[0] not in m.rm.profile_list():
        raise MouseError("the mouse said OK but the new profile isn't listed")
    return free[0]


def factory_reset(m, keep, folder=BACKUP_DIR):
    """Reset to factory, VerseBind's way: every profile but `keep` deleted; `keep` gets factory buttons,
    DPI stages, polling and spectrum lighting, then the VerseBind layout. Returns a list of what was done."""
    done = []
    ids = m.rm.profile_list()
    if keep not in ids:
        raise MouseError("the mouse has no profile %d" % keep, 1)
    may_write(m)
    if m.rm.active_profile() != keep:
        set_active(m, keep)
    bk = backup(m, folder, "before a factory reset")
    for p in sorted(ids):
        if p != keep:
            _cmd(m, 0x05, 0x03, 0x01, [p])
            time.sleep(0.3)
            done.append("deleted profile %d" % p)
    recs = read_buttons(m, keep, 0, list(FACTORY_BUTTONS))
    n = 0
    for b, rec in sorted(FACTORY_BUTTONS.items()):
        want = layout_record(b) if b in LAYOUT else rec
        if not same_function(recs[b], want):
            write_button(m, bk, keep, b, want)
            n += 1
    done.append("%d button(s) set" % n)
    if set_stages(m, keep, FACTORY_STAGES, FACTORY_STAGE, folder):
        done.append("DPI stages 400/800/1600/3200/6400")
    if set_polling(m, keep, FACTORY_POLLING, folder):
        done.append("polling 1000 Hz")
    for z in ZONES:
        raw = bytes([keep, ZONES[z], 0x03, 0x00, 0x28, 0x00]) + bytes(4)
        try:
            m.rm.write_setting(keep, ZONE_SETTING[z], raw)
        except rp.CommandError:
            pass
    done.append("spectrum lighting")
    return done


# --------------------------------------------------------------------------
# Command line (used by the emergency stop script, and for checks by hand)
# --------------------------------------------------------------------------

def main(argv):
    """versebind_naga.py estop-light | info | layout-check [profile]"""
    cmd = argv[0] if argv else ""
    try:
        with open_mouse() as m:
            if cmd == "estop-light":
                try:
                    with open(os.path.join(os.path.expanduser("~"), ".config", "versebind", "settings.json"),
                              encoding="utf-8") as f:
                        if json.load(f).get("mouse_light_by_state") is False:
                            return 0
                except (OSError, ValueError, AttributeError):
                    pass
                # Emergency stop: every zone pulses red (live profile, nothing saved; breathing UNTESTED,
                # falls back to static red). Restarting VerseBind puts the app's lighting back.
                for z in ZONES:
                    live_light(m, z, "breathing", "#ff0000", 255)
                return 0
            if cmd == "info":
                print(json.dumps(info(m), indent=1))
                return 0
            if cmd == "layout-check":
                p = int(argv[1]) if len(argv) > 1 else 2
                bad = check_layout(m, p)
                print("VerseBind layout on profile %d: %s" % (p, "OK" if not bad else
                      "differs on " + ", ".join(rp.button_name(b) for b in bad)))
                return 0 if not bad else 7
    except MouseError as e:
        print(str(e), file=sys.stderr)
        return e.code
    print(main.__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
