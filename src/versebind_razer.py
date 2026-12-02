#!/usr/bin/env python3
"""
versebind_razer.py (VerseBind 1.2.0) = razer_profile.py from the Razer mouse project, 2026-11-24,
unchanged apart from this line: the proven USB code. VerseBind uses it through versebind_naga.py;
it still works on its own as a command (python3 versebind_razer.py check|info|get|backup ...).

razer_profile.py - read and switch the onboard profile of a Razer mouse,
and read (dump/back up) its button mappings.

Built for the Razer Naga Left-Handed Edition (5 onboard profiles), using the
profile and button commands documented by the rz3 project (Basilisk V3 Pro 35K),
razerqdhid, and freenapse. Works on Windows and Linux.

Setup (Windows):  pip install hidapi.  Close Razer Synapse first (system tray -> Exit);
                  Synapse and this script can't control the mouse at the same time.
Setup (Linux):    nothing to install - uses /dev/hidraw with standard Python only.
                  Run as your normal user (never sudo). Needs a one-time permission
                  rule: 70-razer-naga-hidraw.rules (instructions inside that file).
                  The OpenRazer daemon and the OpenRGB program must not be running -
                  the script checks this itself and tells you how to stop them.
The mouse is found by its USB ID on any port, every time (nothing is remembered).

Exit codes: 0 OK, 1 usage error, 2 mouse not found, 3 no permission to use the mouse,
            4 the mouse didn't answer or didn't confirm a change,
            5 (Linux) the OpenRazer daemon is running, 6 (Linux) OpenRGB is running.

Usage:
  python3 razer_profile.py check           # Linux, read-only: is this computer ready? (mouse
                                           #   found, permission, OpenRazer, OpenRGB, rule)
  python razer_profile.py info             # read-only: find the mouse, show firmware + profiles
  python razer_profile.py get              # read-only: show active profile
  python razer_profile.py set 3            # switch to profile 3 (1=white 2=red 3=green 4=blue 5=cyan)
  python razer_profile.py next             # cycle to the next stored profile (also: set next)
  python razer_profile.py buttons [N]      # read-only: list button IDs and their mappings
                                           #   (profile N, default = active profile)
  python razer_profile.py settings N       # read-only: DPI, DPI stages, polling rate and
                                           #   lighting stored in profile N
  python razer_profile.py backup [FILE]    # read-only: save every stored profile's button
                                           #   tables (normal + Hypershift) to a JSON file
                                           #   (default: naga_backup_<time>.json)
  python razer_profile.py map 3 thumb1 key F
                                           # WRITE: change what a button does on a profile.
                                           #   Actions: key <KEY>, mouse <BUTTON>,
                                           #   repeat <BUTTON> [rate], hypershift, dpi ...,
                                           #   profile ..., turbo <KEY> [ms], media <NAME>, off.
                                           #   Add "hypershift" at the end for that layer.
                                           #   Backs up first, confirms by reading back.
                                           #   ("map" alone = help)
  python razer_profile.py mapkey 3 thumb1 F  # same as: map 3 thumb1 key F
  python razer_profile.py light 3 all static FF0000
                                           # WRITE: lighting of a profile (zones: all, logo,
                                           #   scroll, side; effects: static RRGGBB, spectrum, off)
  python razer_profile.py dpistages 3 500,1000,2000 2
                                           # WRITE: DPI stages of a profile (+ active stage)
  python razer_profile.py polling 3 500   # WRITE: polling rate of a profile (125/250/500/1000 Hz)
  python razer_profile.py brightness 3 all 128
                                           # WRITE: light brightness of a profile (0-255;
                                           #   zones: all, logo, scroll, side)
  python razer_profile.py restore FILE 3   # WRITE: put profile 3 back as it is in a backup
                                           #   (buttons, DPI stages, polling and lighting;
                                           #   the active DPI stage stays where it is)
  python razer_profile.py raw CC II SS [args...]
                                           # read-only debug: send one READ command (hex values,
                                           #   ID must have the 0x80 bit set) and print the reply
"""
import json
import os
import sys
import time

EXIT_USAGE, EXIT_NOT_FOUND, EXIT_NO_PERMISSION, EXIT_NO_CONFIRM = 1, 2, 3, 4
EXIT_OPENRAZER, EXIT_OPENRGB = 5, 6


def fail(code, msg):
    """One short plain-English line on stderr, then exit with a code VerseBind can test."""
    print(msg, file=sys.stderr)
    sys.exit(code)


# Linux: built-in hidraw backend (standard library only). Elsewhere: hidapi.
# RAZER_BACKEND=hidapi forces hidapi on Linux (debugging only).
USE_HIDRAW = sys.platform.startswith("linux") and os.environ.get("RAZER_BACKEND") != "hidapi"
if USE_HIDRAW:
    import fcntl
else:
    try:
        import hid
    except ImportError:
        fail(EXIT_USAGE, "Missing library: run  pip install hidapi")

SYSFS_HIDRAW = "/sys/class/hidraw"
PROC = "/proc"
UDEV_RULE = "/etc/udev/rules.d/70-razer-naga-hidraw.rules"
OPENRAZER_STOP = "systemctl --user stop openrazer-daemon"
OPENRAZER_DISABLE = "systemctl --user disable openrazer-daemon"


def running_pids(is_it):
    """PIDs of running processes (any user) for which is_it(comm, argv) is true.
    Reads /proc only - nothing to install, nothing touched."""
    pids = []
    try:
        entries = os.listdir(PROC)
    except OSError:
        return pids
    for e in entries:
        if not e.isdigit() or int(e) == os.getpid():
            continue
        try:
            with open(os.path.join(PROC, e, "cmdline"), "rb") as fh:
                argv = [a for a in fh.read().split(b"\0") if a]
            with open(os.path.join(PROC, e, "comm"), "rb") as fh:
                comm = fh.read().strip()
        except OSError:
            continue
        if is_it(comm, argv):
            pids.append(int(e))
    return pids


def _is_openrazer(comm, argv):
    # Only the program itself counts: its name (comm, cut to 15 letters by Linux), or
    # "python3 /usr/bin/openrazer-daemon". A terminal merely mentioning the name doesn't.
    names = [os.path.basename(a) for a in argv[:2]]
    return comm.startswith(b"openrazer-daemo") or (names and names[0] == b"openrazer-daemon") \
        or (len(names) == 2 and names[0].startswith(b"python")
            and names[1] == b"openrazer-daemon")


def _is_openrgb(comm, argv):
    # The OpenRGB program itself: installed package, Flatpak (the program inside the
    # sandbox still shows as "openrgb") or AppImage (OpenRGB_*.AppImage). Flatpak's wrapper
    # processes and a terminal mentioning the name don't count.
    first = os.path.basename(argv[0]).lower() if argv else b""
    return comm.lower() == b"openrgb" or first == b"openrgb" \
        or (first.startswith(b"openrgb") and first.endswith(b".appimage"))


def openrazer_daemon_pids():
    """PIDs of running OpenRazer daemons (any user), found by reading /proc."""
    return running_pids(_is_openrazer)


def openrgb_pids():
    """PIDs of running OpenRGB programs (any user), found by reading /proc."""
    return running_pids(_is_openrgb)


def openrazer_installed():
    import shutil
    return shutil.which("openrazer-daemon")


def openrgb_installed():
    """Where OpenRGB is installed (program path or Flatpak), or None."""
    import shutil
    where = shutil.which("openrgb")
    if where:
        return where
    for d in ("/var/lib/flatpak/app/org.openrgb.OpenRGB",
              os.path.expanduser("~/.local/share/flatpak/app/org.openrgb.OpenRGB")):
        if os.path.isdir(d):
            return "Flatpak org.openrgb.OpenRGB"
    return None


def openrgb_autostart():
    """Login-autostart entries that start OpenRGB (files in ~/.config/autostart)."""
    found = []
    folder = os.path.expanduser("~/.config/autostart")
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found
    for n in names:
        if not n.endswith(".desktop"):
            continue
        path = os.path.join(folder, n)
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read().lower()
        except OSError:
            continue
        if "openrgb" in n.lower() or any(ln.startswith("exec=") and "openrgb" in ln
                                         for ln in text.splitlines()):
            if "hidden=true" not in text:
                found.append(path)
    return found


OPENRGB_STOP = "Quit OpenRGB (its window, or its tray icon -> Quit)"
OPENRGB_AUTOSTART = "System Settings -> Autostart -> remove OpenRGB"


def check_openrazer():
    """Stop before touching the mouse if OpenRazer or OpenRGB is running: they talk to
    the same mouse and would fight this script (same reason Synapse must be closed on
    Windows). Bazzite ships OpenRGB's permission rules; that's fine - only the running
    OpenRGB program gets in the way."""
    pids = openrazer_daemon_pids()
    if pids:
        fail(EXIT_OPENRAZER, "The OpenRazer daemon is running (process "
             + ", ".join(map(str, pids)) + ") and would fight this script over the mouse.\n"
             "Stop it with:                        " + OPENRAZER_STOP + "\n"
             "Keep it from starting at login with: " + OPENRAZER_DISABLE + "\n"
             "Then run this command again.")
    pids = openrgb_pids()
    if pids:
        auto = openrgb_autostart()
        fail(EXIT_OPENRGB, "OpenRGB is running (process " + ", ".join(map(str, pids))
             + ") and could fight this script over the mouse.\n"
             + OPENRGB_STOP + ", then run this command again."
             + ("\nIt starts at login (" + ", ".join(auto) + "). To stop that: "
                + OPENRGB_AUTOSTART if auto else ""))


def _hidioc(nr, size):
    """_IOC(_IOC_READ|_IOC_WRITE, 'H', nr, size) - HIDIOCSFEATURE = 0x06, HIDIOCGFEATURE = 0x07."""
    return (3 << 30) | (size << 16) | (ord("H") << 8) | nr


class HidrawDevice:
    """The few hidapi calls this script uses, done with Linux hidraw ioctls."""

    def __init__(self):
        self.fd = None

    def open_path(self, path):
        self.fd = os.open(path, os.O_RDWR)      # PermissionError if the udev rule is missing

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def send_feature_report(self, data):
        buf = bytearray(data)                   # byte 0 = report ID (0x00)
        fcntl.ioctl(self.fd, _hidioc(0x06, len(buf)), buf, True)
        return len(buf)

    def get_feature_report(self, report_id, length):
        buf = bytearray(length)
        buf[0] = report_id
        n = fcntl.ioctl(self.fd, _hidioc(0x07, length), buf, True)
        return list(buf[:n]) if 0 < n <= length else list(buf)


def hidraw_enumerate(vendor_id):
    """Every hidraw node whose USB vendor ID matches, read from sysfs (no permission needed)."""
    out = []
    try:
        names = sorted(os.listdir(SYSFS_HIDRAW))
    except OSError:
        return out
    for name in names:
        devdir = os.path.join(SYSFS_HIDRAW, name, "device")
        try:
            with open(os.path.join(devdir, "uevent"), encoding="utf-8") as fh:
                ue = dict(line.rstrip("\n").split("=", 1) for line in fh if "=" in line)
            bus, vid, pid = (int(x, 16) for x in ue["HID_ID"].split(":"))
        except (OSError, KeyError, ValueError):
            continue
        if bus != 0x03 or vid != vendor_id:     # USB only
            continue
        iface = None
        try:                                    # parent of the HID device = USB interface
            usb_if = os.path.dirname(os.path.realpath(devdir))
            with open(os.path.join(usb_if, "bInterfaceNumber"), encoding="utf-8") as fh:
                iface = int(fh.read().strip(), 16)
        except (OSError, ValueError):
            pass
        out.append({"path": "/dev/" + name, "vendor_id": vid, "product_id": pid,
                    "product_string": ue.get("HID_NAME", ""), "interface_number": iface})
    return out

RAZER_VID = 0x1532
TRANSACTION_IDS = (0x1F, 0x3F, 0xFF)   # newer -> older mice; auto-detected
PROFILE_COLORS = {0: "direct (not saved)", 1: "white", 2: "red", 3: "green", 4: "blue", 5: "cyan"}
STATUS = {0x00: "new", 0x01: "busy", 0x02: "ok", 0x03: "fail", 0x04: "timeout", 0x05: "unsupported"}

# Button IDs: Basilisk V3 (rz3) + Naga Left-Handed (read 2026-11-23: thumb grid
# 1..12 = 0x40..0x4B, DPI buttons 0x0B/0x0C, bottom profile button 0x0E).
BUTTON_NAMES = {
    0x01: "left click", 0x02: "right click", 0x03: "wheel click",
    0x04: "side 4 (back)", 0x05: "side 5 (forward)",
    0x09: "wheel up", 0x0A: "wheel down", 0x34: "tilt left", 0x35: "tilt right",
    0x0B: "DPI button 1", 0x0C: "DPI button 2",
    0x0E: "profile button", 0x0F: "clutch/sniper", 0x60: "top 1", 0x6A: "top 2",
}
MOUSE_BUTTONS = {1: "left", 2: "right", 3: "middle", 4: "back", 5: "forward",
                 9: "wheel up", 0x0A: "wheel down", 0x68: "tilt left", 0x69: "tilt right"}
MODIFIERS = [(0x01, "LCtrl"), (0x02, "LShift"), (0x04, "LAlt"), (0x08, "LWin"),
             (0x10, "RCtrl"), (0x20, "RShift"), (0x40, "RAlt"), (0x80, "RWin")]
PROFILE_SWITCH = {0x01: "next profile", 0x02: "previous profile", 0x03: "jump to profile",
                  0x04: "next profile (wrap)", 0x05: "previous profile (wrap)"}
DPI_SWITCH = {0x01: "next stage", 0x02: "previous stage", 0x03: "jump to stage",
              0x06: "next stage (wrap)", 0x07: "previous stage (wrap)"}
# Consumer-page usages for media keys (USB HID usage tables, page 0x0C).
MEDIA_USAGES = {"volup": 0xE9, "voldown": 0xEA, "mute": 0xE2, "playpause": 0xCD,
                "next": 0xB5, "prev": 0xB6, "stop": 0xB7}
MEDIA_NAMES = {v: k for k, v in MEDIA_USAGES.items()}
CATEGORIES = {0x00: "disabled", 0x01: "mouse", 0x02: "keyboard", 0x03: "macro (repeat)",
              0x04: "macro (while held)", 0x05: "macro (toggle)", 0x06: "DPI switch",
              0x07: "profile switch", 0x09: "system power", 0x0A: "media",
              0x0B: "double-click", 0x0C: "Hypershift", 0x0D: "multi-click",
              0x0E: "multi-click/side scroll", 0x0F: "macro (sequence)", 0x12: "scroll mode"}


def hid_key_name(u):
    if 0x04 <= u <= 0x1D:
        return chr(ord("A") + u - 0x04)
    if 0x1E <= u <= 0x26:
        return str(u - 0x1D)
    if u == 0x27:
        return "0"
    if 0x3A <= u <= 0x45:
        return f"F{u - 0x39}"
    if 0x68 <= u <= 0x73:
        return f"F{u - 0x5B}"
    if 0x59 <= u <= 0x61:
        return f"Num{u - 0x58}"
    if u == 0x62:
        return "Num0"
    named = {0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space",
             0x2D: "-", 0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\", 0x33: ";", 0x34: "'",
             0x35: "`", 0x36: ",", 0x37: ".", 0x38: "/", 0x39: "CapsLock",
             0x49: "Insert", 0x4A: "Home", 0x4B: "PageUp", 0x4C: "Delete", 0x4D: "End",
             0x4E: "PageDown", 0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up",
             0xE0: "LCtrl", 0xE1: "LShift", 0xE2: "LAlt", 0xE3: "LWin",
             0xE4: "RCtrl", 0xE5: "RShift", 0xE6: "RAlt", 0xE7: "RWin"}
    return named.get(u, f"key 0x{u:02X}")


def describe_function(cat, data):
    """Human-readable description of a function block (category + data bytes)."""
    name = CATEGORIES.get(cat, f"category 0x{cat:02X}")
    if cat == 0x00:
        return "disabled"
    if cat == 0x01 and data:
        return f"mouse: {MOUSE_BUTTONS.get(data[0], hex(data[0]))}"
    if cat == 0x02 and len(data) >= 2:
        mods = [n for bit, n in MODIFIERS if data[0] & bit]
        return "keyboard: " + "+".join(mods + [hid_key_name(data[1])])
    if cat == 0x07 and data:
        s = PROFILE_SWITCH.get(data[0], hex(data[0]))
        if data[0] == 0x03 and len(data) > 1:
            s += f" {data[1]}"
        return f"profile switch: {s}"
    if cat == 0x06 and data:
        s = DPI_SWITCH.get(data[0], hex(data[0]))
        if data[0] == 0x03 and len(data) > 1:
            s += f" {data[1]}"
        return f"DPI switch: {s}"
    if cat == 0x0C:
        return "Hypershift (hold for the Hypershift layer)"
    if cat == 0x0D and len(data) >= 4:
        mods = [n for bit, n in MODIFIERS if data[0] & bit]
        return (f"turbo key: {'+'.join(mods + [hid_key_name(data[1])])} every "
                f"{(data[2] << 8) | data[3]} ms")
    if cat == 0x0A and len(data) >= 2:
        u = (data[0] << 8) | data[1]
        return f"media: {MEDIA_NAMES.get(u, hex(u))}"
    if cat in (0x03, 0x04, 0x05, 0x0F) and len(data) >= 2:
        return f"{name}: macro id {int.from_bytes(bytes(data[:2]), 'big')}"
    return f"{name}: {bytes(data).hex(' ') if data else '(no data)'}"


# Lighting zones to try (OpenRazer: Naga Left-Handed has logo, scroll wheel, right side).
LIGHT_ZONES = {0x01: "scroll", 0x04: "logo", 0x10: "right_side", 0x05: "backlight",
               0x0A: "strip", 0x11: "left_side"}
LIGHT_EFFECTS = {0x00: "off", 0x01: "static", 0x02: "breathing", 0x03: "spectrum",
                 0x04: "wave", 0x05: "reactive", 0x08: "software-driven"}


STORED_SETTINGS = ["dpi_stages", "polling"] + \
    [f"{kind}_{z}" for z in LIGHT_ZONES.values() for kind in ("light", "brightness")]
ZONE_IDS = {v: k for k, v in LIGHT_ZONES.items()}


def setting_read_cmd(profile, name):
    if name == "dpi":
        return 0x04, 0x85, 0x07, [profile]
    if name == "dpi_stages":
        return 0x04, 0x86, 0x26, [profile]
    if name == "polling":
        return 0x00, 0x8E, 0x02, [profile]
    kind, zone = name.split("_", 1)
    if kind == "light":
        return 0x0F, 0x82, 0x0C, [profile, ZONE_IDS[zone]]
    return 0x0F, 0x84, 0x03, [profile, ZONE_IDS[zone]]


def norm_setting(name, raw):
    """The part of a setting's raw bytes that matters for compare/restore.
    Drops the profile byte (the Naga answers lighting reads with 00 there) and, for DPI
    stages, the active-stage byte (it changes whenever the DPI button is pressed)."""
    raw = bytes(raw)
    if name == "dpi_stages":
        count = raw[2]
        return raw[2:3 + 7 * min(count, 5)].hex(" ")
    if name.startswith("light_"):
        n = raw[5]
        return raw[1:min(6 + 3 * n, 12)].hex(" ")
    return raw[1:].hex(" ")


def describe_settings(st, profile=None):
    lines = []
    if profile is not None:
        echo = []
        for name, e in st.items():
            if "raw" in e and not name.startswith(("light_", "brightness_")):
                # (the Naga always answers lighting reads with 00 there - harmless)
                b0 = bytes.fromhex(e["raw"])[0]
                if b0 != profile:
                    echo.append(f"{name}={b0}")
        if echo:
            lines.append(f"  NOTE: the mouse answered for a different profile on: {', '.join(echo)}")

    def raw(name):
        e = st.get(name, {})
        return bytes.fromhex(e["raw"]) if "raw" in e else None

    d = raw("dpi")
    lines.append(f"  DPI now:     {(d[1] << 8) | d[2]} x {(d[3] << 8) | d[4]}   raw {d[:7].hex(' ')}"
                 if d else f"  DPI now:     not read ({st['dpi']['error']})")
    d = raw("dpi_stages")
    if d:
        active, count = d[1], d[2]
        stages = []
        for i in range(min(count, 5)):
            r = d[3 + 7 * i: 10 + 7 * i]
            x, y = (r[1] << 8) | r[2], (r[3] << 8) | r[4]
            stages.append(f"{x}" if x == y else f"{x}x{y}")
        lines.append(f"  DPI stages:  {' / '.join(stages)}  (active stage {active})   raw {d[:10].hex(' ')} ...")
    else:
        lines.append(f"  DPI stages:  not read ({st['dpi_stages']['error']})")
    d = raw("polling")
    if d:
        hz = {1: 1000, 2: 500, 4: 250, 8: 125}.get(d[1])
        lines.append(f"  Polling:     {hz} Hz   raw {d.hex(' ')}" if hz else f"  Polling:     raw {d.hex(' ')}")
    else:
        lines.append(f"  Polling:     not read ({st['polling']['error']})")
    for zname in LIGHT_ZONES.values():
        e, b = raw(f"light_{zname}"), raw(f"brightness_{zname}")
        if e is None and b is None:
            continue
        txt = "?"
        if e:
            eff, mode, speed, n = e[2], e[3], e[4], e[5]
            txt = LIGHT_EFFECTS.get(eff, f"effect 0x{eff:02X}")
            cols = [e[6 + 3 * i: 9 + 3 * i].hex() for i in range(min(n, 1))]
            if cols:
                txt += " #" + " #".join(cols)
            txt += f" (mode {mode}, speed {speed})"
        bri = f", brightness {b[2]}/255" if b else ""
        lines.append(f"  Light {zname + ':':<12} {txt}{bri}   raw {e.hex(' ') if e else '-'}")
    return "\n".join(lines)


def button_name(b):
    if 0x40 <= b <= 0x4B:
        return f"thumb {b - 0x3F}"
    return BUTTON_NAMES.get(b, "?")


# Data length per category, as seen on the Naga Left-Handed (the byte after the
# category is NOT always the length there: keyboard shows 01 or 02, repeat 01 or 03).
# DPI/profile switch (06/07) aren't listed: there the flag is the length (1, or 2 for "jump").
CATEGORY_DATA_LEN = {0x00: 0, 0x01: 1, 0x02: 2, 0x0A: 2, 0x0C: 1, 0x0D: 4, 0x0E: 3}


def describe_record(rec):
    cat, flag, data = rec
    n = CATEGORY_DATA_LEN.get(cat)
    d = data[:n] if n is not None else data[:max(flag, 0)]
    if cat == 0x0E and len(d) == 3:
        rate = (d[1] << 8) | d[2]
        return f"repeat {MOUSE_BUTTONS.get(d[0], hex(d[0]))} (rate {rate}, flag {flag})"
    s = describe_function(cat, d)
    if cat == 0x02 and flag != 2:
        s += f" (flag {flag})"
    return s


def build_report(tid, cmd_class, cmd_id, data_size, args=b""):
    r = bytearray(90)
    r[1] = tid
    r[5] = data_size
    r[6] = cmd_class
    r[7] = cmd_id
    r[8:8 + len(args)] = args
    crc = 0
    for b in r[2:88]:
        crc ^= b
    r[88] = crc
    return r


class CommandError(IOError):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class RazerMouse:
    def __init__(self, dev, tid, info):
        self.dev, self.tid, self.info = dev, tid, info

    def _read_reply(self, cmd_class, cmd_id):
        """Read a reply, skipping stale replies to earlier commands (rz3: the
        mouse can answer one command late)."""
        resp = None
        for _ in range(6):
            raw = bytes(self.dev.get_feature_report(0x00, 91))
            if len(raw) == 91:
                raw = raw[1:]            # drop report-ID byte
            if len(raw) < 90:
                raise CommandError(f"short reply ({len(raw)} bytes)")
            resp = raw
            if resp[6] == cmd_class and resp[7] == cmd_id:
                return resp
            time.sleep(0.03)
        return resp                      # give up matching; let status decide

    def cmd_full(self, cmd_class, cmd_id, data_size, args=b"", retries=5):
        """Send a command and return the whole 90-byte reply."""
        report = build_report(self.tid, cmd_class, cmd_id, data_size, args)
        status = None
        for attempt in range(retries):
            self.dev.send_feature_report(bytes([0x00]) + bytes(report))
            time.sleep(0.06)
            resp = self._read_reply(cmd_class, cmd_id)
            status = resp[0]
            if status == 0x01:           # busy -> retry
                time.sleep(0.1)
                continue
            if status == 0x04 and attempt == 0:   # asleep -> one retry
                time.sleep(0.3)
                continue
            if status != 0x02:
                raise CommandError(f"command {cmd_class:02x}/{cmd_id:02x} -> status "
                                   f"{STATUS.get(status, hex(status))}", status)
            return resp
        raise CommandError(f"command {cmd_class:02x}/{cmd_id:02x}: no OK reply "
                           f"(last status {STATUS.get(status, status)})", status)

    def cmd(self, cmd_class, cmd_id, data_size, args=b"", retries=5):
        resp = self.cmd_full(cmd_class, cmd_id, data_size, args, retries)
        return resp[8:8 + max(data_size, 1)] if data_size else resp[8:88]

    # --- read-only ---
    def firmware(self):
        a = self.cmd(0x00, 0x81, 0x02)
        return f"{a[0]}.{a[1]}"

    def profile_count(self):
        return self.cmd(0x05, 0x80, 0x01)[0]

    def profile_list(self):
        a = self.cmd(0x05, 0x81, 0x50)
        # reply: max slots, then the ids that exist
        return [b for b in a[1:1 + 5] if b]

    def active_profile(self):
        return self.cmd(0x05, 0x84, 0x01)[0]

    def button_ids(self):
        """Ask the mouse for its list of remappable button IDs (02/84).
        Reply: count, then that many IDs. Returns (ids, how) or (None, error)."""
        last = None
        for size in (0x50, 0x00):        # exact size unknown on the Naga; try both
            try:
                a = self.cmd(0x02, 0x84, size) if size else self.cmd_full(0x02, 0x84, 0)[8:88]
                n = a[0]
                ids = list(a[1:1 + n])
                if n and all(ids):
                    return ids, f"02/84 (data size 0x{size:02X})"
            except CommandError as e:
                last = e
        return None, str(last) if last else "02/84 returned an empty list"

    def read_button(self, profile, button, layer=0):
        """Read one button's function with 02/8C. Returns (category, data_bytes, raw10)."""
        a = self.cmd(0x02, 0x8C, 0x0A, bytes([profile, button, layer]))
        # Naga Left-Handed: the echoed layer byte is unreliable, so only profile and
        # button are checked. Use read_table (02/8E) for real reads.
        if a[0] != profile or a[1] != button:
            raise CommandError(f"02/8C echoed {a[:3].hex(' ')}, expected "
                               f"{profile:02x} {button:02x}")
        cat, length = a[3], a[4]
        return cat, list(a[5:5 + min(length, 5)]), bytes(a[:10])

    def scan_button_ids(self, profile):
        """Fallback if 02/84 fails: probe IDs 0x01..0x7F with 02/8C."""
        found = []
        for b in range(0x01, 0x80):
            try:
                self.read_button(profile, b, 0)
                found.append(b)
            except CommandError:
                pass
        return found

    def read_table(self, profile, layer, expected_ids):
        """Read a profile's whole button table with 02/8E (paged, 9 records per page).
        Confirmed on the Naga Left-Handed: page = [profile, layer, offset] + 9 records of
        8 bytes [button, category, flag/size, data x5]. Returns (records, raw_pages, error).
        records: {button_id: (category, flag, data5)}. error is set if the table is
        incomplete -- a partial table must never be used to restore (rz3 warning)."""
        records, pages = {}, []
        for offset in range(0, 64, 9):
            try:
                resp = self.cmd_full(0x02, 0x8E, 0x50, bytes([profile, layer, offset]))
            except CommandError as e:
                return records, pages, str(e)
            body = resp[8:88]
            pages.append(body.hex())
            if body[0] != profile or body[1] != layer or body[2] != offset:
                return records, pages, (f"page header {body[:3].hex(' ')}, expected "
                                        f"{profile:02x} {layer:02x} {offset:02x}")
            got = 0
            for i in range(9):
                rec = body[3 + 8 * i: 11 + 8 * i]
                if rec[0] == 0:
                    break
                records[rec[0]] = (rec[1], rec[2], list(rec[3:8]))
                got += 1
            if got < 9:
                break
        missing = [b for b in expected_ids if b not in records]
        if missing:
            return records, pages, "missing buttons " + " ".join(f"0x{b:02X}" for b in missing)
        return records, pages, None

    def read_setting(self, profile, name):
        """Read one per-profile setting; returns raw bytes (raises CommandError)."""
        cls, cid, size, args = setting_read_cmd(profile, name)
        return self.cmd(cls, cid, size, bytes(args))

    def read_settings(self, profile):
        """Per-profile settings other than buttons (razerqdhid + OpenRazer layouts).
        Every entry is {"raw": hex} or {"error": text}; read-only."""
        out = {}
        for name in ["dpi"] + STORED_SETTINGS:
            try:
                out[name] = {"raw": self.read_setting(profile, name).hex(" ")}
            except CommandError as e:
                out[name] = {"error": str(e)}
        return out

    def write_setting(self, profile, name, raw):
        """Write one stored setting from its raw read-back layout, then verify by reading
        it again. raw[0] (the profile byte) is replaced by `profile`."""
        raw = bytes([profile]) + bytes(raw[1:])
        if name == "dpi_stages":
            self.cmd(0x04, 0x06, 0x26, raw[:0x26])
        elif name == "polling":
            self.cmd(0x00, 0x0E, 0x02, raw[:2])
        elif name.startswith("light_"):
            n = raw[5]
            size = min(6 + 3 * n, 0x0C)
            self.cmd(0x0F, 0x02, size, raw[:size])
        elif name.startswith("brightness_"):
            self.cmd(0x0F, 0x04, 0x03, raw[:3])
        else:
            raise CommandError(f"don't know how to write {name}")
        time.sleep(0.05)
        got = self.read_setting(profile, name)
        if norm_setting(name, got) != norm_setting(name, raw):
            raise CommandError(f"wrote {name} = {raw.hex(' ')}, but it reads back as "
                               f"{got.hex(' ')}")
        return got

    # --- write ---
    def set_profile(self, n):
        self.cmd(0x05, 0x04, 0x01, bytes([n]))
        time.sleep(0.1)
        now = self.active_profile()          # verify by reading back
        if now != n:
            raise CommandError(f"mouse acknowledged, but active profile reads back as {now}")
        return now

    def write_record(self, profile, button, layer, cat, flag, data):
        """Write one button's function with 02/0C, then verify with a 02/8E read.
        Args: [profile, button, layer, category, flag/size, data x5] (rz3 layout).
        A disabled button (category 0) is sent as [profile, button, layer] only (rz3)."""
        if cat == 0x00:
            self.cmd(0x02, 0x0C, 0x03, bytes([profile, button, layer]))
        else:
            data = (list(data) + [0] * 5)[:5]
            self.cmd(0x02, 0x0C, 0x0A, bytes([profile, button, layer, cat, flag] + data))
        time.sleep(0.05)
        recs, _, err = self.read_table(profile, layer, [button])
        if err:
            raise CommandError(f"wrote button 0x{button:02X}, but reading it back failed: {err}")
        got = recs[button]
        want = (cat, flag if cat else got[1], (list(data) + [0] * 5)[:5] if cat else got[2])
        if cat == 0x00:
            ok = got[0] == 0x00
        else:
            ok = got == want
        if not ok:
            raise CommandError(f"wrote button 0x{button:02X} = {bytes([cat, flag] + list(want[2])).hex(' ')}, "
                               f"but it reads back as {bytes([got[0], got[1]] + got[2]).hex(' ')}")
        return got


def find_mouse(verbose=False):
    """Find the mouse on any USB port: list every Razer HID interface by USB ID, then pick
    the one that answers a harmless firmware read. Nothing about the port is stored."""
    candidates = hidraw_enumerate(RAZER_VID) if USE_HIDRAW else hid.enumerate(RAZER_VID)
    if not candidates:
        fail(EXIT_NOT_FOUND, "No Razer mouse found. Is it plugged in?")
    candidates.sort(key=lambda i: (i.get("interface_number") is None, i.get("interface_number") or 0))
    denied = []
    for info in candidates:
        for tid in TRANSACTION_IDS:
            dev = HidrawDevice() if USE_HIDRAW else hid.device()
            try:
                dev.open_path(info["path"])
                m = RazerMouse(dev, tid, info)
                fw = m.firmware()
                if verbose:
                    print(f"Found: {info.get('product_string')}  PID 0x{info['product_id']:04X}  "
                          f"interface {info.get('interface_number')}  transaction ID 0x{tid:02X}  "
                          f"firmware {fw}")
                return m
            except PermissionError:
                denied.append(info["path"])
                break                       # same answer for every transaction ID
            except (IOError, OSError, ValueError, IndexError):
                dev.close()
    if denied and len(denied) == len(candidates):
        fail(EXIT_NO_PERMISSION, "No permission to use the mouse (" + ", ".join(denied) + "). "
             "Install 70-razer-naga-hidraw.rules (see the instructions inside it).")
    if USE_HIDRAW:
        fail(EXIT_NO_CONFIRM, "Found the Razer mouse but it didn't answer. Make sure the "
             "OpenRazer daemon isn't running, then unplug and replug the mouse.")
    fail(EXIT_NO_CONFIRM, "Found Razer devices but none answered. Make sure Synapse is fully "
         "closed (tray icon -> Exit), then try again.")


def get_button_ids(m, profile):
    ids, how = m.button_ids()
    if ids:
        return ids, how
    print(f"  (02/84 button list failed: {how}; scanning IDs 0x01-0x7F instead, ~10 s)")
    return m.scan_button_ids(profile), "scan with 02/8C"


def cmd_buttons(m, profile):
    ids, how = get_button_ids(m, profile)
    tables = {}
    for layer in (0, 1):
        recs, _, err = m.read_table(profile, layer, ids)
        if err:
            print(f"WARNING: layer {'normal' if layer == 0 else 'hypershift'}: {err}")
        tables[layer] = recs
    print(f"Profile {profile} ({PROFILE_COLORS.get(profile, '?')}) - {len(ids)} buttons, "
          f"IDs from {how}, table from 02/8E")
    print(f"{'ID':>4}  {'button':<17} {'normal':<38} hypershift")
    for b in ids:
        cells = []
        for layer in (0, 1):
            r = tables[layer].get(b)
            cells.append(describe_record(r) if r else "<not read>")
        print(f"0x{b:02X}  {button_name(b):<17} {cells[0]:<38} {cells[1]}")


def collect_state(m):
    """Read everything we back up. Returns (state dict, list of failures)."""
    profiles = m.profile_list()
    ids, how = get_button_ids(m, profiles[0] if profiles else 1)
    out = {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "device": {"product": m.info.get("product_string"),
                   "pid": f"0x{m.info['product_id']:04X}",
                   "interface": m.info.get("interface_number"),
                   "transaction_id": f"0x{m.tid:02X}",
                   "firmware": m.firmware()},
        "active_profile": m.active_profile(),
        "stored_profiles": profiles,
        "button_ids": [f"0x{b:02X}" for b in ids],
        "button_ids_source": how,
        "note": ("record = [category, flag/size, data x5] from 02/8E; "
                 "pages = raw 02/8E replies (80 bytes each)"),
        "profiles": {},
    }
    failures = []
    for p in profiles:
        entry = {}
        for layer, lname in ((0, "normal"), (1, "hypershift")):
            recs, pages, err = m.read_table(p, layer, ids)
            if err:
                failures.append(f"profile {p} {lname}: {err}")
            entry[lname] = {
                "buttons": {f"0x{b:02X}": {
                    "record": bytes([c, f] + d).hex(" "),
                    "description": describe_record((c, f, d))}
                    for b, (c, f, d) in sorted(recs.items())},
                "pages": pages,
            }
        settings = {}
        for name in STORED_SETTINGS:
            try:
                settings[name] = m.read_setting(p, name).hex(" ")
            except CommandError:
                pass                    # not supported on this mouse (e.g. lighting zone)
        entry["settings"] = settings
        out["profiles"][str(p)] = entry
    out["complete"] = not failures
    out["failures"] = failures
    return out, failures


def save_state(out, path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)
    failures = out["failures"]
    n_ids = len(out["button_ids"])
    print(f"Saved {len(out['stored_profiles'])} profiles x {n_ids} buttons x 2 layers to {path}")
    if failures:
        print(f"WARNING: backup is INCOMPLETE ({len(failures)} problems) and must not be "
              "used to restore:")
        for line in failures[:5]:
            print("  " + line)
    else:
        print("Backup is complete.")
    return not failures


def cmd_backup(m, path):
    out, _ = collect_state(m)
    return save_state(out, path)


def parse_button(text):
    t = text.lower().replace(" ", "")
    if t.startswith("thumb") and t[5:].isdigit() and 1 <= int(t[5:]) <= 12:
        return 0x3F + int(t[5:])
    try:
        return int(t, 16)
    except ValueError:
        sys.exit(f"Unknown button '{text}'. Use thumb1 .. thumb12, or a hex ID like 0x40.")


KEY_NAMES = {}
for _u in list(range(0x04, 0x74)) + list(range(0xE0, 0xE8)):
    KEY_NAMES.setdefault(hid_key_name(_u).lower(), _u)
MOD_NAMES = {"ctrl": 0x01, "lctrl": 0x01, "shift": 0x02, "lshift": 0x02, "alt": 0x04,
             "lalt": 0x04, "win": 0x08, "lwin": 0x08, "rctrl": 0x10, "rshift": 0x20,
             "ralt": 0x40, "rwin": 0x80}


def parse_key(text):
    """'F', 'f', '5', 'F3', 'Tab', 'Ctrl+C', 'Shift+Alt+X' -> (modifier mask, HID usage)."""
    parts = text.split("+")
    mods = 0
    for p in parts[:-1]:
        if p.lower() not in MOD_NAMES:
            sys.exit(f"Unknown modifier '{p}'. Use Ctrl, Shift, Alt, Win (or RCtrl etc.).")
        mods |= MOD_NAMES[p.lower()]
    key = parts[-1].lower()
    if key not in KEY_NAMES:
        sys.exit(f"Unknown key '{parts[-1]}'. Examples: F, 5, F3, Tab, Space, Enter, -, =.")
    return mods, KEY_NAMES[key]


def record_map(state):
    """{(profile, part, item): value} for a backup or a fresh read. part is "normal" /
    "hypershift" (item = button id) or "settings" (item = setting name)."""
    out = {(p, ln, bid): r["record"]
           for p, e in state.get("profiles", {}).items()
           for ln in ("normal", "hypershift") if ln in e
           for bid, r in e[ln]["buttons"].items()}
    for p, e in state.get("profiles", {}).items():
        for name, raw in e.get("settings", {}).items():
            out[(p, "settings", name)] = norm_setting(name, bytes.fromhex(raw))
    return out


def safety_backup(m):
    """Before any write: make sure the mouse's current settings can be got back.
    Reuses the newest backup in this folder if the only differences between it and the
    mouse are changes this script made and logged in that backup ("changes_after").
    Otherwise (e.g. Synapse changed something) it saves a new backup first."""
    import glob
    out, failures = collect_state(m)
    if failures:
        save_state(out, time.strftime("naga_backup_%Y%m%d_%H%M%S.json"))
        sys.exit("Stopped: the backup wasn't complete, so nothing was written.")
    files = sorted(glob.glob("naga_backup_*.json"), reverse=True)
    if files:
        try:
            with open(files[0], encoding="utf-8") as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            old = None
        if old and old.get("complete") and old.get("device", {}).get("pid") == out["device"]["pid"]:
            logged = {}
            for c in old.get("changes_after", []):
                logged[(c["profile"], c["layer"], c["button"])] = c["record"]
            then, now = record_map(old), record_map(out)
            unexplained = [k for k in set(then) | set(now)
                           if then.get(k) != now.get(k) and logged.get(k) != now.get(k)]
            if not unexplained:
                note = " plus the changes logged in it" if logged else ""
                print(f"Settings are covered by {files[0]}{note} (no new backup needed).")
                return files[0]
    path = time.strftime("naga_backup_%Y%m%d_%H%M%S.json")
    print("Saving a backup of the current settings first...")
    save_state(out, path)
    return path


def log_change(backup_path, profile, layer, button, rec):
    """Append a button change this script made to the backup that covers it."""
    log_entry(backup_path, str(profile), "hypershift" if layer else "normal",
              f"0x{button:02X}", bytes([rec[0], rec[1]] + list(rec[2])).hex(" "),
              describe_record(rec))


def log_setting(backup_path, profile, name, raw):
    log_entry(backup_path, str(profile), "settings", name, norm_setting(name, raw),
              name + " " + bytes(raw).hex(" "))


def log_entry(backup_path, profile, part, item, value, description):
    with open(backup_path, encoding="utf-8") as fh:
        b = json.load(fh)
    b.setdefault("changes_after", []).append({
        "time": time.strftime("%Y-%m-%d %H:%M:%S"), "profile": profile, "layer": part,
        "button": item, "record": value, "description": description})
    with open(backup_path, "w", encoding="utf-8") as fh:
        json.dump(b, fh, indent=2)


MOUSE_ACTIONS = {"left": 0x01, "right": 0x02, "middle": 0x03, "back": 0x04, "forward": 0x05,
                 "wheelup": 0x09, "wheeldown": 0x0A}
MAP_HELP = """Usage: razer_profile.py map <profile 1-5> <button> <action> [hypershift]
  button:  thumb1 .. thumb12, or a hex ID (0x34 tilt left, 0x35 tilt right, 0x0B/0x0C DPI buttons)
  action:  key <KEY>            e.g.  key F   key Tab   key Ctrl+C
           mouse <BUTTON>       left right middle back forward wheelup wheeldown
           repeat <BUTTON> [N]  repeats while held (as Synapse's turbo scroll); N = rate, default 142
           hypershift           hold this button to use the Hypershift layer of all buttons
           dpi next|prev|nextwrap|prevwrap   or   dpi stage <N>
           profile next|prev|nextwrap|prevwrap   or   profile <1-5>
           turbo <KEY> [ms]     repeats a key while held, every ms (default 50)
           media <NAME>         volup voldown mute playpause next prev stop
           off                  the button does nothing
  examples:  map 3 thumb1 mouse right     map 3 thumb2 off     map 3 thumb3 repeat wheeldown
             map 3 thumb12 hypershift     map 3 thumb1 key X hypershift
             map 3 thumb5 dpi next        map 3 thumb6 profile 2     map 3 thumb7 turbo E 100"""
SWITCH_WORDS = {"next": 0x01, "prev": 0x02}


def parse_action(words):
    """Returns (category, flag, data) for a map action, as Synapse stores it on the Naga."""
    if not words:
        sys.exit(MAP_HELP)
    kind = words[0].lower()
    if kind == "off":
        return 0x00, 0x00, []
    if kind == "key" and len(words) >= 2:
        mods, usage = parse_key(words[1])
        return 0x02, 0x02, [mods, usage]
    if kind == "mouse" and len(words) >= 2 and words[1].lower() in MOUSE_ACTIONS:
        return 0x01, 0x01, [MOUSE_ACTIONS[words[1].lower()]]
    if kind == "repeat" and len(words) >= 2 and words[1].lower() in MOUSE_ACTIONS:
        rate = int(words[2]) if len(words) >= 3 and words[2].isdigit() else 142
        if not 1 <= rate <= 0xFFFF:
            sys.exit("Rate must be 1-65535.")
        return 0x0E, 0x03, [MOUSE_ACTIONS[words[1].lower()], rate >> 8, rate & 0xFF]
    if kind == "hypershift" and len(words) == 1:
        return 0x0C, 0x01, [0x01]
    arg = words[1].lower() if len(words) >= 2 else ""
    if kind == "dpi":
        codes = {"next": 0x01, "prev": 0x02, "nextwrap": 0x06, "prevwrap": 0x07}
        if arg in codes:
            return 0x06, 0x01, [codes[arg]]
        if arg == "stage" and len(words) >= 3 and words[2].isdigit() and 1 <= int(words[2]) <= 5:
            return 0x06, 0x02, [0x03, int(words[2])]
    if kind == "profile":
        codes = {"next": 0x01, "prev": 0x02, "nextwrap": 0x04, "prevwrap": 0x05}
        if arg in codes:
            return 0x07, 0x01, [codes[arg]]
        if arg.isdigit() and 1 <= int(arg) <= 5:
            return 0x07, 0x02, [0x03, int(arg)]
    if kind == "turbo" and arg:
        mods, usage = parse_key(words[1])
        ms = int(words[2]) if len(words) >= 3 and words[2].isdigit() else 50
        if not 1 <= ms <= 0xFFFF:
            sys.exit("Interval must be 1-65535 ms.")
        return 0x0D, 0x04, [mods, usage, ms >> 8, ms & 0xFF]
    if kind == "media" and arg in MEDIA_USAGES:
        u = MEDIA_USAGES[arg]
        return 0x0A, 0x02, [u >> 8, u & 0xFF]
    sys.exit(MAP_HELP)


def do_map(m, profile, button, layer, cat, flag, data):
    if profile not in m.profile_list():
        sys.exit(f"Profile {profile} isn't stored on the mouse.")
    ids, _ = m.button_ids()
    if ids and button not in ids:
        sys.exit(f"This mouse has no button 0x{button:02X}.")
    bk = safety_backup(m)
    got = m.write_record(profile, button, layer, cat, flag, data)
    log_change(bk, profile, layer, button, got)
    print(f"Profile {profile}, {button_name(button)} ({'Hypershift' if layer else 'normal'}) "
          f"is now: {describe_record(got)}  (confirmed by reading it back)")


def cmd_map(m, argv):
    if len(argv) < 3 or not argv[0].isdigit():
        sys.exit(MAP_HELP)
    layer = 0
    if len(argv) > 3 and argv[-1].lower() == "hypershift":
        # a trailing "hypershift" means the layer, unless it IS the action
        # ("map 3 thumb12 hypershift" = make thumb 12 the Hypershift button)
        layer, argv = 1, argv[:-1]
    cat, flag, data = parse_action(argv[2:])
    do_map(m, int(argv[0]), parse_button(argv[1]), layer, cat, flag, data)


def cmd_mapkey(m, argv):
    if len(argv) < 3 or not argv[0].isdigit():
        sys.exit("Usage: razer_profile.py mapkey <profile 1-5> <button> <key> [hypershift]")
    cmd_map(m, [argv[0], argv[1], "key"] + argv[2:])


def cmd_restore(m, argv):
    if len(argv) < 2 or not argv[1].isdigit():
        sys.exit("Usage: razer_profile.py restore <backup file> <profile 1-5>")
    path, profile = argv[0], int(argv[1])
    with open(path, encoding="utf-8") as fh:
        b = json.load(fh)
    if not b.get("complete"):
        sys.exit("That backup is marked INCOMPLETE. It must not be used to restore.")
    if b["device"]["pid"] != f"0x{m.info['product_id']:04X}":
        sys.exit(f"That backup is from a different mouse model ({b['device']['pid']}).")
    entry = b["profiles"].get(str(profile))
    if not entry or "normal" not in entry:
        sys.exit(f"Profile {profile} isn't in that backup (or it's an old-format backup).")
    bk = safety_backup(m)
    changed = 0
    for layer, lname in ((0, "normal"), (1, "hypershift")):
        current, _, err = m.read_table(profile, layer, [])
        if err:
            sys.exit(f"Couldn't read profile {profile} {lname}: {err}")
        for bid, rec in entry[lname]["buttons"].items():
            button = int(bid, 16)
            r = list(bytes.fromhex(rec["record"]))
            cat, flag, data = r[0], r[1], r[2:7]
            if current.get(button) == (cat, flag, data):
                continue
            got = m.write_record(profile, button, layer, cat, flag, data)
            log_change(bk, profile, layer, button, got)
            print(f"  restored {lname} {button_name(button)}: {rec['description']}")
            changed += 1
    restored_settings = 0
    for name, raw_hex in entry.get("settings", {}).items():
        want = bytes.fromhex(raw_hex)
        try:
            now = m.read_setting(profile, name)
        except CommandError:
            continue
        # The active DPI stage is left alone, like the active profile: the DPI buttons change
        # it in normal use, and backups ignore it too. Stage values are still restored.
        if norm_setting(name, now) == norm_setting(name, want):
            continue
        got = m.write_setting(profile, name, want)
        log_setting(bk, profile, name, got)
        print(f"  restored setting {name}")
        restored_settings += 1
    print(f"Profile {profile}: {changed} button(s) and {restored_settings} setting(s) restored "
          f"from {path}; everything else already matched.")


LIGHT_HELP = """Usage: razer_profile.py light <profile 1-5> <zone> <effect> [colour]
  zone:    all, logo, scroll, side
  effect:  static RRGGBB   (e.g. static FF0000 = red)   spectrum   off
  example: light 3 all static FF0000"""
DPI_HELP = """Usage: razer_profile.py dpistages <profile 1-5> <dpi,dpi,...> [active stage]
  1 to 5 stages, each 100-20000; active stage counts from 1 (default 1)
  example: dpistages 3 500,1000,2000 2"""


def check_profile(m, profile):
    if profile not in m.profile_list():
        sys.exit(f"Profile {profile} isn't stored on the mouse.")


def cmd_light(m, argv):
    if len(argv) < 3 or not argv[0].isdigit():
        sys.exit(LIGHT_HELP)
    profile, zone, effect = int(argv[0]), argv[1].lower(), argv[2].lower()
    zones = {"logo": ["logo"], "scroll": ["scroll"], "side": ["right_side"],
             "all": ["scroll", "logo", "right_side"]}.get(zone)
    if not zones:
        sys.exit(LIGHT_HELP)
    if effect == "static":
        if len(argv) < 4 or len(argv[3]) != 6:
            sys.exit(LIGHT_HELP)
        try:
            rgb = list(bytes.fromhex(argv[3]))
        except ValueError:
            sys.exit("Colour must be 6 hex digits, e.g. FF0000 (red), 00FF00, 0000FF.")
        body = [0x01, 0x00, 0x00, 0x01] + rgb
    elif effect == "spectrum":
        body = [0x03, 0x00, 0x28, 0x00]
    elif effect == "off":
        body = [0x00, 0x00, 0x00, 0x00]
    else:
        sys.exit(LIGHT_HELP)
    check_profile(m, profile)
    bk = safety_backup(m)
    for z in zones:
        raw = bytes([profile, ZONE_IDS[z]] + body + [0] * (10 - len(body)))
        got = m.write_setting(profile, f"light_{z}", raw)
        log_setting(bk, profile, f"light_{z}", got)
        print(f"Profile {profile}, light {z}: now {effect}"
              f"{' #' + argv[3].upper() if effect == 'static' else ''}  (confirmed by reading it back)")


def cmd_dpistages(m, argv):
    if len(argv) < 2 or not argv[0].isdigit():
        sys.exit(DPI_HELP)
    profile = int(argv[0])
    try:
        dpis = [int(x) for x in argv[1].split(",")]
    except ValueError:
        sys.exit(DPI_HELP)
    active = int(argv[2]) if len(argv) > 2 and argv[2].isdigit() else 1
    if not 1 <= len(dpis) <= 5 or not all(100 <= d <= 20000 for d in dpis) \
            or not 1 <= active <= len(dpis):
        sys.exit(DPI_HELP)
    check_profile(m, profile)
    raw = [profile, active, len(dpis)]
    for i, d in enumerate(dpis):
        raw += [i + 1, d >> 8, d & 0xFF, d >> 8, d & 0xFF, 0, 0]   # stage numbers count from 1
    raw += [0] * (0x26 - len(raw))
    bk = safety_backup(m)
    got = m.write_setting(profile, "dpi_stages", bytes(raw))
    log_setting(bk, profile, "dpi_stages", got)
    print(f"Profile {profile}: DPI stages now {' / '.join(map(str, dpis))}, active stage "
          f"{got[1]}  (confirmed by reading it back)")


POLL_HELP = """Usage: razer_profile.py polling <profile 1-5> <125|250|500|1000>
  example: polling 3 500"""
BRIGHT_HELP = """Usage: razer_profile.py brightness <profile 1-5> <zone> <0-255>
  zone: all, logo, scroll, side      example: brightness 3 all 40"""


def cmd_polling(m, argv):
    hz_to_ms = {125: 8, 250: 4, 500: 2, 1000: 1}
    if len(argv) < 2 or not argv[0].isdigit() or not argv[1].isdigit() \
            or int(argv[1]) not in hz_to_ms:
        sys.exit(POLL_HELP)
    profile, hz = int(argv[0]), int(argv[1])
    check_profile(m, profile)
    bk = safety_backup(m)
    got = m.write_setting(profile, "polling", bytes([profile, hz_to_ms[hz]]))
    log_setting(bk, profile, "polling", got)
    print(f"Profile {profile}: polling rate now {hz} Hz  (confirmed by reading it back)")


def cmd_brightness(m, argv):
    if len(argv) < 3 or not argv[0].isdigit() or not argv[2].isdigit() \
            or not 0 <= int(argv[2]) <= 255:
        sys.exit(BRIGHT_HELP)
    profile, value = int(argv[0]), int(argv[2])
    zones = {"logo": ["logo"], "scroll": ["scroll"], "side": ["right_side"],
             "all": ["scroll", "logo", "right_side"]}.get(argv[1].lower())
    if not zones:
        sys.exit(BRIGHT_HELP)
    check_profile(m, profile)
    bk = safety_backup(m)
    for z in zones:
        got = m.write_setting(profile, f"brightness_{z}", bytes([profile, ZONE_IDS[z], value]))
        log_setting(bk, profile, f"brightness_{z}", got)
        print(f"Profile {profile}, brightness {z}: now {got[2]}/255  (confirmed by reading it back)")


def cmd_settings(m, profile):
    st = m.read_settings(profile)
    print(f"Profile {profile} ({PROFILE_COLORS.get(profile, '?')}) settings (read-only):")
    print(describe_settings(st, profile))


def cmd_raw(m, argv):
    try:
        nums = [int(x, 16) for x in argv]
    except ValueError:
        sys.exit("raw: give hex bytes, e.g.  raw 05 84 01")
    if len(nums) < 3:
        sys.exit("raw: need class, id and data size, e.g.  raw 05 84 01")
    cls, cid, size, args = nums[0], nums[1], nums[2], bytes(nums[3:])
    if not cid & 0x80:
        sys.exit("raw only sends READ commands (command ID with the 0x80 bit set).")
    resp = m.cmd_full(cls, cid, size, args)
    print(f"status {STATUS.get(resp[0], resp[0])}  class {resp[6]:02x} id {resp[7]:02x} "
          f"size {resp[5]:02x}")
    print("args: " + resp[8:8 + max(size, 16)].hex(" "))


def cmd_check():
    """Read-only readiness report for Linux. Talks to nothing; returns an exit code."""
    if not USE_HIDRAW:
        print("'check' is for Linux. On Windows: close Synapse (tray -> Exit) and run 'info'.")
        return 0
    problems = []
    print(f"Python {sys.version.split()[0]}  (standard library only - nothing to install)")
    devs = hidraw_enumerate(RAZER_VID)
    if devs:
        print("Razer mouse:  found")
        for d in devs:
            try:
                with open(os.path.join(SYSFS_HIDRAW, d["path"][5:], "device", "uevent"),
                          encoding="utf-8") as fh:
                    drv = next((ln.strip().split("=", 1)[1] for ln in fh
                                if ln.startswith("DRIVER=")), "?")
            except OSError:
                drv = "?"
            ok = os.access(d["path"], os.R_OK | os.W_OK)
            print(f"  {d['path']}  {d['product_string']}  PID 0x{d['product_id']:04X}  "
                  f"interface {d['interface_number']}  kernel driver {drv}  "
                  f"{'access OK' if ok else 'NO ACCESS'}")
        if not any(os.access(d["path"], os.R_OK | os.W_OK) for d in devs):
            problems.append(("No permission to use the mouse. Install the permission rule "
                             "(instructions inside 70-razer-naga-hidraw.rules)", EXIT_NO_PERMISSION))
    else:
        print("Razer mouse:  NOT found")
        problems.append(("No Razer mouse found. Is it plugged in?", EXIT_NOT_FOUND))
    print(f"Permission rule:  {'installed' if os.path.exists(UDEV_RULE) else 'not installed'}"
          f"  ({UDEV_RULE})")
    pids = openrazer_daemon_pids()
    where = openrazer_installed()
    if pids:
        print(f"OpenRazer daemon:  RUNNING (process {', '.join(map(str, pids))})")
        problems.append(("Stop OpenRazer:  " + OPENRAZER_STOP + "\n    and keep it off at login:  "
                         + OPENRAZER_DISABLE, EXIT_OPENRAZER))
    else:
        print("OpenRazer daemon:  not running" +
              (f"  (installed at {where} - fine as long as it stays stopped)" if where
               else "  (not installed)"))
    pids = openrgb_pids()
    where = openrgb_installed()
    auto = openrgb_autostart()
    if pids:
        print(f"OpenRGB program:  RUNNING (process {', '.join(map(str, pids))})")
        problems.append((OPENRGB_STOP + (f"\n    and keep it off at login:  {OPENRGB_AUTOSTART}"
                                         if auto else ""), EXIT_OPENRGB))
    else:
        print("OpenRGB program:  not running" +
              (f"  (installed: {where} - fine as long as it isn't running)" if where
               else "  (not installed)"))
    if auto:
        print("  NOTE: OpenRGB starts at login: " + ", ".join(auto))
    print("(The 'razermouse' kernel driver and OpenRGB's permission rules that Bazzite "
          "includes are fine;\n only a running OpenRazer daemon or OpenRGB program gets in the way.)")
    if not problems:
        print("\nREADY: run  python3 razer_profile.py info")
        return 0
    print("\nTO FIX:")
    for text, _ in problems:
        print("  - " + text)
    return problems[0][1]


def main():
    actions = ("check", "info", "get", "set", "next", "buttons", "settings", "backup", "raw", "map",
               "mapkey", "restore", "light", "dpistages", "polling", "brightness")
    if len(sys.argv) < 2 or sys.argv[1] not in actions:
        sys.exit(__doc__)
    action = sys.argv[1]
    if USE_HIDRAW and os.geteuid() == 0:
        fail(EXIT_USAGE, "Please run this as your normal user, not with sudo. "
             "If it says 'no permission', install 70-razer-naga-hidraw.rules instead.")
    if action == "check":
        sys.exit(cmd_check())
    if USE_HIDRAW:
        check_openrazer()
    m = find_mouse(verbose=(action == "info"))
    try:
        if action == "info":
            ids = m.profile_list()
            print(f"Profile slots: {m.profile_count()} enabled -> "
                  + ", ".join(f"{i} ({PROFILE_COLORS.get(i, '?')})" for i in ids))
            a = m.active_profile()
            print(f"Active profile: {a} ({PROFILE_COLORS.get(a, '?')})")
        elif action == "get":
            a = m.active_profile()
            print(f"{a} ({PROFILE_COLORS.get(a, '?')})")
        elif action == "set" and len(sys.argv) > 2 and sys.argv[2].lower() == "next":
            action = "next"
        if action == "set":
            if len(sys.argv) < 3 or not sys.argv[2].isdigit():
                sys.exit("Usage: razer_profile.py set <1-5>   (or: set next)")
            n = int(sys.argv[2])
            ids = m.profile_list()
            if n not in ids:
                sys.exit(f"Profile {n} isn't stored on the mouse. Stored profiles: {ids}. "
                         "Save one to that slot in Synapse first.")
            m.set_profile(n)
            print(f"Switched to profile {n} ({PROFILE_COLORS.get(n, '?')})")
        elif action == "next":
            ids = sorted(m.profile_list())
            cur = m.active_profile()
            n = ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ids[0]
            m.set_profile(n)
            print(f"Switched to profile {n} ({PROFILE_COLORS.get(n, '?')})")
        elif action == "buttons":
            if len(sys.argv) > 2:
                if not sys.argv[2].isdigit():
                    sys.exit("Usage: razer_profile.py buttons [profile 1-5]")
                p = int(sys.argv[2])
            else:
                p = m.active_profile()
                if p == 0:
                    sys.exit("Active profile is 0 (direct/unsaved). Give a profile number: "
                             "buttons 1")
            cmd_buttons(m, p)
        elif action == "settings":
            if len(sys.argv) < 3 or not sys.argv[2].isdigit():
                sys.exit("Usage: razer_profile.py settings <profile 0-5>   (0 = live, unsaved)")
            cmd_settings(m, int(sys.argv[2]))
        elif action == "backup":
            path = sys.argv[2] if len(sys.argv) > 2 else \
                time.strftime("naga_backup_%Y%m%d_%H%M%S.json")
            cmd_backup(m, path)
        elif action == "raw":
            cmd_raw(m, sys.argv[2:])
        elif action == "map":
            cmd_map(m, sys.argv[2:])
        elif action == "mapkey":
            cmd_mapkey(m, sys.argv[2:])
        elif action == "restore":
            cmd_restore(m, sys.argv[2:])
        elif action == "light":
            cmd_light(m, sys.argv[2:])
        elif action == "dpistages":
            cmd_dpistages(m, sys.argv[2:])
        elif action == "polling":
            cmd_polling(m, sys.argv[2:])
        elif action == "brightness":
            cmd_brightness(m, sys.argv[2:])
    except IOError as e:
        fail(EXIT_NO_CONFIRM, f"Error: {e}")
    finally:
        m.dev.close()


if __name__ == "__main__":
    main()
