#!/usr/bin/env python3
"""1.5.2 (the public build; privacy test changed in 1.5.3): writing to the mouse's memory is off by default,
the USB-ID guard, the settings migration for installs that already wrote to their mouse, the location-independent
launcher, and no personal details in the shipped files.  Run: python3 tests/test_152.py"""
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REAL_HOME = os.path.expanduser("~")          # 1.5.3: read before HOME is pointed at a throwaway folder
HOME = tempfile.mkdtemp(prefix="vb152-home-")
os.environ["HOME"] = HOME
STATE = os.path.join(HOME, "naga.json")
os.environ["VERSEBIND_FAKE_NAGA"] = STATE
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, HERE)

import versebind_core as core  # noqa: E402
import versebind_naga as vn  # noqa: E402
import fake_naga  # noqa: E402


def fresh_mouse():
    fake_naga.save(STATE, fake_naga.new_state())


class Settings(unittest.TestCase):
    def test_default_off(self):
        self.assertFalse(core.DEFAULT_SETTINGS["mouse_write_memory"])
        self.assertFalse(core.DEFAULT_SETTINGS["mouse_write_any_model"])
        s, _ = core.load_settings(os.path.join(HOME, "nothing-here.json"))
        self.assertFalse(s["mouse_write_memory"])

    def test_migration(self):
        path = os.path.join(HOME, "old-settings.json")
        with open(path, "w") as f:
            json.dump({"theme": "Black Hole"}, f)
        nb = os.path.join(HOME, ".local", "share", "versebind", "naga-backups")
        import shutil
        shutil.rmtree(nb, ignore_errors=True)
        s, _ = core.load_settings(path)
        self.assertFalse(s["mouse_write_memory"])          # no mouse backups: stays off
        os.makedirs(nb, exist_ok=True)
        open(os.path.join(nb, "backup.json"), "w").close()
        try:
            s, _ = core.load_settings(path)
            self.assertTrue(s["mouse_write_memory"])        # it wrote before: stays on
            self.assertFalse(s["mouse_write_any_model"])
            with open(path, "w") as f:
                json.dump({"mouse_write_memory": False}, f)
            s, _ = core.load_settings(path)
            self.assertFalse(s["mouse_write_memory"])       # a choice made is kept
        finally:
            os.remove(os.path.join(nb, "backup.json"))

    def test_rules(self):
        for k in ("mouse_write_memory", "mouse_write_any_model"):
            self.assertEqual(core.SETTING_RULES[k][0], "bool")


class Gate(unittest.TestCase):
    def setUp(self):
        fresh_mouse()
        vn.set_write_permission(False, False)

    def test_off_blocks_every_write(self):
        with vn.open_mouse(check_conflicts=False) as m:
            self.assertFalse(vn.writes_allowed(m))
            self.assertTrue(vn.check_layout(m, 2))           # reading works: the factory layout differs
            for fn in (lambda: vn.apply_layout(m, 2), lambda: vn.set_stages(m, 2, [500, 900], 1),
                       lambda: vn.set_polling(m, 2, 500),
                       lambda: vn.delete_profile(m, 3, 2), lambda: vn.factory_reset(m, 2)):
                with self.assertRaises(vn.MouseError) as cm:
                    fn()
                self.assertEqual(cm.exception.code, vn.EXIT_WRITES_OFF)
            self.assertIsNone(vn.create_profile(m))         # all five places full: nothing to write anyway
            self.assertTrue(vn.check_layout(m, 2))           # nothing was written
            vn.live_dpi(m, 1200)                             # live settings still work
            self.assertFalse(vn.set_stages(m, 2, [400, 800, 1600, 3200, 6400], 3))   # same values: no write needed

    def test_on_writes(self):
        vn.set_write_permission(True)
        with vn.open_mouse(check_conflicts=False) as m:
            self.assertTrue(vn.writes_allowed(m))
            self.assertTrue(vn.apply_layout(m, 2))
            self.assertEqual(vn.check_layout(m, 2), [])

    def test_other_model_refused_unless_allowed(self):
        vn.set_write_permission(True, False)
        with vn.open_mouse(pid=0x0099, check_conflicts=False) as m:
            self.assertFalse(vn.writes_allowed(m))
            with self.assertRaises(vn.MouseError) as cm:
                vn.apply_layout(m, 2)
            self.assertEqual(cm.exception.code, vn.EXIT_WRITES_OFF)
            self.assertIn("1532:0099", str(cm.exception))
            vn.set_write_permission(True, True)
            self.assertTrue(vn.writes_allowed(m))
            self.assertTrue(vn.apply_layout(m, 2))

    def test_pid_from_core(self):
        self.assertEqual(vn.PID, 0x008D)
        self.assertEqual(vn.TESTED_PID, 0x008D)


# 1.5.3: the privacy test holds no personal details itself. The strings to look for (one regular expression per
# line, '#' starts a comment) live in a file that is never shipped: the one named in VERSEBIND_PRIVACY_PATTERNS, or
# ~/.config/versebind-dev/personal-patterns.txt. Without it, the personal-details test is skipped with a note; the
# check for home-folder paths below needs no file and always runs.
HOME_PATH = re.compile(r"/(?:var/)?home/(?!<)[a-z]")
TEXT = (".py", ".js", ".sh", ".md", ".conf", ".svg", ".txt", ".desktop", ".json")


def personal_patterns():
    path = os.environ.get("VERSEBIND_PRIVACY_PATTERNS") or os.path.join(
        REAL_HOME, ".config", "versebind-dev", "personal-patterns.txt")
    if not os.path.isfile(path):
        return None, path
    pats = [ln.strip() for ln in open(path, encoding="utf-8") if ln.strip() and not ln.lstrip().startswith("#")]
    return (re.compile("|".join(pats), re.I) if pats else None), path


def shipped_texts():
    """(label, text) for every shipped file: text files as they are, Word files' XML, PDFs' text when pdftotext is
    there, and every file inside a built installer in dist/."""
    import base64, io, json, shutil, subprocess, zipfile, zlib
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in ("fonts", "__pycache__")]
        for name in files:
            p = os.path.join(base, name)
            rel = os.path.relpath(p, ROOT)
            yield rel + " (name)", rel
            if name.endswith(TEXT):
                text = open(p, encoding="utf-8", errors="replace").read()
                yield rel, text
                if name.startswith("versebind_install_") and name.endswith(".py"):
                    for m in re.finditer(r'"(eNr[A-Za-z0-9+/=]{100,})"', text):
                        for k, v in json.loads(zlib.decompress(base64.b64decode(m.group(1)))).items():
                            mode, data = (v[0], v[1]) if isinstance(v, list) else ("b", v)
                            if not k.startswith("fonts/"):
                                raw = base64.b64decode(data) if mode.startswith("b") else data.encode()
                                yield "%s{%s}" % (rel, k), raw.decode("utf-8", "replace")
            elif name.endswith(".docx"):
                with zipfile.ZipFile(p) as z:
                    for n in z.namelist():
                        if n.endswith(".xml"):
                            yield "%s!%s" % (rel, n), z.read(n).decode("utf-8", "replace")
            elif name.endswith(".pdf") and shutil.which("pdftotext"):
                yield rel, subprocess.run(["pdftotext", p, "-"], capture_output=True, text=True).stdout
                yield rel + " (info)", subprocess.run(["pdfinfo", p], capture_output=True, text=True).stdout


def find(rx):
    bad = []
    for label, text in shipped_texts():
        for i, line in enumerate(text.splitlines(), 1):
            if rx.search(line):
                bad.append("%s:%d: %s" % (label, i, line.strip()[:100]))
    return bad


class Privacy(unittest.TestCase):
    def test_no_home_paths(self):
        self.assertEqual(find(HOME_PATH), [])

    def test_no_personal_details(self):
        rx, path = personal_patterns()
        if rx is None:
            self.skipTest("no personal patterns file (%s); only the author's PC has one" % path)
        self.assertEqual(find(rx), [])

    def test_launcher(self):
        dist = os.path.join(ROOT, "dist")
        names = [n for n in os.listdir(dist) if n.endswith(".desktop")] if os.path.isdir(dist) else []
        if not names:
            self.skipTest("run build.py first")
        text = open(os.path.join(dist, names[0]), encoding="utf-8").read()
        self.assertIn("%k", text)
        self.assertNotIn("/home/", text)
        exec_line = [ln for ln in text.splitlines() if ln.startswith("Exec=")][0]
        inner = exec_line.split('"')[1]
        for ch in "$`\\":
            self.assertNotIn(ch, inner)                     # nothing the desktop-entry standard reserves

    def test_licence(self):
        text = open(os.path.join(ROOT, "LICENSE"), encoding="utf-8").read()
        self.assertTrue(text.startswith("MIT License"))
        self.assertIn("Copyright (c) 2026 Used2BCoder", text)


if __name__ == "__main__":
    unittest.main()
