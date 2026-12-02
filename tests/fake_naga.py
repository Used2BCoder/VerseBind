"""A pretend Naga Left-Handed for Claude's tests (1.2.0): answers the Razer feature reports the way the
real mouse did in the Nov 23-25 tests (lighting replies carry 00 as the profile byte, a name record
only on Synapse-named profiles, 22 buttons, five profiles). Its state lives in a JSON file so the
engine (another process) and the test can share it.

Mind the lesson of Nov 25: this mouse behaves as I assume the real one does. Anything only proven
here is listed as UNTESTED in versebind_naga.py."""
import json
import os
import time

BUTTONS = [0x01, 0x02, 0x03, 0x09, 0x0A, 0x0B, 0x0C, 0x0E, 0x34, 0x35] + list(range(0x40, 0x4C))


def factory_profile(name=None):
    import versebind_naga as vn
    return {
        "normal": {"%02x" % b: [r[0], r[1]] + list(r[2]) for b, r in vn.FACTORY_BUTTONS.items()},
        "hypershift": {"%02x" % b: [r[0], r[1]] + list(r[2]) for b, r in vn.FACTORY_BUTTONS.items()},
        "stages": [3, 400, 800, 1600, 3200, 6400], "dpi": 1600, "polling": 1,
        "light": {"01": [3, 0, 0x28, 0], "04": [3, 0, 0x28, 0], "10": [3, 0, 0x28, 0]},
        "bright": {"01": 255, "04": 255, "10": 255}, "name": name,
    }


def new_state(names=("", "VerseBind", "Windows", "Star Citizen", "")):
    st = {"present": True, "active": 2, "profiles": {}, "live": {"dpi": 800, "light": {}, "bright": {}},
          "log": [], "refuse": []}
    for i, n in enumerate(names, 1):
        st["profiles"][str(i)] = factory_profile(n or None)
    return st


def save(path, st):
    tmp = path + ".new"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, path)


def load(path):
    with open(path) as f:
        return json.load(f)


class FakeHid:
    def __init__(self, path):
        self.path = path
        self.reply = bytes(90)
        if not os.path.exists(path):
            save(path, new_state())

    def present(self):
        try:
            return load(self.path).get("present", True)
        except (OSError, ValueError):
            return False

    def close(self):
        pass

    def send_feature_report(self, data):
        r = bytes(data[1:])
        size, cls, cid = r[5], r[6], r[7]
        args = r[8:8 + 80]
        st = load(self.path)
        st["log"] = (st.get("log") or [])[-200:] + ["%02x/%02x %s" % (cls, cid, args[:12].hex())]
        status, out = 0x02, bytearray(80)
        try:
            status, data_out = self.handle(st, cls, cid, size, args)
            out[:len(data_out)] = data_out
        except KeyError:
            status = 0x03
        if "%02x/%02x" % (cls, cid) in (st.get("refuse") or []):
            status = 0x03
        save(self.path, st)
        rep = bytearray(90)
        rep[0] = status
        rep[1] = r[1]
        rep[5] = size
        rep[6], rep[7] = cls, cid
        rep[8:88] = out
        self.reply = bytes(rep)
        return len(data)

    def get_feature_report(self, report_id, length):
        return [0] + list(self.reply)

    # ---- the commands ----
    def handle(self, st, cls, cid, size, a):
        P = st["profiles"]
        if not st.get("present", True):
            raise OSError(19, "No such device")
        if (cls, cid) == (0x00, 0x81):
            return 2, [1, 0]
        if (cls, cid) == (0x05, 0x80):
            return 2, [len(P)]
        if (cls, cid) == (0x05, 0x81):
            ids = sorted(int(k) for k in P)
            return 2, [5] + ids
        if (cls, cid) == (0x05, 0x84):
            return 2, [st["active"]]
        if (cls, cid) == (0x05, 0x04):
            if str(a[0]) not in P:
                return 3, []
            st["active"] = a[0]
            return 2, [a[0]]
        if (cls, cid) == (0x05, 0x02):
            if str(a[0]) not in P and len(P) < 5:
                P[str(a[0])] = factory_profile()
            return 2, [a[0]]
        if (cls, cid) == (0x05, 0x03):
            if len(P) > 1:
                P.pop(str(a[0]), None)
            return 2, [a[0]]
        if (cls, cid) == (0x05, 0x88):
            p = P[str(a[0])]
            if not p.get("name"):
                return 3, []
            off = (a[1] << 8) | a[2]
            rec = (bytes(range(16)) + p["name"].encode() + bytes(250))[:250]
            return 2, [a[0], a[1], a[2], 0, 0xFA] + list(rec[off:off + 75])
        if (cls, cid) == (0x02, 0x84):
            return 2, [len(BUTTONS)] + BUTTONS
        if (cls, cid) == (0x02, 0x8E):
            p, layer, off = a[0], a[1], a[2]
            table = P[str(p)]["hypershift" if layer else "normal"]
            body = [p, layer, off]
            for b in BUTTONS[off:off + 9]:
                body += [b] + table["%02x" % b]
            return 2, body
        if (cls, cid) == (0x02, 0x0C):
            p, b, layer = a[0], a[1], a[2]
            table = P[str(p)]["hypershift" if layer else "normal"]
            if size == 0x03:
                table["%02x" % b] = [0, 0, 0, 0, 0, 0, 0]
            else:
                table["%02x" % b] = list(a[3:10])
            st.setdefault("writes", []).append(["button", p, b])
            return 2, list(a[:10])
        if (cls, cid) == (0x04, 0x85):
            d = st["live"]["dpi"] if a[0] == 0 else P[str(a[0])]["dpi"]
            return 2, [a[0], d >> 8, d & 255, d >> 8, d & 255, 0, 0]
        if (cls, cid) == (0x04, 0x05):
            d = (a[1] << 8) | a[2]
            if a[0] == 0:
                st["live"]["dpi"] = d
            else:
                P[str(a[0])]["dpi"] = d
            return 2, list(a[:7])
        if (cls, cid) == (0x04, 0x86):
            s = P[str(a[0])]["stages"]
            out = [a[0], s[0], len(s) - 1]
            for i, d in enumerate(s[1:]):
                out += [i + 1, d >> 8, d & 255, d >> 8, d & 255, 0, 0]
            return 2, out
        if (cls, cid) == (0x04, 0x06):
            n = a[2]
            P[str(a[0])]["stages"] = [a[1]] + [(a[4 + 7 * i] << 8) | a[5 + 7 * i] for i in range(n)]
            st.setdefault("writes", []).append(["stages", a[0]])
            return 2, list(a[:0x26])
        if (cls, cid) == (0x00, 0x8E):
            return 2, [a[0], P[str(a[0])]["polling"]]
        if (cls, cid) == (0x00, 0x0E):
            P[str(a[0])]["polling"] = a[1]
            st.setdefault("writes", []).append(["polling", a[0]])
            return 2, [a[0], a[1]]
        if (cls, cid) == (0x0F, 0x82):
            z = "%02x" % a[1]
            light = st["live"]["light"].get(z, [3, 0, 0x28, 0]) if a[0] == 0 else P[str(a[0])]["light"][z]
            return 2, [0, a[1]] + light + [0] * (10 - len(light))
        if (cls, cid) == (0x0F, 0x02):
            z = "%02x" % a[1]
            body = list(a[2:size])
            if a[0] == 0:
                st["live"]["light"][z] = body
            else:
                P[str(a[0])]["light"][z] = body
            return 2, list(a[:size])
        if (cls, cid) == (0x0F, 0x84):
            z = "%02x" % a[1]
            b = st["live"]["bright"].get(z, 255) if a[0] == 0 else P[str(a[0])]["bright"][z]
            return 2, [a[0], a[1], b]
        if (cls, cid) == (0x0F, 0x04):
            z = "%02x" % a[1]
            if a[0] == 0:
                st["live"]["bright"][z] = a[2]
            else:
                P[str(a[0])]["bright"][z] = a[2]
            return 2, list(a[:3])
        return 5, []


def sleep_short():
    time.sleep(0)
