import os, sys, subprocess, time, tempfile, socket, threading, json, dbus
T = tempfile.mkdtemp(); RT = tempfile.mkdtemp(); os.makedirs(T + "/.config/versebind")
notes = T + "/notes"; ln = T + "/logind"
fk = subprocess.Popen([sys.executable, "tests/fakes.py", notes])
lg = subprocess.Popen([sys.executable, "tests/fake_logind.py", ln])
time.sleep(1.5)
ns = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); ns.bind(T + "/n.sock"); ns.settimeout(0.2)
msgs = []
def rd():
    while True:
        try: msgs.append(ns.recv(512).decode())
        except socket.timeout: pass
threading.Thread(target=rd, daemon=True).start()
env = dict(os.environ, HOME=T, XDG_RUNTIME_DIR=RT, VERSEBIND_TEST_AS_ROOT="1", NOTIFY_SOCKET=T + "/n.sock", WATCHDOG_USEC="5000000")
e = subprocess.Popen([sys.executable, "src/versebind_engine.py"], env=env, stderr=subprocess.DEVNULL); time.sleep(2.5)
s = dbus.SystemBus().get_object("org.freedesktop.login1", "/org/freedesktop/login1", introspect=False)
s.Emit(True, dbus_interface="test.Sleep"); time.sleep(1)
s.Emit(False, dbus_interface="test.Sleep"); time.sleep(4)
usec = [m for m in msgs if "WATCHDOG_USEC" in m]
print("watchdog changes:", [m.split("WATCHDOG_USEC=")[1] for m in usec])
print("logind calls:", open(ln).read().split("\n")[1:-1])
log = open(T + "/.local/state/versebind/versebind.log").read()
print("\n".join(l[20:] for l in log.splitlines() if "sleep" in l.lower() or "woke" in l or "Focus script" in l))
e.terminate(); print("engine exit:", e.wait(5)); fk.kill(); lg.kill()
