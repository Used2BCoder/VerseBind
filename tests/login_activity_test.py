import os, sys, subprocess, time, tempfile, json
T = tempfile.mkdtemp(); RT = tempfile.mkdtemp()
os.makedirs(T + "/.config/versebind")
if os.path.exists("/tmp/act.out"): os.remove("/tmp/act.out")
fa = subprocess.Popen([sys.executable, "tests/fake_activity_manager.py"])
fk = subprocess.Popen([sys.executable, "tests/fakes.py", T + "/notes"])
time.sleep(1.5)
env = dict(os.environ, HOME=T, XDG_RUNTIME_DIR=RT, VERSEBIND_TEST_AS_ROOT="1")
def run(secs):
    e = subprocess.Popen([sys.executable, "src/versebind_engine.py"], env=env, stderr=subprocess.DEVNULL)
    time.sleep(secs); e.terminate(); e.wait(5)
run(14)       # first start since login: should switch Gaming -> Main
first = open("/tmp/act.out").read() if os.path.exists("/tmp/act.out") else ""
os.remove("/tmp/act.out") if os.path.exists("/tmp/act.out") else None
run(7)        # a restart in the same session: must NOT switch
second = open("/tmp/act.out").read() if os.path.exists("/tmp/act.out") else ""
log = open(T + "/.local/state/versebind/versebind.log").read()
print("first run switched:", repr(first)); print("second run switched:", repr(second))
print("\n".join(l for l in log.splitlines() if "Login" in l or "Engine started" in l))
fa.kill(); fk.kill()
