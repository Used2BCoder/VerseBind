#!/usr/bin/env python3
"""VerseBind installer (version @VERSION@).

On Bazzite, in a terminal, as your normal user (no sudo):

    python3 ~/Downloads/@INSTALLER_NAME@              install or update
    python3 ~/Downloads/@INSTALLER_NAME@ --check      check the setup only
    python3 ~/Downloads/@INSTALLER_NAME@ --uninstall  remove VerseBind completely

1.5.0: or double-click "Install VerseBind @BUILD@.desktop" next to this file in Dolphin: the same install in its
own window, no terminal (python3 @INSTALLER_NAME@ --gui).

(From 1.1.0 every installer has its version in its name, so keep each one you download.)

What it installs (all inside your home folder; Bazzite's read-only system is untouched):
  ~/.local/share/versebind/        the program files (and the theme fonts, in fonts/)
  ~/.local/bin/versebind           the `versebind` command (status, tests, check, check --full, check --fix)
  ~/.config/systemd/user/          versebind-engine / -window / -failed / -check services
  ~/.local/share/applications/     "VerseBind" in the KDE menu
  ~/.local/share/icons/hicolor/scalable/apps/versebind.svg   the Orbit V icon (Stage 3)
  ~/.config/versebind/             settings (kept when you update)
  ~/.local/state/versebind/        the log and the setup-check reports
  ~/VerseBind/Version <version>/User Documentation/   the user documents (START HERE, rebuild guide, Hardware setup by
                                   hand, Terminal commands); it asks first and you can pick another
                                   main folder (1.1.0; ~/VerseBind since 1.1.1)
It also points your existing Ctrl+Shift+Esc shortcut at VerseBind's emergency stop
(the old target is backed up and put back by --uninstall), and adds a KDE window
rule so the VerseBind window opens on your Gaming activity.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import time
import zlib

VERSION = "@VERSION@"
PAYLOAD = "@PAYLOAD@"
DOCS = "@DOCS@"              # 1.1.0: the user documents for this version
BUILD = "@BUILD@"

HOME = os.path.expanduser("~")
APP = os.path.join(HOME, ".local", "share", "versebind")
BIN = os.path.join(HOME, ".local", "bin", "versebind")
UNITS = os.path.join(HOME, ".config", "systemd", "user")
APPS = os.path.join(HOME, ".local", "share", "applications")
ICON = os.path.join(HOME, ".local", "share", "icons", "hicolor", "scalable", "apps", "versebind.svg")
CONFIG = os.path.join(HOME, ".config", "versebind")
STATE = os.path.join(HOME, ".local", "state", "versebind")
LOG = os.path.join(STATE, "versebind.log")
RECORD = os.path.join(APP, "install-record.json")
BACKUP = os.path.join(APP, "backup")
MENU = os.path.join(APPS, "versebind.desktop")
ESTOP = os.path.join(APP, "versebind_estop.sh")
RULE_ID = "5f3c2a1e-7b4d-4c8e-9a61-0e5b1d2c3a4f"      # VerseBind's KWin window rule
ENGINE_UNIT, WINDOW_UNIT, FAILED_UNIT = "versebind-engine.service", "versebind-window.service", "versebind-failed.service"
CHECK_UNIT = "versebind-check.service"
FILES_ONLY = "--files-only" in sys.argv               # Claude's test mode: write files, touch nothing else

PY = sys.executable or "/usr/bin/python3"

ENGINE_SERVICE = """[Unit]
Description=VerseBind engine (focus, keyboard profile, key lights, toggles, anti-AFK, Naga keypad, safety)
After=graphical-session.target
PartOf=graphical-session.target
# R44: after two restarts within a minute, stop trying and say so
StartLimitIntervalSec=60
StartLimitBurst=2
OnFailure=versebind-failed.service

[Service]
Type=notify
NotifyAccess=main
ExecStartPre=-/bin/sh {app}/versebind_desktop_profile.sh
ExecStart={py} {app}/versebind_engine.py
# R33: keyboard back to the Desktop profile whenever the engine stops, crashes included
ExecStopPost=-/bin/sh {app}/versebind_desktop_profile.sh
Restart=on-failure
RestartSec=1
# R30: the engine pings from its main loop every second; 5 s of silence = frozen
WatchdogSec=5
WatchdogSignal=SIGKILL
TimeoutStartSec=30
TimeoutStopSec=2

[Install]
WantedBy=graphical-session.target
"""

WINDOW_SERVICE = """[Unit]
Description=VerseBind window
After=graphical-session.target versebind-engine.service
PartOf=graphical-session.target

[Service]
ExecStart={py} {app}/versebind_window.py --background
Restart=no

[Install]
WantedBy=graphical-session.target
"""

FAILED_SERVICE = """[Unit]
Description=VerseBind gave up restarting the engine

[Service]
Type=oneshot
ExecStart=/bin/sh {app}/versebind_failed.sh
"""

CHECK_SERVICE = """[Unit]
Description=VerseBind system check at login (R55): quiet if all is well, a notification if not
After=graphical-session.target versebind-engine.service
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart={py} {app}/versebind_check.py --login

[Install]
WantedBy=graphical-session.target
"""

MENU_ENTRY = """[Desktop Entry]
Type=Application
Name=VerseBind
GenericName=Keybinding platform
Comment=Keybinding and anti-AFK platform
Exec={py} {app}/versebind_window.py
Icon=versebind
Terminal=false
Categories=Game;Utility;
StartupWMClass=versebind
"""

ESTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=VerseBind emergency stop
Exec={estop}
Icon=process-stop
NoDisplay=true
"""

WRAPPER = """#!/bin/sh
exec {py} "{app}/versebind_ctl.py" "$@"
"""


def say(s=""):
    print(s, flush=True)


def run(cmd, timeout=30):
    if FILES_ONLY:
        return 0, "(skipped in files-only mode)"
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip()
    except FileNotFoundError:
        return 127, "(not found: %s)" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, "(timed out)"


def log_line(text):
    os.makedirs(STATE, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    if isinstance(text, bytes):
        with open(tmp, "wb") as f:
            f.write(text)
    else:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def load_record():
    try:
        with open(RECORD, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_record(rec):
    write(RECORD, json.dumps(rec, indent=2))


def payload():
    return json.loads(zlib.decompress(base64.b64decode(PAYLOAD)).decode("utf-8"))


def docs_payload():
    return json.loads(zlib.decompress(base64.b64decode(DOCS)).decode("utf-8")) if DOCS else {}


# --------------------------------------------------------------------------
# User documents folder (1.1.0, Nov 24)
# --------------------------------------------------------------------------

DOCS_DEFAULT = os.path.join(HOME, "VerseBind")       # Nov 24: ~/VerseBind/Version x.x.x
DOCS_SUB = "User Documentation"   # 1.3.0 (Nov 26): Version x.x.x holds the installer and source; the
                                  # documents go in this sub-folder of it (the version folder may already exist)


def docs_folder_of(base):
    return os.path.join(base, "Version " + BUILD, DOCS_SUB)


def ask_docs_folder(rec):
    """Explain the documents folder and let him pick another place; the choice is remembered."""
    base = rec.get("docs_folder") or DOCS_DEFAULT
    names = sorted({os.path.splitext(n)[0] for n in docs_payload()})
    say("User documents")
    say("  VerseBind keeps its user documents in a main folder, with a \"Version ...\" folder inside it")
    say("  for each version (older ones are left as they are); the documents go in its \"%s\"" % DOCS_SUB)
    say("  sub-folder. This version's documents:")
    for n in names:
        say("    - %s" % n)
    say("  Main folder:  %s" % base)
    say("  They'll go in: %s" % docs_folder_of(base))
    if FILES_ONLY or not sys.stdin.isatty():
        say("")
        return base
    while True:
        try:
            a = input("  Press Enter to keep that main folder, or type another MAIN folder (the installer makes\n"
                      "  \"Version %s/%s\" inside it; for example ~/VerseBind): " % (BUILD, DOCS_SUB)).strip()
        except EOFError:
            a = ""
        if not a:
            say("")
            return base
        a = os.path.expanduser(a.strip("\"'"))
        if not os.path.isabs(a):
            a = os.path.join(HOME, a)
        a = os.path.normpath(a)
        try:
            os.makedirs(a, exist_ok=True)
        except OSError as e:
            say("  Can't use that folder (%s). Try another, or press Enter for the one above." % e.strerror)
            continue
        say("  OK: %s\n" % docs_folder_of(a))
        return a


DOCS_KIND_SUB = {".docx": "docx User Docs", ".md": "md User Docs"}


def install_docs(base):
    docs = docs_payload()
    if not docs:
        return None
    folder = docs_folder_of(base)
    os.makedirs(folder, exist_ok=True)              # the Version folder may already be there (installer, source)
    for name, data in docs.items():
        # 1.5.1 (Dec 1): fewer files at first glance: the PDFs in the folder itself, the Word and Markdown
        # copies in their own sub-folders
        sub = DOCS_KIND_SUB.get(os.path.splitext(name)[1].lower(), "")
        write(os.path.join(folder, sub, name), base64.b64decode(data))
    say("  user documents      -> %s (%d files)" % (folder, len(docs)))
    return folder


def core_module():
    sys.path.insert(0, APP)
    import versebind_core
    return versebind_core


# --------------------------------------------------------------------------
# Pieces
# --------------------------------------------------------------------------

def check_python():
    missing = []
    for mod in ("dbus", "gi", "PySide6"):
        try:
            __import__(mod)
        except Exception as e:
            missing.append("%s (%s)" % (mod, e))
    return missing


def install_files():
    files = payload()
    os.makedirs(APP, exist_ok=True)
    fonts = 0
    for name, (mode, data) in files.items():
        if mode.startswith("b"):
            write(os.path.join(APP, name), base64.b64decode(data), int(mode[1:], 8))
            fonts += name.startswith("fonts/") and name.endswith(".ttf")
        else:
            write(os.path.join(APP, name), data, int(mode, 8))
    say("  program files       -> %s (%d files, %d theme fonts)" % (APP, len(files), fonts))
    core = core_module()
    settings = os.path.join(CONFIG, "settings.json")
    if os.path.exists(settings):
        say("  settings            -> kept (%s); new settings start at their defaults" % settings)
    else:
        core.save_settings(settings, json.loads(json.dumps(core.DEFAULT_SETTINGS)))
        say("  settings            -> %s (defaults)" % settings)
    write(BIN, WRAPPER.format(py=PY, app=APP), 0o755)
    say("  command             -> %s" % BIN)
    for name, text in ((ENGINE_UNIT, ENGINE_SERVICE), (WINDOW_UNIT, WINDOW_SERVICE), (FAILED_UNIT, FAILED_SERVICE),
                       (CHECK_UNIT, CHECK_SERVICE)):
        write(os.path.join(UNITS, name), text.format(py=PY, app=APP))
    say("  services            -> %s" % UNITS)
    write(ICON, files["versebind.svg"][1])
    say("  icon (Orbit V)      -> %s" % ICON)
    write(MENU, MENU_ENTRY.format(py=PY, app=APP))
    say("  KDE menu entry      -> %s" % MENU)


def wire_estop(rec):
    """Point the existing Ctrl+Shift+Esc shortcut at VerseBind's stop script (R30)."""
    core = core_module()
    try:
        ini = core.parse_kde_ini(open(os.path.join(HOME, ".config", "kglobalshortcutsrc"),
                                      encoding="utf-8", errors="replace").read())
    except OSError:
        ini = {}
    candidates = [os.path.join(APPS, n) for n in core.find_shortcut_launchers(ini, "Ctrl+Shift+Esc")]
    candidates = [p for p in candidates if os.path.exists(p)]
    if not candidates:
        for p in sorted(os.listdir(APPS)) if os.path.isdir(APPS) else []:
            full = os.path.join(APPS, p)
            if p.endswith(".desktop") and "estop-test.sh" in open(full, encoding="utf-8", errors="replace").read():
                candidates.append(full)
    if not candidates:
        path = os.path.join(APPS, "versebind-estop.desktop")
        write(path, ESTOP_ENTRY.format(estop=ESTOP))
        rec["estop_created"] = path
        say("  Ctrl+Shift+Esc      -> NOT FOUND. Set it by hand: System Settings > Keyboard > Shortcuts >")
        say("                         Add New > Command or Script: %s , key Ctrl+Shift+Esc" % ESTOP)
        return False
    for path in candidates:
        text = open(path, encoding="utf-8", errors="replace").read()
        if ESTOP in text:
            say("  Ctrl+Shift+Esc      -> already runs VerseBind's stop (%s)" % os.path.basename(path))
            continue
        os.makedirs(BACKUP, exist_ok=True)
        bk = os.path.join(BACKUP, os.path.basename(path))
        if not os.path.exists(bk):
            shutil.copy2(path, bk)
        lines, done = [], False
        for line in text.splitlines():
            if line.startswith("Exec="):
                line = "Exec=" + ESTOP
                done = True
            elif line.startswith("Name="):
                line = "Name=VerseBind emergency stop"
            lines.append(line)
        if not done:
            lines.append("Exec=" + ESTOP)
        write(path, "\n".join(lines) + "\n")
        rec.setdefault("estop_rewired", {})[path] = bk
        say("  Ctrl+Shift+Esc      -> now runs VerseBind's stop (was the test kit's; backup kept)")
    run(["kbuildsycoca6", "--noincremental"], timeout=60)
    return True


def gaming_activity():
    try:
        import dbus
        bus = dbus.SessionBus()
        o = bus.get_object("org.kde.ActivityManager", "/ActivityManager/Activities", introspect=False)
        iface = "org.kde.ActivityManager.Activities"
        for aid in o.ListActivities(dbus_interface=iface):
            if str(o.ActivityName(aid, dbus_interface=iface)).strip().lower() == "gaming":
                return str(aid)
    except Exception:
        pass
    return None


def kconf_read(group, key):
    rc, out = run(["kreadconfig6", "--file", "kwinrulesrc", "--group", group, "--key", key])
    return out if rc == 0 else ""


def kconf_write(group, key, value):
    return run(["kwriteconfig6", "--file", "kwinrulesrc", "--group", group, "--key", key, str(value)])[0] == 0


def kwin_reconfigure():
    run(["gdbus", "call", "--session", "--dest", "org.kde.KWin", "--object-path", "/KWin",
         "--method", "org.kde.KWin.reconfigure"])


def add_window_rule(rec):
    """R2: the window opens on the Gaming activity (apps can't place themselves on Wayland)."""
    if not shutil.which("kwriteconfig6"):
        say("  window rule         -> skipped (kwriteconfig6 not found)")
        return False
    act = gaming_activity()
    if not act:
        say("  window rule         -> skipped: no KDE activity named \"Gaming\" found")
        return False
    rules = rule_list()
    for key, value in (("Description", "VerseBind window"), ("wmclass", "versebind"), ("wmclassmatch", 1),
                       ("activity", act), ("activityrule", 3)):          # 3 = Apply Initially
        kconf_write(RULE_ID, key, value)
    # 0.1.4 asked KDE to remember the position; it didn't. VerseBind does it itself now.
    for key in ("position", "positionrule", "size", "sizerule"):
        run(["kwriteconfig6", "--file", "kwinrulesrc", "--group", RULE_ID, "--key", key, "--delete"])
    if RULE_ID not in rules:
        rules.append(RULE_ID)
    write_rule_list(rules)
    kwin_reconfigure()
    rec["window_rule"] = RULE_ID
    say("  window rule         -> VerseBind opens on the Gaming activity")
    return True


def rule_list():
    """KWin keeps the rule list under "rules" (older) or "Order" (Plasma 6.8 rewrites it so)."""
    out = []
    for key in ("Order", "rules"):
        for r in kconf_read("General", key).split(","):
            if r and r not in out:
                out.append(r)
    return out


def write_rule_list(rules):
    kconf_write("General", "Order", ",".join(rules))
    kconf_write("General", "rules", ",".join(rules))
    kconf_write("General", "count", len(rules))


def remove_window_rule():
    rules = rule_list()
    if RULE_ID in rules:
        rules.remove(RULE_ID)
        write_rule_list(rules)
    run(["kwriteconfig6", "--file", "kwinrulesrc", "--group", RULE_ID, "--key", "wmclass", "--delete"])
    for key in ("Description", "wmclassmatch", "activity", "activityrule", "position", "positionrule",
                "size", "sizerule"):
        run(["kwriteconfig6", "--file", "kwinrulesrc", "--group", RULE_ID, "--key", key, "--delete"])
    kwin_reconfigure()


def wait_engine(seconds=15):
    sys.path.insert(0, APP)
    import versebind_ctl
    t0 = time.time()
    while time.time() - t0 < seconds:
        if versebind_ctl.status():
            return True
        time.sleep(0.5)
    return False


# --------------------------------------------------------------------------
# Install / uninstall / check
# --------------------------------------------------------------------------

def install():
    say("VerseBind installer, version %s\n" % VERSION)
    if not FILES_ONLY:
        missing = check_python()
        if missing:
            say("These Python parts are missing, so VerseBind can't run yet:")
            for m in missing:
                say("  - " + m)
            say("\nNothing was installed. Copy this output into a help request.")
            return 1
    updating = os.path.exists(os.path.join(APP, "versebind_engine.py"))
    rec = load_record()
    docs_base = ask_docs_folder(rec)
    if updating:
        say("Updating an existing install (settings are kept).")
        run(["systemctl", "--user", "stop", WINDOW_UNIT, ENGINE_UNIT])
        run(["pkill", "-f", "versebind_window.py"])
    say("Installing:")
    install_files()
    docs_folder = install_docs(docs_base)
    if docs_folder:
        rec["docs_folder"] = docs_base
    if FILES_ONLY:
        say("\n(files-only mode: stopped here)")
        return 0
    run(["kbuildsycoca6", "--noincremental"], timeout=60)
    wire_estop(rec)
    add_window_rule(rec)
    rec["version"] = VERSION
    rec["installed"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_record(rec)
    run(["systemctl", "--user", "daemon-reload"])
    run(["systemctl", "--user", "reset-failed", ENGINE_UNIT])
    rc, out = run(["systemctl", "--user", "enable", ENGINE_UNIT, WINDOW_UNIT, CHECK_UNIT])
    say("  start at login      -> %s" % ("on" if rc == 0 else "FAILED: " + out))
    rc, out = run(["systemctl", "--user", "start", ENGINE_UNIT], timeout=40)
    if rc != 0:
        say("  engine              -> FAILED to start: %s" % out)
    up = wait_engine(15)
    say("  engine              -> %s" % ("running" if up else "NOT answering (see: versebind log)"))
    run(["systemctl", "--user", "start", "--no-block", WINDOW_UNIT])
    log_line("Installed VerseBind %s" % VERSION)

    say("\nRunning the setup check...")
    time.sleep(2)
    sys.path.insert(0, APP)
    try:
        # 1.3.0: wait (up to 20 s, normally about 1 s) for the engine to finish talking to the mouse, so the
        # check doesn't report it as a problem while it is still connecting (Nov 25 and Nov 26)
        import versebind_check
        versebind_check.wait_ready(versebind_check.Probe(), seconds=15, mouse_seconds=20)
    except Exception:
        pass
    import versebind_ctl
    results = versebind_ctl.check()
    fails = sum(1 for r in results if r[0] == "FAIL")
    say("")
    if fails:
        # Nov 22: offer the fixes right here, so nothing has to be typed after installing
        say("Installed, but %d check%s failed." % (fails, "" if fails == 1 else "s"))
        fixed = False
        if sys.stdin.isatty():
            try:
                a = input("Go through the problems and fix them now? Each fix is explained and asks first. [Y/n] ")
            except EOFError:
                a = "n"
            if a.strip().lower() in ("", "y", "yes"):
                say("")
                rc = subprocess.call([PY, os.path.join(APP, "versebind_check.py"), "--fix"])
                fixed = rc == 0
        if not fixed:
            say("To fix them later: versebind check --fix  (or copy this output into a help request).")
    else:
        say("Installed. The VerseBind window should be on your Gaming activity.")
    if docs_folder:
        say("Your user documents for this version: %s" % docs_folder)
    say("The `versebind` command works in a new terminal (try: versebind status).")
    say("If it says 'command not found', use:  %s status" % BIN)
    return 0


def uninstall():
    say("Removing VerseBind...\n")
    rec = load_record()
    run(["systemctl", "--user", "disable", "--now", ENGINE_UNIT, WINDOW_UNIT, CHECK_UNIT])
    run(["pkill", "-f", "versebind_window.py"])
    run(["sh", os.path.join(APP, "versebind_desktop_profile.sh")])
    run(["gdbus", "call", "--session", "--dest", "org.kde.KWin", "--object-path", "/Scripting",
         "--method", "org.kde.kwin.Scripting.unloadScript", "versebind_focus"])
    for name in (ENGINE_UNIT, WINDOW_UNIT, FAILED_UNIT, CHECK_UNIT):
        p = os.path.join(UNITS, name)
        if os.path.exists(p):
            os.remove(p)
    run(["systemctl", "--user", "daemon-reload"])
    run(["systemctl", "--user", "reset-failed", ENGINE_UNIT])
    say("  services            -> stopped and removed")
    for path, bk in (rec.get("estop_rewired") or {}).items():
        if os.path.exists(bk):
            shutil.copy2(bk, path)
            say("  Ctrl+Shift+Esc      -> put back as before (%s)" % os.path.basename(path))
    if rec.get("estop_created") and os.path.exists(rec["estop_created"]):
        os.remove(rec["estop_created"])
    if shutil.which("kwriteconfig6"):
        remove_window_rule()
        say("  window rule         -> removed")
    for p in (MENU, BIN, ICON):
        if os.path.exists(p):
            os.remove(p)
    run(["kbuildsycoca6", "--noincremental"], timeout=60)
    nb = os.path.join(APP, "naga-backups")              # 1.2.0: the mouse backups are kept
    if os.path.isdir(nb) and os.listdir(nb):
        keep = os.path.join(rec.get("docs_folder") or os.path.join(HOME, "VerseBind"), "Naga backups")
        os.makedirs(keep, exist_ok=True)
        for name in os.listdir(nb):
            shutil.copy2(os.path.join(nb, name), os.path.join(keep, name))
        say("  mouse backups       -> kept in %s" % keep)
    for d in (APP, CONFIG, STATE):
        shutil.rmtree(d, ignore_errors=True)
    say("  files, settings, log -> removed")
    if rec.get("docs_folder"):
        say("  user documents      -> kept in %s (delete them yourself if you don't want them)" % rec["docs_folder"])
    say("\nVerseBind is gone. The keyboard is in the Desktop profile. The Naga keeps VerseBind's layout on its "
        "VerseBind profile (the thumb buttons send F13 to F24); Synapse, or a mouse backup, puts it back.")
    return 0


# --------------------------------------------------------------------------
# 1.5.0 (Nov 29): the double-click installer. "Install VerseBind <x>.desktop" next to this file starts
# it with --gui: a small window shows the install as it runs (no terminal) and ends with the setup check's result.
# Without PySide6 it opens the same install in Konsole instead.
# --------------------------------------------------------------------------

def gui_main():
    passthru = [a for a in sys.argv[1:] if a not in ("--gui",)]
    try:
        from PySide6.QtCore import QProcess, QProcessEnvironment, Qt, QTimer
        from PySide6.QtGui import QFontDatabase, QIcon, QTextCursor
        from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QPushButton,
                                       QVBoxLayout, QWidget)
    except Exception:
        konsole = shutil.which("konsole")
        if konsole:
            os.execv(konsole, [konsole, "--hold", "-e", PY, os.path.abspath(__file__)] + passthru)
        say("PySide6 isn't there and Konsole wasn't found: run  python3 %s  in a terminal." % __file__)
        return 1
    app = QApplication(sys.argv[:1])
    app.setApplicationName("VerseBind installer")
    app.setDesktopFileName("versebind")
    win = QWidget()
    win.setWindowTitle("Install VerseBind %s" % BUILD)
    win.setWindowIcon(QIcon.fromTheme("system-software-install"))
    win.resize(760, 560)
    v = QVBoxLayout(win)
    v.setContentsMargins(18, 16, 18, 16)
    v.setSpacing(10)
    head = QLabel("Installing VerseBind %s…" % BUILD)
    f = head.font()
    f.setPointSizeF(f.pointSizeF() * 1.5)
    f.setBold(True)
    head.setFont(f)
    v.addWidget(head)
    sub = QLabel("This takes about half a minute. Nothing needs typing; VerseBind's own window opens on your "
                 "Gaming activity when it's done.")
    sub.setWordWrap(True)
    v.addWidget(sub)
    bar = QProgressBar()
    bar.setRange(0, 0)                       # busy until the installer finishes
    bar.setTextVisible(False)
    v.addWidget(bar)
    out = QPlainTextEdit()
    out.setReadOnly(True)
    out.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
    v.addWidget(out, 1)
    result = QLabel("")
    result.setWordWrap(True)
    result.setTextFormat(Qt.RichText)
    v.addWidget(result)
    row = QHBoxLayout()
    fix_btn = QPushButton("Fix the problems…")
    fix_btn.setToolTip("Opens the setup check's fixes in Konsole: each one is explained and asks first. A step "
                       "that needs your password asks in KDE's password box.")
    fix_btn.hide()
    docs_btn = QPushButton("Open User Documentation folder")
    docs_btn.hide()
    close_btn = QPushButton("Close")
    close_btn.setEnabled(False)
    row.addWidget(fix_btn)
    row.addWidget(docs_btn)
    row.addStretch(1)
    row.addWidget(close_btn)
    v.addLayout(row)
    close_btn.clicked.connect(win.close)
    text = []
    proc = QProcess(win)
    env = QProcessEnvironment.systemEnvironment()
    env.insert("PYTHONUNBUFFERED", "1")
    proc.setProcessEnvironment(env)
    proc.setProcessChannelMode(QProcess.MergedChannels)

    def read():
        chunk = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
        text.append(chunk)
        out.moveCursor(QTextCursor.End)
        out.insertPlainText(chunk)
        out.ensureCursorVisible()

    def finished(code, _status):
        read()
        whole = "".join(text)
        bar.setRange(0, 1)
        bar.setValue(1)
        close_btn.setEnabled(True)
        close_btn.setDefault(True)
        summary = ""
        for line in whole.splitlines():
            if " pass" in line and " fail" in line:
                summary = line.strip()
        folder = ""
        for line in whole.splitlines():
            if line.startswith("Your user documents for this version: "):
                folder = line.split(": ", 1)[1].strip()
        if folder:
            docs_btn.show()
            docs_btn.clicked.connect(lambda: subprocess.Popen(["xdg-open", folder], start_new_session=True))
        if code == 0 and "check" in whole and "failed" in whole and "Installed, but" in whole:
            head.setText("VerseBind %s is installed, with something to fix" % BUILD)
            result.setText("<b style='color:#c98a00'>%s</b><br>Click <b>Fix the problems…</b>: each fix is "
                           "explained and asks first." % (summary or "The setup check found a problem."))
            fix_btn.show()
        elif code == 0 and "Installed." in whole:
            head.setText("VerseBind %s is installed" % BUILD)
            result.setText("<b style='color:#27ae60'>%s</b><br>The VerseBind window should be on your Gaming "
                           "activity." % (summary or "Setup check: no problems."))
        elif code == 0:
            head.setText("Done")
            result.setText("<b>%s</b>" % (summary or "The installer finished."))
        else:
            head.setText("VerseBind %s was not installed" % BUILD)
            result.setText("<b style='color:#da4453'>The installer stopped (code %d).</b> Keep the text above "
                           "for a help request." % code)
        log_line("Double-click installer finished (code %d)" % code)
        if os.environ.get("VERSEBIND_GUI_TEST"):
            QTimer.singleShot(200, app.quit)

    def fix():
        konsole = shutil.which("konsole")
        cmd = [PY, os.path.join(APP, "versebind_check.py"), "--fix", "--wait"]
        envp = dict(os.environ, VERSEBIND_GUI_AUTH="1")
        if konsole:
            subprocess.Popen([konsole, "-e"] + cmd, env=envp, start_new_session=True)
        else:
            subprocess.Popen(cmd, env=envp, start_new_session=True)

    fix_btn.clicked.connect(fix)
    proc.readyReadStandardOutput.connect(read)
    proc.finished.connect(finished)
    win.show()
    proc.start(PY, [os.path.abspath(__file__)] + passthru)
    if not proc.waitForStarted(5000):
        out.setPlainText("The installer couldn't start: %s" % proc.errorString())
        close_btn.setEnabled(True)
    if os.environ.get("VERSEBIND_GUI_TEST"):
        QTimer.singleShot(120000, app.quit)
    rc = app.exec()
    if os.environ.get("VERSEBIND_GUI_TEST"):
        print("".join(text))
        print("GUI HEAD:", head.text())
        print("GUI RESULT:", result.text())
    return rc


def main():
    if "--gui" in sys.argv and os.geteuid() != 0:
        return gui_main()
    if os.geteuid() == 0 and not os.environ.get("VERSEBIND_TEST_AS_ROOT"):
        say("Please run this WITHOUT sudo:  python3 %s" % os.path.abspath(__file__))
        return 1
    if not sys.platform.startswith("linux"):
        say("This installer only runs on Linux (Bazzite).")
        return 1
    if "--uninstall" in sys.argv:
        return uninstall()
    if "--check" in sys.argv:
        if not os.path.exists(os.path.join(APP, "versebind_ctl.py")):
            say("VerseBind isn't installed yet.")
            return 1
        sys.path.insert(0, APP)
        import versebind_ctl
        return 1 if any(r[0] == "FAIL" for r in versebind_ctl.check()) else 0
    return install()


if __name__ == "__main__":
    sys.exit(main())
