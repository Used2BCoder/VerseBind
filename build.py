#!/usr/bin/env python3
"""Builds dist/versebind_install_<build>.py from src/ (one self-contained installer file).

Text files (.py .sh .js .svg) go in as text; fonts/ (Stage 3) goes in as bytes.
1.1.0: the installer's name carries the build (Nov 24), and it carries the user documents
from docs/ (START HERE, rebuild guide, Hardware setup by hand) plus "Terminal commands", which is
made here from the same list as Help > Terminal commands (md, then docx with pandoc and pdf with
LibreOffice when they are there)."""
import base64, json, os, shutil, sys, zlib
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "src")
sys.path.insert(0, src)
import versebind_core
EXEC = ("versebind_engine.py", "versebind_window.py", "versebind_ctl.py", "versebind_check.py")
files = {}
for name in sorted(os.listdir(src)):
    if name.endswith((".py", ".sh", ".js", ".svg")) and not name.startswith(("test_", "check")):
        mode = "755" if name.endswith(".sh") or name in EXEC else "644"
        files[name] = (mode, open(os.path.join(src, name), encoding="utf-8").read())
fonts = os.path.join(src, "fonts")
for name in sorted(os.listdir(fonts)):
    if name.endswith((".ttf", ".otf", ".txt")):
        data = open(os.path.join(fonts, name), "rb").read()
        files["fonts/" + name] = ("b644", base64.b64encode(data).decode())
blob = base64.b64encode(zlib.compress(json.dumps(files).encode(), 9)).decode()

# ---- user documents (1.1.0) ----
docs_dir = os.path.join(here, "docs")
os.makedirs(docs_dir, exist_ok=True)
md = os.path.join(docs_dir, "Terminal commands.md")
open(md, "w", encoding="utf-8").write(versebind_core.terminal_markdown())
# 1.5.1 (Dec 1): every document as md, docx and pdf, the Word and PDF copies with narrow margins (0.5 inch);
# START HERE gets a Word copy too (it borrows Hardware setup by hand's styles). build_docs.py does it.
if shutil.which("pandoc"):
    sys.path.insert(0, here)
    import build_docs
    hw = os.path.join(docs_dir, "Hardware setup by hand.docx")
    for name in sorted(os.listdir(docs_dir)):
        if name.endswith(".md"):
            ref = hw if name.startswith("START HERE") and not os.path.exists(
                os.path.join(docs_dir, name[:-3] + ".docx")) else None
            build_docs.make(os.path.join(docs_dir, name), ref)
docs = {}
for name in sorted(os.listdir(docs_dir)):
    if name.endswith((".md", ".docx", ".pdf")):
        docs[name] = base64.b64encode(open(os.path.join(docs_dir, name), "rb").read()).decode()
docs_blob = base64.b64encode(zlib.compress(json.dumps(docs).encode(), 9)).decode()

build = versebind_core.build_number()
tpl = open(os.path.join(here, "installer_template.py"), encoding="utf-8").read()
out = (tpl.replace("@VERSION@", versebind_core.VERSION).replace("@BUILD@", build)
       .replace("@INSTALLER_NAME@", versebind_core.INSTALLER_NAME)
       .replace("@PAYLOAD@", blob).replace("@DOCS@", docs_blob))
os.makedirs(os.path.join(here, "dist"), exist_ok=True)
dst = os.path.join(here, "dist", versebind_core.INSTALLER_NAME)
open(dst, "w", encoding="utf-8").write(out)
# 1.5.0 (Nov 29): the double-click installer, a KDE launcher next to the installer
launcher = os.path.join(here, "dist", "Install VerseBind %s.desktop" % build)
# 1.5.2 (public build): the launcher finds the installer next to itself (%k is the .desktop file's own path),
# so it works from any folder and holds no user name or home path. No characters the desktop-entry standard
# reserves ($ ` \\ ") appear inside the quoted argument, so KDE and GNOME read it the same way.
pycode = ("import os,sys,subprocess;n='%(n)s';h=os.path.expanduser('~');"
          "c=[os.path.dirname(os.path.abspath(a)) for a in sys.argv[1:] if a]+[os.getcwd(),"
          "os.path.join(h,'VerseBind','Version %(b)s'),os.path.join(h,'Downloads'),os.path.join(h,'Desktop')];"
          "f=[os.path.join(d,n) for d in c if os.path.isfile(os.path.join(d,n))];"
          "os.execv(sys.executable,[sys.executable,f[0],'--gui']) if f else subprocess.run(['notify-send',"
          "'VerseBind','Keep this launcher in the same folder as %(n)s, then try again.'])"
          % {"n": versebind_core.INSTALLER_NAME, "b": build})
# KDE fills in %%k (this file's own path); some other desktops leave it empty, so the code above also looks in
# the current folder, ~/VerseBind/Version <x>, Downloads and Desktop, and says so in a notification if not found.
open(launcher, "w", encoding="utf-8").write(
    "[Desktop Entry]\n"
    "Type=Application\n"
    "Name=Install VerseBind %s\n"
    "Comment=Double-click to install or update VerseBind %s (no terminal needed)\n"
    "Icon=system-software-install\n"
    "Exec=python3 -c \"%s\" %%k\n"
    "Terminal=false\n"
    "Categories=Utility;\n" % (build, build, pycode))
os.chmod(launcher, 0o755)
print("built", dst, len(out), "bytes,", len(files), "files:", ", ".join(files))
print("built", launcher)
print("user documents (%d): %s" % (len(docs), ", ".join(docs)))
