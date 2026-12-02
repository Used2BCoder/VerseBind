"""Runs the real engine against a fake KWin, fake ckb-next, fake game, fake light pipes,
a fake K100 and Naga (FIFOs fed with input events) and a recording virtual mouse/keyboard.
Run with:  dbus-run-session -- python3.12 tests/integration.py
Stage 1a checks first (unchanged), then Stage 1b, then Stage 2 (the Naga keypad and tilt).
1.2.0: the Naga sends VerseBind's layout (thumbs F13-F24, tilts 102nd key / keypad =), goes through the
app pages, and a pretend Naga (tests/fake_naga.py) answers the USB side.
"""
import json, os, signal, socket, struct, subprocess, sys, tempfile, threading, time

import dbus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)
import versebind_core as core  # noqa: E402

T = tempfile.mkdtemp(prefix="vbtest-")
HOME = os.path.join(T, "home")
BIN = os.path.join(T, "bin")
DEV = os.path.join(T, "dev")
os.makedirs(BIN)
os.makedirs(DEV)
os.makedirs(os.path.join(HOME, ".config", "versebind"))
CKB_LOG = os.path.join(T, "ckb.log")
UOUT = os.path.join(T, "uinput.out")
FAKE_NAGA = os.path.join(T, "naga.json")
sys.path.insert(0, os.path.join(ROOT, "tests"))
import fake_naga  # noqa: E402
fake_naga.save(FAKE_NAGA, fake_naga.new_state())
THUMB = {n: 182 + n for n in range(1, 13)}       # what thumb n sends on the VerseBind profile (F13-F24)
TILT_L, TILT_R = core.KEY_102ND, core.KEY_KPEQUAL
GRABS = os.path.join(T, "grabs.out")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))
    print(("PASS " if ok else "FAIL ") + name + (("  [%s]" % detail) if detail else ""), flush=True)


# fake ckb-next: "-m NAME" logs the switch; anything else just runs (so comm == ckb-next)
with open(os.path.join(BIN, "ckb-next"), "w") as f:
    f.write('#!/bin/bash\nif [ "$1" = "-m" ]; then rm -f %s; echo "$2" >> %s; sleep 0.05; exit 0; fi\n'
            'while true; do sleep 1; done\n' % (os.path.join(T, "manual_profile"), CKB_LOG))
MANUAL = os.path.join(T, "manual_profile")      # 1.1.0: the K100's profile key pressed by hand
os.chmod(os.path.join(BIN, "ckb-next"), 0o755)

# fake pipes: like real ckb-next (probe, Nov 24), held open for reading only in the Star Citizen profile
pipes = {}
for k in ("NumLk", "G3", "G4"):
    p = os.path.join(T, "pipe_" + k)
    os.mkfifo(p)
    pipes[k] = p
pipe_out = os.path.join(T, "pipes.out")


def ckb_mode():
    try:
        return open(MANUAL).read().strip()
    except OSError:
        pass
    try:
        lines = open(CKB_LOG).read().splitlines()
        return lines[-1] if lines else None
    except OSError:
        return None


def pipe_reader(k, p):
    buf = b""
    while True:
        if ckb_mode() != "Star Citizen":
            time.sleep(0.02)
            continue
        fd = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
        try:
            while ckb_mode() == "Star Citizen":
                try:
                    data = os.read(fd, 4096)
                except BlockingIOError:
                    data = b""
                if not data:
                    time.sleep(0.01)
                    continue
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    with open(pipe_out, "a") as o:
                        o.write("%s %s\n" % (k, line.decode()))
        finally:
            os.close(fd)


for k, p in pipes.items():
    threading.Thread(target=pipe_reader, args=(k, p), daemon=True).start()


def pipe_lines():
    try:
        return open(pipe_out).read().splitlines()
    except OSError:
        return []


# fake input devices: FIFOs, each held open for writing so the engine never sees an end
EV = "llHHi"
nodes = {}
for ev in ("event12", "event3", "event4", "event5"):
    path = os.path.join(DEV, ev)
    os.mkfifo(path)
    nodes[ev] = os.open(path, os.O_RDWR | os.O_NONBLOCK)
K100, NAGA_MOUSE, NAGA_KEYS, NAGA_KEYS2 = nodes["event12"], nodes["event3"], nodes["event4"], nodes["event5"]


def send(fd, events, sec=0, usec=0):
    data = b"".join(struct.pack(EV, sec, usec, t, c, v) for t, c, v in events) + struct.pack(EV, sec, usec, 0, 0, 0)
    os.write(fd, data)


def key(fd, code, value):
    send(fd, [(1, code, value)])


def tap(fd, code, held=0.05):
    key(fd, code, 1)
    time.sleep(held)
    key(fd, code, 0)


settings = {"pipes": pipes, "profile_settle_s": 0.35}
json.dump(settings, open(os.path.join(HOME, ".config", "versebind", "settings.json"), "w"))
NAGA_TEXT = ('I: Bus=0003 Vendor=1532 Product=008d Version=0111\nN: Name="Razer Naga"\nH: Handlers=kbd event4\n'
             'B: EV=120013\nB: KEY=%s\n\n'
             'I: Bus=0003 Vendor=1532 Product=008d Version=0111\nN: Name="Razer Naga"\nH: Handlers=mouse2 event3\n'
             'B: EV=17\nB: KEY=%s\nB: REL=%s\n\n'
             'I: Bus=0003 Vendor=1532 Product=008d Version=0111\nN: Name="Razer Naga Keyboard"\nH: Handlers=kbd event5\n'
             'B: EV=120013\nB: KEY=%s\n\n'
             % (" ".join(core.make_bits(list(range(1, 256)))),
                " ".join(core.make_bits([core.BTN_LEFT, core.BTN_RIGHT, core.BTN_MIDDLE, core.BTN_SIDE, core.BTN_EXTRA])),
                " ".join(core.make_bits([core.REL_X, core.REL_Y, core.REL_WHEEL, core.REL_WHEEL_HI_RES])),
                " ".join(core.make_bits(list(range(1, 256))))))
K100_TEXT = 'I: Bus=0003 Vendor=1b1c Product=1b7d Version=0001\nN: Name="ckb1: CORSAIR K100 vKB"\nH: Handlers=kbd event12\n'
DEVICES = os.path.join(T, "devices")


def write_devices(naga=True):
    open(DEVICES + ".new", "w").write((NAGA_TEXT if naga else "") + K100_TEXT)
    os.replace(DEVICES + ".new", DEVICES)


write_devices()

# ---------------- fakes in their own process ----------------
NOTE_FILE = os.path.join(T, "fakes.notes")
fakes = subprocess.Popen([sys.executable, os.path.join(ROOT, "tests", "fakes.py"), NOTE_FILE])
bus = dbus.SessionBus()


def notes():
    try:
        return open(NOTE_FILE).read().splitlines()
    except OSError:
        return []


while "fakes ready" not in notes():
    time.sleep(0.05)
ctl = bus.get_object("test.Fakes", "/Control", introspect=False)

# ---------------- systemd notify socket ----------------
nsock_path = os.path.join(T, "notify.sock")
nsock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
nsock.bind(nsock_path)
nsock.settimeout(0.2)
NOTIFY = []


def notify_reader():
    while True:
        try:
            NOTIFY.append((time.time(), nsock.recv(256).decode()))
        except socket.timeout:
            pass


threading.Thread(target=notify_reader, daemon=True).start()

env = dict(os.environ, HOME=HOME, PATH=BIN + ":" + os.environ["PATH"], XDG_RUNTIME_DIR=T,
           VERSEBIND_INPUT_DEVICES=DEVICES, NOTIFY_SOCKET=nsock_path, VERSEBIND_TEST_AS_ROOT="1",
           VERSEBIND_DEV_DIR=DEV, VERSEBIND_FAKE_UINPUT=UOUT, VERSEBIND_FAKE_GRAB=GRABS,
           VERSEBIND_FAKE_NAGA=FAKE_NAGA)
ckb = subprocess.Popen([os.path.join(BIN, "ckb-next"), "--background"], env=env)


def start_engine():
    return subprocess.Popen([sys.executable, os.path.join(SRC, "versebind_engine.py")], env=env,
                            stdout=open(os.path.join(T, "engine.out"), "a"), stderr=subprocess.STDOUT)


def status():
    try:
        o = bus.get_object("org.versebind.Engine", "/Engine", introspect=False)
        return json.loads(str(o.GetStatus(dbus_interface="org.versebind.Engine", timeout=1)))
    except Exception:
        return None


def st(k):
    return (status() or {}).get(k)


def command(c):
    o = bus.get_object("org.versebind.Engine", "/Engine", introspect=False)
    return str(o.Command(c, dbus_interface="org.versebind.Engine", timeout=5))


def ckb_lines():
    try:
        return open(CKB_LOG).read().splitlines()
    except OSError:
        return []


def uout():
    try:
        return open(UOUT).read().splitlines()
    except OSError:
        return []


def grabs():
    try:
        return open(GRABS).read().splitlines()
    except OSError:
        return []


def wait(pred, secs=6):
    t0 = time.time()
    while time.time() - t0 < secs:
        if pred():
            return True
        time.sleep(0.05)
    return False


def focus(w, kind="activated"):
    ctl.Focus(kind, json.dumps(w), dbus_interface="test.Control")


GAME = {"resourceClass": "starcitizen.exe", "pid": 99, "id": "g"}
KON = {"resourceClass": "org.kde.konsole", "pid": 5, "id": "k"}
DOLPHIN = {"resourceClass": "org.kde.dolphin", "pid": 6, "id": "d2"}

# ======================= Stage 1a =======================
eng = start_engine()
check("engine answers on D-Bus", wait(lambda: status() is not None, 10))
check("READY=1 sent to systemd", wait(lambda: any("READY=1" in m for _, m in NOTIFY), 5))
check("focus script loaded into KWin once", wait(lambda: notes().count("loadScript versebind_focus") == 1, 3))
check("focus script reporting", wait(lambda: st("kwin_script"), 5))
check("startup sets Desktop profile (R33)", wait(lambda: ckb_lines()[:1] == ["Desktop"], 5), str(ckb_lines()))
check("Naga and K100 seen", wait(lambda: st("naga") and st("k100"), 4))
check("virtual mouse, keyboard and Naga keypad made", st("virtual") == "ready" and
      sum(1 for l in uout() if l.startswith("create")) == 3, str(uout()[:4]))
check("game not running", st("game") == "not running")
check("anti-AFK off at a normal start (R16)", st("afk") == {"state": "off"})

game = subprocess.Popen(["bash", "-c", 'exec -a "Z:\\\\Program Files\\\\StarCitizen\\\\LIVE\\\\Bin64\\\\StarCitizen.exe" sleep 100000'])
check("game process detected (in background)", wait(lambda: st("game") == "in background", 5))

n0 = len(ckb_lines())
focus(GAME)
check("game focused -> Star Citizen profile", wait(lambda: ckb_lines()[n0:] == ["Star Citizen"], 3), str(ckb_lines()[n0:]))
check("lights sent red on all three pipes (R13)",
      wait(lambda: all(any(l == k + " " + "rgb ff0000ff" for l in pipe_lines()) for k in pipes), 4))

n1 = len(ckb_lines())
focus(KON); time.sleep(0.1); focus(GAME); time.sleep(1.0)
check("quick flick out and back (<0.35 s) does not switch", len(ckb_lines()) == n1, str(ckb_lines()[n1:]))

# ---- 1.1.0: the K100's profile key pressed by hand (Nov 24) ----
time.sleep(2.5)
n2 = len(ckb_lines())
open(MANUAL, "w").write("Desktop")             # in the game, profile key -> Desktop
check("1.1 profile key to Desktop in the game: seen within 1 s",
      wait(lambda: st("profile") == "Desktop" and st("profile_manual") is True, 1.5), str(st("profile")))
time.sleep(1.5)
check("1.1 and VerseBind leaves it (no switch back)", len(ckb_lines()) == n2 and st("profile") == "Desktop",
      str(ckb_lines()[n2:]))
focus(KON)
time.sleep(0.8)
check("1.1 click out of the game: VerseBind takes over again (already Desktop, no switch)",
      len(ckb_lines()) == n2 and st("profile_manual") is False, str(ckb_lines()[n2:]))
focus(GAME)
check("1.1 click back in: switched to Star Citizen as usual",
      wait(lambda: ckb_lines()[n2:] == ["Star Citizen"], 3), str(ckb_lines()[n2:]))
focus(KON)
check("1.1 out again: Desktop", wait(lambda: ckb_lines()[n2:] == ["Star Citizen", "Desktop"], 3), str(ckb_lines()[n2:]))
time.sleep(3)
p0 = len(pipe_lines())
open(MANUAL, "w").write("Star Citizen")        # on the desktop, profile key -> Star Citizen
check("1.1 profile key to Star Citizen on the desktop: seen at once",
      wait(lambda: st("profile") == "Star Citizen" and st("profile_manual") is True, 1.5), str(st("profile")))
check("1.1 and the key lights are sent (R13)",
      wait(lambda: all(any(l.startswith(k + " ") for l in pipe_lines()[p0:]) for k in pipes), 3))
tap(K100, core.KEY_F14)                        # G4 in the Star Citizen profile, game not focused
time.sleep(0.4)
check("1.1 G4 there: no false Desktop-profile warning", st("fkey_warning") == "", st("fkey_warning"))
focus(GAME)
time.sleep(0.8)
check("1.1 click into the game: already Star Citizen, no switch", ckb_lines()[n2:] == ["Star Citizen", "Desktop"]
      and st("profile_manual") is False, str(ckb_lines()[n2:]))
focus(KON)
check("1.1 out: Desktop again", wait(lambda: ckb_lines()[n2:] == ["Star Citizen", "Desktop", "Desktop"], 3),
      str(ckb_lines()[n2:]))
time.sleep(3)
tap(K100, core.KEY_F14)                        # really in Desktop and G4 sends its key: a real warning
check("1.1 a real Desktop-profile problem still warns", wait(lambda: "G4" in (st("fkey_warning") or ""), 1.5))
focus(GAME)
check("1.1 the warning clears once the keyboard is in the Star Citizen profile",
      wait(lambda: st("fkey_warning") == "", 3), st("fkey_warning"))
check("1.1 ckb-next running: not reported missing", st("ckb_missing_s") == 0)

for i in range(20):
    focus(KON if i % 2 == 0 else GAME)
    time.sleep(0.08)
focus(KON)
time.sleep(1.5)
check("after 20 fast switches: Desktop", st("profile") == "Desktop" and ckb_lines()[-1] == "Desktop")

focus(GAME); time.sleep(1.0)
focus({"resourceClass": "org.kde.plasmashell", "pid": 50, "id": "p"}); time.sleep(0.8)
check("activity-switch pop-up ignored", st("profile") == "Star Citizen")
focus({"resourceClass": "plasmashell", "pid": 50, "id": "d", "desktopWindow": True}); time.sleep(0.8)
check("desktop = not the game", st("profile") == "Desktop")

focus(GAME); time.sleep(0.8)
ckb.kill(); ckb.wait()
check("ckb-next gone noticed", wait(lambda: not st("ckb_running"), 4))
n2 = len(ckb_lines())
ckb = subprocess.Popen([os.path.join(BIN, "ckb-next"), "--background"], env=env)
check("ckb-next back: profile re-applied (R40)", wait(lambda: "Star Citizen" in ckb_lines()[n2:], 7))

ctl.RestartKWin(dbus_interface="test.Control")
check("KWin gone: fail safe to Desktop (R51)", wait(lambda: st("profile") == "Desktop", 3))
check("KWin back: script reloaded, game focused again", wait(lambda: st("profile") == "Star Citizen", 6))

# ======================= Stage 1b =======================
time.sleep(0.6)


def uouts_since(n):
    return uout()[n:]


def nudged(lines):
    return any(l.startswith("mouse 2 0 ") or l.startswith("mouse 2 1 ") for l in lines)


def circle_sums(lines):
    """Total X, Y of the virtual mouse's moves, and whether it went out 20 units."""
    x = y = far = 0
    for l in lines:
        if l.startswith("mouse 2 0 "):
            x += int(l.split()[3])
            far = max(far, x)
        elif l.startswith("mouse 2 1 "):
            y += int(l.split()[3])
    return x, y, far == 20


# --- held click (R10, R11, R13), 1b-2 and 1b-3 ---
u0, p0 = len(uout()), len(pipe_lines())
tap(K100, core.KEY_F15)
check("NumLk (F15) in the game: virtual left button held", wait(lambda: "mouse 1 272 1" in uouts_since(u0), 2),
      str(uouts_since(u0)))
check("NumLk light green", wait(lambda: "NumLk rgb 00ff00ff" in pipe_lines()[p0:], 2))
check("status: held click on", st("held_click") is True)
u0 = len(uout())
key(NAGA_MOUSE, core.BTN_RIGHT, 1); key(NAGA_MOUSE, core.BTN_RIGHT, 0)
time.sleep(0.3)
check("a real RIGHT click does not end it (R11)", st("held_click") is True and "mouse 1 272 0" not in uouts_since(u0))
p0 = len(pipe_lines())
key(NAGA_MOUSE, core.BTN_LEFT, 1)
check("one real left click ends it at once (R11)", wait(lambda: "mouse 1 272 0" in uouts_since(u0), 1))
key(NAGA_MOUSE, core.BTN_LEFT, 0)
check("NumLk light red again", wait(lambda: "NumLk rgb ff0000ff" in pipe_lines()[p0:], 2))
u0 = len(uout())
tap(K100, core.KEY_F15); time.sleep(0.3); tap(K100, core.KEY_F15)
check("NumLk twice: held then let go", wait(lambda: uouts_since(u0)[-1:] == ["mouse 1 272 0"], 2), str(uouts_since(u0)))

# --- sprint (R12), 1b-4 ---
u0 = len(uout())
tap(K100, core.KEY_F13)
check("G3 (F13): Up + Right Shift held", wait(lambda: uouts_since(u0)[:2] == ["keyboard 1 103 1", "keyboard 1 54 1"], 2),
      str(uouts_since(u0)))
check("G3 light green", wait(lambda: "G3 rgb 00ff00ff" in pipe_lines(), 2))
u0 = len(uout())
tap(K100, 17)                                                           # W: not a sprint key
time.sleep(0.3)
check("another key does not end sprint", st("sprint") is True)
tap(K100, core.KEY_UP)
check("one real Up tap ends sprint (R12)", wait(lambda: "keyboard 1 103 0" in uouts_since(u0), 1) and
      "keyboard 1 54 0" in uouts_since(u0))

# --- leaving the game (R7, R8), 1b-5 ---
tap(K100, core.KEY_F15); tap(K100, core.KEY_F13)
wait(lambda: st("held_click") and st("sprint"), 2)
u0, p0 = len(uout()), len(pipe_lines())
t0 = time.time()
focus(KON)
check("Alt+Tab out: both let go at once (R8, R51)",
      wait(lambda: {"mouse 1 272 0", "keyboard 1 103 0", "keyboard 1 54 0"} <= set(uouts_since(u0)), 1),
      "%.2f s" % (time.time() - t0))
focus(GAME)
time.sleep(3.0)
check("back in the game: both stay off, lights red", not st("held_click") and not st("sprint") and
      "NumLk rgb ff0000ff" in pipe_lines()[p0:] and "G3 rgb ff0000ff" in pipe_lines()[p0:])
focus(KON); time.sleep(0.6)
u0 = len(uout())
tap(K100, core.KEY_F15); tap(K100, core.KEY_F13)
time.sleep(0.4)
check("NumLk and G3 do nothing outside the game (R5)", not st("held_click") and not st("sprint") and
      not [l for l in uouts_since(u0) if l.endswith(" 1")])

# --- anti-AFK (R17-R23, R37), 1b-6 to 1b-9 ---
focus(GAME); wait(lambda: st("profile") == "Star Citizen", 3); time.sleep(0.5)
r = command("set afk_start_after_s 10")
check("setting change accepted (start after 10 s)", r == "ok", r)
check("out-of-range setting refused", command("set afk_move 81").startswith("error"))
check("scroll buttons can be changed and put back (R14)", command("set scroll_buttons [9, 8]") == "ok" and
      st("settings")["scroll_buttons"] == [9, 8] and command("set scroll_buttons [9, 9]").startswith("error") and
      command("set scroll_buttons [9, 12]") == "ok")
u0, p0, nn = len(uout()), len(pipe_lines()), len(notes())
tap(K100, core.KEY_F14)
check("G4 (F14): anti-AFK on, G4 green, notification, sleep blocked (R17, R22, R23)",
      wait(lambda: (st("afk") or {}).get("state") == "countdown", 2) and
      wait(lambda: "G4 rgb 00ff00ff" in pipe_lines()[p0:], 2) and "notify Anti-AFK on" in notes()[nn:] and
      "ss-inhibit" in notes()[nn:] and "pm-inhibit" in notes()[nn:])
nxt = (st("afk") or {}).get("next_s", 0)
check("countdown shown matches the setting", 9 <= nxt <= 10.1, str(nxt))
t_on = time.time()
check("first nudge after the start-after time (R19, R20)", wait(lambda: nudged(uouts_since(u0)), 12),
      "%.1f s" % (time.time() - t_on))
check("nudge goes round a small circle and ends where it started",
      wait(lambda: circle_sums(uouts_since(u0)) == (0, 0, True), 2), str(circle_sums(uouts_since(u0))))
st_ = st("afk")
check("after a nudge the countdown shows the interval (30 s)", st_["state"] == "countdown" and 28 <= st_["next_s"] <= 30.1,
      str(st_))
send(NAGA_MOUSE, [(2, 0, 9), (2, 1, 4)])                                   # a real move
time.sleep(0.2)
st_ = st("afk")
check("a real mouse move restarts the countdown, anti-AFK stays on (R37)",
      st_["state"] == "countdown" and 9 <= st_["next_s"] <= 10.1 and st_.get("first"), str(st_))
u0 = len(uout())
time.sleep(9.9)
check("nudge again 10 s after that move", wait(lambda: nudged(uouts_since(u0)), 1.5))
key(K100, 30, 1)                                                           # a key during the nudge
key(K100, 30, 0)
time.sleep(0.4)
check("a key during the nudge stops it: the rest of the circle is skipped (R19)",
      circle_sums(uouts_since(u0))[:2] != (0, 0), str(uouts_since(u0)))
u0 = len(uout())
focus(KON)
check("Alt+Tab out: still on, shows waiting for game (R18)", wait(lambda: st("afk")["state"] == "waiting", 1))
time.sleep(12)
check("no nudge on the desktop while waiting", not [l for l in uouts_since(u0) if l.startswith("mouse 2")])
focus(GAME)
check("back in the game: nudges again", wait(lambda: nudged(uouts_since(u0)), 3))
check("anti-AFK state kept for a restart", os.path.exists(os.path.join(T, "versebind", "antiafk.json")))

# --- crash test (R9, R44), 1b-13 and 1b-14 ---
tap(K100, core.KEY_F15); tap(K100, core.KEY_F13)
wait(lambda: st("held_click") and st("sprint"), 2)
pid = st("pid")
r = command("crash 1")
check("crash in 1 s accepted", r.startswith("ok"), r)
check("engine killed (SIGKILL, no clean-up)", eng.wait(5) == -9)
check("killed engine left the virtual devices for the kernel to remove (no clean release ran)",
      not uout()[-1].startswith("destroy"), uout()[-1])
nn = len(notes())
eng = start_engine()
check("restarted engine answers", wait(lambda: status() is not None and st("pid") != pid, 10))
check("restart after a problem flagged + notified", st("restarted_after_problem") and
      wait(lambda: "notify VerseBind restarted" in notes()[nn:], 3))
check("anti-AFK back on after the restart, held click and sprint off (R44, R16)",
      wait(lambda: (st("afk") or {}).get("state") in ("countdown", "nudging", "waiting"), 3) and
      not st("held_click") and not st("sprint") and "notify Anti-AFK is still on" in notes()[nn:])
check("restart notifications are critical (show over the full-screen game)",
      "urgency VerseBind restarted 2" in notes() and "urgency Anti-AFK is still on 2" in notes() and
      "urgency Anti-AFK on 1" in notes())
check("after restart the game focus is picked up (R44)", wait(lambda: st("profile") == "Star Citizen", 4))
check("G4 light green after the restart", wait(lambda: pipe_lines()[-3:].count("G4 rgb 00ff00ff") >= 1, 4),
      str(pipe_lines()[-3:]))
check("restarted engine takes the Naga keypad over again (R44, R15)",
      wait(lambda: (st("naga_keypad") or {}).get("taken_over"), 3) and grabs().count("grab %s/event4" % DEV) == 2,
      str(grabs()))
u0 = len(uout())
check("and it nudges after the restart", wait(lambda: nudged(uouts_since(u0)), 13))

# --- R52 bring to front ---
o = bus.get_object("org.versebind.Engine", "/Engine", introspect=False)
check("R52 off by default: engine answers nothing", str(o.BringFront("act", dbus_interface="org.versebind.Engine")) == "")
command("set bring_game_front true")
check("R52 on, game running: engine answers the game's class",
      str(o.BringFront("act", dbus_interface="org.versebind.Engine")) == "starcitizen.exe")
command("set bring_game_front false")

# --- notification test button ignores a repeat (Stage 1a finding) ---
r1, r2 = command("notify-test 1"), command("notify-test 1")
check("test notification: a second click within 10 s is ignored", r1.startswith("ok") and r2.startswith("ignored"))
check("test notification arrives", wait(lambda: "notify VerseBind test notification" in notes(), 4))

# --- Test screen (R27) ---
focus(KON); wait(lambda: st("profile") == "Desktop", 3)
command("testscreen 5")
key(K100, 29, 1); key(K100, 42, 1); key(K100, 50, 1); key(K100, 50, 0); key(K100, 42, 0); key(K100, 29, 0)
tap(NAGA_KEYS, THUMB[12])
tap(K100, 30)
time.sleep(0.4)
te = st("test_events")
check("Test screen: G1 (Ctrl+Shift+M) and Naga 12 shown", [e["tile"] for e in te][:2] == ["G1", "12"], str(te))
# 1.4.0 (Nov 27): the real key is shown on the Test screen, but never written to the log
check("Test screen: an ordinary key is shown by name (1.4.0)", te[2]["tile"] is None and te[2]["sends"] == "A",
      str(te[2]))
_lg = open(os.path.join(HOME, ".local", "state", "versebind", "versebind.log")).read()
check("Test screen: the ordinary key is not in the log", "sends A" not in _lg and "Shift+A" not in _lg)
nck = len(ckb_lines())
check("Test the Star Citizen profile: held on the desktop", command("test-profile on") == "ok" and
      wait(lambda: ckb_lines()[nck:] == ["Star Citizen"], 3), str(ckb_lines()[nck:]))
u0 = len(uout())
tap(K100, core.KEY_F13)
time.sleep(0.4)
check("G3 on the Test screen is tested, not toggled", not st("sprint") and st("test_events")[-1]["tile"] == "G3")


def flash_keys(lines):
    """1.3.0: each key's own colour sequence (the three keys flash together)."""
    out = {}
    for ln in lines:
        k, _rgb, col = ln.split()
        out.setdefault(k, []).append(col)
    return out


pf = len(pipe_lines())
r = command("flash-lights")
GR = ["00ff00ff", "ff0000ff"] * 3
check("key-light flash check (1.3.0): NumLk, G3, G4 green together, three times, then back", r.startswith("ok") and
      wait(lambda: all(flash_keys(pipe_lines()[pf:]).get(k, [])[:6] == GR for k in ("NumLk", "G3", "G4")), 6),
      "%s %s" % (r, pipe_lines()[pf:]))
command("testscreen 0")
check("Test screen closed: back to Desktop", wait(lambda: ckb_lines()[-1] == "Desktop", 3))

# --- game closes (R18, R23), 1b-11 ---
nn = len(notes())
focus(KON)
game.kill(); game.wait()
t0 = time.time()
check("game closed: anti-AFK off within about 15 s, with a notification (R18)",
      wait(lambda: st("afk") == {"state": "off"}, 16) and wait(lambda: "notify Anti-AFK off" in notes()[nn:], 2),
      "%.1f s" % (time.time() - t0))
check("and the PC may sleep again (R23)", "ss-uninhibit" in notes()[nn:] and not st("sleep_block"))
check("game shown as not running", st("game") == "not running")

# --- on before the game (R18), 1b-12 ---
command("antiafk on")
time.sleep(3)
check("turned on with no game running: it stays on and waits", st("afk")["state"] == "waiting")
game = subprocess.Popen(["bash", "-c", 'exec -a "Z:\\\\StarCitizen\\\\Bin64\\\\StarCitizen.exe" sleep 100000'])
wait(lambda: st("game") == "in background", 5)
u0 = len(uout())
focus(GAME)
check("then nudges once the game is focused", wait(lambda: nudged(uouts_since(u0)), 13))
command("antiafk off")

# ======================= Stage 2: the Naga keypad and tilt (1.2.0: through the app pages) =======================
print("\n----- Stage 2 -----", flush=True)
wait(lambda: st("profile") == "Star Citizen", 3)
kp = st("naga_keypad") or {}
check("only the Naga's keyboard part is taken over, never the pointer (R15; no page changes its buttons)",
      kp.get("taken_over") and kp.get("taken") == ["event4", "event5"] and
      not [g for g in grabs() if g.endswith("/event3")] and
      kp.get("parts") == {"event4": "keys", "event5": "keys", "event3": "pointer"}, "%s %s" % (kp, grabs()))
check("app page: Star Citizen while the game is focused", (st("app_page") or {}).get("id") == "sc", st("app_page"))
u0 = len(uout())
tap(NAGA_KEYS2, THUMB[10], held=0.2)
time.sleep(0.2)
check("a keypad key on the Naga's second keys part works too (10 gives Tab)",
      [l for l in uouts_since(u0) if not l.startswith("mouse 2")] == ["keyboard 1 15 1", "keyboard 1 15 0"],
      str(uouts_since(u0)))


def keypad_lines(lines):
    return [l for l in lines if l.startswith("keypad ")]


def scroll_lines(lines, direction=None):
    return [l for l in lines if l.startswith("mouse 2 8 ") and (direction is None or l.endswith(" %d" % direction))]


def apps():
    return json.loads(json.dumps((status() or {}).get("settings", {}).get("apps") or []))


def set_apps(a):
    return command("set apps %s" % json.dumps(a))


# 2-2: blocked keys
u0 = len(uout())
for n in (1, 2, 3, 4, 5, 6, 7, 8, 11):
    tap(NAGA_KEYS, THUMB[n], held=0.03)
time.sleep(0.3)
check("2-2 in the game keypad 1-8 and 11 send nothing (R15)",
      [l for l in uouts_since(u0) if not l.startswith("mouse 2 0 ") and not l.startswith("mouse 2 1 ")] == [],
      str(uouts_since(u0)))

# 2-3: scrolling
u0 = len(uout())
key(NAGA_KEYS, THUMB[9], 1)
time.sleep(1.0)
key(NAGA_KEYS, THUMB[9], 0)
t_rel = len(uout())
time.sleep(0.6)
ups = scroll_lines(uouts_since(u0), 1)
check("2-3 holding 9 scrolls up at the set speed (9/s) (R14)", 8 <= len(ups) <= 11 and
      "mouse 2 11 120" in uouts_since(u0), "%d clicks" % len(ups))
check("2-3 it stops the moment 9 is let go", scroll_lines(uout()[t_rel:]) == [], str(scroll_lines(uout()[t_rel:])))
u0 = len(uout())
key(NAGA_KEYS, THUMB[12], 1); time.sleep(0.5); key(NAGA_KEYS, THUMB[12], 0)
time.sleep(0.2)
check("2-3 holding 12 scrolls down", 4 <= len(scroll_lines(uouts_since(u0), -1)) <= 6 and
      not scroll_lines(uouts_since(u0), 1), str(len(scroll_lines(uouts_since(u0), -1))))
u0 = len(uout())
key(NAGA_KEYS, THUMB[9], 1); key(NAGA_KEYS, THUMB[12], 1)
time.sleep(0.6)
key(NAGA_KEYS, THUMB[9], 0); key(NAGA_KEYS, THUMB[12], 0)
time.sleep(0.2)
check("2-3 9 and 12 together: no scrolling", len(scroll_lines(uouts_since(u0))) <= 1, str(scroll_lines(uouts_since(u0))))

# 2-1 on the real engine: a stuttering button 12
u0 = len(uout())
key(NAGA_KEYS, THUMB[12], 1); time.sleep(0.4)
key(NAGA_KEYS, THUMB[12], 0); time.sleep(0.03); key(NAGA_KEYS, THUMB[12], 1)             # a 30 ms blip
time.sleep(0.57)
key(NAGA_KEYS, THUMB[12], 0)
time.sleep(0.3)
downs = len(scroll_lines(uouts_since(u0), -1))
check("worn button 12: a 30 ms blip is smoothed over (scrolls as if held 1 s)", 8 <= downs <= 11 and
      (st("naga_live") or {}).get("stutters", 0) >= 1, "%d clicks, %s" % (downs, st("naga_live")))

# 2-4: speed (1.2.0: each binding's own repeat speed, on the app page)
for speed, lo, hi in ((1, 1, 2), (40, 36, 44)):
    a = apps()
    a[1]["bindings"]["t9"]["rate"] = speed
    r = set_apps(a)
    u0 = len(uout())
    key(NAGA_KEYS, THUMB[9], 1); time.sleep(1.0); key(NAGA_KEYS, THUMB[9], 0)
    time.sleep(0.2)
    n = len(scroll_lines(uouts_since(u0), 1))
    check("2-4 repeat speed %d: %d clicks in 1 s (%s)" % (speed, n, r), lo <= n <= hi)
a = apps()
a[1]["bindings"]["t9"]["rate"] = 9
set_apps(a)

# 2-5: Tab
u0 = len(uout())
key(NAGA_KEYS, THUMB[10], 1); time.sleep(0.3); key(NAGA_KEYS, THUMB[10], 0)
time.sleep(0.2)
check("2-5 keypad 10 gives Tab, held as long as the button (R15)",
      [l for l in uouts_since(u0) if not l.startswith("mouse 2")] == ["keyboard 1 15 1", "keyboard 1 15 0"],
      str(uouts_since(u0)))

# 1.3.0: the K100 keys through the app page (Keyboard (K100))
check("1.3.0 G2 not set up until it sends F16", "kG2" not in (st("k100_seen") or []), str(st("k100_seen")))
u0 = len(uout())
tap(K100, core.KEY_F16)
time.sleep(0.3)
check("1.3.0 G2 sending F16 counts as set up; on the Star Citizen page it does nothing yet",
      "kG2" in (st("k100_seen") or []) and [l for l in uouts_since(u0) if not l.startswith("mouse 2")] == [],
      "%s %s" % (st("k100_seen"), uouts_since(u0)))
check("1.3.0 the set-up keys are remembered on disk", os.path.exists(os.path.join(
    HOME, ".local", "state", "versebind", "k100-keys-seen.json")))
a = apps()
check("1.3.0 the Star Citizen page has NumLk/G3/G4 as Click & Hold, sprint, anti-AFK (as before 1.3.0)",
      a[1]["keys"]["kNumLk"]["action"] == "click_hold" and a[1]["keys"]["kG3"]["action"] == "sprint" and
      a[1]["keys"]["kG4"]["action"] == "antiafk" and a[0]["keys"]["kG3"]["do"] == "pass", str(a[1].get("keys")))
a[1]["keys"]["kG2"] = {"do": "key", "keys": [15]}
set_apps(a)
time.sleep(0.3)
u0 = len(uout())
key(K100, core.KEY_F16, 1); time.sleep(0.3); key(K100, core.KEY_F16, 0)
time.sleep(0.2)
check("1.3.0 G2 bound to Tab on the Star Citizen page gives Tab, held as long as the key",
      [l for l in uouts_since(u0) if not l.startswith("mouse 2")] == ["keyboard 1 15 1", "keyboard 1 15 0"],
      str(uouts_since(u0)))
a[1]["keys"]["kG2"] = {"do": "pass"}
set_apps(a)
time.sleep(0.3)

# 2-6: tilt in the game
u0 = len(uout())
key(NAGA_KEYS, TILT_L, 1)
time.sleep(0.6)
held_mid = "mouse 1 274 1" in uouts_since(u0) and "mouse 1 274 0" not in uouts_since(u0)
for _ in range(5):
    key(NAGA_KEYS, TILT_L, 2); time.sleep(0.03)
key(NAGA_KEYS, TILT_L, 0)
time.sleep(0.2)
lines = [l for l in uouts_since(u0) if not l.startswith("mouse 2")]
check("2-6 tilt in the game: middle click held while tilted (R34)",
      held_mid and lines == ["mouse 1 274 1", "mouse 1 274 0"], str(lines))
u0 = len(uout())
key(NAGA_KEYS, TILT_R, 1); time.sleep(0.2); key(NAGA_KEYS, TILT_R, 0)
time.sleep(0.2)
check("2-6 tilt right in the game: middle click",
      [l for l in uouts_since(u0) if not l.startswith("mouse 2")] == ["mouse 1 274 1", "mouse 1 274 0"])

# 2-12: leaving while scrolling
u0 = len(uout())
key(NAGA_KEYS, THUMB[9], 1)
time.sleep(0.5)
focus(KON)
t_out = len(uout())
time.sleep(0.6)
key(NAGA_KEYS, THUMB[9], 2)
key(NAGA_KEYS, THUMB[9], 0)
time.sleep(0.3)
check("2-12 Alt+Tab out while holding 9: scrolling stops, no stray 9 typed (R8)",
      len(scroll_lines(uouts_since(u0))) >= 3 and len(scroll_lines(uout()[t_out + 1:])) == 0 and
      "keyboard 1 10 1" not in uouts_since(u0), str(uouts_since(t_out)))

# 2-12 redo (Nov 19): Alt+Tab while holding 9 - KDE keeps the game focused while the switcher is open
focus(GAME); wait(lambda: st("profile") == "Star Citizen", 3)
u0 = len(uout())
key(NAGA_KEYS, THUMB[9], 1)
time.sleep(0.4)
key(K100, 56, 1); key(K100, 15, 1)                                          # Alt+Tab on the K100
t_tab = len(uout())
time.sleep(0.8)                                                             # switcher open: game still focused
check("2-12 Alt+Tab while holding 9: scrolling stops at once, even with the game still focused",
      len(scroll_lines(uouts_since(u0))) >= 2 and scroll_lines(uout()[t_tab + 1:]) == [] and st("game") == "focused",
      str(uout()[t_tab:t_tab + 4]))
key(K100, 15, 0); key(K100, 56, 0)
focus(KON)
key(NAGA_KEYS, THUMB[9], 0)
time.sleep(0.3)
check("2-12 and no stray 9 after Alt+Tab", "keyboard 1 10 1" not in uouts_since(u0))
u0 = len(uout())
focus(GAME); wait(lambda: st("profile") == "Star Citizen", 3)
key(NAGA_KEYS, THUMB[9], 1); time.sleep(0.3); key(NAGA_KEYS, THUMB[9], 0)
time.sleep(0.1)
check("2-12 scrolling works again after the Alt+Tab", len(scroll_lines(uouts_since(u0), 1)) >= 2)
focus(KON); time.sleep(0.5)
check("app page: Desktop with Konsole focused", (st("app_page") or {}).get("id") == "desktop", st("app_page"))

# 2-8: keypad on the desktop (Konsole focused): the Desktop page types 1-9, 0, - and =
u0 = len(uout())
for n in range(1, 13):
    tap(NAGA_KEYS, THUMB[n], held=0.02)
time.sleep(0.3)
want = []
for n in range(1, 13):
    want += ["keyboard 1 %d 1" % (n + 1), "keyboard 1 %d 0" % (n + 1)]
got = [l for l in uouts_since(u0) if l.startswith("keyboard ")]
check("2-8 on the desktop the keypad types 1-9, 0, - and = (Desktop page)",
      got == want and not scroll_lines(uouts_since(u0)) and not keypad_lines(uouts_since(u0)), str(got[:6]))


def tilt(code, held=0.4):
    key(NAGA_KEYS, code, 1)
    t_end = time.time() + held
    while time.time() < t_end:
        time.sleep(0.033)
        key(NAGA_KEYS, code, 2)
    key(NAGA_KEYS, code, 0)
    time.sleep(0.2)


# 2-10: tilt in Konsole
u0 = len(uout())
tilt(TILT_L, held=2.0)
tilt(TILT_R, held=0.3)
lines = [l for l in uouts_since(u0) if not l.startswith("mouse 2")]
check("2-10 in Konsole: one Ctrl+Shift+C held 2 s, one Ctrl+Shift+V; no bare Ctrl+C (R35)", lines == [
    "keyboard 1 29 1", "keyboard 1 42 1", "keyboard 1 46 1", "keyboard 1 46 0", "keyboard 1 42 0", "keyboard 1 29 0",
    "keyboard 1 29 1", "keyboard 1 42 1", "keyboard 1 47 1", "keyboard 1 47 0", "keyboard 1 42 0", "keyboard 1 29 0"],
    str(lines))

# 2-9: tilt on the desktop in an ordinary app
focus(DOLPHIN)
time.sleep(0.3)
u0 = len(uout())
tilt(TILT_L, held=2.0)
tilt(TILT_R, held=2.0)
lines = [l for l in uouts_since(u0) if not l.startswith("mouse 2")]
check("2-9 in an app: tilt left copies once, tilt right pastes once, each held 2 s (R35)", lines == [
    "keyboard 1 29 1", "keyboard 1 46 1", "keyboard 1 46 0", "keyboard 1 29 0",
    "keyboard 1 29 1", "keyboard 1 47 1", "keyboard 1 47 0", "keyboard 1 29 0"], str(lines))

# 2-11 (1.2.0): the Desktop page's tilt as a plain key combination, held while tilted
a = apps()
a[0]["bindings"]["tl"] = {"do": "key", "keys": [29, 46]}
set_apps(a)
u0 = len(uout())
tilt(TILT_L, held=0.1)
lines = [l for l in uouts_since(u0) if not l.startswith("mouse 2")]
check("2-11 tilt bound to Ctrl+C: held while tilted, let go in reverse", lines == [
    "keyboard 1 29 1", "keyboard 1 46 1", "keyboard 1 46 0", "keyboard 1 29 0"], str(lines))
a[0]["bindings"]["tl"] = {"do": "action", "action": "copy"}
set_apps(a)

# 2-15 (1.2.0): a key VerseBind's layout never sends (the factory 1) is passed on and the layout checked
nn = len(open(os.path.join(HOME, ".local", "state", "versebind", "versebind.log")).read())
u0 = len(uout())
tap(NAGA_KEYS, 2, held=0.03)
time.sleep(0.4)
log_now = open(os.path.join(HOME, ".local", "state", "versebind", "versebind.log")).read()[nn:]
check("2-15 an unexpected keypad key: passed on, and the layout is checked again",
      keypad_lines(uouts_since(u0)) == ["keypad 1 2 1", "keypad 1 2 0"] and "never sends" in log_now,
      str(uouts_since(u0)))

# 2-16: anti-AFK sees the Naga keypad
focus(GAME); wait(lambda: st("profile") == "Star Citizen", 3)
command("antiafk on")
time.sleep(3.0)
tap(NAGA_KEYS, THUMB[1], held=0.03)                                         # keypad 1 (blocked in the game)
time.sleep(0.2)
a = st("afk")
check("2-16 a keypad press restarts the anti-AFK countdown (R37)", a["state"] == "countdown" and a["next_s"] >= 9.5,
      str(a))
command("antiafk off")

# ======================= 1.2.0: the mouse over USB (pretend Naga) =======================
print("\n----- 1.2.0 mouse -----", flush=True)
m = st("mouse") or {}
fn = fake_naga.load(FAKE_NAGA)
check("mouse found over USB, VerseBind profile active", m.get("state") == "connected" and m.get("active") == 2,
      str({k: m.get(k) for k in ("state", "text", "active")}))
# 1.5.2 (public build): writing to the mouse's memory is off by default: the integrity check only reports
check("1.5.2 writing off by default: the integrity check reports, nothing is written",
      st("settings").get("mouse_write_memory") is False and (m.get("integrity") or {}).get("state") == "not written"
      and not fn.get("writes") and fn["profiles"]["2"]["normal"]["40"][:4] != [2, 2, 0, 0x68],
      str(m.get("integrity")))
r = command("mouse factory-reset")
wait(lambda: ((st("mouse") or {}).get("result") or {}).get("job") == "factory-reset")
res = (st("mouse") or {}).get("result") or {}
check("1.5.2 writing off: a Danger zone command is refused, nothing written",
      res.get("ok") is False and "switched off" in (res.get("text") or "") and not fake_naga.load(FAKE_NAGA).get("writes"),
      str(res))
check("1.5.2 writing turned on", command("set mouse_write_memory true") == "ok")
command("mouse check")
wait(lambda: ((st("mouse") or {}).get("integrity") or {}).get("state") == "repaired", 10)
m = st("mouse") or {}
fn = fake_naga.load(FAKE_NAGA)
elog = open(os.path.join(HOME, ".local", "state", "versebind", "versebind.log")).read()
check("integrity check at start: the factory layout was replaced by VerseBind's (14 buttons)",
      "integrity check: VerseBind's layout put back on 14 buttons" in elog and
      (m.get("integrity") or {}).get("state") in ("ok", "repaired") and
      fn["profiles"]["2"]["normal"]["40"][:4] == [2, 2, 0, 0x68] and fn["profiles"]["2"]["normal"]["34"][:4] ==
      [2, 2, 0, 0x64], str(m.get("integrity")))
check("a backup was saved before writing", len(os.listdir(os.path.join(HOME, ".local", "share", "versebind",
                                                                      "naga-backups"))) >= 1)
check("the other profiles were never written", not [w for w in fn.get("writes", []) if w[1] != 2], str(fn.get("writes")))
check("names read, never written", m.get("names", {}).get("3") == "Windows" and
      not [l for l in fn["log"] if l.startswith("05/08")])
focus(GAME)
check("game focused: the Star Citizen page's lighting on the live profile (static blue)",
      wait(lambda: fake_naga.load(FAKE_NAGA)["live"]["light"].get("04", [])[:7] == [1, 0, 0, 1, 0x4d, 0x9b, 0xff], 3),
      str(fake_naga.load(FAKE_NAGA)["live"]["light"]))
focus(KON)
check("desktop focused: the Desktop page's spectrum lighting",
      wait(lambda: fake_naga.load(FAKE_NAGA)["live"]["light"].get("04", [])[:1] == [3], 3))
check("live DPI 800 (stage 2), stored profile untouched by the focus changes",
      fake_naga.load(FAKE_NAGA)["live"]["dpi"] == 800 and (st("mouse") or {}).get("live", {}).get("dpi") == 800)
fn = fake_naga.load(FAKE_NAGA)
fn["active"] = 3
fake_naga.save(FAKE_NAGA, fn)
check("mouse moved to profile 3 (Windows): put back on the VerseBind profile, with the 5 s message",
      wait(lambda: fake_naga.load(FAKE_NAGA)["active"] == 2, 6) and
      wait(lambda: "Windows" in (((st("mouse") or {}).get("message") or {}).get("text") or ""), 2),
      str((st("mouse") or {}).get("message")))
# a thumb bound to DPI: next stage, live
a = apps()
a[0]["bindings"]["t1"] = {"do": "dpi", "step": "next"}
set_apps(a)
tap(NAGA_KEYS, THUMB[1])
check("a thumb bound to Changes DPI: next stage (1600), live only",
      wait(lambda: fake_naga.load(FAKE_NAGA)["live"]["dpi"] == 1600, 3), str(fake_naga.load(FAKE_NAGA)["live"]))
# the wheel click bound: the pointer part is taken over, movement passed on unchanged
a[0]["bindings"]["t1"] = {"do": "key", "keys": [2]}
a[0]["bindings"]["wc"] = {"do": "key", "keys": [15]}
set_apps(a)
check("a page binds the wheel click: the pointer part is taken over",
      wait(lambda: "grab %s/event3" % DEV in grabs(), 3) and st("naga_pointer") is True, str(grabs()[-3:]))
u0 = len(uout())
send(NAGA_MOUSE, [(2, core.REL_X, 7), (2, core.REL_Y, -3)])
key(NAGA_MOUSE, core.BTN_MIDDLE, 1); key(NAGA_MOUSE, core.BTN_MIDDLE, 0)
key(NAGA_MOUSE, core.BTN_LEFT, 1); key(NAGA_MOUSE, core.BTN_LEFT, 0)
send(NAGA_MOUSE, [(2, core.REL_WHEEL, 1), (2, core.REL_WHEEL_HI_RES, 120)])
time.sleep(0.3)
lines = uouts_since(u0)
check("movement and the left button passed on unchanged; the wheel click gives Tab; the wheel scrolls", lines == [
    "mouse 2 0 7", "mouse 2 1 -3", "keyboard 1 15 1", "keyboard 1 15 0", "mouse 1 272 1", "mouse 1 272 0",
    "mouse 2 8 1", "mouse 2 11 120"], str(lines))
a[0]["bindings"]["wc"] = {"do": "pass"}
set_apps(a)
check("no page binds them any more: the pointer part is given back",
      wait(lambda: grabs()[-1:] == ["ungrab %s/event3" % DEV], 3) and st("naga_pointer") is False, str(grabs()[-2:]))
r = command("mouse remove-windows")
check("Remove Windows profiles: only the VerseBind profile is left",
      r.startswith("ok") and wait(lambda: sorted(fake_naga.load(FAKE_NAGA)["profiles"]) == ["2"], 6),
      str(sorted(fake_naga.load(FAKE_NAGA)["profiles"])))
r = command("mouse add-profile")
check("Add a factory profile: placed in the first free place",
      wait(lambda: sorted(fake_naga.load(FAKE_NAGA)["profiles"]) == ["1", "2"], 6))
focus(GAME); wait(lambda: st("profile") == "Star Citizen", 3)

# 2-14: replug
write_devices(naga=False)
check("2-14 Naga unplugged: noticed, keypad let go", wait(lambda: st("naga") is False, 4) and
      set(grabs()[-2:]) == {"ungrab %s/event4" % DEV, "ungrab %s/event5" % DEV}, str(grabs()[-2:]))
write_devices(naga=True)
check("2-14 plugged back in: taken over again", wait(lambda: (st("naga_keypad") or {}).get("taken_over"), 5) and
      set(grabs()[-2:]) == {"grab %s/event4" % DEV, "grab %s/event5" % DEV})
u0 = len(uout())
key(NAGA_KEYS, THUMB[9], 1); time.sleep(0.3); key(NAGA_KEYS, THUMB[9], 0)
time.sleep(0.2)
check("2-14 scrolling works again in the game", len(scroll_lines(uouts_since(u0), 1)) >= 2)

# 2-13: emergency stop while scrolling and Tab held: everything let go, keypad given back
key(NAGA_KEYS, THUMB[9], 1); key(NAGA_KEYS, THUMB[10], 1)
time.sleep(0.3)
u0 = len(uout())
eng.send_signal(signal.SIGTERM)
check("2-13 emergency stop: engine exits 0", eng.wait(3) == 0)
check("2-13 Tab let go and the keypad given back to the mouse (R9, R30)",
      "keyboard 1 15 0" in uouts_since(u0) and
      set(grabs()[-2:]) == {"ungrab %s/event4" % DEV, "ungrab %s/event5" % DEV}, str(uouts_since(u0)[-6:]))
key(NAGA_KEYS, THUMB[9], 0); key(NAGA_KEYS, THUMB[10], 0)
env2 = dict(env, HOME=HOME)
subprocess.run([sys.executable, os.path.join(SRC, "versebind_naga.py"), "estop-light"], env=env2, timeout=10)
check("emergency stop light: every zone pulses red (live profile)",
      all(fake_naga.load(FAKE_NAGA)["live"]["light"].get(z, [])[:7] == [2, 1, 0, 1, 255, 0, 0] for z in ("01", "04", "10")),
      str(fake_naga.load(FAKE_NAGA)["live"]["light"]))

# ---- clean quit: everything let go, no anti-AFK restored next time ----
eng = start_engine()
wait(lambda: status() is not None, 10)
wait(lambda: st("profile") == "Star Citizen", 4)
tap(K100, core.KEY_F15)
wait(lambda: st("held_click"), 2)
command("quit")
check("quit: engine exits with code 0", eng.wait(5) == 0)
check("quit: held click let go and devices removed cleanly", "mouse 1 272 0" in uout()[-8:] and
      uout()[-1].startswith("destroy"), str(uout()[-4:]))
check("quit: anti-AFK state removed", not os.path.exists(os.path.join(T, "versebind", "antiafk.json")))
eng = start_engine()
wait(lambda: status() is not None, 10)
check("after a clean quit: not flagged, anti-AFK off (R16)", st("restarted_after_problem") is False and
      st("afk") == {"state": "off"})
# --- 1.4.0: backups, restore, undo, flash toggle ---
r = command("backup now")
bk = os.path.join(HOME, "VerseBind", "Backups")
check("1.4.0 backup now: a file in ~/VerseBind/Backups", r.startswith("ok") and any(
    n.endswith(".vbbackup") and "(made by you)" in n for n in os.listdir(bk)), r)
apps0 = st("settings")["apps"]
apps1 = json.loads(json.dumps(apps0))
apps1[1]["bindings"]["t5"] = {"do": "keylock", "keys": [17], "layer": "normal"}
check("1.4.0 a new kind is accepted (key lock on Thumb 5)", command("set apps %s" % json.dumps(apps1)) == "ok")
check("1.4.0 a change schedules an automatic backup", (st("backups") or {}).get("pending") is True)
newest = sorted(n for n in os.listdir(bk) if "(made by you)" in n)[-1]
r = command("backup restore %s" % json.dumps({"file": os.path.join(bk, newest), "parts": {"mouse": True}}))
check("1.4.0 restore the mouse part brings Thumb 5 back", r.startswith("ok") and
      st("settings")["apps"][1]["bindings"]["t5"] == apps0[1]["bindings"]["t5"], r)
check("1.4.0 a backup of how things were is made first", any("(before a restore)" in n for n in os.listdir(bk)))
r = command("backup undo")
check("1.4.0 undo the last restore puts the key lock back", r.startswith("ok") and
      st("settings")["apps"][1]["bindings"]["t5"]["do"] == "keylock", r)
check("1.4.0 flash-lights off when not flashing is fine", command("flash-lights off") == "ok")
# 1.5.1 (Dec 1): Status > Right now > Application, from the focus script's list of open windows
_apps = apps()
_extra = [p for p in _apps if p["id"] not in ("desktop", "sc")]
set_apps(_apps + ([] if _extra else [dict(_apps[1], id="ff", name="Firefox", window="firefox", antiafk=False)]))
bus.get_object("org.versebind.Engine", "/Engine", introspect=False).Report(
    json.dumps({"kind": "windows", "list": ["Firefox", "org.kde.dolphin"]}), dbus_interface="org.versebind.Engine")
focus(DOLPHIN)
_ok = wait(lambda: any(r["id"] == "ff" and r["state"] == "running" for r in (st("apps_state") or [])), 3)
_rows = st("apps_state") or []
check("1.5.1 Application lines: every app page but Desktop, an open app shows running",
      _ok and all(r["id"] != "desktop" for r in _rows) and any(r["id"] == "sc" for r in _rows), str(_rows))
bus.get_object("org.versebind.Engine", "/Engine", introspect=False).Report(
    json.dumps({"kind": "windows", "list": ["org.kde.dolphin"]}), dbus_interface="org.versebind.Engine")
check("1.5.1 a closed app shows not running",
      wait(lambda: any(r["id"] == "ff" and r["state"] == "not running" for r in (st("apps_state") or [])), 3))
eng.send_signal(signal.SIGTERM)
check("SIGTERM (emergency stop / systemctl stop) exits 0 within 2 s", eng.wait(2) == 0)

subprocess.run(["sh", "-c", open(os.path.join(SRC, "versebind_estop.sh")).read().split("gdbus call", 1)[1].split(">/dev/null")[0]
                .replace("\\\n", " ").join(["gdbus call", ""])], env=env, timeout=10)
check("emergency-stop notification is critical", wait(lambda: "urgency VerseBind stopped 2" in notes(), 3))
log = open(os.path.join(HOME, ".local", "state", "versebind", "versebind.log")).read()
check("log exists and has no tracebacks", "Traceback" not in log and "Internal error" not in log)
_typing = "\n".join(l for l in log.splitlines() if " page" not in l)   # 1.4.0: a page's binding text may name a key
check("log never names ordinary keys (R41)", " W " not in _typing and "key 30" not in _typing and "(A)" not in _typing)
print("\n----- engine log (end) -----\n" + log[-5000:])
print("\n%d passed, %d failed" % (sum(1 for r in RESULTS if r[0]), sum(1 for r in RESULTS if not r[0])))
ckb.kill(); fakes.kill(); game.kill()
sys.exit(0 if all(r[0] for r in RESULTS) else 1)
