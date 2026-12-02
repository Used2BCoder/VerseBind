#!/usr/bin/env python3
"""The `versebind` command: status, tests and the setup check.

    versebind status              what the engine sees right now
    versebind start               start VerseBind and open its window (also clears a "gave up" state)
    versebind stop                emergency stop (same as Ctrl+Shift+Esc)
    versebind window              open the window
    versebind log [N]             last N lines of the log (default 40)
    versebind check               check the PC setup (PASS / FAIL / CHECK BY EYE), save a report
    versebind check --full        ... then test every K100 key, the key lights, the Naga keypad and tilt
    versebind check --fix         ... then explain each problem and offer the safe fixes (asks first)
    versebind quit                stop VerseBind normally (like the Quit VerseBind button)
    versebind antiafk on|off      turn anti-AFK on or off (like the window button)
    versebind reload-focus        reload the focus script into KDE
    versebind crash-test [S]      crash the engine once, after S seconds (default 0), so you
                                  can be back in the game first (1b-13, 1b-14, 2-13)
    versebind window-crash-test   force-close the window (1b-16)
    versebind freeze-test         freeze the engine on purpose (watchdog test, 1a-9)
    versebind restart-limit-test  crash it repeatedly until it stops trying (1a-10)
    versebind notify-test [S]     notification after S seconds (default 10; 1a-17)

    1.2.0 (Mouse control update):
    versebind mouse               the Naga: profiles, active profile, integrity check, live DPI and lighting
    versebind mouse check         run the mouse profile integrity check now (puts VerseBind's layout back)
    versebind mouse backup        save a backup of everything stored on the mouse

    1.4.0 (backups, Nov 27; replaces mouse export/import):
    versebind backup              make a full backup now (app pages, settings, ckb-next profiles, Naga copy)
    versebind backup list         the backups in ~/VerseBind/Backups, newest first
    versebind backup undo         undo the last restore (restoring itself is done in the window)
"""

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import versebind_core as core  # noqa: E402

BUS_NAME, OBJ_PATH, IFACE = "org.versebind.Engine", "/Engine", "org.versebind.Engine"
ENGINE_UNIT, WINDOW_UNIT = "versebind-engine.service", "versebind-window.service"
HOME = os.path.expanduser("~")
LOG_FILE = os.path.join(HOME, ".local", "state", "versebind", "versebind.log")
ESTOP = os.path.join(HERE, "versebind_estop.sh")
APPS = os.path.join(HOME, ".local", "share", "applications")
ICON = os.path.join(HOME, ".local", "share", "icons", "hicolor", "scalable", "apps", "versebind.svg")


def run(cmd, timeout=10):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip()
    except FileNotFoundError:
        return 127, "(not found: %s)" % cmd[0]
    except subprocess.TimeoutExpired:
        return 124, "(timed out)"


def engine_call(method, *args, timeout=2.0):
    import dbus
    obj = dbus.SessionBus().get_object(BUS_NAME, OBJ_PATH, introspect=False)
    return str(getattr(obj, method)(*args, dbus_interface=IFACE, timeout=timeout))


def status():
    try:
        return json.loads(engine_call("GetStatus", timeout=1.0))
    except Exception:
        return None


def append_log(line):
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), line))
    except OSError:
        pass


def wait_engine(old_pid=None, seconds=15):
    t0 = time.time()
    while time.time() - t0 < seconds:
        st = status()
        if st and st.get("pid") != old_pid:
            return st
        time.sleep(0.5)
    return None


def afk_text(a):
    state = (a or {}).get("state", "off")
    if state == "off":
        return "off"
    if state == "countdown":
        return "on, next nudge in %s" % core.fmt_secs(a.get("next_s", 0))
    if state == "nudging":
        return "on, nudging now"
    return "on, waiting for Star Citizen to be focused"


def keypad_text(st):
    k = st.get("naga_keypad") or {}
    if not st.get("naga"):
        return "Naga not found"
    return k.get("note") or ("taken over" if k.get("taken_over") else "not taken over")


def colour_of(st):
    vb = core.MOUSE["vb_profile"]
    return core.MOUSE["profile_colours"].get(vb, "red")


def mouse_text(st):
    m = (st or {}).get("mouse") or {}
    if m.get("state") != "connected":
        return "%s%s" % (m.get("state", "?"), (" (%s)" % m["text"]) if m.get("text") else "")
    act = m.get("active")
    names = m.get("names") or {}
    vb = m.get("vb_profile", core.MOUSE["vb_profile"])
    on = "the VerseBind profile" if act == vb else "profile %s (%s%s)" % (
        act, core.MOUSE["profile_colours"].get(act, "?"), ", \"%s\"" % names[str(act)] if names.get(str(act)) else "")
    return "connected, firmware %s, on %s" % (m.get("firmware"), on)


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_status():
    st = status()
    if not st:
        rc, state = run(["systemctl", "--user", "is-active", ENGINE_UNIT])
        print("Engine: not running (systemd says: %s)" % state)
        print("Start it with: versebind start")
        return 1
    print("Engine:            running, pid %s, up %s s%s" % (st["pid"], st["uptime_s"],
          " (restarted after a problem)" if st.get("restarted_after_problem") else ""))
    print("Game:              %s" % st["game"])
    print("Focused window:    %s" % st["focused_class"])
    print("Keyboard profile:  %s%s" % (st["profile"], " (set with the keyboard's profile key)" if st.get("profile_manual")
                                        else "" if st["profile"] == st["profile_wanted"]
                                        else " (switching to %s)" % st["profile_wanted"]))
    print("Click & Hold:      %s" % ("ON" if st.get("held_click") else "off"))
    print("Sprint:            %s" % ("ON" if st.get("sprint") else "off"))
    print("Anti-AFK:          %s" % afk_text(st.get("afk")))
    print("ckb-next:          %s" % ("running" if st["ckb_running"] else "NOT running"))
    print("K100:              %s" % ("connected" if st["k100"] else "not found"))
    print("Naga:              %s" % ("connected (light should be %s, the VerseBind profile)" % colour_of(st).lower()
                                     if st["naga"] else "not found"))
    print("Naga keypad, tilt: %s" % keypad_text(st))
    print("Naga over USB:     %s" % mouse_text(st))
    page = (st.get("app_page") or {}).get("name")
    live = ((st.get("mouse") or {}).get("live") or {})
    print("App page:          %s%s" % (page or "?", (" · %s DPI" % live["dpi"]) if live.get("dpi") else ""))
    if st.get("naga_slot_warning"):
        print("Naga profile:      WARNING: %s" % st["naga_slot_warning"])
    print("Virtual devices:   %s" % st.get("virtual", "?"))
    print("Focus script:      %s" % ("reporting" if st["kwin_script"] else "NOT reporting (game counts as not focused)"))
    print("Screen lock/sleep: %s" % ("blocked (" + "; ".join(st["sleep_block_detail"]) + ")" if st["sleep_block"]
                                     else "normal"))
    hw = st.get("hardware") or {}
    print("Hardware setup:    keyboard \"%s\", mouse \"%s\"" % (hw.get("keyboard", "?"), hw.get("mouse", "?")))
    print("Theme:             %s" % ((st.get("settings") or {}).get("theme", "?")))
    print("Version:           %s" % st["version"])
    print("Log:               %s" % st["log_file"])
    return 0


def clear_crash_marker():
    """A start by hand is not a restart after a problem: drop a marker left by an earlier crash."""
    if status() is None:
        try:
            os.remove(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "versebind", "engine.running"))
        except OSError:
            pass


def cmd_start():
    clear_crash_marker()
    run(["systemctl", "--user", "reset-failed", ENGINE_UNIT])
    rc, out = run(["systemctl", "--user", "start", ENGINE_UNIT], timeout=30)
    if rc != 0:
        print("Could not start the engine: %s" % out)
        return 1
    st = wait_engine(None, 10)
    print("Engine running." if st else "Engine started but isn't answering yet; try: versebind status")
    cmd_window()                        # the window too (Nov 19: after an emergency stop it stayed closed)
    print("Window opening (if it was already open, it comes to the front).")
    return 0


def cmd_simple(command):
    try:
        print(engine_call("Command", command, timeout=10.0))
        return 0
    except Exception as e:
        print("The engine isn't answering (%s)" % str(e).splitlines()[0])
        return 1


def cmd_freeze():
    st = status()
    if not st:
        print("The engine isn't running. Start it first: versebind start")
        return 1
    print("Freezing the engine on purpose. The watchdog should close it within about 5 s,")
    print("and systemd should start it again. Watching for up to 20 s...")
    cmd_simple("freeze")
    t0 = time.time()
    back = wait_engine(st["pid"], 20)
    if back:
        print("PASS: a new engine (pid %s) answered %.1f s after the freeze." % (back["pid"], time.time() - t0))
        for _ in range(12):                        # give it a moment to re-apply the profile
            if back.get("profile") not in (None, "unknown"):
                break
            time.sleep(0.5)
            back = status() or back
        print("Keyboard profile now: %s (should match where you are)" % back["profile"])
        return 0
    print("FAIL: no new engine within 20 s. Upload the log: versebind log 80")
    return 1


def cmd_crash(delay=0):
    st = status()
    if not st:
        print("The engine isn't running. Start it first: versebind start")
        return 1
    if delay:
        print("The engine will be killed in %d s (like a real crash: no clean-up). Go into the game" % delay)
        print("now and set things up; watch what lets go when it happens.")
    cmd_simple("crash %d" % delay)
    back = wait_engine(st["pid"], 15 + delay)
    if back:
        print("Killed and restarted (new pid %s)." % back["pid"])
        time.sleep(1.5)
        back = status() or back
        print("Now: Click & Hold %s, Sprint %s, Anti-AFK %s" % ("ON" if back.get("held_click") else "off",
              "ON" if back.get("sprint") else "off", afk_text(back.get("afk"))))
        print("Naga keypad, tilt: %s" % keypad_text(back))
        append_log("Crash test (%d s): engine restarted as pid %s" % (delay, back["pid"]))
        return 0
    print("It did not come back within %d s." % (15 + delay))
    return 1


def cmd_window_crash():
    rc, out = run(["pkill", "-9", "-f", "versebind_window.py"])
    if rc == 0:
        print("The window was force-closed. The engine keeps running; reopen it from the KDE menu.")
        append_log("Window crash test: the window was force-closed (kill -9)")
    else:
        print("No VerseBind window was running.")
    return 0


def cmd_restart_limit():
    print("Restart-limit test (1a-10): crashes the engine again and again. After two restarts")
    print("within a minute systemd should give up, the keyboard should be white, and a")
    print("notification should say VerseBind stopped. Takes about 20 seconds.\n")
    st = status()
    if not st:
        print("The engine isn't running. Start it first: versebind start")
        return 1
    crashes = 0
    while crashes < 4:
        crashes += 1
        print("Crash %d..." % crashes)
        cmd_simple("crash")
        back = wait_engine(st["pid"], 12)
        if not back:
            break
        print("  restarted (pid %s)" % back["pid"])
        st = back
        time.sleep(1)
    time.sleep(2)
    rc, state = run(["systemctl", "--user", "is-active", ENGINE_UNIT])
    print("\nAfter %d crash(es) systemd says the engine is: %s" % (crashes, state))
    ok = state == "failed"
    print("PASS: it stopped trying." if ok else "FAIL: expected 'failed'.")
    print("Check: keyboard white, and a 'VerseBind stopped' notification.")
    print("Start it again with: versebind start")
    append_log("Restart-limit test: %d crash(es), engine state %s" % (crashes, state))
    return 0 if ok else 1


def cmd_log(n=40):
    if not os.path.exists(LOG_FILE):
        print("No log yet at %s" % LOG_FILE)
        return 1
    with open(LOG_FILE, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    sys.stdout.write("".join(lines[-n:]))
    print("\n(log file: %s)" % LOG_FILE)
    return 0


def cmd_estop():
    if not os.path.exists(ESTOP):
        print("Emergency stop script missing: %s" % ESTOP)
        return 1
    return subprocess.call([ESTOP])


def cmd_backup(rest):
    """versebind backup [list | undo] (1.4.0)."""
    c = rest[0] if rest else "now"
    if c == "list":
        bs = core.list_backups()
        if not bs:
            print("No backups yet in %s" % core.BACKUP_DIR)
            return 0
        print("Backups in %s (newest first):" % core.BACKUP_DIR)
        for b in bs:
            print("  %s" % b["name"])
        return 0
    if c not in ("now", "undo"):
        print("versebind backup | versebind backup list | versebind backup undo")
        return 1
    try:
        r = engine_call("Command", "backup %s" % c, timeout=15.0)
    except Exception as e:
        print("The engine isn't answering (%s). Start it first: versebind start" % str(e).splitlines()[0])
        return 1
    print(r[3:].strip() if r.startswith("ok") else r)
    return 0 if r.startswith("ok") else 1


def cmd_mouse(rest):
    """versebind mouse [check | backup] (1.2.0)."""
    c = rest[0] if rest else ""
    if c == "backup":
        import versebind_naga as vn
        try:
            with vn.open_mouse() as m:
                path = vn.backup(m, reason="asked for (versebind mouse backup)")
        except vn.MouseError as e:
            print("No backup: %s" % e)
            return e.code
        print("Backup: %s" % path)
        return 0
    if c == "check":
        return cmd_simple("mouse check")
    st = status()
    if not st:
        print("The engine isn't running. Start it first: versebind start")
        return 1
    m = st.get("mouse") or {}
    print("Mouse:             %s" % mouse_text(st))
    names = m.get("names") or {}
    vb = m.get("vb_profile", core.MOUSE["vb_profile"])
    for p in m.get("profiles") or []:
        print("  profile %d  %-6s %-22s %s%s" % (p, core.MOUSE["profile_colours"].get(p, "?"),
                                                 names.get(str(p)) or "(no name)",
                                                 "VerseBind (all apps)" if p == vb else "Other (not VerseBind's)",
                                                 "   <- active" if p == m.get("active") else ""))
    i = m.get("integrity") or {}
    print("Integrity check:   %s%s%s" % (i.get("state"), (": " + i["text"]) if i.get("text") else "",
                                         (" (%s)" % i["at"]) if i.get("at") else ""))
    live = m.get("live") or {}
    if live.get("dpi"):
        print("Live settings:     %s page, %s DPI (stage %s of %d), %s Hz" % (
            live.get("page"), live.get("dpi"), live.get("stage"), len(live.get("stages") or []), live.get("polling")))
        print("Lighting:          %s" % ", ".join("%s %s%s" % (z, v.get("effect"), " " + v["colour"] if
                                                                v.get("effect") == "static" else "")
                                                  for z, v in (live.get("light") or {}).items()))
    print("Pointer part:      %s" % ("taken over (a page changes a button or the wheel; movement passed on)" if
                                     st.get("naga_pointer") else "untouched"))
    return 0


def cmd_window():
    subprocess.Popen([sys.executable, os.path.join(HERE, "versebind_window.py")], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


# --------------------------------------------------------------------------
# Setup check
# --------------------------------------------------------------------------

def check(quiet=False):
    """The quick setup check (R47), from versebind_check.py. Returns [(state, what, detail)];
    the installer counts the FAILs."""
    import versebind_check as vc
    probe = vc.Probe()
    results = vc.run_checks(probe)
    if not quiet:
        vc.print_results(results)
    vc.finish(results, "quick", probe)
    return [(state, c.title, detail) for c, state, detail in results]


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    c, rest = argv[0], argv[1:]
    if c == "status":
        return cmd_status()
    if c == "start":
        return cmd_start()
    if c in ("stop", "estop"):
        return cmd_estop()
    if c == "window":
        return cmd_window()
    if c == "log":
        return cmd_log(int(rest[0]) if rest and rest[0].isdigit() else 40)
    if c == "check":
        import versebind_check
        return versebind_check.main(rest)
    if c == "antiafk":
        return cmd_simple("antiafk %s" % (rest[0] if rest else "toggle"))
    if c == "freeze-test":
        return cmd_freeze()
    if c == "crash-test":
        return cmd_crash(int(rest[0]) if rest and rest[0].isdigit() else 0)
    if c == "window-crash-test":
        return cmd_window_crash()
    if c == "restart-limit-test":
        return cmd_restart_limit()
    if c == "notify-test":
        return cmd_simple("notify-test %s" % (rest[0] if rest else "10"))
    if c == "reload-focus":
        return cmd_simple("reload-focus")
    if c == "backup":
        return cmd_backup(rest)
    if c == "mouse":
        return cmd_mouse(rest)
    if c == "quit":
        rc = cmd_simple("quit")
        run(["systemctl", "--user", "stop", "--no-block", ENGINE_UNIT, WINDOW_UNIT])
        run(["pkill", "-f", "versebind_window.py"])
        return rc
    print("Unknown command: %s\n" % c)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
