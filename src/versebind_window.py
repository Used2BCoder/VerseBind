#!/usr/bin/env python3
"""VerseBind window (Stage 3: themes).

A separate program from the engine (R49): closing or crashing it never touches
binds or anti-AFK. Closing the window leaves the engine running (R50); "Quit
VerseBind" stops everything.

Stage 3 adds the theme system (versebind_themes.py): KDE native and Cosmos are built;
the other seven kept themes arrive one at a time. "Upgraded" themes (Cosmos and five
others) also show the anti-AFK countdown dial and four Status gadgets.
"""

import html
import json
import math
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import versebind_core as core  # noqa: E402
import versebind_themes as themes  # noqa: E402
import versebind_fx as fx  # noqa: E402

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer  # noqa: E402
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QPainter, QPalette, QPen, QRadialGradient,  # noqa: E402
                           QSessionManager)
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QBoxLayout, QButtonGroup, QCheckBox, QComboBox,  # noqa: E402
                               QDialog, QDialogButtonBox, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLayout, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QSystemTrayIcon,
                               QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

BUS_NAME = "org.versebind.Engine"
OBJ_PATH = "/Engine"
IFACE = "org.versebind.Engine"
ENGINE_UNIT = "versebind-engine.service"
WINDOW_UNIT = "versebind-window.service"
ESTOP = os.path.join(HERE, "versebind_estop.sh")
ICON_FILE = os.path.join(HERE, "versebind.svg")
LOG_FILE = os.path.join(os.path.expanduser("~"), ".local", "state", "versebind", "versebind.log")

THEME = {"t": themes.KDE_NATIVE}          # the theme in use (painted parts read their colours here)


def C(key):
    return themes.qc(THEME["t"]["c"].get(key, "#888888"))


# The name in two colours (Nov 22): "Verse" white (dark grey on the light KDE native theme),
# "Bind" in a colour of the theme, as in the Gaming theme's tab bar.
NAME_COLOURS = {
    "KDE native": ("#232629", "#1f6fae"),
    "Cosmos": ("#ffffff", "#8fb8ff"),
    "Aurora Drift": ("#ffffff", "#7dffc4"),
    "Gaming": ("#ffffff", "#2ef2a8"),
    "Sci-fi cockpit": ("#ffffff", "#5fd8ff"),
    "Hangar": ("#ffffff", "#f2c200"),
    "Planetfall": ("#ffffff", "#6fd3ff"),
    "Black Hole": ("#ffffff", "#ff9a3c"),
    "Supernova": ("#ffffff", "#ff7a45"),
    "Widget-like": ("#fcfcfc", "#3daee9"),
}


def name_html(t, caps=None):
    """VerseBind as rich text: Verse in white (or dark grey), Bind in the theme's colour."""
    caps = t.get("caps") if caps is None else caps
    verse, bind = ("VERSE", "BIND") if caps else ("Verse", "Bind")
    c0, c1 = t.get("name_colours") or NAME_COLOURS.get(t.get("name"),
                                                        ("#ffffff", (t.get("c") or {}).get("accent", "#8fb8ff")))
    return "<span style='color:%s'>%s</span><span style='color:%s'>%s</span>" % (c0, verse, c1, bind)


CHECK_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 18"><path d="M3.5 9.5l3.5 3.5 7.5-8" '
             'fill="none" stroke="%s" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def check_mark_file(colour="#ffffff", name="check.svg"):
    """The tick drawn in a ticked box (written once next to the program, or in the cache)."""
    for d in (HERE, os.path.join(os.path.expanduser("~"), ".cache", "versebind")):
        path = os.path.join(d, name)
        try:
            if not os.path.exists(path):
                os.makedirs(d, exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(CHECK_SVG % colour)
            return path
        except OSError:
            continue
    return ""


ARROW_SVG = {   # 1.5.0 (Nov 29): number-box arrows drawn in the theme's accent colour, every theme
    "up": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 11 7"><path d="M1 6l4.5-4.5L10 6" fill="none" '
          'stroke="%s" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "down": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 11 7"><path d="M1 1l4.5 4.5L10 1" fill="none" '
            'stroke="%s" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
}


def arrow_file(colour, which):
    """A spin-box arrow in `colour`, written once to the cache (one file per colour)."""
    d = os.path.join(os.path.expanduser("~"), ".cache", "versebind")
    path = os.path.join(d, "arrow-%s-%s.svg" % (which, colour.lstrip("#").lower()))
    try:
        if not os.path.exists(path):
            os.makedirs(d, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(ARROW_SVG[which] % colour)
        return path
    except OSError:
        return ""


def spin_rgba(colour, alpha):
    q = QColor(colour)
    return "rgba(%d,%d,%d,%d)" % (q.red(), q.green(), q.blue(), int(alpha * 255))


# --------------------------------------------------------------------------
# Engine connection
# --------------------------------------------------------------------------

class EngineClient:
    """Talks to the engine over D-Bus. Short timeouts so a frozen engine can't freeze the window."""

    def __init__(self):
        import dbus
        self.dbus = dbus
        self.bus = None

    def _obj(self):
        if self.bus is None:
            self.bus = self.dbus.SessionBus()
        return self.bus.get_object(BUS_NAME, OBJ_PATH, introspect=False)

    def status(self):
        try:
            return json.loads(str(self._obj().GetStatus(dbus_interface=IFACE, timeout=0.8)))
        except Exception as e:
            self.last_error = str(e)
            return None

    def command(self, cmd, timeout=2.0):
        try:
            return str(self._obj().Command(cmd, dbus_interface=IFACE, timeout=timeout))
        except Exception as e:
            return "error: %s" % e

    def set(self, key, value):
        return self.command("set %s %s" % (key, json.dumps(value)))


def systemctl(*args, wait=True):
    p = subprocess.Popen(["systemctl", "--user"] + list(args), stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True)
    if wait:
        try:
            out, _ = p.communicate(timeout=5)
            return out.strip()
        except subprocess.TimeoutExpired:
            return ""
    return ""


def start_engine():
    try:   # a start by hand is not a restart after a problem
        os.remove(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "versebind", "engine.running"))
    except OSError:
        pass
    systemctl("reset-failed", ENGINE_UNIT)
    systemctl("start", "--no-block", ENGINE_UNIT)


def emergency_stop():
    """R30 (c): the same stop script as Ctrl+Shift+Esc, run outside the window."""
    try:
        subprocess.Popen([ESTOP], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


CKB_MISSING_WARN_S = 60      # 1.1.0: ckb-next missing this long -> the yellow message with "Start ckb-next"


def start_ckb_next():
    """Start ckb-next the way its own login entry does (1.1.0, a button asked for). In its own scope, so it
    never belongs to VerseBind's window or engine (the engine never starts it: R-rule since Stage 1a)."""
    cmd = ["ckb-next", "--background"]
    for full in (["systemd-run", "--user", "--scope", "--quiet", "--collect"] + cmd, cmd):
        try:
            subprocess.Popen(full, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            log_line("Start ckb-next clicked: %s" % " ".join(full))
            return True
        except OSError:
            continue
    log_line("Start ckb-next clicked, but ckb-next could not be started")
    return False


def log_line(text):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
    except OSError:
        pass


# --------------------------------------------------------------------------
# Small building blocks
# --------------------------------------------------------------------------

def label(text="", cls=None, wrap=False, sel=False):
    w = QLabel(text)
    if cls:
        w.setProperty("class", cls)
    if wrap:
        w.setWordWrap(True)
    if sel:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if cls in ("head", "ghead", "pagehead", "cardtitle"):
        w.setProperty("orig", text)
    return w


def set_head_text(w, text):
    """A heading whose text changes: themes with capitals show it in capitals."""
    w.setProperty("orig", text)
    w.setText(text.upper() if THEME["t"].get("caps") else text)


def paint_brackets(w):
    """Sci-fi cockpit: cyan corner brackets, top left and bottom right of cards and panels."""
    n = THEME["t"].get("brackets")
    if not n:
        return
    p = QPainter(w)
    p.setPen(QPen(C("bracket"), 2, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
    W, H = w.width() - 1, w.height() - 1
    p.drawPolyline([QPointF(1, n), QPointF(1, 1), QPointF(n, 1)])
    p.drawPolyline([QPointF(W - n, H), QPointF(W, H), QPointF(W, H - n)])
    p.end()


def paint_grid(w):
    """Sci-fi cockpit: the blueprint grid, drawn on a panel lined up with the window's own grid, so it runs
    through the panels instead of stopping at their edges (Nov 20)."""
    step = THEME["t"].get("grid")
    if not step:
        return
    from PySide6.QtCore import QPoint
    off = w.mapTo(w.window(), QPoint(0, 0))
    col = C("accent")
    col.setAlphaF(themes.GRID_ALPHA)
    p = QPainter(w)
    p.setPen(QPen(col, 1))
    x = (step - off.x() % step) % step
    while x < w.width():
        p.drawLine(x, 0, x, w.height())
        x += step
    y = (step - off.y() % step) % step
    while y < w.height():
        p.drawLine(0, y, w.width(), y)
        y += step
    p.end()


def paint_topline(w):
    """Planetfall: a thin cyan glow along the top edge of cards and panels, fading out at both ends."""
    if not THEME["t"].get("topline"):
        return
    from PySide6.QtGui import QLinearGradient
    p = QPainter(w)
    g = QLinearGradient(8, 0, w.width() - 8, 0)
    c0 = C("accent")
    c0.setAlphaF(0)
    c1 = C("accent")
    c1.setAlphaF(0.8)
    g.setColorAt(0, c0)
    g.setColorAt(0.5, c1)
    g.setColorAt(1, c0)
    p.fillRect(QRectF(8, 0, w.width() - 16, 1), QBrush(g))
    p.end()


class Stripe(QWidget):
    """Hangar: the yellow and black hazard stripe under the tab bar."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(8)

    def paintEvent(self, ev):
        from PySide6.QtGui import QPolygonF
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#111111"))
        p.setPen(Qt.NoPen)
        p.setBrush(C("accent"))
        left = themes.FX.get("stripe_red_until", 0) - time.monotonic()
        if left > 0:                                 # 1.5.0: an emergency stop flashes it red (six flashes)
            on = int(left / 0.175) % 2 == 0
            p.fillRect(self.rect(), QColor("#1a0000"))
            p.setBrush(QColor("#ff2a2a") if on else QColor(255, 42, 42, 40))
        h = self.height()
        x = -h
        while x < self.width() + h:                  # 45-degree bands, 12 px yellow, 12 px black (as the mockup)
            p.drawPolygon(QPolygonF([QPointF(x, h), QPointF(x + h, 0), QPointF(x + h + 17, 0), QPointF(x + 17, h)]))
            x += 34
        p.end()


class Panel(QFrame):
    def paintEvent(self, ev):
        super().paintEvent(ev)
        paint_grid(self)
        if self.property("class") == "panel":
            paint_brackets(self)
            paint_topline(self)


def panel(title=None, cls="panel"):
    f = Panel()
    f.setProperty("class", cls)
    v = QVBoxLayout(f)
    v.setContentsMargins(14, 10, 14, 12)
    v.setSpacing(6)
    if title:
        v.addWidget(label(title, "head" if cls == "panel" else "ghead"))
    return f, v


def divider():
    d = QFrame()
    d.setProperty("class", "gdiv")
    return d


def restyle(w):
    w.style().unpolish(w)
    w.style().polish(w)


def set_prop(w, name, value):
    if w.property(name) != value:
        w.setProperty(name, value)
        restyle(w)


def afk_line(a):
    state = (a or {}).get("state", "off")
    if state == "off":
        return "Off"
    if state == "countdown":
        return "Next nudge in %s" % core.fmt_secs(a.get("next_s", 0))
    if state == "nudging":
        return "Nudging now"
    return "Paused until game is focused"


def app_icon():
    return QIcon(ICON_FILE) if os.path.exists(ICON_FILE) else QIcon.fromTheme("versebind")


# --------------------------------------------------------------------------
# Title bar with the Anti-AFK badge (R22)
# --------------------------------------------------------------------------

class TitleBar(QFrame):
    def __init__(self, win):
        super().__init__()
        self.setObjectName("titlebar")
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 5, 6, 5)
        self.icon = QLabel()
        self.icon.setPixmap(app_icon().pixmap(QSize(22, 22)))
        self.icon.setFixedSize(24, 24)
        self.badge = QLabel("Anti-AFK off")
        self.badge.setAlignment(Qt.AlignCenter)
        self.badge.setMinimumWidth(150)
        self.title = QLabel("VerseBind")
        self.title.setObjectName("title")
        self.title.setAlignment(Qt.AlignCenter)
        mini = QPushButton("–")
        mini.setObjectName("winbtn")
        mini.setToolTip("Minimise")
        mini.clicked.connect(win.showMinimized)
        close = QPushButton("✕")
        close.setObjectName("closebtn")
        close.setToolTip("Close the window (VerseBind keeps running)")
        close.clicked.connect(win.close_from_button)
        spacer = QLabel("")
        spacer.setFixedWidth(150 + 8 + 64 - 30)
        lay.addWidget(self.icon)
        lay.addWidget(spacer)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.badge)
        lay.addSpacing(8)
        lay.addWidget(mini)
        lay.addWidget(close)
        self.on = False
        self.phase = 0.0
        self.pulse = QTimer(self)
        self.pulse.timeout.connect(self._pulse)
        self.set_badge(None)

    def apply_theme(self, t):
        f = self.title.font()
        f.setLetterSpacing(QFont.AbsoluteSpacing, t.get("title_spacing", 3.0))
        self.title.setFont(f)
        self.title.setTextFormat(Qt.RichText)
        self.title.setText(name_html(t))
        self.on = not self.on          # force the badge to redraw in the new colours
        self.set_badge(self.last if hasattr(self, "last") else None)

    def set_badge(self, afk):
        self.last = afk
        state = (afk or {}).get("state", "off")
        radius = THEME["t"].get("badge_radius", 11 if THEME["t"].get("radius") else 10)
        if state == "off":
            self.on = False
            self.pulse.stop()
            self.badge.setText("Anti-AFK off")
            self.badge.setStyleSheet("color:%s;border:1px solid %s;border-radius:%dpx;padding:2px 10px;"
                                     "font-size:11px;background:transparent;" % (
                                         C("muted").name(), C("muted").name(), radius))
            return
        if state == "countdown":
            txt = "ANTI-AFK ON · %s" % core.fmt_secs(afk.get("next_s", 0))
        elif state == "nudging":
            txt = "ANTI-AFK ON · nudging"
        else:
            txt = "ANTI-AFK ON · waiting for game"
        self.badge.setText(txt)
        if not self.on:
            self.on = True
            self.pulse.start(60)
        self._pulse()

    def _pulse(self):
        self.phase += 0.12
        k = (math.sin(self.phase) + 1) / 2              # 0..1
        glow = int(3 + 5 * k)
        light = 215 + int(40 * k)
        radius = THEME["t"].get("badge_radius", 11 if THEME["t"].get("radius") else 10)
        base = THEME["t"].get("badge")
        if base:                                     # the theme's own badge colour (Aurora Drift: green)
            r, g, b = base
            lift = int(30 * k)
            self.badge.setStyleSheet(
                "color:%s;background:rgb(%d,%d,%d);border:%dpx solid rgba(%d,%d,%d,%d);border-radius:%dpx;"
                "padding:1px 10px;font-size:11px;font-weight:700;" % (
                    THEME["t"].get("badge_text", "#02261a"), min(255, r + lift), min(255, g + lift // 3), min(255, b + lift // 2), max(1, glow // 3),
                    r, g, b, 120 + int(135 * k), radius))
            return
        self.badge.setStyleSheet(
            "color:#1d1300;background:rgb(255,%d,%d);border:%dpx solid rgba(243,156,31,%d);border-radius:%dpx;"
            "padding:1px 10px;font-size:11px;font-weight:700;" % (light - 40, 60 + int(60 * k), max(1, glow // 3),
                                                                  120 + int(135 * k), radius))

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()
            ev.accept()


# --------------------------------------------------------------------------
# Sidebar (Cosmos: a constellation of star dots joined by a line)
# --------------------------------------------------------------------------

def paint_outlined(btn, p, left):
    """Bright white, extra-bold text with a dark outline and glow (Aurora Drift and Black Hole menus,
    Theme decisions Nov 19). Qt style sheets have no text-shadow, so the text is drawn as an outline here."""
    from PySide6.QtGui import QFontMetricsF, QPainterPath
    from PySide6.QtWidgets import QStyle, QStyleOptionButton
    opt = QStyleOptionButton()
    btn.initStyleOption(opt)
    opt.text = ""
    btn.style().drawControl(QStyle.CE_PushButton, opt, p, btn)
    f = btn.font()
    text = btn.text()
    if f.capitalization() == QFont.AllUppercase:
        text = text.upper()
    dpr = btn.devicePixelRatioF()
    key = (text, f.toString(), btn.width(), btn.height(), left, dpr)
    cached = getattr(btn, "_outline_cache", None)
    if not cached or cached[0] != key:
        # drawn once and kept: stroking the letters on every repaint cost about 18 ms a frame (Nov 20)
        from PySide6.QtGui import QPixmap
        pm = QPixmap(int(btn.width() * dpr), int(btn.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        fm = QFontMetricsF(f)
        y = (btn.height() + fm.ascent() - fm.descent()) / 2
        path = QPainterPath()
        path.addText(left, y, f, text)
        for width, alpha in ((7, 70), (4, 150), (2.2, 255)):
            q.setPen(QPen(QColor(0, 0, 0, alpha), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            q.drawPath(path)
        q.fillPath(path, QColor("#ffffff"))
        q.end()
        cached = (key, pm)
        btn._outline_cache = cached
    p.drawPixmap(0, 0, cached[1])


class NavButton(QPushButton):
    def paintEvent(self, ev):
        t = THEME["t"]
        helpnav = self.property("class") == "helpnav"
        if t.get("outline_text") and (not helpnav or t.get("outline_help", True)):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            paint_outlined(self, p, 13 if helpnav else t.get("outline_left", 30))
            p.end()
        else:
            super().paintEvent(ev)
        if t.get("nav_codes") and not helpnav and not t.get("topnav"):
            # Sci-fi cockpit: a small code before each page name (01 Status ... 06 Activity log)
            p = QPainter(self)
            f = QFont(t.get("mono", "Space Mono"))
            f.setPixelSize(11)
            p.setFont(f)
            col = C("code_on") if self.isChecked() else C("code")
            col.setAlphaF(0.75)
            p.setPen(col)
            n = PAGES.index(self.property("orig")) + 1 if self.property("orig") in PAGES else 0
            p.drawText(QRectF(10, 0, 24, self.height()), Qt.AlignVCenter | Qt.AlignLeft, "%02d" % n)
            p.end()
        if not t.get("nav_dots") or helpnav:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        if t.get("nav_dots") == "line":                     # Planetfall: a short line, amber and glowing when active
            y = self.height() / 2
            if on:
                glow = C("dot_on")
                glow.setAlphaF(0.35)
                p.setPen(QPen(glow, 6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(12, y), QPointF(26, y))
            col = C("dot_on") if on else C("dot")
            col.setAlphaF(1.0 if on else 0.6)
            p.setPen(QPen(col, 2, Qt.SolidLine, Qt.FlatCap))
            p.drawLine(QPointF(12, y), QPointF(26, y))
            return
        if t.get("nav_dots") == "tick":                     # Aurora Drift: a small round tick
            col = C("dot_on") if on else C("dot")
            c = QPointF(16, self.height() / 2)
            if on:
                glow = QRadialGradient(c, 9)
                g0 = QColor(col)
                g0.setAlphaF(0.8)
                g1 = QColor(col)
                g1.setAlphaF(0)
                glow.setColorAt(0, g0)
                glow.setColorAt(1, g1)
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(glow))
                p.drawEllipse(c, 9, 9)
            col.setAlphaF(1.0 if on else 0.6)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(c, 3, 3)
            return
        col = C("dot_on") if on else C("dot")
        c = QPointF(16, self.height() / 2)
        glow = QRadialGradient(c, 11 if on else 7)
        g0 = QColor(col)
        g0.setAlphaF(0.75 if on else 0.45)
        g1 = QColor(col)
        g1.setAlphaF(0)
        glow.setColorAt(0, g0)
        glow.setColorAt(1, g1)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(c, 11 if on else 7, 11 if on else 7)
        p.setBrush(col)
        p.drawEllipse(c, 5, 5)


class Sidebar(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.buttons = []

    def paintEvent(self, ev):
        super().paintEvent(ev)
        paint_grid(self)
        if THEME["t"].get("nav_dots") is not True or len(self.buttons) < 2:
            return
        a, b = self.buttons[0], self.buttons[-1]
        x = a.x() + 16
        y0 = a.y() + a.height() / 2
        y1 = b.y() + b.height() / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(0, y0, 0, y1)
        for at, key in ((0, "line0"), (0.5, "accent"), (1, "line1")):
            c = C(key)
            c.setAlphaF(0.6)
            g.setColorAt(at, c)
        p.setPen(QPen(QBrush(g), 1))
        p.drawLine(QPointF(x, y0), QPointF(x, y1))


# --------------------------------------------------------------------------
# Status page: the three cards, the anti-AFK dial, and the four gadgets (upgraded themes)
# --------------------------------------------------------------------------

class AfkDial(QWidget):
    """Cosmos: a sun with a moon on a dashed orbit; the arc is the time left to the next nudge."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(110, 128)
        self.state = {"state": "off"}

    def set_state(self, a):
        self.state = a or {"state": "off"}
        self.update()

    def paintEvent(self, ev):
        if THEME["t"].get("dial") == "wave":
            return _paint_wave(self)
        if THEME["t"].get("dial") == "ring":
            return _paint_ring(self)
        if THEME["t"].get("dial") == "gauge":
            return _paint_gauge(self)
        if THEME["t"].get("dial") == "planet":
            return _paint_planet(self)
        if THEME["t"].get("dial") == "spiral":
            return _paint_spiral(self)
        if THEME["t"].get("dial") == "nova":
            return _paint_nova(self)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy, r = 55, 55, 46
        a = self.state
        st = a.get("state", "off")
        frac = 0.0
        if st == "countdown":
            frac = max(0.0, min(1.0, a.get("next_s", 0) / max(1.0, float(a.get("of_s") or 30))))
        elif st == "nudging":
            frac = 1.0
        track = C("accent")
        track.setAlphaF(0.25)
        pen = QPen(track, 1.5)
        pen.setDashPattern([2, 2.7])
        p.setPen(pen)
        p.drawEllipse(QPointF(cx, cy), r, r)
        if frac > 0:
            arc = C("nudge") if st == "nudging" else C("accent")
            arc.setAlphaF(0.85)
            p.setPen(QPen(arc, 3, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 90 * 16, int(-360 * 16 * frac))
        sun = QRadialGradient(QPointF(cx, cy), 20)
        sun.setColorAt(0, C("sun0"))
        sun.setColorAt(0.45, C("sun1"))
        edge = C("sun2")
        edge.setAlphaF(0)
        sun.setColorAt(1, edge)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(sun))
        p.drawEllipse(QPointF(cx, cy), 20, 20)
        ang = math.radians(90 - 360 * frac)
        mx, my = cx + r * math.cos(ang), cy - r * math.sin(ang)
        p.setPen(QPen(C("accent2"), 2))
        p.setBrush(C("moon"))
        p.drawEllipse(QPointF(mx, my), 6, 6)
        txt = {"off": "OFF", "nudging": "NUDGE", "waiting": "WAITING"}.get(st)
        if st == "countdown":
            txt = core.fmt_secs(a.get("next_s", 0))
        f = QFont("Space Mono")
        f.setPixelSize(11)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
        p.setFont(f)
        p.setPen(C("afk") if st != "off" else C("muted"))
        p.drawText(QRectF(0, 110, 110, 18), Qt.AlignCenter, txt)


def afk_fraction(a):
    st = a.get("state", "off")
    if st == "countdown":
        return max(0.0, min(1.0, a.get("next_s", 0) / max(1.0, float(a.get("of_s") or 30))))
    return 1.0 if st == "nudging" else 0.0


def afk_short(a):
    st = a.get("state", "off")
    if st == "countdown":
        return core.fmt_secs(a.get("next_s", 0))
    return {"off": "OFF", "nudging": "NUDGE", "waiting": "WAITING"}.get(st, "")


def _paint_nova(self):
    """Supernova: a shock ring grows out of a bright star as the countdown runs, fading as it goes; it reaches
    the dashed circle when the nudge happens (the mockup)."""
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing)
    a = self.state
    st = a.get("state", "off")
    q = 1.0 if st == "nudging" else (1.0 - afk_fraction(a) if st == "countdown" else 0.0)
    c = QPointF(55, 55)
    pen = QPen(QColor(255, 120, 80, 51), 1)
    pen.setDashPattern([2, 4])
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, 46, 46)
    if st != "off":
        p.setOpacity(0.9 - 0.6 * q)
        p.setPen(QPen(C("nudge") if st == "nudging" else QColor("#ffb347"), 3))
        p.drawEllipse(c, 8 + 38 * q, 8 + 38 * q)
        p.setOpacity(1)
    g = QRadialGradient(c, 14)
    g.setColorAt(0, QColor("#ffffff"))
    g.setColorAt(0.45, QColor("#ffb347"))
    g.setColorAt(1, QColor(255, 61, 90, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(c, 14, 14)
    f = QFont(THEME["t"].get("mono", "Space Mono"))
    f.setPixelSize(11)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
    p.setFont(f)
    p.setPen(C("afk") if st != "off" else C("muted"))
    p.drawText(QRectF(0, 110, 110, 18), Qt.AlignCenter, afk_short(a))


def _spiral_point(q):
    r = 44 - 30 * q
    a = q * 2.5 * 2 * math.pi - math.pi / 2
    return QPointF(55 + r * math.cos(a), 55 + r * 0.55 * math.sin(a))


def _paint_spiral(self):
    """Black Hole: a dot spirals in towards a small black hole (2.5 turns) as the countdown runs; it reaches
    the hole when the nudge happens. Drawn at 148 px (the mockup's 110 px drawing, scaled)."""
    from PySide6.QtGui import QPainterPath
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing)
    a = self.state
    st = a.get("state", "off")
    q = 1.0 if st == "nudging" else (1.0 - afk_fraction(a) if st == "countdown" else 0.0)
    p.save()
    if THEME["t"].get("dial_fill"):
        # only the part of the drawing with something in it (y 22 to 90 of 110): the spiral is wide and flat
        k = self.width() / 110.0
        p.scale(k, k)
        p.translate(0, -22)
    else:
        side = min(self.width(), self.height() - 18)
        p.translate((self.width() - side) / 2, 0)
        p.scale(side / 110.0, side / 110.0)
    p.setPen(QPen(QColor(255, 154, 60, 64), 1))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(55, 55), 50, 27)
    path = QPainterPath()
    n = 100
    path.moveTo(_spiral_point(0))
    for i in range(1, n + 1):
        path.lineTo(_spiral_point(i / n))
    pen = QPen(QColor(255, 190, 110, 90), 1)
    pen.setDashPattern([2, 3])
    p.setPen(pen)
    p.drawPath(path)
    g = QRadialGradient(QPointF(55, 55), 22)
    g.setColorAt(0, QColor("#000000"))
    g.setColorAt(0.55, QColor("#000000"))
    g.setColorAt(0.70, QColor(255, 154, 60, 178))
    g.setColorAt(1, QColor(255, 154, 60, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawEllipse(QPointF(55, 55), 22, 22)
    p.setPen(QPen(QColor(255, 236, 200, 217), 1.5))
    p.setBrush(QColor("#000000"))
    p.drawEllipse(QPointF(55, 55), 12, 12)
    dot = _spiral_point(q)
    p.setPen(QPen(C("nudge") if st == "nudging" else QColor("#ff9a3c"), 2))
    p.setBrush(QColor("#fff1d6"))
    p.drawEllipse(dot, 4, 4)
    p.restore()
    f = QFont(THEME["t"].get("mono", "Space Mono"))
    f.setPixelSize(11)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
    p.setFont(f)
    p.setPen(C("afk") if st != "off" else C("muted"))
    p.drawText(QRectF(0, self.height() - 18, self.width(), 18), Qt.AlignCenter, afk_short(a))


def _paint_planet(self):
    """Planetfall: a satellite flies along a dashed arc over a planet towards a rising sun; when it reaches the
    sun, the nudge happens. The bright part of the arc is the way it has come (the mockup)."""
    from PySide6.QtGui import QLinearGradient, QPainterPath
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing)
    a = self.state
    st = a.get("state", "off")
    q = 1.0 if st == "nudging" else (1.0 - afk_fraction(a) if st == "countdown" else 0.0)
    planet = QPainterPath()
    planet.moveTo(-20, 110)
    planet.quadTo(55, 64, 130, 110)
    planet.closeSubpath()
    g = QLinearGradient(0, 87, 0, 110)
    g.setColorAt(0, QColor("#1d6fa8"))
    g.setColorAt(1, QColor("#03101f"))
    p.fillPath(planet, QBrush(g))
    rim = QPainterPath()
    rim.moveTo(-20, 110)
    rim.quadTo(55, 64, 130, 110)
    p.setPen(QPen(QColor(120, 220, 255, 204), 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawPath(rim)
    box = QRectF(9, 16, 92, 92)                              # the half circle from (9, 62) over to (101, 62)
    faint = C("accent")
    faint.setAlphaF(0.25)
    pen = QPen(faint, 1.5)
    pen.setDashPattern([2, 2.7])
    p.setPen(pen)
    p.drawArc(box, 180 * 16, -180 * 16)
    if q > 0:
        p.setPen(QPen(C("nudge") if st == "nudging" else C("accent"), 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(box, 180 * 16, int(-180 * 16 * q))
    sun = QRadialGradient(QPointF(101, 62), 13)
    sun.setColorAt(0, QColor("#ffffff"))
    sun.setColorAt(0.45, QColor("#ffcf7a"))
    sun.setColorAt(1, QColor(255, 207, 122, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(sun))
    p.drawEllipse(QPointF(101, 62), 13, 13)
    sx = 55 - 46 * math.cos(math.pi * q)
    sy = 62 - 46 * math.sin(math.pi * q)
    p.setBrush(QColor("#e9f6ff"))
    p.drawRect(QRectF(sx - 4, sy - 2, 8, 4))                 # the satellite: body and solar panel
    p.setBrush(C("accent"))
    p.drawRect(QRectF(sx - 1, sy - 5, 2, 10))
    f = QFont(THEME["t"].get("mono", "Space Mono"))
    f.setPixelSize(11)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
    p.setFont(f)
    p.setPen(C("afk") if st != "off" else C("muted"))
    p.drawText(QRectF(0, 110, 110, 18), Qt.AlignCenter, afk_short(a))


def _paint_ring(self):
    """Gaming: a plain ring; the bright arc is the time left to the next nudge, and the middle says
    OFF, ON or NUDGING (the Gaming mockup)."""
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing)
    a = self.state
    st = a.get("state", "off")
    cx, cy, r = 55, 55, 46
    p.setPen(QPen(C("track"), 6))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)
    frac = afk_fraction(a)
    nudging = st == "nudging"
    ring = C("ring") if "ring" in THEME["t"]["c"] else C("accent")     # Sci-fi cockpit: amber
    if frac > 0:
        p.setPen(QPen(C("nudge") if nudging else ring, 6, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), 90 * 16, int(-360 * 16 * frac))
    family, size, bold = THEME["t"].get("ring_font", ("Chakra Petch", 15, True))
    f = QFont(family)
    f.setPixelSize(size)
    f.setWeight(QFont.Bold if bold else QFont.Normal)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
    p.setFont(f)
    p.setPen(C("nudge") if nudging else (ring if st != "off" else C("muted")))
    p.drawText(QRectF(0, 0, 110, 110), Qt.AlignCenter, {"off": "OFF", "nudging": "NUDGING"}.get(st, "ON"))


def _paint_gauge(self):
    """Widget-like (1.5.0): a Plasma ring gauge like Memory Usage and Total CPU Use. A thick dark track; the blue
    arc starts at the bottom and runs clockwise for the time left to the next nudge (a dot when there's
    none); the middle says Off, On or Nudging in plain lettering."""
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing)
    a = self.state
    st = a.get("state", "off")
    cx, cy, r = 55, 55, 44
    p.setPen(QPen(C("track"), 8))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(cx, cy), r, r)
    frac = afk_fraction(a)
    nudging = st == "nudging"
    col = C("nudge") if nudging else C("accent")
    if st == "off":
        col = C("muted")
    if frac > 0.01:
        p.setPen(QPen(col, 8, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), -90 * 16, int(-360 * 16 * frac))
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy + r), 4, 4)
    f = QFont(THEME["t"].get("mono", "Noto Sans"))
    f.setPixelSize(15)
    p.setFont(f)
    p.setPen(C("nudge") if nudging else C("text"))
    p.drawText(QRectF(0, 0, 110, 110), Qt.AlignCenter, {"off": "Off", "nudging": "Nudging"}.get(st, "On"))


def _paint_wave(self):
    """Aurora Drift: an aurora ribbon over a hill; the bright part is the time left to the next nudge.
    Drawn 10 px higher than the other dials (Theme decisions, Nov 19)."""
    from PySide6.QtGui import QLinearGradient, QPainterPath
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(0, -10)
    a = self.state
    st = a.get("state", "off")
    hill = QPainterPath()
    hill.moveTo(0, 92)
    hill.quadTo(55, 70, 110, 92)
    hill.lineTo(110, 110)
    hill.lineTo(0, 110)
    hill.closeSubpath()
    p.fillPath(hill, C("hill"))
    wave = QPainterPath()
    wave.moveTo(8, 60)
    wave.cubicTo(26, 30, 40, 74, 56, 46)
    wave.cubicTo(72, 18, 86, 28, 102, 52)
    faint = C("wave0")
    faint.setAlphaF(0.2)
    p.setPen(QPen(faint, 10, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawPath(wave)
    frac = afk_fraction(a)
    if frac > 0:
        n = 60
        part = QPainterPath()
        part.moveTo(wave.pointAtPercent(0))
        for i in range(1, int(n * frac) + 1):
            part.lineTo(wave.pointAtPercent(i / n))
        g = QLinearGradient(8, 0, 102, 0)
        g.setColorAt(0, C("nudge") if st == "nudging" else C("wave0"))
        g.setColorAt(1, C("nudge") if st == "nudging" else C("wave1"))
        pen = QPen(QBrush(g), 10, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setOpacity(0.9)
        p.setPen(pen)
        p.drawPath(part)
        p.setOpacity(1)
    f = QFont("IBM Plex Mono")
    f.setPixelSize(11)
    f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
    p.setFont(f)
    p.setPen(C("afk") if st != "off" else C("muted"))
    p.drawText(QRectF(0, 110, 110, 18), Qt.AlignCenter, afk_short(a))


class KeyCard(QFrame):
    def __init__(self, key, title, button=None, kind="on", dial=False):
        super().__init__()
        self.setProperty("class", "card")
        self.kind = kind                  # "on" (green ON) or "afk" (yellow ON)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(6)
        top = QHBoxLayout()
        cap = QLabel(key)
        cap.setProperty("class", "keycap")
        cap.setAlignment(Qt.AlignCenter)
        top.addWidget(cap)
        top.addStretch(1)
        self.corner = QLabel("OFF")
        self.corner.setProperty("class", "corner")
        top.addWidget(self.corner)
        v.addLayout(top)
        self.dial = AfkDial() if dial else None
        if self.dial:
            # the dial sits over a placeholder in the layout: that lets a theme make it bigger and lift it into
            # the empty space between the keycap and the corner label (Black Hole: 148 px, 20 px up, Nov 19)
            self.dial_slot = QWidget()
            self.dial_slot.setFixedSize(110, 128)
            v.addWidget(self.dial_slot, 0, Qt.AlignHCenter)
            self.dial.setParent(self)
            self.dial.setAttribute(Qt.WA_TransparentForMouseEvents)
            self.dial_lift = 0
        v.addWidget(label(title, "cardtitle"))
        self.desc = label("", "dim", wrap=True)
        v.addWidget(self.desc)
        self.line = label("", "cardline", wrap=True)
        self.line.setStyleSheet("font-weight:600;")
        self.line.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        v.addWidget(self.line)
        v.addStretch(1)
        self.button = button
        if button:
            v.addWidget(button)
        self.setMinimumWidth(200)

    def set_on(self, on, text=None):
        """Stage 3 (Nov 19): the card keeps its normal look; only the corner says ON."""
        self.corner.setText(text or ("ON" if on else "OFF"))
        set_prop(self.corner, "st", (self.kind if on else "off"))

    def set_nudge(self, on):
        set_prop(self, "nudge", "true" if on else "false")
        if THEME["t"].get("chamfer"):
            self.update()

    def size_dial(self, w, h, lift):
        """The dial's size and how far it rises above its place in the layout."""
        self.dial.setFixedSize(w, h)
        self.dial_slot.setFixedSize(w, max(0, h - lift))
        self.dial_lift = lift
        self.place_dial()

    def place_dial(self):
        if not self.dial:
            return
        fill = THEME["t"].get("dial_fill")
        if fill and self.dial.isVisible():
            # Black Hole (Nov 20: "make the dial bigger"): as wide as the card allows, up to a limit
            max_w, ratio = fill
            w = max(110, min(max_w, self.width() - 28))
            h = int(w * ratio) + 18
            if self.dial.size() != QSize(w, h):
                self.dial.setFixedSize(w, h)
                self.dial_slot.setFixedSize(w, h)
                self.dial_lift = 0
        g = self.dial_slot.geometry()
        self.dial.move(g.x() + (g.width() - self.dial.width()) // 2, g.y() - self.dial_lift)
        self.dial.raise_()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.dial:
            QTimer.singleShot(0, self.place_dial)

    def showEvent(self, ev):
        super().showEvent(ev)
        if self.dial:
            QTimer.singleShot(0, self.place_dial)

    def paintEvent(self, ev):
        cut = THEME["t"].get("chamfer")
        if not cut:
            super().paintEvent(ev)
            paint_grid(self)
            paint_brackets(self)
            paint_topline(self)
            return
        # Gaming: cut top-right and bottom-left corners (style sheets can't do clip-path)
        from PySide6.QtGui import QPolygonF
        w, h = self.width() - 0.5, self.height() - 0.5
        poly = QPolygonF([QPointF(0.5, 0.5), QPointF(w - cut, 0.5), QPointF(w, 0.5 + cut), QPointF(w, h),
                          QPointF(0.5 + cut, h), QPointF(0.5, h - cut)])
        nudge = self.property("nudge") == "true"
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(C("card_nudge") if nudge else C("card"))
        p.setPen(QPen(C("nudge") if nudge else C("card_edge"), 1))
        p.drawPolygon(poly)


class ScrollDial(QWidget):
    """The scroll meter's dial: speed as an arc, a needle that spins while the keypad scrolls."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(76, 76)
        self.speed = 9
        self.dir = None
        self.angle = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._spin)

    def set_state(self, speed, direction):
        self.speed = speed
        if direction != self.dir:
            self.dir = direction
            if direction:
                self.timer.start(40)
            else:
                self.timer.stop()
        self.update()

    def _spin(self):
        self.angle = (self.angle + (14.4 if self.dir == "up" else -14.4)) % 360
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(8, 8, 60, 60)
        p.setPen(QPen(C("track"), 5))
        p.drawEllipse(rect)
        p.setPen(QPen(C("accent"), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(rect, 90 * 16, int(-360 * 16 * min(1.0, self.speed / 40.0)))
        if self.dir:
            p.save()
            p.translate(38, 38)
            p.rotate(self.angle)
            p.setPen(Qt.NoPen)
            p.setBrush(C("accent2"))
            p.drawRect(QRectF(-1, -30, 2, 10))
            p.restore()
        f = QFont(THEME["t"].get("mono", "Space Mono"))
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(C("text"))
        p.drawText(QRectF(0, 0, 76, 76), Qt.AlignCenter, "%d/s" % self.speed)


def dot(colour_key):
    d = QLabel()
    d.setFixedSize(10, 10)
    d.setStyleSheet("background:%s;border-radius:5px;" % C(colour_key).name())
    return d


def dh_size():
    """Device health's Connected / Not found text: a theme with a wide font makes it smaller so it fits next to
    K100 and Naga (Black Hole, Nov 20)."""
    px = THEME["t"].get("dh_px")
    return "font-size:%dpx;" % px if px else ""


class Gadgets(QWidget):
    """The four Status gadgets for upgraded themes (Theme decisions, Nov 19)."""

    LAMPS = 50         # 1.5.0 (Nov 29): the NumLk / G3 / G4 lamps, shorter than before (TOP)
    TOP = 80           # the top part of Session clock, Key lights and Device health line up (62 until Device
                       # health got a second profile line, Nov 20)

    def __init__(self, win):
        super().__init__()
        self.win = win
        g = QHBoxLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(12)

        # Session clock
        f, v = panel("Session clock", "gadget")
        top = QWidget()
        top.setFixedHeight(self.TOP)
        tv = QVBoxLayout(top)
        tv.setContentsMargins(0, 4, 0, 0)
        tv.setSpacing(0)
        self.session = label("0:00:00", "gbig")
        self.session_sub = label("Star Citizen not running", "gsub")
        # 1.5.0 (Nov 29): both clocks centred across the (widened) box, side to side only
        for w_ in (self.session, self.session_sub):
            w_.setAlignment(Qt.AlignHCenter)
        tv.addWidget(self.session)
        tv.addWidget(self.session_sub)
        v.addWidget(top)
        v.addSpacing(6)
        v.addWidget(divider())
        v.addSpacing(6)
        self.away = label("0:00:00", "gbig")
        self.away.setAlignment(Qt.AlignHCenter)
        v.addWidget(self.away)
        away_sub = label("Away (anti-AFK)", "gsub")
        away_sub.setAlignment(Qt.AlignHCenter)
        v.addWidget(away_sub)
        v.addStretch(1)
        f.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        g.addWidget(f, 1)

        # Keyboard (1.2.1, Nov 26: was "Key lights"; the K100 lines from Device health moved here)
        f, v = panel("Keyboard", "gadget")
        top = QWidget()
        top.setFixedHeight(self.LAMPS)              # 1.5.0: shorter, to make room for four status lines
        th = QHBoxLayout(top)
        th.setContentsMargins(0, 0, 0, 0)
        th.setSpacing(6)
        self.lamps = {}
        for k in ("NumLk", "G3", "G4"):
            lamp = QLabel("%s\nOFF" % k)
            lamp.setProperty("class", "lamp")
            lamp.setAlignment(Qt.AlignCenter)
            # 1.1.0 (Nov 24): greyed out well down while Star Citizen isn't running, in every theme
            fx = QGraphicsOpacityEffect(lamp)
            fx.setOpacity(1.0)
            lamp.setGraphicsEffect(fx)
            th.addWidget(lamp, 1)
            self.lamps[k] = lamp
        v.addWidget(top)
        v.addSpacing(6)
        v.addWidget(divider())
        v.addSpacing(6)
        # 1.1.1 (Nov 24): "Keyboard Profile:" always white; a blank line; then the profile's name
        # centred, only the name in colour. 1.1.2: the name the same size as "No stutters this session"
        kb_v = v
        kb_f = f
        self.kb_frame = f                           # 1.5.0: the Sci-fi cockpit's SIGNAL LOST brackets go round it
        self.lamp_note = label("Keyboard Profile:", "gsub")
        self.lamp_note.hide()

        # The K100 lines (from Device health, removed in 1.2.1)
        f, v = panel("Device health", "gadget")
        top = QWidget()
        tg = QGridLayout(top)
        tg.setContentsMargins(0, 2, 0, 0)
        tg.setHorizontalSpacing(6)
        tg.setVerticalSpacing(1)
        self.k100_dot = QLabel()
        self.k100_dot.setFixedSize(10, 10)
        tg.addWidget(self.k100_dot, 0, 0)
        tg.addWidget(label("K100", "dhname"), 0, 1)
        self.k100_val = label("Connected")
        self.k100_val.setAlignment(Qt.AlignRight)
        tg.addWidget(self.k100_val, 0, 2)
        self.k100_line2 = label("Desktop profile", "gsub")      # the keyboard's ckb-next profile (Nov 20)
        self.k100_line2.setAlignment(Qt.AlignRight)
        tg.addWidget(self.k100_line2, 1, 1, 1, 2)
        self.lamp_prof = label("", wrap=True)
        self.lamp_prof.hide()
        tg.setColumnStretch(2, 1)
        top.hide()                                  # 1.5.0: replaced by the lines below (kept for update_from)
        self.k100_old = top
        # 1.5.0 (Nov 29): laid out like the Mouse box, with Active app and Lighting added
        kg = QGridLayout()
        kg.setHorizontalSpacing(8)
        kg.setVerticalSpacing(4)
        self.kb_vals = {}
        for i, k in enumerate(("Status", "Keyboard profile", "Active app", "Lighting")):
            kg.addWidget(label(k, "gsub"), i, 0, Qt.AlignTop)
            vl = label("\u2014", wrap=True)
            vl.setTextFormat(Qt.RichText)
            kg.addWidget(vl, i, 1)
            self.kb_vals[k] = vl
        kg.setColumnStretch(1, 1)
        kb_v.addLayout(kg)
        kb_v.addStretch(1)
        kb_f.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        g.addWidget(kb_f, 1)
        top = QWidget()
        tg = QGridLayout(top)
        self.naga_dot = QLabel()
        self.naga_dot.setFixedSize(10, 10)
        tg.addWidget(self.naga_dot, 2, 0)
        tg.addWidget(label("Naga", "dhname"), 2, 1)
        self.naga_val = label("Connected")
        self.naga_val.setAlignment(Qt.AlignRight)
        tg.addWidget(self.naga_val, 2, 2)
        self.naga_line2 = label("Red profile", "gsub")          # right under "Connected" (Nov 20)
        self.naga_line2.setAlignment(Qt.AlignRight)
        tg.addWidget(self.naga_line2, 3, 1, 1, 2)
        tg.setColumnStretch(2, 1)
        v.addWidget(top)
        v.addSpacing(6)
        v.addWidget(divider())
        v.addSpacing(4)
        v.addWidget(label("Switch wear", "gsub"))
        self.wear = label("", wrap=True)
        self.wear.setMinimumHeight(36)
        v.addWidget(self.wear)
        v.addStretch(1)
        b = QPushButton("Open test screen")
        b.setObjectName("gbtn")
        b.setProperty("tight", True)
        b.clicked.connect(lambda: self.win.go("Test screen"))
        b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.test_btn = b
        self.test_box = v
        v.addWidget(b)
        f.hide()                                    # 1.2.1: Device health is gone (switch wear: Mouse panel)
        self.health_frame = f                       # (kept, hidden, until the build removes it)

        # Scroll meter
        f, v = panel("Scroll meter", "gadget")
        v.addWidget(label("Naga side keypad buttons", "gsub"))
        v.addStretch(1)
        self.scroll_box = QBoxLayout(QBoxLayout.TopToBottom)
        self.scroll_box.setSpacing(8)
        self.sdial = ScrollDial()
        self.scroll_box.addWidget(self.sdial, 0, Qt.AlignHCenter)
        self.scroll_state = label("Idle")
        self.scroll_state.setStyleSheet("font-weight:600;")
        self.scroll_state.setAlignment(Qt.AlignHCenter)
        self.scroll_box.addWidget(self.scroll_state)
        v.addLayout(self.scroll_box)
        v.addStretch(1)
        holds = QHBoxLayout()
        holds.setSpacing(6)
        self.hold_up = QLabel("Hold 9")
        self.hold_down = QLabel("Hold 12")
        for h in (self.hold_up, self.hold_down):
            h.setProperty("class", "holdpill")
            h.setAlignment(Qt.AlignCenter)
            h.setToolTip("Lights up while you hold this Naga button in the game")
            holds.addWidget(h, 1)
        v.addLayout(holds)
        f.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        g.addWidget(f, 1)
        self.setMinimumWidth(3 * 180 + 24)

    def fit_health(self):
        """Connected / Not found next to K100 and Naga: a size smaller when the box is too narrow for it (narrow
        windows, wide fonts; Nov 20), so it never runs into the name."""
        from PySide6.QtGui import QFontMetricsF
        for val in (self.k100_val, self.naga_val):
            base = val.property("base") or ""
            if val.styleSheet() != base:
                val.setStyleSheet(base)
            val.ensurePolished()
            room = val.width()
            if room <= 1:
                continue
            f = val.font()
            need = QFontMetricsF(f).horizontalAdvance(val.text()) + 2
            if need > room:
                px = f.pixelSize() if f.pixelSize() > 0 else f.pointSizeF() * 96 / 72
                val.setStyleSheet(base + "font-size:%dpx;" % max(9, int(px * room / need)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        QTimer.singleShot(0, self.fit_health)

    def apply_theme(self, t):
        side = bool(t.get("scroll_side"))
        self.scroll_box.setDirection(QBoxLayout.LeftToRight if side else QBoxLayout.TopToBottom)
        self.scroll_box.setAlignment(self.sdial, Qt.AlignLeft | Qt.AlignVCenter if side else Qt.AlignHCenter)
        self.scroll_state.setAlignment((Qt.AlignLeft | Qt.AlignVCenter) if side else Qt.AlignHCenter)
        centre = bool(t.get("gbtn_centre"))
        self.test_btn.setSizePolicy(QSizePolicy.Fixed if centre else QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.test_box.setAlignment(self.test_btn, Qt.AlignHCenter if centre else Qt.Alignment())

    def update_from(self, st):
        if not st:
            return
        s = st["settings"]
        # Session clock
        since = st.get("game_running_since")
        if since:
            self.session.setText(core.fmt_clock((st.get("now") or time.time()) - since))
            self.session_sub.setText("Star Citizen running")
        else:
            self.session.setText("0:00:00")
            self.session_sub.setText("Star Citizen not running")
        away = st.get("afk_since_s") if st["afk"]["state"] != "off" else 0
        self.away.setText(core.fmt_clock(away or 0))
        # Key lights
        sc = st.get("profile") == core.PROFILE_SC
        lights = st.get("lights") or {}
        # 1.1.2 (Nov 24): NumLk, G3 and G4 are unlit in the Desktop profile, so the icons are greyed out
        # whenever the keyboard isn't in the Star Citizen profile (game not running included)
        dim = not sc
        for k, lamp in self.lamps.items():
            on = bool(lights.get(k))
            lamp.setText("%s\n%s" % (k, "ON" if on else "OFF"))
            set_prop(lamp, "st", ("on" if on else "off") if sc else "desk")
            lamp.graphicsEffect().setOpacity(LAMP_DIM if dim else 1.0)
        name, colour = keyboard_profile_line(st)
        self.lamp_note.setStyleSheet("color:%s;font-weight:600;" % keyboard_profile_white())
        self.lamp_prof.setText(name)
        self.lamp_prof.setStyleSheet("color:%s;font-weight:600;" % colour)    # as the Switch wear line
        # Device health
        # K100 (Nov 20): green when all is well, amber for a ckb-next problem, red when not found
        if not st.get("k100"):
            kkey, ktext, ktip = "bad", "Not found", "ckb-next's keyboard isn't there: is ckb-next running?"
        elif not st.get("ckb_running"):
            kkey, ktext, ktip = "warn", "ckb-next off", "ckb-next isn't running, so the profiles can't switch"
        elif st.get("fkey_warning"):
            kkey, ktext, ktip = "warn", "Check profile", st["fkey_warning"]
        else:
            kkey, ktext, ktip = "good", "Connected", "Connected through ckb-next, %s profile" % st.get("profile")
        self.k100_dot.setStyleSheet("background:%s;border-radius:5px;" % C(kkey).name())
        self.k100_val.setText(ktext)
        self.k100_val.setProperty("base", "color:%s;font-weight:600;%s" % (C(kkey).name(), dh_size()))
        self.k100_val.setToolTip(ktip)
        prof = st.get("profile")
        if not st.get("k100"):
            self.k100_line2.setText("Is ckb-next running?")
        elif prof in core.KEYBOARD["profiles"]:
            pname, pcol = keyboard_profile_line(st)
            self.k100_line2.setTextFormat(Qt.RichText)
            self.k100_line2.setText("<span style='color:%s;font-weight:600'>%s</span> profile" % (pcol, pname))
        else:
            self.k100_line2.setText("Profile not known yet")
        # 1.5.0: the Keyboard box's lines
        self.kb_vals["Status"].setText("<span style='color:%s;font-weight:600'>%s</span>" % (C(kkey).name(), ktext))
        self.kb_vals["Status"].setToolTip(ktip)
        self.kb_vals["Keyboard profile"].setText(
            "<span style='color:%s;font-weight:600'>%s</span>" % (keyboard_profile_line(st)[1],
                                                                  html.escape(keyboard_profile_line(st)[0])))
        self.kb_vals["Active app"].setText(html.escape((st.get("app_page") or {}).get("name") or "\u2014"))
        self.kb_vals["Lighting"].setText(k100_light_html(st))
        m = st.get("mouse") or {}
        if not st.get("naga"):
            key, top, line2 = "bad", "Not found", "Plug the Naga back in"
        elif st.get("naga_slot_warning"):
            key, top, line2 = "warn", "Connected", "Not on its VerseBind profile"
        elif m.get("state") == "connected" and m.get("active") is not None:
            key, top = "good", "Connected"
            line2 = profile_html(m, m["active"]) + (" profile" if m["active"] == m.get("vb_profile") else "")
        else:
            key, top, line2 = "good", "Connected", "VerseBind profile"
        self.naga_line2.setTextFormat(Qt.RichText)
        self.naga_dot.setStyleSheet("background:%s;border-radius:5px;" % C(key).name())
        self.naga_val.setText(top)
        self.naga_val.setProperty("base", "color:%s;font-weight:600;%s" % (C(key).name(), dh_size()))
        self.fit_health()
        self.naga_line2.setText(line2)
        live = st.get("naga_live") or {}
        n = live.get("stutters", 0)
        if n:
            self.wear.setText("%d stutter%s smoothed over this session" % (n, "" if n == 1 else "s"))
            self.wear.setStyleSheet("color:%s;font-weight:600;" % C("warn").name())
        else:
            self.wear.setText("No stutters this session")
            self.wear.setStyleSheet("color:%s;font-weight:600;" % C("good").name())
        # Scroll meter (1.2.0: the Star Citizen page's scroll buttons and speed)
        game = core.game_page(s)
        up, down = core.scroll_thumbs(game)
        speed = next((b.get("rate", 9) for b in game["bindings"].values() if b.get("do") == "repeat" and
                      str(b.get("what", "")).startswith("wheel")), 9)
        self.hold_up.setText("Hold %s" % (up or "–"))
        self.hold_down.setText("Hold %s" % (down or "–"))
        held = live.get("held") or []
        set_prop(self.hold_up, "st", "on" if "up" in held else "off")
        set_prop(self.hold_down, "st", "on" if "down" in held else "off")
        d = live.get("scrolling")
        self.scroll_state.setText({"up": "Scrolling up", "down": "Scrolling down"}.get(d, "Idle"))
        self.sdial.set_state(int(speed), d)


LAMP_DIM = 0.28          # how far the Key lights fade outside the Star Citizen profile (1.1.0; 1.1.2)


def keyboard_profile_white():
    """White, or dark grey on the light KDE native theme (the colour of "Verse")."""
    return (THEME["t"].get("name_colours") or NAME_COLOURS.get(THEME["t"].get("name"), ("#ffffff", None)))[0]


def keyboard_profile_line(st):
    """Key lights' profile name (Nov 24): Star Citizen in blue, Desktop in white (dark grey on the
    light KDE native theme). "Keyboard Profile:" above it stays white."""
    white = keyboard_profile_white()
    prof = st.get("profile")
    if prof == core.PROFILE_SC:
        return prof, ((THEME["t"].get("name_colours") or ("", "#1f6fae"))[1] if THEME["t"].get("light")
                      else "#5aa9ff")
    if prof in core.KEYBOARD["profiles"]:
        return prof, white
    return "not known yet", C("muted").name() if "muted" in THEME["t"]["c"] else white


def naga_line(st):
    """The Status page's Naga row (R15, R36): text and colour key."""
    if not st.get("naga"):
        return "not found: plug the Naga back in", "bad"
    colour = core.MOUSE["profile_colours"][core.MOUSE["vb_profile"]]
    k = st.get("naga_keypad") or {}
    live = st.get("naga_live") or {}
    if st.get("naga_slot_warning"):
        return "connected, but not on its %s (VerseBind) profile" % colour, "warn"
    if k.get("taken_over"):
        text = "connected, buttons handled by the %s page (VerseBind profile, %s light)" % (
            (st.get("app_page") or {}).get("name", "?"), colour)
        if live.get("scrolling"):
            text += " · scrolling %s" % live["scrolling"]
        if live.get("stutters"):
            text += " · %d blip%s smoothed" % (live["stutters"], "" if live["stutters"] == 1 else "s")
        return text, "good"
    return "connected · keypad and tilt NOT handled: %s" % k.get("note", "?"), "warn"


def k100_line(st):
    """The Right now K100 row (KDE native and Hangar, Nov 20): coloured like the Naga row, with the
    same rules as Device health: green connected, amber ckb-next problem, red not found."""
    if not st.get("k100"):
        return "not found (is ckb-next running?)", "bad"
    if not st.get("ckb_running"):
        return "connected, but ckb-next isn't running, so the profiles can't switch", "warn"
    if st.get("fkey_warning"):
        return "connected · check ckb-next's Desktop profile (see the warning above)", "warn"
    return "connected through ckb-next", "good"


WARN_INK = "#3a2a00"      # the yellow messages' text colour, the same in every theme


class WarnStack(QWidget):
    """The yellow messages on Status (1.1.0, Nov 24). Each has its own ✕. A closed message stays
    away until its problem clears and comes back, or its wording changes; each also clears by itself once
    the problem is gone."""

    def __init__(self, keys):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.rows = {}
        self.closed = {}
        self.shown = {}
        for k in keys:
            f = QFrame()
            f.setObjectName("warn")
            h = QHBoxLayout(f)
            h.setContentsMargins(12, 10, 8, 10)
            h.setSpacing(10)
            text = label("", wrap=True)
            text.setTextFormat(Qt.RichText)
            h.addWidget(text, 1)
            act = QPushButton()
            act.setObjectName("warnact")
            act.setCursor(Qt.PointingHandCursor)
            act.setStyleSheet("QPushButton#warnact { background: #ffe58a; color: %s; border: 2px solid #e0a800; "
                              "border-radius: 5px; padding: 5px 12px; font-weight: 700; font-size: 13px; "
                              "letter-spacing: 0px; text-transform: none; } "
                              "QPushButton#warnact:hover { background: #ffd84d; } "
                              "QPushButton#warnact:disabled { color: #8a7a40; }" % WARN_INK)
            act.setVisible(False)
            h.addWidget(act, 0, Qt.AlignVCenter)
            x = QPushButton("✕")
            x.setObjectName("warnclose")
            x.setToolTip("Close this message")
            x.setCursor(Qt.PointingHandCursor)
            x.setFlat(True)
            x.setFixedSize(28, 28)
            x.setStyleSheet("QPushButton#warnclose { border: none; background: transparent; font-size: 16px; "
                            "font-weight: 700; padding: 0; color: %s; } "
                            "QPushButton#warnclose:hover { background: rgba(58,42,0,40); border-radius: 4px; }"
                            % WARN_INK)
            x.clicked.connect(lambda _c=False, key=k: self.close_one(key))
            h.addWidget(x, 0, Qt.AlignTop)
            v.addWidget(f)
            f.setVisible(False)
            self.rows[k] = (f, text, act, x)
        self.setVisible(False)

    def set_action(self, key, text, fn):
        act = self.rows[key][2]
        act.setText(text)
        act.setVisible(True)
        act.clicked.connect(lambda: fn(act))

    def close_one(self, key):
        self.closed[key] = self.shown.get(key)
        self.rows[key][0].setVisible(False)
        self.setVisible(any(f.isVisibleTo(self) for f, *_r in self.rows.values()))
        log_line("Yellow message closed (%s)" % key)

    def show_messages(self, messages):
        """messages: {key: html}; keys left out have no problem right now."""
        for k in list(self.closed):
            if k not in messages or messages[k] != self.closed[k]:
                del self.closed[k]
        self.shown = dict(messages)
        any_on = False
        for k, (f, text, _act, _x) in self.rows.items():
            on = k in messages and k not in self.closed
            if on and text.text() != messages[k]:
                text.setText(messages[k])
            f.setVisible(on)
            any_on = any_on or on
        self.setVisible(any_on)


class MousePanel(QWidget):
    """1.2.0 (Nov 25): the Mouse panel under Click & Hold and Sprint, beside the tall Anti-AFK card."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        mf, mv = panel("Mouse", "gadget")
        self.frame = mf
        row = QHBoxLayout()
        row.setSpacing(14)
        info = QGridLayout()
        info.setHorizontalSpacing(12)
        info.setVerticalSpacing(4)
        self.vals = {}
        for i, k in enumerate(("Status", "Mouse profile", "Active app", "Lighting", "Last button",
                               "Switch wear")):
            info.addWidget(label(k, "gsub"), i, 0, Qt.AlignTop)
            vl = label("—", wrap=True)
            vl.setTextFormat(Qt.RichText)
            info.addWidget(vl, i, 1)
            self.vals[k] = vl
        info.setColumnStretch(1, 1)
        row.addLayout(info, 1)
        self.dpi_box = QWidget()
        dpi = QVBoxLayout(self.dpi_box)
        dpi.setContentsMargins(0, 0, 0, 0)
        dpi.setSpacing(2)
        self.big = label("—", "gbig")
        self.big.setAlignment(Qt.AlignHCenter)
        dpi.addWidget(self.big)
        self.dpi_lines = []
        for t in ("DPI", "", ""):
            l2 = label(t, "gsub")
            l2.setAlignment(Qt.AlignHCenter)
            dpi.addWidget(l2)
            self.dpi_lines.append(l2)
        dpi.addStretch(1)
        row.addWidget(self.dpi_box)
        row.addSpacing(28)          # Nov 25: the DPI readout moved in from the right edge
        mv.addLayout(row)
        mv.addStretch(1)
        lay.addWidget(mf)

    def update_from(self, st):
        m = st.get("mouse") or {}
        state, _k = mouse_state_html(m)
        self.vals["Status"].setText(state)
        act = m.get("active")
        self.vals["Mouse profile"].setText(profile_html(m, act) if m.get("state") == "connected" and act is not None
                                           else "—")
        self.vals["Active app"].setText(html.escape((st.get("app_page") or {}).get("name") or "—"))
        live = m.get("live") or {}
        self.vals["Lighting"].setText(light_html(live))
        last = (st.get("naga_live") or {}).get("last")
        if last:
            res = last.get("result") or ""
            tail = ", repeating" if res.startswith("Scroll") and "held" in res else ""
            self.vals["Last button"].setText("%s \u2192 %s%s" % (html.escape(last["name"]),
                                                                  html.escape(res.split(" (")[0].split(" while")[0]),
                                                                  tail))
        else:
            self.vals["Last button"].setText("—")
        n = (st.get("naga_live") or {}).get("stutters", 0)      # 1.2.1: moved here from Device health
        self.vals["Switch wear"].setText(
            "<span style='color:%s;font-weight:600'>%s</span>" % (
                C("warn").name(), "%d stutter%s smoothed over this session" % (n, "" if n == 1 else "s"))
            if n else "<span style='color:%s;font-weight:600'>No stutters this session</span>" % C("good").name())
        show = bool((st.get("settings") or {}).get("mouse_show_dpi", True))
        self.dpi_box.setVisible(show)
        if live.get("dpi"):
            self.big.setText(str(live["dpi"]))
            # 1.5.0 (Nov 29): no stage shown anywhere; the polling rate moves up a line
            self.dpi_lines[1].setText("%s Hz" % live["polling"] if live.get("polling") else "")
            self.dpi_lines[2].setText("")
        else:
            self.big.setText("—")
            self.dpi_lines[1].setText("")
            self.dpi_lines[2].setText("")


def apps_state_html(st):
    """1.5.1 (Dec 1): Right now > Application, one line per app page: the app in use first, then the
    others, most recently used first; "No active application" when none is running."""
    rows = st.get("apps_state")
    if rows is None:                       # an engine older than 1.5.1: the old Star Citizen line
        g = st.get("game")
        rows = [{"name": "Star Citizen", "state": {"focused": "in use", "in background": "running"}.get(g, "not running")}]
    if not any(r["state"] != "not running" for r in rows):
        return "<span style='color:%s'>No active application</span>" % C("muted").name()
    out = []
    for r in rows:
        name = html.escape(r["name"])
        if r["state"] == "in use":
            out.append("<span style='color:%s;font-weight:600'>%s · running, in use</span>" % (C("good").name(), name))
        elif r["state"] == "running":
            out.append("%s · running" % name)
        else:
            out.append("<span style='color:%s'>%s · not running</span>" % (C("muted").name(), name))
    return "<br>".join(out)


class StatusPage(QWidget):
    ROWS = [("game", "Application"), ("profile", "Keyboard profile"), ("naga", "Naga Mouse"), ("k100", "K100 Keyboard"),
            ("integrity", "Mouse profile integrity check"), ("sleep", "Screen lock and sleep"), ("engine", "Engine")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        self.scroll_area = scroll            # 1.5.1: Widget-like fades its scroll bar with the frame
        inner = QWidget()
        scroll.setWidget(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(12)

        # engine not running
        self.down = QFrame()
        self.down.setObjectName("bad")
        h = QHBoxLayout(self.down)
        h.setContentsMargins(12, 8, 12, 8)
        h.addWidget(label("The VerseBind engine isn't running, so nothing below works right now.", wrap=True), 1)
        self.start_btn = QPushButton("Start engine")
        self.start_btn.clicked.connect(start_engine)
        h.addWidget(self.start_btn)
        v.addWidget(self.down)

        # warnings: ckb-next not running (1.1.0), Naga profile (R36), ckb-next Desktop profile (Stage 1a finding)
        self.warn = WarnStack(("mouse", "ckb", "naga", "fkey"))
        self.mouse_msg = (None, 0.0)              # 1.2.0: the "switched back" message closes after 5 s 
        self.warn.set_action("ckb", "Start ckb-next", self.start_ckb)
        v.addWidget(self.warn)

        # the three cards (D3: NumLk and G3 show status only)
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.numlk = KeyCard("NumLk", "Click & Hold", kind="on")
        self.g3 = KeyCard("G3", "Sprint", kind="on")
        self.afk_btn = QPushButton("Turn on")
        self.afk_btn.setObjectName("primary")
        self.afk_btn.clicked.connect(self.toggle_afk)
        self.g4 = KeyCard("G4", "Anti-AFK", self.afk_btn, kind="afk", dial=True)
        # 1.2.0 (Nov 25): the 1.1.2 layout, with Click & Hold and Sprint as tall as their content and the
        # Mouse panel in the space under them, beside the tall Anti-AFK card. The same in every theme.
        cards = QGridLayout()
        cards.setHorizontalSpacing(12)
        cards.setVerticalSpacing(12)
        cards.addWidget(self.numlk, 0, 0)
        cards.addWidget(self.g3, 0, 1)
        cards.addWidget(self.g4, 0, 2, 2, 1)
        self.mouse_panel = MousePanel()
        cards.addWidget(self.mouse_panel, 1, 0, 1, 2)
        cards.setRowStretch(1, 1)
        for c in range(3):
            cards.setColumnStretch(c, 1)
        self.cards_row = QWidget()
        self.cards_row.setLayout(cards)
        cards.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.cards_row)

        self.gadgets = Gadgets(win)
        v.addWidget(self.gadgets)

        # Right now (Recent activity has its own page, Activity log: Nov 18)
        f, pv = panel("Right now")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(5)
        self.vals = {}
        self.keys = {}
        for i, (key, text) in enumerate(self.ROWS):
            kl = label(text, "key")
            self.keys[key] = kl
            grid.addWidget(kl, i, 0, Qt.AlignTop)
            val = label("…", wrap=True, sel=True)
            grid.addWidget(val, i, 1)
            self.vals[key] = val
        grid.setColumnStretch(1, 1)
        pv.addLayout(grid)
        v.addWidget(f)
        self.right_now = f
        v.addStretch(1)
        self.flash_on = False
        self.flasher = QTimer(self)
        self.flasher.timeout.connect(self._flash)

    def apply_theme(self, t):
        up = t.get("upgraded")
        self.gadgets.setVisible(up)
        self.gadgets.apply_theme(t)
        self.g4.dial.setVisible(up)
        self.g4.dial_slot.setVisible(up)
        w, h, lift = t.get("dial_size", (110, 112 if t.get("dial") == "ring" else 128, 0))
        self.g4.size_dial(w, h, lift)
        for c in (self.numlk, self.g3, self.g4):
            c.layout().setContentsMargins(*((16, 16, 16, 16) if t.get("chamfer") else (14, 12, 14, 12)))
            c.update()
        # Right now: the Naga and K100 rows are in Device health in the upgraded themes (Nov 20)
        for key in ("naga", "k100", "profile"):
            self.vals[key].setVisible(not up)
            self.keys[key].setVisible(not up)
        QTimer.singleShot(0, self.reserve_lines)

    def reserve_lines(self):
        """Room for two lines in each card's status line, so turning a toggle on or off never changes the
        cards' height and pushes the rest of the page down (Nov 20)."""
        for c in (self.numlk, self.g3, self.g4):
            lh = c.line.fontMetrics().lineSpacing()
            c.line.setMinimumHeight(2 * lh + 2)
            c.desc.setMinimumHeight(2 * c.desc.fontMetrics().lineSpacing() + 2)

    def _flash(self):
        self.flash_on = not self.flash_on
        self.g4.set_nudge(self.flash_on)

    def toggle_afk(self):
        st = self.win.last
        on = not (st and st.get("afk", {}).get("state", "off") != "off")
        self.win.client.command("antiafk %s" % ("on" if on else "off"))
        self.win.refresh()

    def update_from(self, st):
        self.down.setVisible(st is None)
        if st is None:
            for c in (self.numlk, self.g3, self.g4):
                c.set_on(False, "—")
                c.line.setText("Engine not running")
            self.g4.dial.set_state(None)
            self.afk_btn.setEnabled(False)
            for k in self.vals:
                self.vals[k].setText("—")
            self.vals["engine"].setText("not running (or not responding) · window %s" % core.VERSION)
            self.warn.setVisible(False)
            return
        s = st["settings"]
        focused = st["game"] == "focused"
        sk, cb = core.hold_keys(s)                    # 1.4.0: from the Star Citizen page
        btn = core.key_choice_name(cb)
        keys = " + ".join(core.key_choice_name(k) for k in sk)
        self.numlk.desc.setText("Holds %s down for you. A real %s click lets go." % (btn.split(" (")[0],
                                btn.split(" (")[-1].rstrip(")")))
        self.g3.desc.setText("Holds %s. A real %s tap stops it." % (keys, " or ".join(
            core.key_choice_name(k).replace(" arrow", "") for k in sk)))
        self.g4.desc.setText("Nudges mouse when AFK for %s while game is focused."
                             % core.fmt_secs(s["afk_start_after_s"]))
        self.numlk.set_on(st["held_click"])
        self.numlk.line.setText("Holding %s now" % btn.split(" (")[0] if st["held_click"] else
                                "Press NumLk in the game" if focused else "Press NumLk in the game (not focused now)")
        self.g3.set_on(st["sprint"])
        self.g3.line.setText("Sprinting now" if st["sprint"] else
                             "Press G3 in the game" if focused else "Press G3 in the game (not focused now)")
        a = st["afk"]
        on = a["state"] != "off"
        self.g4.set_on(on)
        self.g4.line.setText(afk_line(a))
        # 1.5.0 (Nov 29): dimmed while the focused app's page doesn't allow anti-AFK
        blocked = core.afk_not_allowed_page(s, (st.get("app_page") or {}).get("id"))
        fx = self.g4.graphicsEffect()
        if not isinstance(fx, QGraphicsOpacityEffect):
            fx = QGraphicsOpacityEffect(self.g4)
            self.g4.setGraphicsEffect(fx)
        fx.setOpacity(0.4 if blocked else 1.0)
        if blocked:
            self.g4.line.setText("Not allowed in %s" % blocked["name"])
        self.g4.setToolTip("%s's page doesn't allow anti-AFK (Settings \u203a Apps \u203a %s \u203a When it is "
                           "used\u2026)" % (blocked["name"], blocked["name"]) if blocked else "")
        self.g4.dial.set_state(a)
        if a["state"] == "nudging":                  # Anti-AFK still flashes amber while nudging
            if not self.flasher.isActive():
                self.flasher.start(300)
        elif self.flasher.isActive() or self.flash_on:
            self.flasher.stop()
            self.flash_on = False
            self.g4.set_nudge(False)
        self.afk_btn.setEnabled(True)
        self.afk_btn.setText("Turn off" if on else "Turn on")
        set_prop(self.afk_btn, "on", "true" if on else "false")
        if THEME["t"].get("upgraded"):
            self.gadgets.update_from(st)

        v = self.vals
        v["game"].setTextFormat(Qt.RichText)
        v["game"].setText(apps_state_html(st))
        prof = st.get("profile", "unknown")
        extra = ""
        if st.get("profile_manual"):
            extra = "  (set with the keyboard's profile key; VerseBind takes over at your next click into or out "\
                    "of the game)"
        elif prof != st.get("profile_wanted"):
            extra = "  (switching to %s)" % st.get("profile_wanted")
        if st.get("test_hold_sc"):
            extra += "  (held by the Test screen)"
        if not st.get("ckb_running"):
            extra += "  — ckb-next is not running"
        v["profile"].setText(prof + extra)
        text, key = naga_line(st)
        v["naga"].setText(text)
        i = (st.get("mouse") or {}).get("integrity") or {}
        istate = i.get("state") or "not checked"
        if not s.get("mouse_integrity_check"):
            itext, ikey = "off (Settings \u203a Mouse (Naga))", "muted"
        elif istate in ("ok", "repaired"):
            itext, ikey = "%s \u00b7 %s%s" % ("OK" if istate == "ok" else "Repaired", i.get("text", ""),
                                               (" (checked %s)" % i["at"]) if i.get("at") else ""), "good"
        elif istate in ("failed", "no profile"):
            itext, ikey = "FAILED \u00b7 %s" % i.get("text", ""), "bad"
        elif istate == "not written":             # 1.5.2: writing to the mouse is switched off
            itext, ikey = "Differs \u00b7 %s" % i.get("text", ""), "warn"
        else:
            itext, ikey = "not checked yet", "muted"
        v["integrity"].setText(itext)
        v["integrity"].setStyleSheet("color:%s;font-weight:600;" % C(ikey).name())
        self.mouse_panel.update_from(st)
        v["naga"].setStyleSheet("color:%s;font-weight:600;" % C(key).name())
        text, key = k100_line(st)
        v["k100"].setText(text)
        v["k100"].setStyleSheet("color:%s;font-weight:600;" % C(key).name())
        if st.get("sleep_block"):
            bad = [d.split(":")[0] for d in st.get("sleep_block_detail", []) if "FAILED" in d]
            v["sleep"].setText("blocked while anti-AFK is on" + ("  (not blocked: %s)" % ", ".join(bad) if bad else ""))
        else:
            v["sleep"].setText("normal")
        up = st.get("uptime_s", 0)
        notes = []
        if st.get("restarted_after_problem"):
            notes.append("restarted after a problem")
        if st.get("virtual") != "ready":
            notes.append("virtual devices %s" % st.get("virtual"))
        if not st.get("kwin_script"):
            notes.append("focus script not reporting")
        v["engine"].setText("running, up %d:%02d:%02d · %s%s" % (up // 3600, up // 60 % 60, up % 60, st.get("version"),
                            (" · " + "; ".join(notes)) if notes else ""))
        warnings = {}
        msg = (st.get("mouse") or {}).get("message")
        if msg and msg.get("seq") != self.mouse_msg[0]:
            self.mouse_msg = (msg["seq"], time.monotonic() + 5.0)
            log_line("Status: %s" % msg["text"])
        if msg and time.monotonic() < self.mouse_msg[1]:
            left = max(1, int(round(self.mouse_msg[1] - time.monotonic())))
            warnings["mouse"] = "<b>%s</b> <span style='font-size:11px'>(closes in %d seconds)</span>" % (
                html.escape(msg["text"]), left)
        if not st.get("ckb_running") and st.get("ckb_missing_s", 0) >= CKB_MISSING_WARN_S:
            warnings["ckb"] = ("<b>ckb-next isn't running.</b> The K100 can't switch profiles and the key lights "
                               "won't show until it starts (it normally starts by itself at login).")
        if st.get("naga_slot_warning"):
            first, _, rest = st["naga_slot_warning"].partition(". ")
            warnings["naga"] = "<b>%s.</b> %s" % (html.escape(first), html.escape(rest))
        if st.get("fkey_warning"):
            warnings["fkey"] = "<b>Check ckb-next's Desktop profile.</b> " + html.escape(st["fkey_warning"])
        self.warn.show_messages(warnings)

    def start_ckb(self, btn):
        btn.setEnabled(False)
        btn.setText("Starting ckb-next…")
        if not start_ckb_next():
            QMessageBox.warning(self, "VerseBind", "ckb-next could not be started. In Konsole, try: ckb-next")

        def back():
            btn.setText("Start ckb-next")
            btn.setEnabled(True)
        QTimer.singleShot(20000, back)            # the message goes away by itself once ckb-next is up


# --------------------------------------------------------------------------
# Settings page
# --------------------------------------------------------------------------

class KeysDialog(QDialog):
    def __init__(self, parent, what, current):
        super().__init__(parent)
        self.what = what
        self.setWindowTitle("VerseBind — %s" % {"sprint": "Sprint keys", "click": "Click & Hold button",
                                                 "scroll": "Naga scroll buttons"}[what])
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(10)
        v.setSizeConstraint(QLayout.SetMinimumSize)        # never smaller than the text needs
        self.setMinimumWidth(500)
        self.boxes = []
        if what == "scroll":
            v.addWidget(label("Choose the side-keypad buttons that scroll while held in the game, for example if "
                              "a switch starts to stutter. They must be different. Button %d isn't offered: it "
                              "gives Tab in the game." % core.TAB_BUTTON, wrap=True))
            for i, text in enumerate(("Naga button that scrolls up", "Naga button that scrolls down")):
                box = QComboBox()
                for n in core.SCROLL_BUTTON_CHOICES:
                    box.addItem("button %d" % n, n)
                box.setCurrentIndex(max(0, box.findData(current[i])))
                row = QHBoxLayout()
                row.addWidget(label(text))
                row.addWidget(box, 1)
                v.addLayout(row)
                self.boxes.append(box)
            self.warn = label("", wrap=True)
            self.warn.setStyleSheet("color:#da4453;")
            v.addWidget(self.warn)
            default = core.DEFAULT_SETTINGS["scroll_buttons"]
        elif what == "sprint":
            v.addWidget(label("Sprint holds these keys down. A real tap of either one stops it.\n"
                              "Change them only if you change your sprint bind in Star Citizen.", wrap=True))
            for i in range(2):
                box = QComboBox()
                if i == 1:
                    box.addItem("(no second key)", None)
                for code, name in core.SPRINT_KEY_CHOICES:
                    box.addItem(name, code)
                want = current[i] if i < len(current) else None
                box.setCurrentIndex(max(0, box.findData(want)))
                row = QHBoxLayout()
                row.addWidget(label("Key %d" % (i + 1)))
                row.addWidget(box, 1)
                v.addLayout(row)
                self.boxes.append(box)
            default = core.DEFAULT_SETTINGS["sprint_keys"]
        else:
            v.addWidget(label("Click & Hold holds this mouse button down. A real click of the same button lets go.",
                              wrap=True))
            box = QComboBox()
            for code, name in core.CLICK_CHOICES:
                box.addItem(name, code)
            box.setCurrentIndex(max(0, box.findData(current)))
            v.addWidget(box)
            self.boxes.append(box)
            default = core.DEFAULT_SETTINGS["click_button"]
        self.default = default
        for w in self.findChildren(QLabel):
            if w.wordWrap():
                w.setMinimumWidth(460)                     # so the wrapped text gets its full height
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        back = bb.addButton("Put back the default", QDialogButtonBox.ResetRole)
        back.clicked.connect(self.put_back)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def accept(self):
        if self.what == "scroll" and self.boxes[0].currentData() == self.boxes[1].currentData():
            self.warn.setText("Scroll up and scroll down must be different buttons.")
            return
        super().accept()

    def put_back(self):
        if self.what == "scroll":
            for box, n in zip(self.boxes, self.default):
                box.setCurrentIndex(box.findData(n))
        elif self.what == "sprint":
            self.boxes[0].setCurrentIndex(self.boxes[0].findData(self.default[0]))
            self.boxes[1].setCurrentIndex(self.boxes[1].findData(self.default[1]))
        else:
            self.boxes[0].setCurrentIndex(self.boxes[0].findData(self.default))

    def value(self):
        if self.what == "scroll":
            return [b.currentData() for b in self.boxes]
        if self.what == "sprint":
            vals = [b.currentData() for b in self.boxes if b.currentData() is not None]
            return vals
        return self.boxes[0].currentData()


class SliderRow(QWidget):
    def __init__(self, page, key, title, lo, hi, step, default, fmt, note=""):
        super().__init__()
        self.page, self.key, self.fmt = page, key, fmt
        self.lo, self.hi, self.default, self.note = lo, hi, default, note
        g = QGridLayout(self)
        g.setContentsMargins(0, 2, 0, 2)
        self.title = label(title)
        g.addWidget(self.title, 0, 0)
        self.val = label("", )
        self.val.setStyleSheet("font-weight:600;")
        self.val.setMinimumWidth(70)
        self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        g.addWidget(self.val, 0, 2)
        self.s = QSlider(Qt.Horizontal)
        self.s.setRange(lo, hi)
        self.s.setSingleStep(step)
        self.s.setPageStep(step * 2)
        self.step = step
        self.s.setMinimumWidth(150)
        g.addWidget(self.s, 0, 1)
        self.help = label("", "dim", wrap=True)
        g.addWidget(self.help, 1, 1, 1, 2)
        self.set_note(note)
        g.setColumnStretch(1, 1)
        g.setColumnMinimumWidth(0, 250)
        self.s.valueChanged.connect(self.moved)
        self.s.sliderReleased.connect(self.commit)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.commit)
        self.dirty = False

    def set_note(self, note):
        f = self.fmt
        self.help.setText("%s to %s, default %s%s" % (f(self.lo), f(self.hi), f(self.default),
                                                      ("  ·  " + note) if note else ""))

    def moved(self, value):
        snapped = int(round(value / self.step) * self.step) if self.step > 1 else value
        snapped = max(self.s.minimum(), min(self.s.maximum(), snapped))
        if snapped != value:
            self.s.blockSignals(True)
            self.s.setValue(snapped)
            self.s.blockSignals(False)
        self.val.setText(self.fmt(snapped))
        self.dirty = True
        self.timer.start(500)                  # saves automatically (R26)

    def commit(self):
        if self.dirty:
            self.dirty = False
            self.page.win.client.set(self.key, int(self.s.value()))
            self.page.win.refresh()

    def show_value(self, v):
        if self.dirty or self.s.isSliderDown():
            return
        self.s.blockSignals(True)
        self.s.setValue(int(v))
        self.s.blockSignals(False)
        self.val.setText(self.fmt(int(v)))


_CKB_CACHE = {"mtime": None, "data": {}}


def ckb_bindings_cached():
    """1.4.0: ckb-next's key bindings, read again only when its settings file changes."""
    path = os.path.join(os.path.expanduser("~"), ".config", "ckb-next", "ckb-next.conf")
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return {}
    if mt != _CKB_CACHE["mtime"]:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                _CKB_CACHE["data"] = core.ckb_bindings(f.read())
            _CKB_CACHE["mtime"] = mt
        except OSError:
            return {}
    return _CKB_CACHE["data"]


_CKB_LIGHT = {"mtime": None, "data": {}}


def ckb_lighting_cached():
    """1.5.0: each ckb-next profile's lighting, read again only when ckb-next's settings file changes."""
    path = os.path.join(os.path.expanduser("~"), ".config", "ckb-next", "ckb-next.conf")
    try:
        mt = os.path.getmtime(path)
        if mt != _CKB_LIGHT["mtime"]:
            with open(path, encoding="utf-8", errors="replace") as f:
                _CKB_LIGHT["data"] = core.ckb_lighting(f.read())
            _CKB_LIGHT["mtime"] = mt
    except OSError:
        return {}
    return _CKB_LIGHT["data"]


def k100_light_html(st):
    """Status > Keyboard > Lighting (1.5.0, Nov 29): the profile's effect and main colour, in that colour,
    as ckb-next's own settings have them."""
    if not st.get("k100"):
        return "\u2014"
    li = ckb_lighting_cached().get(st.get("profile") or "")
    if not li:
        return "<span style='color:%s'>not known</span>" % C("muted").name()
    word = core.colour_word(li["colour"]) if li.get("colour") else ""
    text = li["effect"]                 # in its colour, as the Mouse box shows its lighting
    col = li["colour"] if li.get("colour") and word not in ("black",) else C("text").name()
    if THEME["t"].get("light") and word == "white":
        col = C("text").name()
    return "<span style='color:%s;font-weight:600'>%s</span>" % (col, html.escape(text))


KEY_LEGEND = [("vb", "VerseBind decides", "ckb-next makes the key send a spare F key; what it does is chosen on "
                                          "each app page in VerseBind."),
              ("ckb", "Set in ckb-next", "a macro or key ckb-next types by itself; change it in ckb-next."),
              ("todo", "Not set up yet", "ckb-next doesn't make this key send anything yet (one step in ckb-next, "
                                         "see Help \u203a Keyboard and ckb-next).")]


def key_legend(vertical=True):
    """1.4.0 (Nov 27): one boxed explanation per outline, drawn with the same outline as the keys."""
    lay = QVBoxLayout() if vertical else QHBoxLayout()
    lay.setSpacing(6)
    for kind, head, text in KEY_LEGEND:
        l2 = label("<b>%s</b>: %s" % (head, text), wrap=True)
        l2.setTextFormat(Qt.RichText)
        l2.setProperty("class", "legend")
        l2.setProperty("kind", kind)
        lay.addWidget(l2)
    return lay



class BackupPanel:
    """1.5.1 (Dec 1): the Backup and restore panel, on Settings > General since 1.5.1 (it was on All apps,
    which made it look like it backed up the app pages only)."""

    def build_backup(self):
        """1.4.0 (Nov 27): the one place for backups (replaces every Import/Export). A full backup is one
        file; Restore asks what to bring back. Automatic backups after changes; manual ones any time."""
        f, pv = panel("Backup and restore")
        t = label("A backup is one file with everything: every app page (keyboard and mouse parts), VerseBind's own "
                  "settings, ckb-next's profiles and the newest copy of the Naga's own memory. When you restore, "
                  "you choose what to bring back.", "dim", wrap=True)
        pv.addWidget(t)
        pv.addSpacing(12)                 # 1.5.0 (Nov 29): a line of space after the explanation
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(4)
        self.bk_vals = {}
        # 1.5.0: a blank line between the sections; "Kept in" with one item per line
        rows = [("Automatic backups", 0), (None, 0), ("Newest backup", 0), (None, 0), ("Kept in:", 0),
                ("Folder", 1), ("# of backups", 1), ("# made by you", 2), ("Notes", 1)]
        for i, (k, indent) in enumerate(rows):
            if k is None:
                g.setRowMinimumHeight(i, 12)
                continue
            if k == "Kept in:":
                g.addWidget(label(k, "key"), i, 0, 1, 2)
                continue
            if indent < 2:
                kl = label(k, "key")
                kl.setContentsMargins(18 * indent, 0, 0, 0)
                g.addWidget(kl, i, 0, Qt.AlignTop)
            val = label("\u2026", wrap=True)
            val.setTextFormat(Qt.RichText)
            g.addWidget(val, i, 1)
            self.bk_vals[k] = val
        g.setColumnStretch(1, 1)
        pv.addLayout(g)
        pv.addSpacing(6)
        self.bk_vals["Automatic backups"].setText(
            "a minute after any change to VerseBind's settings or app pages, when ckb-next's profiles change, and "
            "when VerseBind is upgraded. The newest 10 are kept; backups you make yourself are never deleted.")
        row = QHBoxLayout()
        b = QPushButton("Make a full backup now")
        b.setObjectName("primary")
        b.clicked.connect(self.backup_now)
        row.addWidget(b)
        b = QPushButton("Restore\u2026")
        b.clicked.connect(lambda: RestoreDialog(self.win).exec())
        row.addWidget(b)
        self.undo_btn = QPushButton("Undo the last restore")
        self.undo_btn.setEnabled(False)
        self.undo_btn.setToolTip("Puts things back as they were just before your last restore")
        self.undo_btn.clicked.connect(self.undo_restore)
        row.addWidget(self.undo_btn)
        row.addStretch(1)
        b = QPushButton("Open the backups folder")
        b.clicked.connect(self.open_backups)
        row.addWidget(b)
        pv.addLayout(row)
        return f

    def backup_now(self):
        r = self.win.client.command("backup now", timeout=10)
        if not r.startswith("ok"):
            QMessageBox.warning(self, "VerseBind", "The backup wasn't saved: %s" % r)
        self.win.refresh()

    def undo_restore(self):
        if QMessageBox.question(self, "VerseBind", "Put things back as they were just before your last restore?") \
                != QMessageBox.Yes:
            return
        r = self.win.client.command("backup undo", timeout=10)
        (self.win.toasts.show_text if r.startswith("ok") else lambda x: QMessageBox.warning(self, "VerseBind", x))(
            "Last restore undone" if r.startswith("ok") else r)
        self.win.refresh()

    def open_backups(self):
        os.makedirs(backups_folder(), exist_ok=True)
        subprocess.Popen(["xdg-open", backups_folder()], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)

    def fill_backup(self, st):
        bk = st.get("backups") or {}
        last = bk.get("last")
        newest = bk.get("newest")
        if last and newest and last.get("path") == newest.get("path"):
            text = "%s \u00b7 %s, %s" % (html.escape(newest["when"]), core.BACKUP_KINDS.get(last["kind"], ""),
                                         html.escape(last["why"]))
        elif newest:
            text = "%s \u00b7 %s" % (html.escape(newest["when"]), html.escape(newest["name"]))
        else:
            text = "none yet"
        if bk.get("pending"):
            text += " \u00b7 <i>a new one is due in about a minute</i>"
        self.bk_vals["Newest backup"].setText(text)
        self.bk_vals["Folder"].setText("<code>%s</code>" % html.escape(backups_folder().replace(
            os.path.expanduser("~"), "~")))
        self.bk_vals["# of backups"].setText("%d automatic" % bk.get("auto", 0))
        self.bk_vals["# made by you"].setText("%d made by you" % bk.get("manual", 0))
        self.bk_vals["Notes"].setText("Pika Backup copies this folder too")
        self.undo_btn.setEnabled(bool(bk.get("undo")))


class SettingsPage(BackupPanel, QWidget):
    """1.2.0: one class for three Settings pages (left column, Nov 25): "general" (Timing and movement, Options),
    "keyboard" (Keys VerseBind sends, Other G keys) and "themes" (Theme). The Naga panel is gone: its scroll
    buttons are bindings on the app pages now."""

    HEADS = {"general": "General", "keyboard": "Keyboard (K100)", "themes": "Themes"}

    def __init__(self, win, part="general"):
        super().__init__()
        self.win = win
        self.part = part
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(12)
        v.addWidget(label("Settings \u00b7 %s" % self.HEADS[part], "pagehead"))
        v.addWidget(label("Changes are saved automatically and are kept when VerseBind restarts.", "dim"))
        self.sliders = {}
        self.opt = {}
        self.g_edits = {}
        self.theme_by_name = {}
        self.g_shown = None
        if part == "general":
            self.build_general(v)
        elif part == "keyboard":
            self.build_keyboard(v)
        else:
            self.build_themes(v)
        v.addStretch(1)

    def build_general(self, v):
        secs = core.fmt_secs
        f, pv = panel("Timing and movement")
        d = core.DEFAULT_SETTINGS
        self.sliders = {
            "afk_start_after_s": SliderRow(self, "afk_start_after_s", "Anti-AFK: start after", 10, 300, 5,
                                           d["afk_start_after_s"], secs),
            "afk_every_s": SliderRow(self, "afk_every_s", "Anti-AFK: nudge every", 10, 300, 5, d["afk_every_s"], secs),
            "afk_move": SliderRow(self, "afk_move", "Anti-AFK: nudge amount", 1, 80, 1, d["afk_move"],
                                  lambda n: "%d unit%s" % (n, "" if n == 1 else "s"),
                                  "about a pixel each on the desktop; a small turn of the view in the game"),
        }
        for r in self.sliders.values():
            pv.addWidget(r)
        pv.addWidget(label("The Naga's scroll speed is set on each app page (the button's repeat speed).", "dim",
                           wrap=True))
        v.addWidget(f)
        self.build_options(v)
        v.addSpacing(14)
        v.addWidget(self.build_backup())         # 1.5.1: moved here from All apps

    def build_keyboard(self, v):
        # 1.4.0 (Nov 27): a Keyboard status box like the mouse one; "Keys VerseBind sends" moved to the
        # app pages (the keys Sprint holds etc. are chosen where the action is chosen); all six G keys, read from
        # ckb-next and outlined by who decides what they do, with a boxed legend (same boxes as Special keys).
        f, pv = panel("Keyboard")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(4)
        self.kvals = {}
        for i, k in enumerate(("Status", "ckb-next profile", "Active app", "Key lights", "Last special key")):
            g.addWidget(label(k, "key"), i, 0, Qt.AlignTop)
            val = label("\u2026", wrap=True)
            val.setTextFormat(Qt.RichText)
            g.addWidget(val, i, 1)
            self.kvals[k] = val
        g.setColumnStretch(1, 1)
        pv.addLayout(g)
        row = QHBoxLayout()
        row.addWidget(label("Try the keys on the Test screen (Keyboard).", "dim", wrap=True), 1)
        b = QPushButton("Open the Test screen")
        b.clicked.connect(lambda: self.win.go("Test screen", "keys"))
        row.addWidget(b)
        pv.addLayout(row)
        v.addWidget(f)

        f, pv = panel("G keys")
        # 1.5.0 (Nov 29): the G keys first under their own heading, the outline legend below them
        pv.addWidget(label("<b>Your G keys and what each one does right now</b> (read from ckb-next's own settings; "
                           "VerseBind only reads them):", wrap=True))
        pv.addSpacing(2)
        self.g_rows = {}
        for k in ["G1", "G2", "G3", "G4", "G5", "G6"]:
            fr = QFrame()
            fr.setProperty("class", "legend")
            fl = QHBoxLayout(fr)
            fl.setContentsMargins(11, 8, 11, 8)
            fl.setSpacing(12)
            kl = label(k)
            kl.setStyleSheet("font-weight:700;font-size:15px;")
            kl.setFixedWidth(34)
            fl.addWidget(kl, 0, Qt.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(4)
            txt = label("", wrap=True)
            txt.setTextFormat(Qt.RichText)
            col.addWidget(txt)
            e = QLineEdit()
            e.setMaxLength(core.G_KEY_MAX)
            e.setPlaceholderText("Short description for Status, Keys and buttons and Help (optional)")
            e.editingFinished.connect(self.save_g_keys)
            col.addWidget(e)
            if k in core.G_KEYS:
                self.g_edits[k] = e
            else:
                e.hide()
            fl.addLayout(col, 1)
            pv.addWidget(fr)
            self.g_rows[k] = (fr, txt, e)
        # 1.5.1 (Dec 1): the outline legend folds open in place under a button below the G keys
        pv.addSpacing(10)
        row = QHBoxLayout()
        self.legend_btn = QPushButton()
        self.legend_btn.setCheckable(True)
        self.legend_btn.setToolTip("Who decides what a G key does: click to show or hide the legend")
        self.legend_btn.clicked.connect(self.toggle_legend)
        row.addWidget(self.legend_btn)
        row.addStretch(1)
        pv.addLayout(row)
        self.legend_box = QWidget()
        ll = QVBoxLayout(self.legend_box)
        ll.setContentsMargins(0, 6, 0, 0)
        ll.setSpacing(4)
        ll.addWidget(label("Who decides what a G key does:", "dim", wrap=True))
        ll.addLayout(key_legend())
        pv.addWidget(self.legend_box)
        self.toggle_legend(False)
        pv.addSpacing(6)
        pv.addWidget(label("To change a ckb-next key, or to let VerseBind decide what it does on each app page: "
                           "Help \u203a Keyboard and ckb-next.", "dim", wrap=True))
        v.addWidget(f)

    def toggle_legend(self, on):
        self.legend_btn.setChecked(bool(on))
        self.legend_btn.setText(("\u25be  " if on else "\u25b8  ") + "What the G key outlines mean")
        self.legend_box.setVisible(bool(on))

    def fill_keyboard(self, st):
        s = st["settings"]
        ok = st.get("k100")
        ckb = st.get("ckb_running")
        self.kvals["Status"].setText(
            "<span style='color:%s;font-weight:600'>%s</span>" % (
                C("good" if ok and ckb else "bad").name(),
                "Connected \u00b7 ckb-next running" if ok and ckb else
                ("Connected \u00b7 ckb-next not running" if ok else "Not found")))
        pn, pc = keyboard_profile_line(st)
        self.kvals["ckb-next profile"].setText("<span style='color:%s;font-weight:600'>%s</span>" % (pc, html.escape(pn)))
        self.kvals["Active app"].setText(html.escape((st.get("app_page") or {}).get("name") or "\u2014"))
        lights = st.get("lights") or {}
        on = [k for k in ("NumLk", "G3", "G4") if lights.get(k)]
        self.kvals["Key lights"].setText(", ".join(on) + " on" if on else "all off (nothing held, anti-AFK off)")
        last = st.get("k100_last")
        self.kvals["Last special key"].setText("%s \u2192 %s" % (html.escape(last["key"]), html.escape(last["did"]))
                                               if last else "\u2014")
        binds = ckb_bindings_cached()
        apps = s.get("apps") or []
        for k, (fr, txt, e) in self.g_rows.items():
            per = {prof: d.get(k) for prof, d in binds.items()}
            sends = [b["keys"] for b in per.values() if b and b["kind"] == "key"]
            macros = {prof: b for prof, b in per.items() if b and b["kind"] == "macro"}
            if sends:
                kind = "vb"
                jobs = []
                for p in apps:
                    b = (p.get("keys") or {}).get("k" + k)
                    if b and not b.get("unset") and b.get("do") != "pass":
                        jobs.append("%s page: <b>%s</b>" % (html.escape(p["name"]), html.escape(core.binding_text(b))))
                text = ("<b>VerseBind decides, on each app page.</b> ckb-next makes it send %s. %s" % (
                    sends[0], " \u00b7 ".join(jobs) if jobs else "No app page gives it a job yet."))
            elif macros:
                kind = "ckb"
                vals = list(macros.values())
                same = len(macros) == len(binds) and all(m["keys"] == vals[0]["keys"] for m in vals)
                nm = next((m["name"] for m in vals if m["name"]), "")
                what = ("ckb-next macro <b>\u201c%s\u201d</b>: " % html.escape(nm)) if nm else "ckb-next macro: "
                if same:
                    text = what + "%s, in every profile" % html.escape(vals[0]["keys"])
                else:
                    text = what + " \u00b7 ".join("%s profile: %s" % (html.escape(pr), html.escape(m["keys"]))
                                                  for pr, m in macros.items())
                if not e.text() and not e.hasFocus() and nm:
                    e.setPlaceholderText(nm)
            else:
                kind = "todo"
                text = ("<b>Not set up in ckb-next yet.</b> Make it send %s in ckb-next and VerseBind can give it "
                        "a job on each app page." % {"G2": "F16", "G5": "F17"}.get(k, "a spare F key"))
            set_prop(fr, "kind", kind)
            txt.setText(text)
            if k in self.g_edits:
                e.setVisible(kind == "ckb")

    def build_options(self, v):
        f, pv = panel("Options")
        for key, text, note in (
                ("bring_game_front", "Bring Star Citizen to the front when I switch to its activity",
                 "off by default: KDE's normal behaviour is a click into the game"),
                ("pause_animation", "Pause background animation while Star Citizen is focused",
                 "for the animated themes (Cosmos and others), so they never cost the game anything"),
                ("tall_settings", "Stretch the window to full height on every page except Status",
                 "the full height of the monitor it's on; back to its normal size and spot on Status"),
                ("start_in_tray", "Start VerseBind minimized in the system tray",
                 "at login the window waits in the tray; click the VerseBind icon there to open it. While this "
                 "is on, the window's ✕ hides it to the tray (VerseBind keeps running either way)"),
                ("afk_badge", "Show the Anti-AFK badge in the title bar",
                 "the amber \u201cAnti-AFK on\u201d / \u201cAnti-AFK off\u201d box at the top of the window; "
                 "off: it isn't there at all. Anti-AFK itself and its Status card don't change"),
                ("log_focus_names", "Log the focused window's name in the Activity log",
                 "handy for finding an app's window name (Help \u203a Finding an app's window name)")):
            cb = QCheckBox(text)
            cb.clicked.connect(lambda checked, k=key: self.set_opt(k, checked))
            pv.addWidget(cb)
            note_l = label(note, "dim", wrap=True)
            note_l.setContentsMargins(30, 0, 0, 0)
            pv.addWidget(note_l)
            self.opt[key] = cb
        self.login = QCheckBox("Start VerseBind when I log in (works with Bazzite's automatic login)")
        self.login.clicked.connect(self.set_login)
        pv.addWidget(self.login)
        row = QHBoxLayout()
        self.notify_btn = QPushButton("Send a Linux test notification in 10 seconds")
        self.notify_btn.setToolTip("Go into the game full screen and see whether it shows (R22)")
        self.notify_btn.clicked.connect(self.test_notify)
        row.addWidget(self.notify_btn)
        row.addStretch(1)
        pv.addLayout(row)
        v.addWidget(f)

    def build_themes(self, v):
        f, pv = panel("Theme")
        built = [t for t in core.THEMES if t in core.THEMES_BUILT and t in themes.THEMES]
        if len(built) < len(core.THEMES):
            pv.addWidget(label("Built so far: %s. The others arrive one at a time." % ", ".join(built), "dim",
                               wrap=True))
        else:
            pv.addWidget(label("Pick a theme: it changes straight away and is remembered. The animated ones pause "
                               "while Star Citizen is focused (see Options).", "dim", wrap=True))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.theme_btns = QButtonGroup(self)
        self.theme_btns.setExclusive(True)
        self.theme_by_name = {}
        for i, name in enumerate(core.THEMES):
            b = QPushButton(name)
            b.setProperty("plain", True)
            b.setCheckable(True)
            ok = name in built
            b.setEnabled(ok)
            if not ok:
                b.setToolTip("Not built yet (Stage 3, one theme at a time)")
            b.clicked.connect(lambda checked=False, n=name: self.pick_theme(n))
            self.theme_btns.addButton(b)
            grid.addWidget(b, i // 3, i % 3)
            self.theme_by_name[name] = b
        pv.addLayout(grid)
        v.addWidget(f)
        # 1.5.0 (Nov 29): each theme's own effect, all switched by one tick box
        f, pv = panel("Theme effects")
        cb = QCheckBox("Theme effects")
        cb.clicked.connect(lambda checked: self.set_opt("theme_effects", checked))
        pv.addWidget(cb)
        self.opt["theme_effects"] = cb
        note = label("Each theme has something of its own. None of it moves while Star Citizen is focused, so it "
                     "never costs the game anything.", "dim", wrap=True)
        note.setContentsMargins(30, 0, 0, 0)
        pv.addWidget(note)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        grid.setContentsMargins(30, 6, 0, 0)
        for i, (name, what) in enumerate(THEME_EFFECTS):
            grid.addWidget(label(name, "key"), i, 0, Qt.AlignTop)
            grid.addWidget(label(what, wrap=True), i, 1)
        grid.setColumnStretch(1, 1)
        pv.addLayout(grid)
        v.addWidget(f)

    def update_from(self, st):
        if not st:
            return
        s = st["settings"]
        for k, r in self.sliders.items():
            r.show_value(s[k])
        if self.part == "keyboard":
            self.fill_keyboard(st)
        if self.part == "general":
            self.fill_backup(st)
        g = s.get("g_keys") or {}
        if g != self.g_shown:
            self.g_shown = dict(g)
            for k, e in self.g_edits.items():
                if not e.hasFocus():
                    e.setText(core.g_key_text(s, k))
        for k, cb in self.opt.items():
            cb.setChecked(bool(s.get(k)))
        b = self.theme_by_name.get(self.win.theme_name)
        if b and not b.isChecked():
            b.setChecked(True)                         # the theme in use is shown only by its highlight

    def showEvent(self, ev):
        super().showEvent(ev)
        if hasattr(self, "login"):
            self.login.setChecked(systemctl("is-enabled", ENGINE_UNIT) == "enabled")

    def change(self, what):
        st = self.win.last
        if not st:
            return
        s = st["settings"]
        key = {"sprint": "sprint_keys", "click": "click_button", "scroll": "scroll_buttons"}[what]
        dlg = KeysDialog(self, what, s[key])
        if dlg.exec() == QDialog.Accepted:
            r = self.win.client.set(key, dlg.value())
            if not r.startswith("ok"):
                QMessageBox.warning(self, "VerseBind", r)
            self.win.refresh()

    def save_g_keys(self):
        value = {k: e.text() for k, e in self.g_edits.items()}
        r = self.win.client.set("g_keys", value)
        if r.startswith("ok"):
            self.g_shown = None
        self.win.refresh()

    def set_opt(self, key, value):
        self.win.client.set(key, bool(value))
        self.win.refresh()
        if key == "tall_settings":
            self.win.sync_tall()
        if key == "start_in_tray":
            self.win.sync_tray(bool(value))

    def set_login(self, on):
        systemctl("enable" if on else "disable", ENGINE_UNIT, WINDOW_UNIT)
        self.login.setChecked(systemctl("is-enabled", ENGINE_UNIT) == "enabled")

    def test_notify(self):
        self.win.client.command("notify-test 10")
        self.notify_btn.setEnabled(False)             # a second click within 10 s made KDE refuse one
        QTimer.singleShot(10000, lambda: self.notify_btn.setEnabled(True))

    def pick_theme(self, name):
        r = self.win.client.set("theme", name)
        if r.startswith("ok") or self.win.last is None:
            self.win.apply_theme(name)
        self.win.go("Status")                          # R48: then straight to the Status page


# --------------------------------------------------------------------------
# Keys and buttons page (built from the key table, R53)
# --------------------------------------------------------------------------

class KeysPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.addWidget(label("Keys and buttons", "pagehead"))
        self.intro = label("", "dim", wrap=True)
        v.addWidget(self.intro)
        rows = core.key_rows(core.DEFAULT_SETTINGS)
        self.table = QTableWidget(len(rows), 4)
        self.table.setHorizontalHeaderLabels(["Key or button", "In Star Citizen", "On the desktop", "Where it's set up"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setWordWrap(True)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        v.addWidget(self.table, 1)
        self.fill(core.DEFAULT_SETTINGS)
        self.shown = None

    HEADS = ["Key or button", "In Star Citizen", "On the desktop", "Where it's set up"]

    def apply_theme(self, t):
        self.table.setHorizontalHeaderLabels([h.upper() for h in self.HEADS] if t.get("caps") else self.HEADS)
        if getattr(self, "shown", None):
            self.fill(self.shown)                       # the key column's look depends on the theme

    def fill(self, s):
        s = dict(core.DEFAULT_SETTINGS, **s)
        self.intro.setText("Keys light green when on and red when off (NumLk, G3, G4) while the keyboard is in the "
                           "Star Citizen profile. The Naga's buttons come from the app pages (Settings \u203a Apps): "
                           "the Star Citizen page in the game, the Desktop page everywhere else. The Naga stays on "
                           "its VerseBind profile (red light).")
        rows = core.key_rows(s)
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                it = QTableWidgetItem(text)
                if c == 0:
                    f = it.font()
                    f.setBold(True)
                    if THEME["t"].get("key_col_mono"):      # Gaming: the key column in green mono
                        f = QFont(THEME["t"]["mono"])
                        f.setPixelSize(13)
                        it.setForeground(themes.qc(THEME["t"].get("key_col", THEME["t"]["c"]["accent"])))
                    it.setFont(f)
                self.table.setItem(r, c, it)
        self.table.resizeRowsToContents()

    def update_from(self, st):
        if st and st["settings"] != self.shown:
            self.shown = st["settings"]
            self.fill(st["settings"])


# --------------------------------------------------------------------------
# Test screen (R27)
# --------------------------------------------------------------------------

SENDS = {
    # tile: (Desktop profile, Star Citizen profile); None = sends nothing in that profile
    "G1": ("Ctrl+Shift+M", "Ctrl+Shift+M"), "G2": (None, "F16"), "G3": (None, "F13"),
    "G4": (None, "F14"), "G5": (None, "F17"), "G6": ("Meta+Alt+A", "Meta+Alt+A"),
    "NumLk": ("Num Lock", "F15"), "F10": ("F10", "Right Alt+N"), "Windows": ("Meta", "nothing (off)"),
}
NAGA_SENDS = {str(n): s for n, s in core.MOUSE["keypad_labels"].items()}
NAGA_SENDS.update({"Left button": "left click", "Right button": "right click", "Wheel up": "scroll up",
                   "Wheel down": "scroll down", "Wheel click": "middle click",
                   "Tilt left": core.MOUSE["tilt_labels"]["left"], "Tilt right": core.MOUSE["tilt_labels"]["right"]})
RESERVED = {name: core.key_label(code) for name, code, action, _p in core.KEYBOARD["action_keys"] if not action}
GREYED = [("Sensitivity up", "handled inside the mouse"), ("Sensitivity down", "handled inside the mouse"),
          ("Profile button (underneath)", "handled inside the mouse")]


class Tile(QFrame):
    def __init__(self, name, grey=None):
        super().__init__()
        self.setProperty("class", "tile")
        self.name = name
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 6)
        v.setSpacing(1)
        self.t = label(name, wrap=True)
        self.t.setStyleSheet("font-weight:700;")
        v.addWidget(self.t)
        self.sends = label("", "dim", wrap=True)
        self.sends.setStyleSheet("font-size:11px;")
        v.addWidget(self.sends)
        self.st = label("not tested", wrap=True)
        self.st.setStyleSheet("font-size:11px;")
        v.addWidget(self.st)
        self.setMinimumWidth(92)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.presses = 0
        self.stutters = 0
        self.grey = grey
        if grey:
            self.sends.setText(grey)
            self.st.setText("")
            self.set_state("grey")

    def set_state(self, s):
        set_prop(self, "st", s)

    def reset(self):
        self.presses = self.stutters = 0
        if not self.grey:
            self.st.setText("not tested")
            self.set_state("")

    def hit(self, stutter):
        if stutter:
            self.stutters += 1
        else:
            self.presses += 1
        if self.stutters:
            self.st.setText("%d stutter%s / %d presses" % (self.stutters, "" if self.stutters == 1 else "s",
                                                           self.presses + self.stutters))
            self.set_state("stutter")
        else:
            self.st.setText("OK · %d" % self.presses)
            self.set_state("ok")

    def tested(self):
        return self.presses + self.stutters > 0


class TestPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(label("Test screen: press every key and button", "pagehead"), 1)
        reset = QPushButton("Reset")
        reset.clicked.connect(self.reset)
        head.addWidget(reset)
        v.addLayout(head)
        self.intro = label("", "dim", wrap=True)
        v.addWidget(self.intro)
        bar = QFrame()
        bar.setObjectName("holdbar")
        self.holdbar = bar
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 8, 12, 8)
        self.hold = QCheckBox("Test the VerseBind bound keys")
        self.hold.setToolTip("Tests the keys VerseBind handles: holds the keyboard in the Star Citizen profile while "
                             "this page is open, so G2, G3, G4, G5, NumLk (F15) and F10 (Right Alt+N) send their game "
                             "keys. Presses here don't switch anything on.")
        self.hold.clicked.connect(self.set_hold)
        row.addWidget(self.hold)
        self.hold_note = label("off: keyboard in the Desktop profile", wrap=True)
        row.addWidget(self.hold_note, 1)
        self.flash = QPushButton("Flash the key lights")
        self.flash.setCheckable(True)          # 1.4.0 (Nov 27): flashes until clicked again, lit meanwhile
        self.flash.setToolTip("NumLk, G3 and G4 flash green together until you click again")
        self.flash.clicked.connect(self.do_flash)
        row.addWidget(self.flash)
        # 1.5.1 (Dec 1): this bar is about the keyboard, so it moved under K100 special keys (below)
        # 1.2.1 (Nov 26): room above and below "Last press", so it stands out
        v.addSpacing(6)
        v.addWidget(label("Last key or button pressed (mouse or keyboard)", "segcap"))   # 1.5.1: a title
        self.last = label("Last press: —", wrap=True)
        self.last.setObjectName("lastpress")
        v.addWidget(self.last)
        v.addSpacing(10)
        # 1.2.0 (Nov 25): two tabs, Keyboard (K100) and Mouse (Naga); the part above is on both.
        # 1.2.1: a large two-way switch (like two big buttons joined), with "Show the test for" in front
        tabs = QHBoxLayout()
        tabs.setSpacing(0)
        tabs.addWidget(label("Show the test for:", "segcap"))
        tabs.addSpacing(10)
        self.tab_btns = {}
        grp = QButtonGroup(self)
        for k, text in (("keys", "\u2328  Keyboard (K100)"), ("mouse", "\U0001F5B1  Mouse (Naga)")):
            b = QPushButton(text)
            b.setProperty("class", "segtab")
            b.setProperty("side", "left" if k == "keys" else "right")
            b.setProperty("plain", True)
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, key=k: self.show_tab(key))
            grp.addButton(b)
            tabs.addWidget(b)
            self.tab_btns[k] = b
        tabs.addStretch(1)
        v.addLayout(tabs)
        self.tab_pages = {}
        for k in ("keys", "mouse"):
            w = QWidget()
            lay = QVBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(10)
            self.tab_pages[k] = (w, lay)
            v.addWidget(w)
        self.tiles = {}
        self.unset_tiles = {}
        for group, names in core.TEST_TILES.items():
            v = self.tab_pages["keys" if group.startswith("K100") else "mouse"][1]
            f, pv = panel(group)
            grid = QGridLayout()
            grid.setSpacing(8)
            cols = 6 if group == "Naga side keypad" else 5
            items = list(names) + ([g for g, _n in GREYED] if group == "Naga buttons and wheel" else [])
            for i, name in enumerate(items):
                grey = dict(GREYED).get(name)
                if name in core.SENDS_NOTHING:          # G2, G5: not set up in ckb-next (Nov 20)
                    grey = "not used (reserved for %s)" % RESERVED[name]
                t = Tile(name, grey)
                if name in core.SENDS_NOTHING and group.startswith("K100"):
                    # 1.3.0 (Nov 26): G2/G5 greyed right out until ckb-next makes them send a key
                    t.st.setText("not testable")
                    fx = QGraphicsOpacityEffect(t)
                    fx.setOpacity(0.32)
                    t.setGraphicsEffect(fx)
                    t.setToolTip("%s isn't set up in ckb-next yet, so it sends nothing to test" % name)
                    self.unset_tiles[name] = t
                if not grey or name in core.SENDS_NOTHING:      # G2/G5 still light up if ever set up
                    self.tiles[(("K100" if group.startswith("K100") else "Naga"), name)] = t
                grid.addWidget(t, i // cols, i % cols)
            pv.addLayout(grid)
            v.addWidget(f)
        self.tab_pages["keys"][1].addWidget(bar)
        v = self.tab_pages["mouse"][1]
        self.build_mouse_tab(v)
        v = self.tab_pages["keys"][1]
        self.summary = label("", wrap=True)
        self.summary.setStyleSheet("font-weight:600;")
        inner.layout().addWidget(self.summary)
        inner.layout().addStretch(1)
        self.show_tab("keys")
        self.last_seq = None
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.heartbeat)
        self.countable = [k for k in self.tiles if k[1] not in core.SENDS_NOTHING]
        self.update_summary()

    def show_tab(self, key):
        self.tab_btns[key].setChecked(True)
        for k, (w, _l) in self.tab_pages.items():
            w.setVisible(k == key)
        if key == "mouse" and self.isVisible() and not getattr(self, "read_once", False):
            self.read_once = True
            self.win.client.command("mouse read")

    # ---------- 1.2.0: the Mouse (Naga) tab's profiles and self-test ----------
    SELFTEST = [("found", "Mouse found, access OK, no conflicting programs"),
                ("info", "Firmware and profile list read"),
                ("button", "Press the button under the mouse: the active profile must move by one"),
                ("colours", "Switch to each profile and confirm its light colour"),
                ("replug", "Unplug and replug: found again, same profile"),
                ("timing", "Switch time under 2 seconds (expect about 0.4 seconds)"),
                ("back", "Back to the VerseBind profile")]

    def build_mouse_tab(self, v):
        f, pv = panel("Profiles stored on the mouse")
        row = QHBoxLayout()
        self.prof_note = label("", "dim", wrap=True)
        row.addWidget(self.prof_note, 1)
        b = QPushButton("Read mouse again")
        b.clicked.connect(lambda: self.win.client.command("mouse read"))
        row.addWidget(b)
        pv.addLayout(row)
        self.prof_table = QTableWidget(0, 5)
        self.prof_table.setHorizontalHeaderLabels(["Place", "Profile", "Used by", "DPI and lighting", "Integrity"])
        self.prof_table.verticalHeader().setVisible(False)
        self.prof_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.prof_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.prof_table.setFocusPolicy(Qt.NoFocus)
        hh = self.prof_table.horizontalHeader()
        for i in range(5):
            hh.setSectionResizeMode(i, QHeaderView.Stretch if i == 3 else QHeaderView.ResizeToContents)
        self.prof_table.setMinimumHeight(240)
        pv.addWidget(self.prof_table)
        pv.addWidget(label("The light colour belongs to the place number. Only the VerseBind profile is checked; the "
                           "other profiles are never touched. VerseBind reads the names Synapse "
                           "gave the profiles but never changes them.", "dim", wrap=True))
        v.addWidget(f)
        f, pv = panel("Mouse self-test")
        row = QHBoxLayout()
        self.st_prompt = label("Runs the checks one at a time; some ask you to do something with the mouse.", wrap=True)
        row.addWidget(self.st_prompt, 1)
        self.st_btn = QPushButton("Run self-test")
        self.st_btn.clicked.connect(self.run_selftest)
        row.addWidget(self.st_btn)
        pv.addLayout(row)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        self.st_rows = {}
        for i, (k, text) in enumerate(self.SELFTEST):
            g.addWidget(label(text, wrap=True), i, 0)
            r = label("", wrap=True)
            r.setStyleSheet("font-weight:700;")
            g.addWidget(r, i, 1)
            self.st_rows[k] = r
        g.setColumnStretch(0, 1)
        pv.addLayout(g)
        v.addWidget(f)
        self.st = None

    def fill_profiles(self, st):
        m = st.get("mouse") or {}
        detail = m.get("detail") or {}
        key = json.dumps([m.get("profiles"), m.get("names"), m.get("active"), detail.get("at"), m.get("state"),
                          m.get("integrity")])
        if key == getattr(self, "prof_key", None):
            return
        self.prof_key = key
        import versebind_naga as vn
        profs = m.get("profiles") or []
        vb = m.get("vb_profile", core.MOUSE["vb_profile"])
        self.prof_table.setRowCount(len(profs))
        summ = detail.get("summary") or {}
        for r, p in enumerate(profs):
            colour = core.MOUSE["profile_colours"].get(p, "?")
            it = QTableWidgetItem("\u25cf %d  %s" % (p, colour))
            it.setForeground(QColor(vn.COLOUR_HEX.get(colour, "#cccccc")))
            self.prof_table.setItem(r, 0, it)
            name = (m.get("names") or {}).get(str(p)) or "(no name: factory profile)"
            self.prof_table.setItem(r, 1, QTableWidgetItem(name + ("   ACTIVE" if p == m.get("active") else "")))
            self.prof_table.setItem(r, 2, QTableWidgetItem("VerseBind (all apps)" if p == vb else "Other (not VerseBind's)"))
            sm = summ.get(str(p)) or {}
            bits = []
            if sm.get("stages"):
                bits.append("/".join(map(str, sm["stages"])))            # 1.5.0: no stage
            if sm.get("polling"):
                bits.append("%s Hz" % sm["polling"])
            if sm.get("light"):
                bits.append(", ".join("%s %s" % (z, v.get("effect")) for z, v in sm["light"].items()))
            self.prof_table.setItem(r, 3, QTableWidgetItem(" \u00b7 ".join(bits) or "—"))
            if p == vb:
                ok = detail.get("layout_ok")
                i = m.get("integrity") or {}
                txt = "OK" if ok else "differs (run the check)" if ok is False else (i.get("state") or "not checked")
            else:
                txt = "not checked"
            self.prof_table.setItem(r, 4, QTableWidgetItem(txt))
        self.prof_table.resizeRowsToContents()
        # 1.2.1 (Nov 26): tall enough for every profile, no scrolling inside the table
        self.prof_table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        h = self.prof_table.horizontalHeader().height() + 2 * self.prof_table.frameWidth() + \
            sum(self.prof_table.rowHeight(r) for r in range(self.prof_table.rowCount()))
        self.prof_table.setMinimumHeight(h)
        self.prof_table.setMaximumHeight(h)
        state = m.get("state")
        self.prof_note.setText("Read %s." % detail["at"] if detail.get("at") else
                               "Not read yet." if state == "connected" else "The mouse isn't connected (%s)." % state)

    # the self-test: a small step machine driven by a timer (the engine does the USB part)
    def run_selftest(self):
        if self.st is not None:
            return
        for r in self.st_rows.values():
            r.setText("")
        self.st = {"i": 0, "t0": time.monotonic(), "phase": 0}
        self.win.client.command("mouse selftest 240")
        self.st_btn.setEnabled(False)
        log_line("Mouse self-test started")
        self.st_timer = QTimer(self)
        self.st_timer.timeout.connect(self.selftest_step)
        self.st_timer.start(400)

    def st_mark(self, key, ok, text=""):
        r = self.st_rows[key]
        word = "PASS" if ok else "FAIL" if ok is False else "SKIPPED"
        r.setText(word + ((" \u00b7 " + text) if text else ""))
        r.setStyleSheet("font-weight:700;color:%s;" % C("good" if ok else "bad" if ok is False else "muted").name())
        log_line("Mouse self-test: %s: %s%s" % (dict(self.SELFTEST)[key], word, (" (%s)" % text) if text else ""))
        self.st["i"] += 1
        self.st["phase"] = 0
        self.st["t0"] = time.monotonic()

    def selftest_step(self):
        stx = self.st
        st = self.win.client.status() or {}
        m = st.get("mouse") or {}
        if stx is None:
            return
        if stx["i"] >= len(self.SELFTEST):
            self.st_timer.stop()
            self.win.client.command("mouse selftest 0")
            self.st = None
            self.st_btn.setEnabled(True)
            self.st_prompt.setText("Self-test finished. The results are also in the Activity log.")
            return
        key = self.SELFTEST[stx["i"]][0]
        age = time.monotonic() - stx["t0"]
        res = m.get("result") or {}
        vb = m.get("vb_profile", core.MOUSE["vb_profile"])
        profs = m.get("profiles") or []
        if key == "found":
            self.st_mark(key, m.get("state") == "connected", m.get("text") or "")
            if m.get("state") != "connected":
                self.st["i"] = len(self.SELFTEST)
        elif key == "info":
            if stx["phase"] == 0:
                stx["seq"] = res.get("seq")
                self.win.client.command("mouse read")
                stx["phase"] = 1
            elif res.get("seq") != stx.get("seq") and res.get("job") == "read":
                self.st_mark(key, res.get("ok"), "firmware %s, profiles %s" % (m.get("firmware"),
                                                                              ", ".join(map(str, profs))))
            elif age > 15:
                self.st_mark(key, False, "no answer")
        elif key == "button":
            if stx["phase"] == 0:
                stx["from"] = m.get("active")
                stx["phase"] = 1
                self.st_prompt.setText("<b>Press the button under the mouse once now</b> (within 20 seconds).")
            elif m.get("active") not in (None, stx["from"]):
                ids = sorted(profs)
                want = ids[(ids.index(stx["from"]) + 1) % len(ids)] if stx["from"] in ids else None
                self.st_mark(key, m["active"] == want, "%s \u2192 %s" % (stx["from"], m["active"]))
                self.st_prompt.setText("")
            elif age > 20:
                self.st_mark(key, False, "the profile didn't change")
                self.st_prompt.setText("")
        elif key == "colours":
            todo = stx.setdefault("todo", sorted(profs))
            if stx["phase"] == 0:
                if not todo:
                    self.st_mark(key, not stx.get("bad"), ", ".join(stx.get("bad", [])) and "wrong: " +
                                 ", ".join(stx["bad"]))
                    return
                stx["p"] = todo.pop(0)
                stx["seq"] = res.get("seq")
                self.win.client.command("mouse set %d" % stx["p"])
                stx["phase"] = 1
            elif res.get("seq") != stx.get("seq") and res.get("job") == "set":
                colour = core.MOUSE["profile_colours"].get(stx["p"], "?")
                self.st_timer.stop()
                yes = QMessageBox.question(self, "Mouse self-test", "Is the mouse's light now %s?" % colour) ==                     QMessageBox.Yes
                self.st_timer.start(400)
                if not yes:
                    stx.setdefault("bad", []).append("%d" % stx["p"])
                stx["phase"] = 0
            elif age > 15:
                stx.setdefault("bad", []).append("%d (no answer)" % stx["p"])
                stx["phase"] = 0
        elif key == "replug":
            if stx["phase"] == 0:
                stx["before"] = m.get("active")
                stx["phase"] = 1
                self.st_prompt.setText("<b>Unplug the mouse now</b>, wait two seconds, then plug it back in "
                                       "(within 40 seconds).")
            elif stx["phase"] == 1 and m.get("state") != "connected":
                stx["phase"] = 2
                self.st_prompt.setText("<b>Now plug it back in.</b>")
            elif stx["phase"] == 2 and m.get("state") == "connected" and m.get("active") is not None:
                self.st_mark(key, m["active"] == stx["before"], "back on profile %s" % m["active"])
                self.st_prompt.setText("")
            elif age > 40:
                self.st_mark(key, None if stx["phase"] == 1 else False, "not unplugged" if stx["phase"] == 1 else
                             "not found again")
                self.st_prompt.setText("")
        elif key == "timing":
            if stx["phase"] == 0:
                stx["seq"] = res.get("seq")
                self.win.client.command("mouse set %d" % vb)
                stx["phase"] = 1
            elif res.get("seq") != stx.get("seq") and res.get("job") == "set":
                import re
                mt = re.search(r"in ([0-9.]+) s", res.get("text") or "")
                secs = float(mt.group(1)) if mt else 99.0
                self.st_mark(key, res.get("ok") and secs < 2.0, "%.2f s" % secs if mt else res.get("text", ""))
            elif age > 15:
                self.st_mark(key, False, "no answer")
        elif key == "back":
            if stx["phase"] == 0:
                self.win.client.command("mouse selftest 0")
                self.win.client.command("mouse set %d" % vb)
                stx["phase"] = 1
            elif m.get("active") == vb:
                self.st_mark(key, True, "VerseBind profile")
            elif age > 10:
                self.st_mark(key, False, "still on profile %s" % m.get("active"))

    def showEvent(self, ev):
        super().showEvent(ev)
        self.heartbeat()
        self.beat.start(1000)
        if self.tab_btns["mouse"].isChecked():
            self.win.client.command("mouse read")

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self.beat.stop()
        self.win.client.command("testscreen 0")
        self.hold.setChecked(False)
        if self.flash.isChecked():              # 1.4.0: leaving the Test screen stops the flashing
            self.flash.setChecked(False)
            self.do_flash()

    def heartbeat(self):
        if self.isVisible() and not self.win.isMinimized():
            self.win.client.command("testscreen 3")
            if self.hold.isChecked():
                self.win.client.command("test-profile on")

    def set_hold(self, on):
        self.heartbeat()
        r = self.win.client.command("test-profile %s" % ("on" if on else "off"))
        if not r.startswith("ok"):
            self.hold.setChecked(False)
        self.win.refresh()

    def do_flash(self):
        on = self.flash.isChecked()
        self.flash_clicked = time.monotonic()
        r = self.win.client.command("flash-lights %s" % ("on" if on else "off"))
        if not r.startswith("ok"):
            on = False
            self.flash.setChecked(False)
            QMessageBox.information(self, "VerseBind", r)
        self.show_flash(on)

    def show_flash(self, on):
        self.flash.setObjectName("primary" if on else "")
        self.flash.setText("Flashing \u2014 click to stop" if on else "Flash the key lights")
        restyle(self.flash)

    def reset(self):
        for t in self.tiles.values():
            t.reset()
        self.last.setText("Last press: —")
        self.update_summary()

    def update_summary(self):
        n = sum(1 for k in self.countable if self.tiles[k].tested())
        s = sum(1 for k in self.countable if self.tiles[k].stutters)
        self.summary.setText("%d of %d tested · %d with stutters" % (n, len(self.countable), s))

    def update_from(self, st):
        if not st:
            return
        fl = bool(st.get("flashing"))             # 1.4.0: the button follows the engine (it may stop by itself)
        if fl != self.flash.isChecked() and time.monotonic() - getattr(self, "flash_clicked", 0) > 2:
            self.flash.setChecked(fl)
            self.show_flash(fl)
        self.intro.setText(                  # 1.4.0 (Nov 27): plainer
            "Press any key or button to test it. The test works even when another window is in front, so you can "
            "try keys in the game too. Each tile lights up when its key or button is pressed. The mouse tiles show "
            "what the Naga itself sends, before your app pages change it. A tile turns amber if a held button lets "
            "go and presses again by itself (a \u201cstutter\u201d, often a sign of a worn switch).")
        self.fill_profiles(st)
        seen = set(st.get("k100_seen") or [])
        for name, t in self.unset_tiles.items():           # 1.3.0: testable once ckb-next sends its key
            ready = ("k" + name) in seen
            t.graphicsEffect().setOpacity(1.0 if ready else 0.32)
            if ready and t.st.text() == "not testable":
                t.sends.setText("sends %s" % core.btn_sends("k" + name))
                t.st.setText("not tested")
                t.grey = None
                t.set_state("")
        sc = st.get("profile") == core.PROFILE_SC
        for (dev, name), t in self.tiles.items():
            if dev == "K100" and name in SENDS and name not in core.SENDS_NOTHING:
                d, scs = SENDS[name]
                text = scs if sc else d
                t.sends.setText("sends nothing in the Desktop profile" if text is None else "sends " + text)
            elif dev == "Naga":
                t.sends.setText("sends " + NAGA_SENDS.get(name, "?"))
        self.hold.setChecked(bool(st.get("test_hold_sc")) or (self.hold.isChecked() and self.isVisible()))
        on = self.hold.isChecked()
        self.hold_note.setText("ON: keyboard held in the Star Citizen profile" if on else
                               "off: keyboard in the Desktop profile")
        if self.holdbar.property("on") != on:
            self.holdbar.setProperty("on", on)
            for w in [self.holdbar] + self.holdbar.findChildren(QWidget):
                restyle(w)
        evs = st.get("test_events", [])
        if self.last_seq is None:
            self.last_seq = evs[-1]["seq"] if evs else 0
            return
        for e in evs:
            if e["seq"] <= self.last_seq:
                continue
            self.last_seq = e["seq"]
            held = "%d ms" % e["held_ms"] if e["held_ms"] else "—"
            if e["tile"] is None:
                self.last.setText("Last press: %s · %s" % (e["device"], e["sends"]))
                continue
            t = self.tiles.get((e["device"], e["tile"]))
            if t:
                t.hit(e["stutter"])
                st_txt = ("%d stutter%s" % (t.stutters, "" if t.stutters == 1 else "s")) if t.stutters else "clean"
            else:
                st_txt = "clean"
            self.last.setText("Last press: %s · %s · sends %s · held %s · %s" % (
                e["device"], e["tile"], e["sends"], held, "STUTTER" if e["stutter"] else st_txt))
        self.update_summary()


# --------------------------------------------------------------------------
# 1.2.0 (Mouse control update, Nov 25): Settings > Mouse (Naga), Settings > Apps and the app pages.
# Built from the shared building blocks (panel, label, the theme's classes), so every theme looks right.
# --------------------------------------------------------------------------

def hexa(colour, alpha):
    c = QColor(colour)
    return "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), int(alpha * 255))


def extra_qss(t):
    """Rules every theme gets (1.2.0): the left column's dropdowns, tabs, the Naga button grid, number fields.
    Built from the theme's own colours, so it never needs a theme-by-theme edit."""
    import re
    c = t["c"]
    light = bool(t.get("light"))
    m = re.search(r"QLineEdit, QComboBox \{([^}]*)\}", t["qss"])
    field = m.group(1) if m else ""
    acc = c.get("accent", "#8fb8ff")
    fm = re.search(r'QPushButton\.helpnav \{[^}]*font-family: *"([^"]+)"', t["qss"])
    body_font = ('font-family: "%s";' % fm.group(1)) if fm else ""
    text = c.get("text", "#ffffff")
    muted = c.get("muted", "#aaaaaa")
    return """
QSpinBox, QDoubleSpinBox { %(field)s padding-left: 8px; padding-right: 26px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 22px;
    border-left: 1px solid %(spin_edge)s; background: %(spin_bg)s; }
QAbstractSpinBox::up-button { subcontrol-position: top right; border-top-right-radius: 5px;
    border-bottom: 1px solid %(spin_edge)s; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; border-bottom-right-radius: 5px; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background: %(spin_hover)s; }
QAbstractSpinBox::up-button:pressed, QAbstractSpinBox::down-button:pressed { background: %(acc)s; }
QAbstractSpinBox::up-arrow { image: url(%(arrow_up)s); width: 11px; height: 7px; }
QAbstractSpinBox::down-arrow { image: url(%(arrow_down)s); width: 11px; height: 7px; }
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::down-arrow:disabled { image: none; }
QFrame#subnav { background: %(tint)s; border-radius: 8px; }
%(group_tints)s
QCheckBox:disabled { color: %(muted)s; }
QCheckBox::indicator:checked:disabled { background: %(muted)s; border-color: %(muted)s; }
QFrame#savednote { background: %(cell)s; border: 1px dashed %(edge)s; border-radius: 8px; }
QLabel.savedtag { color: %(acc)s; font-size: 12px; font-weight: 600; }
QPushButton.bcell[needs="true"] { border: 1px dashed %(muted)s; background: transparent; }
QPushButton.bcell[ckb="true"] { border: 1px solid %(muted)s; }
QPushButton.bcell[vbkey="true"] { border: 2px solid %(acc)s; }
QPushButton.bcell[vbkey="true"]:checked { border: 2px solid %(acc)s; }
.legend { background: %(cell)s; border-radius: 7px; padding: 7px 10px; }
.legend[kind="vb"] { border: 2px solid %(acc)s; }
.legend[kind="ckb"] { border: 1px solid %(muted)s; }
.legend[kind="todo"] { border: 1px dashed %(muted)s; background: transparent; }
QLabel#handnote { background: %(warnbg)s; border: 1px solid %(warnedge)s; border-radius: 7px; padding: 9px 11px; }
QPushButton.segtab { background: %(cell)s; border: 2px solid %(acc)s; color: %(text)s; padding: 9px 22px;
  font-size: 14px; font-weight: 700; %(font)s min-width: 170px; }
QPushButton.segtab[side="left"] { border-top-left-radius: 9px; border-bottom-left-radius: 9px;
  border-top-right-radius: 0; border-bottom-right-radius: 0; border-right: 1px solid %(acc)s; }
QPushButton.segtab[side="right"] { border-top-right-radius: 9px; border-bottom-right-radius: 9px;
  border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: 1px solid %(acc)s; }
QPushButton.segtab:checked { background: %(acc)s; color: %(ink)s; }
QPushButton.segtab:hover:!checked { background: %(cellon)s; }
QLabel.segcap { font-weight: 700; font-size: 13px; color: %(text)s; }
QLabel#lastpress { font-weight: 700; font-size: 14px; padding: 9px 12px; border-radius: 8px;
  background: %(cell)s; border: 1px solid %(edge)s; }
QFrame#subtabs { border-left: 2px solid %(acc)s; margin-left: 24px; }
QLabel#apphint { padding: 14px 16px; border: 1px dashed %(edge)s; border-radius: 8px; font-size: 14px; }
QFrame#bdetail { border: none; border-left: 2px solid %(edge)s; margin-left: 12px; }
QFrame#bdetail:disabled { border-left: 2px dashed %(muted)s; }
QPushButton.helpnav[deep="true"] { padding-left: 26px; font-size: 12px; }
QPushButton.tabbtn { background: transparent; border: none; border-bottom: 2px solid transparent; color: %(muted)s;
  padding: 7px 12px; font-weight: 600; font-size: 13px; %(font)s border-radius: 0; }
QPushButton.tabbtn:checked { color: %(text)s; border-bottom: 2px solid %(acc)s; }
QPushButton.tabbtn:hover { color: %(text)s; }
QPushButton.bcell { background: %(cell)s; border: 1px solid %(edge)s; border-radius: 7px; padding: 6px 3px;
  color: %(text)s; font-size: 12px; text-align: center; %(font)s font-weight: 600; }
QPushButton.bcell[blocked="true"] { color: %(muted)s; }
QPushButton.bcell:checked { background: %(cellon)s; border: 1px solid %(acc)s; }
QFrame.appcard { background: %(cell)s; border: 1px solid %(edge)s; border-radius: 8px; }
QLabel.badge { border: 1px solid %(acc)s; border-radius: 8px; padding: 1px 7px; font-size: 11px; color: %(acc)s; }
""" % {"field": field, "arrow_up": arrow_file(acc, "up"), "arrow_down": arrow_file(acc, "down"),
       "spin_edge": spin_rgba(acc, 0.55), "spin_bg": spin_rgba(acc, 0.16), "spin_hover": spin_rgba(acc, 0.32),
       "group_tints": "".join('QFrame#subnav[group="%s"] { background: %s; }\n' % kv
                              for kv in (t.get("subnav_tint") or {}).items()),
       "tint": "transparent" if t.get("subnav_plain") else "rgba(0,0,0,18)" if light else "rgba(0,0,0,150)", "acc": acc, "text": text,
       "muted": muted, "cell": "rgba(0,0,0,10)" if light else "rgba(0,0,0,90)", "edge": hexa(acc, 0.35),
       "cellon": hexa(acc, 0.28), "font": body_font,
       "ink": "#ffffff" if light else "#120c06", "warnbg": "rgba(255,190,60,40)", "warnedge": "rgba(255,190,60,140)"}


SAVED_FOLLOWS = {    # 1.5.0 (Nov 29): the device the note talks about matches the open tab
    "kbd": "the keyboard follows it the next time this app gets focus",
    "mouse": "the mouse follows it the next time this app gets focus",
    "rules": "VerseBind uses it the next time this app gets focus",
    None: "the keyboard and mouse follow it the next time this app gets focus",
}


def saved_note_text(which=None):
    return ("<b>\u2713 There's no Save button: changes are saved automatically.</b> Every change on this page is "
            "kept the moment you make it, and %s. A backup is made by itself a minute later "
            "(Settings \u203a General \u203a Backup and restore)." % SAVED_FOLLOWS.get(which, SAVED_FOLLOWS[None]))


def saved_note():
    """1.2.1: the reminder under an app page's settings (there's no Save button to look for)."""
    f = QFrame()
    f.setObjectName("savednote")
    h = QHBoxLayout(f)
    h.setContentsMargins(14, 10, 14, 10)
    t = label(saved_note_text(), wrap=True)
    t.setTextFormat(Qt.RichText)
    h.addWidget(t, 1)
    f.text_label = t
    return f


def colour_dot(colour, size=12):
    return "<span style='color:%s;font-size:%dpx'>&#9679;</span>" % (colour, size)


def profile_html(m, p, vb_name=True):
    """A profile's name in its own light colour (Nov 25: "VerseBind" in red, not "red")."""
    import versebind_naga as vn
    colour = (m.get("colours") or {}).get(str(p)) or (m.get("colours") or {}).get(p) or \
        core.MOUSE["profile_colours"].get(p, "?")
    hexc = vn.COLOUR_HEX.get(colour, "#cccccc")
    if p == m.get("vb_profile", core.MOUSE["vb_profile"]) and vb_name:
        name = "VerseBind"
    else:
        name = (m.get("names") or {}).get(str(p)) or "%s profile" % colour.capitalize()
    return "<span style='color:%s;font-weight:700'>%s</span>" % (hexc, html.escape(name))


def light_html(live):
    """Status > Mouse > Lighting: the logo's effect, in its colour."""
    lt = (live or {}).get("light") or {}
    logo = lt.get("logo") or {}
    eff = str(logo.get("effect") or "")
    if not eff:
        return "—"
    word = {"static": "Static", "spectrum": "Spectrum", "off": "Off", "breathing": "Pulsing (anti-AFK)"}.get(
        eff.split()[0], eff.capitalize())
    colour = logo.get("colour") if eff.startswith(("static", "breathing")) else C("accent").name()
    if eff == "off":
        colour = C("muted").name()
    return "<span style='color:%s;font-weight:600'>%s</span>" % (colour or "#ffffff", word)


def mouse_state_html(m, naga_seen=True):
    state = (m or {}).get("state")
    if state == "connected":
        return "<span style='color:%s;font-weight:600'>Connected</span>" % C("good").name(), "good"
    if state == "starting":
        return "<span style='color:%s'>Looking for the mouse…</span>" % C("muted").name(), "warn"
    if state == "not found":
        return "<span style='color:%s;font-weight:600'>Not found</span>" % C("bad").name(), "bad"
    text = {"no access": "No access (run versebind check --fix)", "conflict": "Another program has it"}.get(
        state, "Problem")
    return "<span style='color:%s;font-weight:600'>%s</span>" % (C("warn").name(), html.escape(text)), "warn"


def page_summary(p, focused_id=None):
    n = sum(1 for b in p["bindings"].values() if b.get("do") not in ("pass", "onmouse"))
    d = p["dpi"]
    logo = p["light"].get("logo", {})
    parts = []
    if p["id"] == "desktop":
        parts.append("Used when no other app is focused")
    else:
        parts.append("Window %s" % (p["window"] or "(none yet: never used)"))
    parts.append("%d DPI" % d["stages"][d["active"] - 1])
    parts.append("%s lighting" % dict(core.LIGHT_EFFECTS).get(logo.get("effect"), "?").split()[0])
    parts.append("%d binding%s" % (n, "" if n == 1 else "s"))
    if p["id"] != "desktop":
        parts.append("K100 → %s" % p["k100"])
    return " · ".join(parts)


def apps_of(st):
    s = (st or {}).get("settings") or {}
    return s.get("apps") or core.clean_apps([])


class PickWindow(QDialog):
    """Pick a window… (Nov 25; 10 seconds since 1.4.0): time to click the app's window; VerseBind reads its window name."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("VerseBind — Pick a window")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        self.text = label("", wrap=True)
        self.text.setTextFormat(Qt.RichText)
        self.text.setFixedWidth(440)          # 1.4.0 (Nov 27): the message was cut in half
        v.addWidget(self.text)
        bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        st = win.client.status() or {}
        self.own = st.get("focused_class")
        self.left = 10                   # 1.4.0 (Nov 27): 10 seconds, was 5
        self.result_class = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(1000)
        self.step(first=True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

    def step(self, first=False):
        if not first:
            self.left -= 1
        if self.left > 0:
            self.text.setText("Click once inside the app's window. VerseBind then reads its window name.<br>"
                              "<b>%d second%s left.</b>" % (self.left, "" if self.left == 1 else "s"))
            self.fit()
            return
        self.timer.stop()
        st = self.win.client.status() or {}
        cls = st.get("focused_class") or ""
        if not cls or cls.startswith("(") or cls == self.own:
            self.text.setText("No other window was clicked (still: %s). Try again, or see Help › Finding an "
                              "app's window name." % html.escape(cls or "unknown"))
            self.fit()
            return
        self.result_class = cls.lower()
        self.accept()

    def fit(self):
        """Tall enough for the whole message (a wrapped label doesn't grow a dialog by itself)."""
        self.text.ensurePolished()
        lines = max(2, self.text.heightForWidth(440) // max(1, self.text.fontMetrics().lineSpacing()))
        self.text.setFixedHeight((lines + 1) * self.text.fontMetrics().lineSpacing())
        self.adjustSize()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.fit()


class MouseSettingsPage(QWidget):
    """Settings > Mouse (Naga) (mockup, Nov 25)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(12)
        v.addWidget(label("Settings · Mouse (Naga)", "pagehead"))
        v.addWidget(label("Only the VerseBind profile is checked; the other profiles are never "
                          "touched.", "dim", wrap=True))

        f, pv = panel("Mouse")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(4)
        self.vals = {}
        for i, k in enumerate(("Status", "Mouse profile", "Model", "Active app")):
            g.addWidget(label(k, "key"), i, 0, Qt.AlignTop)
            val = label("…", wrap=True)
            val.setTextFormat(Qt.RichText)
            g.addWidget(val, i, 1)
            self.vals[k] = val
        g.setColumnStretch(1, 1)
        pv.addLayout(g)
        row = QHBoxLayout()
        row.addWidget(label("The profiles stored on the mouse and the mouse self-test are on the Test screen "
                            "(Mouse tab).", "dim", wrap=True), 1)
        b = QPushButton("Open the Test screen")
        b.clicked.connect(lambda: self.win.go("Test screen", "mouse"))
        row.addWidget(b)
        pv.addLayout(row)
        v.addWidget(f)

        f, pv = panel("While VerseBind is running")
        self.opt = {}
        for key, text, note in (
                ("mouse_keep_profile", "Keep the mouse on the VerseBind profile",
                 "puts it back at start, after a replug and after sleep, and whenever the button under the mouse "
                 "(or another program) moved it"),
                ("mouse_integrity_check", "Mouse profile integrity check at every start",
                 "only the VerseBind profile is checked; the other profiles are never touched. "
                 "If its layout was changed, VerseBind puts it back (a backup is saved first), when writing to the "
                 "mouse's memory is allowed below; otherwise it only reports the difference"),
                ("mouse_light_by_state", "Light by state",
                 "logo pulses amber while anti-AFK is on; after an emergency stop every zone pulses red"),
                ("mouse_show_dpi", "Show DPI changes on the Status page", "")):
            cb = QCheckBox(text)
            cb.clicked.connect(lambda checked, k=key: self.set_opt(k, checked))
            pv.addWidget(cb)
            if note:
                nl = label(note, "dim", wrap=True)
                nl.setContentsMargins(30, 0, 0, 0)
                pv.addWidget(nl)
            self.opt[key] = cb
        row = QHBoxLayout()
        self.check_btn = QPushButton("Check the VerseBind profile now")
        self.check_btn.clicked.connect(lambda: self.win.client.command("mouse check"))
        row.addWidget(self.check_btn)
        self.integrity = label("", wrap=True)
        row.addWidget(self.integrity, 1)
        pv.addLayout(row)
        v.addWidget(f)

        # 1.4.0 (Nov 27): the Backups panel moved to All apps › Backup and restore

        # 1.5.2 (public build): writing to the mouse's on-board memory, off by default, on only after a warning
        f, pv = panel("Writing to the mouse's memory")
        pv.addWidget(label("VerseBind can store its button layout, DPI stages and polling rate on the mouse, and "
                           "add, delete or reset its profiles. These commands were worked out on one mouse only, a "
                           "Razer Naga Left-Handed Edition (USB 1532:008D). Off by default; without it VerseBind still "
                           "reads the mouse and sends DPI and lighting live (nothing stored), but the thumb buttons "
                           "and tilt keep whatever layout the mouse already has.", "dim", wrap=True))
        self.write_cb = QCheckBox("Allow writing to the mouse's memory")
        self.write_cb.clicked.connect(self.toggle_write)
        pv.addWidget(self.write_cb)
        self.any_cb = QCheckBox("Also on a mouse whose USB ID isn't 1532:008D (untested)")
        self.any_cb.clicked.connect(self.toggle_any)
        nl = QWidget()
        nh = QHBoxLayout(nl)
        nh.setContentsMargins(30, 0, 0, 0)
        nh.addWidget(self.any_cb)
        pv.addWidget(nl)
        v.addWidget(f)

        f, pv = panel("Danger zone")
        pv.addWidget(label("These write to the mouse's own memory, so they need “Allow writing to the mouse's memory” above. Each one saves a backup of the mouse first "
                           "(in ~/.local/share/versebind/naga-backups).", "dim", wrap=True))
        row = QHBoxLayout()
        self.danger_btns = []
        for text, cmd, ask in (
                ("Remove other profiles…", "remove-windows",
                 "Delete every profile on the mouse except the VerseBind profile?\n\nAny other program that uses them (Synapse "
                 "on Windows, for example) will then show those places as empty. A backup is saved first."),
                ("Reset to factory…", "factory-reset",
                 "Reset the mouse to factory settings, VerseBind's way?\n\nEvery profile except the VerseBind profile "
                 "is deleted; the VerseBind profile gets factory buttons, DPI stages 400/800/1600/3200/6400, 1000 Hz "
                 "and spectrum lighting, then VerseBind's layout. A backup is saved first."),
                ("Add a factory profile…", "add-profile",
                 "Add a new profile with factory settings in the first free place on the mouse?")):
            b = QPushButton(text)
            self.danger_btns.append(b)
            if cmd != "add-profile":
                b.setObjectName("danger")
            b.clicked.connect(lambda _c=False, c=cmd, q=ask: self.danger(c, q))
            row.addWidget(b)
        row.addStretch(1)
        # 1.5.1 (Dec 1): the buttons sit at the bottom of the box, as in the other boxes: room above them,
        # and the result line (above the buttons) only takes space when there is a result to show
        self.result = label("", wrap=True)
        self.result.hide()
        pv.addWidget(self.result)
        pv.addSpacing(16)
        pv.addLayout(row)
        v.addWidget(f)
        v.addStretch(1)

    def set_opt(self, key, value):
        self.win.client.set(key, bool(value))
        self.win.refresh()

    WRITE_WARNING = (
        "Allow VerseBind to write to the mouse's on-board memory?\n\n"
        "This was tested only on the Razer Naga Left-Handed Edition (USB 1532:008D). On other models it can "
        "damage a profile slot on the mouse.\n\n"
        "VerseBind saves a backup of the mouse before every write, but there is no guarantee it can undo a "
        "problem. Use at your own risk.")
    ANY_WARNING = (
        "Also write to a mouse whose USB ID isn't 1532:008D?\n\n"
        "VerseBind's write commands have never been tried on any other model. A wrong command can damage a "
        "profile slot, or worse, and VerseBind may not be able to put it right. Use at your own risk.")

    def ask_risk(self, text):
        box = QMessageBox(QMessageBox.Warning, "VerseBind", text, QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        box.button(QMessageBox.Yes).setText("I understand, allow it")
        return box.exec() == QMessageBox.Yes

    def toggle_write(self, checked):
        if checked and not self.ask_risk(self.WRITE_WARNING):
            self.write_cb.setChecked(False)
            return
        self.win.client.set("mouse_write_memory", bool(checked))
        if not checked:
            self.win.client.set("mouse_write_any_model", False)
        log_line("Settings > Mouse: writing to the mouse's memory %s" % ("allowed" if checked else "switched off"))
        self.win.refresh()

    def toggle_any(self, checked):
        if checked and not self.ask_risk(self.ANY_WARNING):
            self.any_cb.setChecked(False)
            return
        self.win.client.set("mouse_write_any_model", bool(checked))
        log_line("Settings > Mouse: writing to other models %s" % ("allowed" if checked else "switched off"))
        self.win.refresh()

    def danger(self, cmd, ask):
        if QMessageBox.question(self, "VerseBind", ask) != QMessageBox.Yes:
            return
        r = self.win.client.command("mouse %s" % cmd, timeout=3)
        self.result.setText(r if not r.startswith("ok") else "Working on it… (the result shows here)")
        self.result.show()
        log_line("Settings > Mouse: %s (%s)" % (cmd, r))

    def update_from(self, st):
        if not st:
            return
        s = st["settings"]
        m = st.get("mouse") or {}
        state, _k = mouse_state_html(m)
        self.vals["Status"].setText(state)
        act = m.get("active")
        if m.get("state") == "connected" and act is not None:
            self.vals["Mouse profile"].setText(profile_html(m, act))
        else:
            self.vals["Mouse profile"].setText("—")
        fw = m.get("firmware")
        self.vals["Model"].setText("Razer Naga Left-Handed Edition · USB %s:%s%s" % (
            core.MOUSE["usb"][0], core.MOUSE["usb"][1].upper(), (" · firmware %s" % fw) if fw else ""))
        live = m.get("live") or {}
        page = (st.get("app_page") or {}).get("name") or "?"
        extra = []
        if live.get("dpi"):
            extra.append("%s DPI" % live["dpi"])
        lt = light_html(live)
        if lt != "—":
            extra.append(lt + " lighting")
        self.vals["Active app"].setText(" · ".join([html.escape(page)] + extra))
        for k, cb in self.opt.items():
            cb.setChecked(bool(s.get(k)))
        wr = bool(s.get("mouse_write_memory"))
        self.write_cb.setChecked(wr)
        self.any_cb.setChecked(wr and bool(s.get("mouse_write_any_model")))
        self.any_cb.setEnabled(wr)
        for b in self.danger_btns:
            b.setEnabled(wr)
            b.setToolTip("" if wr else "Needs \u201cAllow writing to the mouse's memory\u201d")
        i = m.get("integrity") or {}
        col = {"ok": "good", "repaired": "good", "failed": "bad", "no profile": "bad",
               "not written": "warn"}.get(i.get("state"), "muted")
        self.integrity.setText("Last check: %s%s" % (i.get("text") or i.get("state") or "not yet",
                                                     (" (%s)" % i["at"]) if i.get("at") else ""))
        self.integrity.setStyleSheet("color:%s;" % C(col).name())
        r = m.get("result") or {}
        if r.get("job") in ("remove-windows", "factory-reset", "add-profile") and r.get("seq") != getattr(
                self, "shown_seq", None):
            self.shown_seq = r.get("seq")
            self.result.setText("%s: %s" % ("Done" if r.get("ok") else "Not done", r.get("text")))
            self.result.show()
            self.result.setStyleSheet("color:%s;font-weight:600;" % C("good" if r.get("ok") else "bad").name())


def backups_folder():
    """1.4.0: ~/VerseBind/Backups (full backups, automatic and manual)."""
    return core.BACKUP_DIR


class RestoreDialog(QDialog):
    """1.4.0 (Nov 27): restore from a full backup, choosing what to bring back. The list of what will
    change updates as boxes are ticked; the engine backs up how things are now first (Undo the last restore)."""

    def __init__(self, win, path=None):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("VerseBind \u2014 Restore from a backup")
        self.setFixedWidth(680)
        self.v = v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(10)
        row = QHBoxLayout()
        self.file_l = label("", wrap=True)
        self.file_l.setTextFormat(Qt.RichText)
        row.addWidget(self.file_l, 1)
        b = QPushButton("Choose another backup\u2026")
        b.clicked.connect(self.choose)
        row.addWidget(b, 0, Qt.AlignTop)
        v.addLayout(row)
        v.addWidget(label("What to bring back", "head"))
        self.checks = {}
        self.boxes = QVBoxLayout()
        self.boxes.setSpacing(4)
        v.addLayout(self.boxes)
        v.addSpacing(4)
        v.addWidget(label("What will change", "head"))
        self.prev = label("", wrap=True)
        self.prev.setTextFormat(Qt.RichText)
        self.prev.setObjectName("handnote")
        v.addWidget(self.prev)
        v.addWidget(label("Before restoring, VerseBind backs up how things are now, so \u201cUndo the last "
                          "restore\u201d can put it back.", "dim", wrap=True))
        bb = QDialogButtonBox()
        self.ok = bb.addButton("Restore what's ticked", QDialogButtonBox.AcceptRole)
        self.ok.setObjectName("primary")
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self.do_restore)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        if path is None:
            bs = [b for b in core.list_backups() if b["kind"] != "undo"]
            path = bs[0]["path"] if bs else None
        self.load(path)

    def choose(self):
        from PySide6.QtWidgets import QFileDialog
        path, _f = QFileDialog.getOpenFileName(self, "Choose a VerseBind backup", core.BACKUP_DIR,
                                               "VerseBind backups (*%s)" % core.BACKUP_EXT)
        if path:
            self.load(path)

    def load(self, path):
        self.path = path
        self.data, err = core.read_backup(path) if path else (None, "there are no backups yet")
        clear_layout(self.boxes)
        self.checks = {}
        if not self.data:
            self.file_l.setText("<b>No backup to restore</b><br>%s" % html.escape(err or ""))
            self.ok.setEnabled(False)
            self.prev.setText("\u2014")
            self.fit()
            return
        d = self.data
        self.file_l.setText("<b>%s</b><br>Made %s (%s) by VerseBind %s" % (
            html.escape(os.path.basename(path)), html.escape(d.get("made", "?").replace("T", " ")),
            html.escape(d.get("why") or ""), html.escape((d.get("version") or "?").split(" (")[0])))
        self.cb("all", "Everything")
        self.cb("kbd", "Keyboard (K100)", "ckb-next's profiles (macros, key colours)%s, the keyboard part of every "
                "app page" % ("" if d.get("ckb_next_conf") else " (not in this backup)"), 24)
        self.cb("mouse", "Mouse (Naga)", "the mouse part of every app page (buttons, DPI, lighting)", 24)
        self.cb("mouse_profile", "Also put VerseBind's profile back on the mouse now (advanced)",
                "rewrites only the VerseBind profile, from VerseBind's own layout; Synapse's profiles are never "
                "touched. Rarely needed: VerseBind does this at every start anyway", 48)
        self.cb("pages", "App pages (keyboard and mouse parts)", "", 24)
        for p in d["settings"].get("apps") or []:
            self.cb("page:" + p["name"], p["name"], "", 48)
        self.cb("settings", "VerseBind's own settings", "theme, options, timing, G key descriptions", 24)
        self.checks["all"].clicked.connect(self.all_clicked)
        self.checks["pages"].clicked.connect(self.pages_clicked)
        self.update_preview()

    def cb(self, key, text, note="", indent=0):
        c = QCheckBox(text)
        box = QVBoxLayout()
        box.setSpacing(1)
        box.setContentsMargins(indent, 0, 0, 0)
        box.addWidget(c)
        if note:
            nl = label(note, "dim", wrap=True)
            nl.setContentsMargins(30, 0, 0, 0)
            box.addWidget(nl)
        self.boxes.addLayout(box)
        self.checks[key] = c
        c.clicked.connect(lambda _c=False: self.update_preview())
        return c

    def all_clicked(self, on):
        for k, c in self.checks.items():
            if k not in ("all", "mouse_profile"):
                c.setChecked(on)
        self.update_preview()

    def pages_clicked(self, on):
        for k, c in self.checks.items():
            if k.startswith("page:"):
                c.setChecked(on)
        self.update_preview()

    def parts(self):
        ch = self.checks
        return {"settings": ch["settings"].isChecked(), "kbd": ch["kbd"].isChecked(),
                "mouse": ch["mouse"].isChecked(), "mouse_profile": ch["mouse_profile"].isChecked(),
                "pages": [k[5:] for k, c in ch.items() if k.startswith("page:") and c.isChecked()]}

    def update_preview(self):
        if not self.data:
            return
        st = self.win.last or {}
        parts = self.parts()
        _new, changes, _ckb = core.restore_plan(self.data, st.get("settings") or {}, parts)
        if parts["mouse_profile"]:
            changes.append("VerseBind's profile on the mouse written again from VerseBind's layout")
        ticked = any([parts["settings"], parts["kbd"], parts["mouse"], parts["mouse_profile"], parts["pages"]])
        if not ticked:
            text = "Tick what to bring back."
        elif not changes:
            text = "Nothing: what's ticked is the same as now."
        else:
            text = "<ul style='margin:2px 0 0 -18px'>%s</ul>" % "".join("<li>%s</li>" % c for c in changes[:12])
            if len(changes) > 12:
                text += "and %d more" % (len(changes) - 12)
        self.prev.setText(text)
        self.ok.setEnabled(bool(changes))
        self.fit()

    def fit(self):
        self.setFixedHeight(self.v.totalHeightForWidth(680))

    def do_restore(self):
        req = json.dumps({"file": self.path, "parts": self.parts()})
        r = self.win.client.command("backup restore %s" % req, timeout=10)
        if r.startswith("ok"):
            self.win.toasts.show_text(r[3:].strip().capitalize() or "Restored")
            self.accept()
        else:
            QMessageBox.warning(self, "VerseBind", r)


def clear_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().setParent(None)
        elif it.layout():
            clear_layout(it.layout())


def default_folder():
    d = os.path.join(os.path.expanduser("~"), "VerseBind")
    return d if os.path.isdir(d) else os.path.expanduser("~")


# 1.4.0: the old Export/Import of app pages is gone; All apps > Backup and restore does it all.


class AppsPage(QWidget):
    """Settings > Apps: every app page, and Add an app (mockup, Nov 25)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(12)
        v.addWidget(label("Settings · All apps", "pagehead"))
        # 1.5.0 (Nov 29): new wording (the keyboard is on the app pages too), and headed sections
        v.addWidget(label("Each app has its own page, and that page holds everything for the app: its keyboard (K100) "
                          "keys and ckb-next profile, its Naga buttons, DPI and lighting, and when the page is used. "
                          "VerseBind uses an app's page while its window has focus, and the Desktop page everywhere "
                          "else.", "dim", wrap=True))
        v.addSpacing(10)
        v.addWidget(label("Existing apps", "head"))
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(8)
        v.addLayout(self.list_box)
        self.cards = []
        self.shown = None

        v.addSpacing(14)
        v.addWidget(label("To set up a new app page", "head"))
        f, pv = panel("Add an app")
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(6)
        g.addWidget(label("Page name"), 0, 0)
        self.name = QLineEdit()
        self.name.setMaxLength(core.APP_NAME_MAX)
        self.name.setPlaceholderText("e.g. Elite Dangerous")
        g.addWidget(self.name, 0, 1, 1, 2)
        g.addWidget(label("Window name (class)"), 1, 0)
        self.window_name = QLineEdit()
        self.window_name.setPlaceholderText("e.g. elitedangerous64.exe")
        g.addWidget(self.window_name, 1, 1)
        b = QPushButton("Pick…")
        b.setToolTip("Click the app's window within 10 seconds")
        b.clicked.connect(self.pick)
        g.addWidget(b, 1, 2)
        g.addWidget(label("Copy settings from"), 2, 0)
        self.copy_from = QComboBox()
        g.addWidget(self.copy_from, 2, 1, 1, 2)
        g.addWidget(label("K100 ckb-next profile"), 3, 0)
        self.k100 = QComboBox()
        for prof in core.KEYBOARD["profiles"]:
            self.k100.addItem(prof, prof)
        g.addWidget(self.k100, 3, 1, 1, 2)
        g.setColumnStretch(1, 1)
        pv.addLayout(g)
        row = QHBoxLayout()
        row.addStretch(1)
        self.add_btn = QPushButton("Add and open page")
        self.add_btn.setObjectName("primary")
        self.add_btn.clicked.connect(self.add)
        row.addWidget(self.add_btn)
        pv.addSpacing(10)                 # 1.4.0 (Nov 27): halfway between the drop-down and the border
        pv.addLayout(row)
        self.add_note = label("", "dim", wrap=True)
        self.add_note.hide()              # shown only when there is something to say
        pv.addWidget(self.add_note)
        v.addWidget(f)

        self.follow = QCheckBox("Send each page's DPI and lighting to the mouse when its app gets focus")
        self.follow.clicked.connect(lambda on: (self.win.client.set("mouse_follow_focus", bool(on)),
                                                self.win.refresh()))
        v.addWidget(self.follow)
        n = label("the mouse stays on the VerseBind profile; waits 0.35 seconds after a focus change, so quick "
                  "Alt+Tabs don't switch", "dim", wrap=True)
        n.setContentsMargins(30, 0, 0, 0)
        v.addWidget(n)
        # 1.5.1 (Dec 1): Backup and restore moved to Settings > General (it backs up everything)
        v.addStretch(1)

    def pick(self):
        d = PickWindow(self.win)
        if d.exec() == QDialog.Accepted and d.result_class:
            self.window_name.setText(d.result_class)

    def add(self):
        apps = apps_of(self.win.last)
        name = " ".join(self.name.text().split())
        win_name = self.window_name.text().strip().lower()
        if not name:
            self.add_note.setText("Give the page a name first.")
            return
        if any(p["name"].lower() == name.lower() for p in apps):
            self.add_note.setText("There is already a page called %s." % name)
            return
        if win_name and any(p["window"] == win_name for p in apps):
            self.add_note.setText("Another page already uses the window %s." % win_name)
            return
        if len(apps) >= core.MAX_APPS:
            self.add_note.setText("That's the most pages VerseBind keeps (%d)." % core.MAX_APPS)
            return
        pid = core.new_page_id([p["id"] for p in apps], name)
        src = self.copy_from.currentData()
        if src:
            base = json.loads(json.dumps(next(p for p in apps if p["id"] == src)))
            base.update(id=pid, name=name, window=win_name)
        else:
            base = core.blank_page(name, win_name, pid, unset=True)   # 1.3.0: buttons start "not chosen"
        base["k100"] = self.k100.currentData()
        base["antiafk"] = False if not src else base.get("antiafk", False)
        if self.win.set_apps(apps + [base]):
            self.name.clear()
            self.window_name.clear()
            self.add_note.setText("")
            log_line("App page added: %s (%s, copied from %s)" % (name, win_name or "no window yet",
                                                                  src or "None (start clean)"))
            self.win.go("App", pid)

    def update_from(self, st):
        if not st:
            return
        apps = apps_of(st)
        focus = (st.get("app_page") or {}).get("id")
        key = (json.dumps([(p["id"], page_summary(p)) for p in apps]), focus)
        self.follow.setChecked(bool(st["settings"].get("mouse_follow_focus")))
        if key == self.shown:
            return
        self.shown = key
        for c in self.cards:
            c.setParent(None)
            c.deleteLater()
        self.cards = []
        for p in apps:
            card = QFrame()
            card.setProperty("class", "appcard")
            h = QHBoxLayout(card)
            h.setContentsMargins(12, 8, 10, 8)
            col = QVBoxLayout()
            col.setSpacing(2)
            top = QHBoxLayout()
            top.setSpacing(8)
            t = label(p["name"])
            t.setStyleSheet("font-weight:700;font-size:14px;")
            top.addWidget(t)
            if p["id"] == "desktop":
                top.addWidget(label("default · always on", "badge"))
            if p["id"] == focus:
                top.addWidget(label("focused now", "badge"))
            top.addStretch(1)
            col.addLayout(top)
            col.addWidget(label(page_summary(p), "dim", wrap=True))
            h.addLayout(col, 1)
            b = QPushButton("Open")
            b.clicked.connect(lambda _c=False, i=p["id"]: self.win.go("App", i))
            h.addWidget(b, 0, Qt.AlignVCenter)
            self.list_box.addWidget(card)
            self.cards.append(card)
        cur = self.copy_from.currentData()
        self.copy_from.clear()
        for p in apps:
            self.copy_from.addItem(p["name"], p["id"])
        self.copy_from.addItem("None (start clean)", None)
        i = self.copy_from.findData(cur) if cur is not None else -1
        self.copy_from.setCurrentIndex(i if i >= 0 else self.copy_from.count() - 1)


class KeyPicker(QWidget):
    """A key or key combination: Ctrl / Shift / Alt / Meta, plus one key."""

    def __init__(self, on_change):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.mods = {}
        for code, name in core.MOD_KEYS:
            cb = QCheckBox(name)
            cb.clicked.connect(lambda _c=False: on_change())
            h.addWidget(cb)
            self.mods[code] = cb
        self.key = QComboBox()
        self.key.addItem("(modifier only)", None)
        for c in core.KEY_CHOICES:
            self.key.addItem(core.key_label(c), c)
        self.key.activated.connect(lambda _i: on_change())
        h.addWidget(self.key, 1)

    def set_keys(self, keys):
        keys = list(keys or [])
        for code, cb in self.mods.items():
            cb.setChecked(code in keys)
        rest = [k for k in keys if k not in self.mods]
        i = self.key.findData(rest[0]) if rest else 0
        if i < 0:
            self.key.addItem(core.key_label(rest[0]), rest[0])
            i = self.key.count() - 1
        self.key.setCurrentIndex(i)

    def keys(self):
        out = [code for code, _n in core.MOD_KEYS if self.mods[code].isChecked()]
        k = self.key.currentData()
        if k is not None:
            out.append(k)
        return out


class SprintKeys(QWidget):
    """1.4.0: the one or two keys Sprint holds (Up arrow + Right Shift by default), chosen on the app page."""

    def __init__(self, on_change):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.a = QComboBox()
        self.b = QComboBox()
        self.b.addItem("(no second key)", None)
        for c, n in core.SPRINT_KEY_CHOICES:
            self.a.addItem(n, c)
            self.b.addItem(n, c)
        for w in (self.a, self.b):
            w.activated.connect(lambda _i: on_change())
        h.addWidget(self.a, 1)
        h.addWidget(label("+"))
        h.addWidget(self.b, 1)

    def set_keys(self, keys):
        keys = list(keys or [core.KEY_UP, core.KEY_RIGHTSHIFT])
        self.a.setCurrentIndex(max(0, self.a.findData(keys[0])))
        self.b.setCurrentIndex(max(0, self.b.findData(keys[1])) if len(keys) > 1 else 0)

    def keys(self):
        out = [self.a.currentData()]
        if self.b.currentData() is not None and self.b.currentData() != out[0]:
            out.append(self.b.currentData())
        return out


class SeqEditor(QWidget):
    """1.4.0: a key sequence, one row per step: the key or combination, then an optional pause."""

    def __init__(self, on_change):
        super().__init__()
        self.on_change = on_change
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        self.rows = []
        self.add_btn = QPushButton("+ Add a step")
        self.add_btn.clicked.connect(lambda: (self.add_row(), self.on_change()))
        self.v.addWidget(self.add_btn, 0, Qt.AlignLeft)

    def add_row(self, step=None):
        from PySide6.QtWidgets import QDoubleSpinBox
        w = QWidget()
        wv = QVBoxLayout(w)
        wv.setContentsMargins(0, 0, 0, 4)
        wv.setSpacing(3)
        top = QHBoxLayout()
        top.setSpacing(6)
        n = label("%d." % (len(self.rows) + 1))
        n.setFixedWidth(22)
        top.addWidget(n)
        kp = KeyPicker(self.on_change)
        kp.set_keys((step or {}).get("keys") or [core.KEY_TAB])
        top.addWidget(kp, 1)
        wv.addLayout(top)
        h = QHBoxLayout()
        h.setSpacing(6)
        h.addSpacing(28)
        wv.addLayout(h)
        h.addWidget(label("then wait"))
        sp = QDoubleSpinBox()
        sp.setRange(0, core.SEQ_MAX_WAIT_MS / 1000)
        sp.setSingleStep(0.1)
        sp.setDecimals(1)
        sp.setFixedWidth(64)
        sp.setValue(((step or {}).get("wait_ms") or 0) / 1000)
        sp.editingFinished.connect(self.on_change)
        h.addWidget(sp)
        h.addWidget(label("seconds"))
        h.addStretch(1)
        x = QPushButton("Remove")
        x.setToolTip("Remove this step")
        x.clicked.connect(lambda _c=False, ww=w: self.remove_row(ww))
        h.addWidget(x)
        self.v.insertWidget(len(self.rows), w)
        self.rows.append((w, kp, sp))
        self.add_btn.setEnabled(len(self.rows) < core.SEQ_MAX_STEPS)

    def remove_row(self, w):
        if len(self.rows) <= 1:
            return
        self.rows = [r for r in self.rows if r[0] is not w]
        w.setParent(None)
        w.deleteLater()
        self.on_change()

    def set_steps(self, steps):
        for w, _k, _s in self.rows:
            w.setParent(None)
            w.deleteLater()
        self.rows = []
        for s in (steps or [{"keys": [core.KEY_TAB], "wait_ms": 0}]):
            self.add_row(s)

    def steps(self):
        return [{"keys": kp.keys(), "wait_ms": int(round(sp.value() * 1000))} for _w, kp, sp in self.rows if kp.keys()]


class SubBinding(QWidget):
    """1.4.0: what a quick tap, or a hold, does (for "One thing on a quick tap, another when held")."""

    def __init__(self, on_change):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.kind = QComboBox()
        for k in core.TAPHOLD_KINDS:
            self.kind.addItem(core.ACTION_KIND_NAME[k], k)
        self.kind.activated.connect(lambda _i: (self.show_kind(), on_change()))
        v.addWidget(self.kind)
        self.keys = KeyPicker(on_change)
        v.addWidget(self.keys)
        self.btn = QComboBox()
        for code, name in core.BTN_CHOICES:
            self.btn.addItem(name, code)
        self.btn.activated.connect(lambda _i: on_change())
        v.addWidget(self.btn)
        self.media = QComboBox()
        for k, name, _c in core.MEDIA_KEYS:
            self.media.addItem(name, k)
        self.media.activated.connect(lambda _i: on_change())
        v.addWidget(self.media)
        self.act = QComboBox()
        for k, name in core.VB_ACTIONS:
            self.act.addItem(name, k)
        self.act.activated.connect(lambda _i: on_change())
        v.addWidget(self.act)

    def show_kind(self):
        k = self.kind.currentData()
        self.keys.setVisible(k in ("key", "keylock"))
        self.btn.setVisible(k == "click")
        self.media.setVisible(k == "media")
        self.act.setVisible(k == "action")

    def set_binding(self, b):
        b = b or {"do": "key", "keys": [core.KEY_TAB]}
        self.kind.setCurrentIndex(max(0, self.kind.findData(b.get("do"))))
        self.keys.set_keys(b.get("keys") or [core.KEY_TAB])
        self.btn.setCurrentIndex(max(0, self.btn.findData(b.get("button", core.BTN_LEFT))))
        self.media.setCurrentIndex(max(0, self.media.findData(b.get("media", "volup"))))
        self.act.setCurrentIndex(max(0, self.act.findData(b.get("action", "copy"))))
        self.show_kind()

    def binding(self):
        k = self.kind.currentData()
        b = {"do": k}
        if k in ("key", "keylock"):
            b["keys"] = self.keys.keys() or [core.KEY_TAB]
        elif k == "click":
            b["button"] = self.btn.currentData()
        elif k == "media":
            b["media"] = self.media.currentData()
        elif k == "action":
            b["action"] = self.act.currentData()
        return b


class AppPage(QWidget):
    """One app page: Bindings, DPI and polling, Lighting, When it is used (mockup, Nov 25)."""

    TABS = [("bind", "Buttons"), ("kbd", "Keyboard (K100)"), ("dpi", "DPI and polling"), ("light", "Lighting"),
            ("rules", "When it is used")]

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.page_id = "desktop"
        self.sel = "t9"
        self.loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        v = QVBoxLayout(inner)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(10)
        self.head = label("Settings · Desktop", "pagehead")
        hh = QHBoxLayout()
        hh.addWidget(self.head, 1)
        hh.addWidget(label("\u2713 Changes are saved automatically", "savedtag"))
        v.addLayout(hh)
        head = QHBoxLayout()
        self.where = label("", "dim", wrap=True)
        head.addWidget(self.where, 1)
        self.rules_btn = QPushButton("When it is used\u2026")
        self.rules_btn.setCheckable(True)
        # 1.5.0 (Nov 29): click again to close, back to what was open before
        self.rules_btn.clicked.connect(lambda: self.show_tab(getattr(self, "before_rules", None)
                                                             if self.cur_tab == "rules" else "rules"))
        # 1.4.0 (Nov 27): no Export/Import/Duplicate here; backups are on the All apps page and
        # "Copy settings from" in Add an app does what Duplicate did
        self.del_btn = QPushButton("Delete page…")
        self.del_btn.setObjectName("danger")
        self.del_btn.clicked.connect(self.delete)
        head.addWidget(self.del_btn)
        v.addLayout(head)
        # 1.2.1 (Nov 26): two big choices first, Keyboard (K100) and Mouse (Naga); the mouse's own tabs
        # (Buttons, DPI and polling, Lighting) appear under Mouse only. "When it is used" belongs to the whole
        # page, so it is a button in the row above, not a tab.
        top = QHBoxLayout()
        top.setSpacing(0)
        top.addWidget(label("Set up this app's:", "segcap"))
        top.addSpacing(10)
        self.top_btns = {}
        tgrp = QButtonGroup(self)
        self.top_grp = tgrp
        for k, text in (("kbd", "\u2328  Keyboard (K100)"), ("mouse", "\U0001F5B1  Mouse (Naga)")):
            b = QPushButton(text)
            b.setProperty("class", "segtab")
            b.setProperty("side", "left" if k == "kbd" else "right")
            b.setProperty("plain", True)
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, key=k: self.top_clicked(key))
            tgrp.addButton(b)
            top.addWidget(b)
            self.top_btns[k] = b
        top.addStretch(1)
        top.addWidget(self.rules_btn)          # for the whole page, so apart from Keyboard / Mouse
        v.addLayout(top)
        self.sub_row = QFrame()
        self.sub_row.setObjectName("subtabs")
        tabs = QHBoxLayout(self.sub_row)
        tabs.setContentsMargins(10, 0, 0, 0)
        tabs.setSpacing(4)
        tabs.addWidget(label("Mouse:", "segcap"))
        self.tab_btns = {}
        grp = QButtonGroup(self)
        for k, text in self.TABS:
            b = QPushButton(text)
            b.setProperty("class", "tabbtn")
            b.setProperty("plain", True)
            b.setCheckable(True)
            b.clicked.connect(lambda _c=False, key=k: self.show_tab(key))
            grp.addButton(b)
            self.tab_btns[k] = b
            if k in ("bind", "dpi", "light"):
                tabs.addWidget(b)
        tabs.addStretch(1)
        v.addWidget(self.sub_row)
        self.hint = label("Choose <b>Keyboard (K100)</b> or <b>Mouse (Naga)</b> above to see and change this app's "
                          "settings for it. <b>When it is used\u2026</b> (on the right) sets the page's name, its window "
                          "name and whether anti-AFK is allowed.", "dim", wrap=True)
        self.hint.setTextFormat(Qt.RichText)
        self.hint.setObjectName("apphint")
        v.addWidget(self.hint)
        self.tabs = QStackedWidget()
        v.addWidget(self.tabs)
        self.tab_w = {}
        self.tab_w["bind"] = self.build_bind()
        self.tab_w["kbd"] = self.build_kbd()
        self.tab_w["dpi"] = self.build_dpi()
        self.tab_w["light"] = self.build_light()
        self.tab_w["rules"] = self.build_rules()
        for k, _t in self.TABS:
            self.tabs.addWidget(self.tab_w[k])
        # 1.2.1 (Nov 26): say where the Save button is (there isn't one), under the settings too
        v.addSpacing(8)
        self.saved = saved_note()
        v.addWidget(self.saved)
        v.addStretch(1)
        self.show_tab(None)
        self.shown = None

    # ---------- the page's data ----------
    def page(self):
        for p in apps_of(self.win.last):
            if p["id"] == self.page_id:
                return json.loads(json.dumps(p))
        return None

    def save(self, page, why):
        apps = apps_of(self.win.last)
        new = [page if p["id"] == page["id"] else p for p in apps]
        if self.win.set_apps(new):
            log_line("App page %s: %s" % (page["name"], why))

    def show_page(self, pid):
        if pid != self.page_id:
            self.show_tab(None)                      # 1.2.1: each app page opens on the Keyboard / Mouse choice
        self.page_id = pid
        self.shown = None
        self.win.refresh()

    def top_clicked(self, key):
        """Keyboard (K100) / Mouse (Naga): a click opens it, a second click closes it again (1.5.0,
        Nov 29: click once to open, again to close, everywhere it applies)."""
        is_open = (key == "kbd" and self.cur_tab == "kbd") or (key == "mouse" and self.cur_tab in ("bind", "dpi",
                                                                                                   "light"))
        self.show_tab(None if is_open else ("bind" if key == "mouse" else "kbd"))

    def show_tab(self, key):
        """None: nothing chosen yet (the page opens like this: only Keyboard and Mouse to pick from)."""
        if key == "rules" and getattr(self, "cur_tab", None) != "rules":
            self.before_rules = getattr(self, "cur_tab", None)
        mouse = key in ("bind", "dpi", "light")
        if hasattr(self, "saved"):
            self.saved.text_label.setText(saved_note_text("mouse" if mouse else key))
        # 1.4.0 (Nov 27): an exclusive button group never lets its checked button go, so Keyboard (K100)
        # stayed lit from the page before; let go of the group's rule while setting them
        self.top_grp.setExclusive(False)
        for k, b in self.top_btns.items():
            b.setChecked((k == "mouse" and mouse) or (k == "kbd" and key == "kbd"))
        self.top_grp.setExclusive(True)
        self.rules_btn.setChecked(key == "rules")
        self.sub_row.setVisible(mouse)
        self.hint.setVisible(key is None)
        self.tabs.setVisible(key is not None)
        self.cur_tab = key
        if key is None:
            return
        if key == "kbd" and self.k_slot.indexOf(self.editor) < 0:
            self.k_slot.insertWidget(0, self.editor)        # the same editor serves the K100 keys (1.3.0)
            self.fill_kbd()
        elif key == "bind" and self.bind_h.indexOf(self.editor) < 0:
            self.editor.setVisible(True)
            self.bind_h.addWidget(self.editor, 1)
            self.fill_editor()
        self.tab_btns[key].setChecked(True)
        self.tabs.setCurrentWidget(self.tab_w[key])
        self.tabs.setFixedHeight(self.tab_w[key].sizeHint().height())

    # ---------- Bindings ----------
    def build_bind(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        f, pv = panel("Side keypad")
        grid = QGridLayout()
        grid.setSpacing(6)
        self.cells = {}
        grp = QButtonGroup(self)
        for i in range(12):
            bid = "t%d" % (i + 1)
            b = QPushButton()
            b.setProperty("class", "bcell")
            b.setProperty("plain", True)
            b.setCheckable(True)
            b.setMinimumSize(64, 44)
            b.clicked.connect(lambda _c=False, x=bid: self.select(x))
            grp.addButton(b)
            grid.addWidget(b, i // 3, i % 3)
            self.cells[bid] = b
        pv.addLayout(grid)
        pv.addSpacing(6)
        pv.addWidget(label("Top of the mouse", "head"))
        grid2 = QGridLayout()
        grid2.setSpacing(6)
        for i, bid in enumerate(["tl", "tr", "wc", "wu", "wd", "d1", "d2", "lb", "rb"]):
            b = QPushButton()
            b.setProperty("class", "bcell")
            b.setProperty("plain", True)
            b.setCheckable(True)
            b.setMinimumSize(64, 44)
            b.clicked.connect(lambda _c=False, x=bid: self.select(x))
            grp.addButton(b)
            grid2.addWidget(b, i // 3, i % 3)
            self.cells[bid] = b
        pv.addLayout(grid2)
        pv.addStretch(1)
        f.setFixedWidth(260)
        h.addWidget(f, 0)

        f, pv = panel()
        self.editor = f                                 # 1.3.0: also used for the K100 keys (moved between tabs)
        self.bind_h = h
        self.sel_name = label("", "head")
        pv.addWidget(self.sel_name)
        self.sel_sends = label("", "dim", wrap=True)
        pv.addWidget(self.sel_sends)
        pv.addSpacing(4)
        self.kind_l = label("In this app the button…")
        pv.addWidget(self.kind_l)
        self.kind = QComboBox()
        self.kind.activated.connect(lambda _i: self.binding_changed("kind"))
        pv.addWidget(self.kind)
        # 1.2.1 (Nov 26): the second choice sits indented under the first, with a line joining them,
        # so it reads as depending on it; on a new page it stays greyed until the first one is chosen.
        self.detail = QFrame()
        self.detail.setObjectName("bdetail")
        outer_pv = pv
        pv = QVBoxLayout(self.detail)
        pv.setContentsMargins(14, 2, 0, 2)
        pv.setSpacing(6)
        outer_pv.addWidget(self.detail)
        self.p_key_l = label("Key or key combination")
        pv.addWidget(self.p_key_l)
        self.p_key = KeyPicker(lambda: self.binding_changed("keys"))
        pv.addWidget(self.p_key)
        from PySide6.QtWidgets import QSpinBox as _QSpin, QDoubleSpinBox
        kr = QHBoxLayout()
        kr.setContentsMargins(0, 0, 0, 0)
        kr.addWidget(label("Repeat speed"))
        self.p_krate = _QSpin()
        self.p_krate.setRange(1, 40)
        self.p_krate.setFixedWidth(64)
        self.p_krate.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.p_krate.editingFinished.connect(lambda: self.binding_changed("krate"))
        kr.addWidget(self.p_krate)
        kr.addWidget(label("per second"))
        kr.addStretch(1)
        self.p_krate_row = QWidget()
        self.p_krate_row.setLayout(kr)
        pv.addWidget(self.p_krate_row)
        self.p_seq_l = label("Steps (up to %d), typed in order" % core.SEQ_MAX_STEPS)
        pv.addWidget(self.p_seq_l)
        self.p_seq = SeqEditor(lambda: self.binding_changed("seq"))
        pv.addWidget(self.p_seq)
        self.p_th = QWidget()
        thv = QVBoxLayout(self.p_th)
        thv.setContentsMargins(0, 0, 0, 0)
        thv.setSpacing(6)
        thv.addWidget(label("<b>On a quick tap:</b>"))
        self.p_tap = SubBinding(lambda: self.binding_changed("tap"))
        thv.addWidget(self.p_tap)
        hr = QHBoxLayout()
        hr.setContentsMargins(0, 6, 0, 0)
        hr.addWidget(label("<b>When held for</b>"))
        self.p_hold_s = QDoubleSpinBox()
        self.p_hold_s.setRange(0.2, 1.5)
        self.p_hold_s.setSingleStep(0.1)
        self.p_hold_s.setDecimals(1)
        self.p_hold_s.setFixedWidth(64)
        self.p_hold_s.editingFinished.connect(lambda: self.binding_changed("holdms"))
        hr.addWidget(self.p_hold_s)
        hr.addWidget(label("<b>seconds:</b>"))
        hr.addStretch(1)
        thv.addLayout(hr)
        self.p_hold = SubBinding(lambda: self.binding_changed("hold"))
        thv.addWidget(self.p_hold)
        pv.addWidget(self.p_th)
        self.p_btn_l = label("Mouse button")
        pv.addWidget(self.p_btn_l)
        self.p_btn = QComboBox()
        for code, name in core.BTN_CHOICES:
            self.p_btn.addItem(name, code)
        self.p_btn.activated.connect(lambda _i: self.binding_changed("button"))
        pv.addWidget(self.p_btn)
        self.p_rep_l = label("Repeats")
        pv.addWidget(self.p_rep_l)
        rr = QHBoxLayout()
        self.p_rep = QComboBox()
        for k, name in core.REPEAT_WHAT:
            self.p_rep.addItem(name, k)
        self.p_rep.activated.connect(lambda _i: self.binding_changed("what"))
        rr.addWidget(self.p_rep, 1)
        rr.addSpacing(8)
        rr.addWidget(label("Repeat speed"))
        from PySide6.QtWidgets import QSpinBox
        self.p_rate = QSpinBox()
        self.p_rate.setRange(1, 40)
        self.p_rate.setFixedWidth(64)                 # 1.2.1: the number only; the unit is a label after it
        self.p_rate.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.p_rate.editingFinished.connect(lambda: self.binding_changed("rate"))
        rr.addWidget(self.p_rate)
        rr.addWidget(label("per second"))
        self.p_rep_row = QWidget()
        self.p_rep_row.setLayout(rr)
        rr.setContentsMargins(0, 0, 0, 0)
        pv.addWidget(self.p_rep_row)
        self.p_dpi = QComboBox()
        self.p_dpi.addItem("Next stage", "next")
        self.p_dpi.addItem("Previous stage", "prev")
        self.p_dpi.activated.connect(lambda _i: self.binding_changed("step"))
        pv.addWidget(self.p_dpi)
        self.p_media = QComboBox()
        for k, name, _c in core.MEDIA_KEYS:
            self.p_media.addItem(name, k)
        self.p_media.activated.connect(lambda _i: self.binding_changed("media"))
        pv.addWidget(self.p_media)
        self.p_act = QComboBox()
        for k, name in core.VB_ACTIONS:
            self.p_act.addItem(name, k)
        self.p_act.activated.connect(lambda _i: self.binding_changed("action"))
        pv.addWidget(self.p_act)
        # 1.4.0 (Nov 27): Sprint's keys and Click & Hold's button are chosen here, per app page
        self.p_spr_l = label("Keys Sprint holds down (your sprint bind in this app)")
        pv.addWidget(self.p_spr_l)
        self.p_spr = SprintKeys(lambda: self.binding_changed("sprint"))
        pv.addWidget(self.p_spr)
        self.p_ch_l = label("Mouse button Click & Hold holds down")
        pv.addWidget(self.p_ch_l)
        self.p_ch = QComboBox()
        for code, name in core.CLICK_CHOICES:
            self.p_ch.addItem(name, code)
        self.p_ch.activated.connect(lambda _i: self.binding_changed("chbtn"))
        pv.addWidget(self.p_ch)
        self.p_note = label("", "dim", wrap=True)
        pv.addWidget(self.p_note)
        pv = outer_pv
        pv.addSpacing(4)
        pv.addWidget(label("Description (Status and Keys and buttons)"))
        self.p_desc = QLineEdit()
        self.p_desc.setMaxLength(60)
        self.p_desc.setPlaceholderText("optional, e.g. Mining laser")
        self.p_desc.editingFinished.connect(lambda: self.binding_changed("desc"))
        pv.addWidget(self.p_desc)
        pv.addSpacing(6)
        self.tester_head = label("Live button tester", "head")
        pv.addWidget(self.tester_head)
        self.tester = label("Press any Naga button.", wrap=True)
        self.tester.setTextFormat(Qt.RichText)
        pv.addWidget(self.tester)
        self.tester_desk = label("On this page, pressing a button doesn't select it (you're using the mouse to "
                                 "click here). Click a tile to choose a button.", "dim", wrap=True)
        pv.addWidget(self.tester_desk)
        pv.addStretch(1)
        h.addWidget(f, 1)
        return w

    def select(self, bid):
        self.sel = bid
        self.cells[bid].setChecked(True)
        self.fill_editor()

    def fill_editor(self):
        p = self.page()
        if not p:
            return
        self.loading = True
        bid = self.cur_bid()
        kbd = bid in core.K100_CODE
        b = self.cur_store(p).get(bid) or {"do": "pass"}
        self.sel_name.setText(core.BTN_NAME[bid])
        if kbd:
            self.sel_sends.setText("ckb-next makes it send %s; VerseBind decides what that does here (the app "
                                   "also gets %s, which games don't use)" % (core.btn_sends(bid), core.btn_sends(bid)))
        else:
            self.sel_sends.setText("The mouse sends %s (VerseBind layout)" % core.btn_sends(bid))
        self.kind_l.setText("In this app the key…" if kbd else "In this app the button…")
        self.tester_head.setVisible(not kbd)
        self.tester.setVisible(not kbd)
        self.tester_desk.setVisible(not kbd and p["id"] == "desktop")
        kinds = core.btn_kinds(bid)
        self.kind.clear()
        for k in kinds:
            if k == "onmouse":
                self.kind.addItem("Changes DPI on the mouse (next / previous stage)", k)
            else:
                self.kind.addItem(core.ACTION_KIND_NAME[k], k)
        ready = not kbd or bid in self.k100_seen()      # a G key ckb-next doesn't send yet: greyed (1.3.0)
        unset = bool(b.get("unset"))                   # 1.3.0: a new page's buttons start unchosen
        if not ready:
            self.kind.insertItem(0, "Not set up in ckb-next yet", None)
        elif unset:
            self.kind.insertItem(0, "Choose what this %s does\u2026" % ("key" if kbd else "button"), None)
        self.kind.setCurrentIndex(0 if (unset or not ready) else max(0, self.kind.findData(b.get("do"))))
        self.kind.setEnabled(kinds != ["onmouse"] and ready)
        do = b.get("do")
        if unset:
            do = "key"                                  # show the usual next choice, greyed out
        self.detail.setEnabled(not unset and ready)
        self.p_desc.setEnabled(ready)
        self.p_key.set_keys(b.get("keys") or [])
        self.p_btn.setCurrentIndex(max(0, self.p_btn.findData(b.get("button", core.BTN_MIDDLE))))
        self.p_rep.setCurrentIndex(max(0, self.p_rep.findData(b.get("what", "wheel_up"))))
        self.p_rate.setValue(int(b.get("rate", 9)))
        self.p_dpi.setCurrentIndex(max(0, self.p_dpi.findData(b.get("step", "next"))))
        self.p_media.setCurrentIndex(max(0, self.p_media.findData(b.get("media", "volup"))))
        self.p_act.setCurrentIndex(max(0, self.p_act.findData(b.get("action", "copy"))))
        self.p_desc.setText(b.get("desc", ""))
        act = b.get("action") if do == "action" else None
        self.p_spr.set_keys(b.get("keys") if act == "sprint" else None)
        self.p_ch.setCurrentIndex(max(0, self.p_ch.findData(b.get("button", core.BTN_LEFT))))
        self.p_krate.setValue(int(b.get("rate", 9)))
        if do == "sequence":
            self.p_seq.set_steps(b.get("steps"))
        if do == "taphold":
            self.p_tap.set_binding(b.get("tap"))
            self.p_hold.set_binding(b.get("hold"))
            self.p_hold_s.setValue(b.get("hold_ms", 500) / 1000)
        keyish = do in ("key", "keylock", "keyrepeat")
        self.p_key_l.setText({"keylock": "Key or combination to hold down", "keyrepeat": "Key or combination to repeat"
                              }.get(do, "Key or key combination"))
        for wdg, on in ((self.p_spr_l, act == "sprint"), (self.p_spr, act == "sprint"),
                        (self.p_ch_l, act == "click_hold"), (self.p_ch, act == "click_hold"),
                        (self.p_krate_row, do == "keyrepeat"), (self.p_seq_l, do == "sequence"),
                        (self.p_seq, do == "sequence"), (self.p_th, do == "taphold"),
                        (self.p_key_l, keyish), (self.p_key, keyish),
                        (self.p_btn_l, do in ("click", "hold", "toggle")), (self.p_btn, do in ("click", "hold", "toggle")),
                        (self.p_rep_l, do == "repeat"), (self.p_rep_row, do == "repeat"), (self.p_dpi, do == "dpi"),
                        (self.p_media, do == "media"), (self.p_act, do == "action")):
            wdg.setVisible(on)
        notes = []
        if kbd and b.get("do") == "action" and b.get("action") in ("click_hold", "sprint", "antiafk") and \
                not p.get("antiafk"):
            notes.append("Click & Hold, sprint and anti-AFK only work on an app page with anti-AFK allowed "
                         "(When it is used\u2026), while that app is focused.")
        if bid in core.MOUSE_ONLY_BTNS:
            notes.append("The DPI buttons behind the wheel are handled inside the mouse: they step through this "
                         "page's DPI stages. They can't be changed in this version.")
        if do == "pass" and bid in core.KEYPAD_BTNS:
            notes.append("Passes the mouse's own key (%s) on to the app." % core.btn_sends(bid))
        if bid in ("lb", "rb") and do != "pass":
            notes.append("Careful: on the Desktop page you need a left button to click. Ctrl+Shift+Esc always gives "
                         "the mouse back.")
        if bid in core.POINTER_BTNS:
            notes.append("While any page changes the left, right or middle button or the wheel, VerseBind takes over "
                         "the mouse's pointer part too; the movement is passed on unchanged.")
        if do == "keylock":
            notes.append("Press it again to let go. Like Sprint, it also lets go when you tap one of those keys "
                         "yourself, and when the app loses focus.")
        if do == "taphold":
            notes.append("A tap acts when you let go; a hold acts once the time is up. So the tap's job comes a moment "
                         "later than a plain key would.")
        if do == "sequence":
            notes.append("Typed once per press. Pressing again while it's still typing is ignored.")
        if do == "action" and b.get("action") in ("click_hold", "sprint") and not kbd:
            notes.append("Works while a game is focused (an app page with anti-AFK allowed).")
        self.p_note.setText("\n".join(notes))
        self.p_note.setVisible(bool(notes))
        self.loading = False
        self.tabs.setFixedHeight(self.tab_w[self.current_tab()].sizeHint().height())

    def cur_bid(self):
        """1.3.0: the button or key the editor shows: a Naga button on Mouse > Buttons, a K100 key on Keyboard."""
        return self.ksel if getattr(self, "cur_tab", None) == "kbd" else self.sel

    def cur_store(self, p):
        return p.setdefault("keys", {}) if self.cur_bid() in core.K100_CODE else p["bindings"]

    def k100_seen(self):
        return set((self.win.last or {}).get("k100_seen") or ["kNumLk", "kG3", "kG4"])

    def current_tab(self):
        return getattr(self, "cur_tab", None) or "bind"

    def binding_changed(self, what):
        if self.loading:
            return
        p = self.page()
        if not p:
            return
        bid = self.cur_bid()
        store = self.cur_store(p)
        old = store.get(bid) or {}
        do = self.kind.currentData()
        if do is None:                                  # still on "Choose what this button does…"
            return
        b = {"do": do, "layer": old.get("layer", "normal")}
        desc = " ".join(self.p_desc.text().split())
        if desc:
            b["desc"] = desc
        if do in ("key", "keylock", "keyrepeat"):
            keys = self.p_key.keys()
            if not keys:
                keys = old.get("keys") or [core.KEY_TAB]
            b["keys"] = keys
            if do == "keyrepeat":
                b["rate"] = int(self.p_krate.value())
        elif do == "sequence":
            b["steps"] = self.p_seq.steps() if old.get("do") == "sequence" else [{"keys": [core.KEY_TAB], "wait_ms": 0}]
        elif do == "taphold":
            if old.get("do") == "taphold":
                b["tap"], b["hold"] = self.p_tap.binding(), self.p_hold.binding()
                b["hold_ms"] = int(round(self.p_hold_s.value() * 1000))
            else:
                b["tap"], b["hold"], b["hold_ms"] = {"do": "key", "keys": [core.KEY_TAB]}, \
                    {"do": "keylock", "keys": [17]}, 500
        elif do in ("click", "hold", "toggle"):
            b["button"] = self.p_btn.currentData()
        elif do == "repeat":
            b["what"] = self.p_rep.currentData()
            b["rate"] = int(self.p_rate.value())
        elif do == "dpi":
            b["step"] = self.p_dpi.currentData()
        elif do == "media":
            b["media"] = self.p_media.currentData()
        elif do == "action":
            b["action"] = self.p_act.currentData()
            if b["action"] == "sprint":
                b["keys"] = self.p_spr.keys()
            elif b["action"] == "click_hold":
                b["button"] = self.p_ch.currentData()
        if bid in ("lb",) and p["id"] == "desktop" and do in ("off",) and \
                QMessageBox.question(self, "VerseBind", "Block the left button on the Desktop page? You won't be able "
                                                        "to click on the desktop.") != QMessageBox.Yes:
            self.fill_editor()
            return
        store[bid] = b
        self.save(p, "%s = %s" % (core.BTN_NAME[bid], core.binding_text(b)))
        self.fill_editor()

    # ---------- Keyboard (K100), 1.3.0 (Nov 26) ----------
    # Each special key is handled by VerseBind on this page (ckb-next makes it send a spare F key once,
    # VerseBind decides per app what that does), or set inside ckb-next (macros), or not set up yet.
    # HARDWARE-SPECIFIC (part of place 3; see CUSTOMIZING.md): the K100 keys on Settings > Apps > Keyboard
    KBD_KEYS = ["G1", "G2", "G3", "G4", "G5", "G6", "NumLk", "F10"]
    KBD_CKB = {"G1": ("Mute", "a ckb-next macro: Ctrl+Shift+M (a mute shortcut), in both profiles"),
               "G6": ("Activity", "a ckb-next macro: Meta+Alt+A (switch KDE activity), in both profiles"),
               "F10": ("Landing", "in ckb-next: the normal F10 on the desktop; Right Alt+N (call for landing) in "
                                  "the Star Citizen profile")}

    def build_kbd(self):
        w = QWidget()
        outer = QVBoxLayout(w)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        f, pv = panel("Keyboard profile")
        row = QHBoxLayout()
        row.addWidget(label("K100 ckb-next profile for this app"))
        self.k_prof = QComboBox()
        for prof in core.KEYBOARD["profiles"]:
            self.k_prof.addItem(prof, prof)
        self.k_prof.activated.connect(lambda _i: self.k_prof_changed())
        row.addWidget(self.k_prof, 1)
        pv.addLayout(row)
        pv.addWidget(label("VerseBind switches the K100 to this ckb-next profile (key colours, macros) when the app "
                           "gets focus. The profile itself is made in ckb-next.", "dim", wrap=True))
        outer.addWidget(f)
        h = QHBoxLayout()
        h.setSpacing(12)
        f, pv = panel("Special keys")
        grid = QGridLayout()
        grid.setSpacing(6)
        self.kcells = {}
        grp = QButtonGroup(self)
        for i, k in enumerate(self.KBD_KEYS):
            b = QPushButton()
            b.setProperty("class", "bcell")
            b.setProperty("plain", True)
            b.setCheckable(True)
            b.setMinimumSize(64, 50)
            b.clicked.connect(lambda _c=False, x=k: self.kselect(x))
            grp.addButton(b)
            grid.addWidget(b, i // 3, i % 3)
            self.kcells[k] = b
        pv.addLayout(grid)
        pv.addSpacing(4)
        pv.addLayout(key_legend())          # 1.4.0 (Nov 27): one box per outline, not "grey box" text
        pv.addStretch(1)
        f.setFixedWidth(260)
        h.addWidget(f, 0)
        right = QWidget()
        self.k_slot = QVBoxLayout(right)
        self.k_slot.setContentsMargins(0, 0, 0, 0)
        self.k_slot.setSpacing(10)
        self.k_card, cv = panel()                        # a key set in ckb-next: what it does, where to change it
        self.k_card_name = label("", "head")
        cv.addWidget(self.k_card_name)
        self.k_card_text = label("", wrap=True)
        cv.addWidget(self.k_card_text)
        cv.addStretch(1)
        self.k_slot.addWidget(self.k_card)
        self.k_note = label("", wrap=True)
        self.k_note.setTextFormat(Qt.RichText)
        self.k_note.setObjectName("handnote")
        self.k_slot.addWidget(self.k_note)
        h.addWidget(right, 1)
        outer.addLayout(h)
        f, pv = panel("Done by hand in ckb-next")
        t = label("VerseBind can't change these itself; ckb-next keeps them in its own profiles. The steps are in "
                  "<b>Hardware setup by hand</b> (section <i>Corsair K100 RGB</i>) in your VerseBind documents "
                  "(the <i>User Documentation</i> folder), and in <b>Help \u203a Keyboard and ckb-next</b>."
                  "<ul style='margin:4px 0 0 -18px'>"
                  "<li>Making a G key send its spare F key (G2 \u2192 F16, G5 \u2192 F17), once, in both profiles</li>"
                  "<li>Macros typed by the keyboard itself (G1 mute, G6 activity switch, F10 in the game)</li>"
                  "<li>Key colours, the light bar, and turning the Windows key off in a game</li>"
                  "<li>Making a new ckb-next profile for a new game</li></ul>", "dim", wrap=True)
        t.setTextFormat(Qt.RichText)
        pv.addWidget(t)
        row = QHBoxLayout()
        b1 = QPushButton("Open Help \u203a Keyboard and ckb-next")
        b1.clicked.connect(lambda: self.win.go("Help", help_index("Keyboard and ckb-next")))
        row.addWidget(b1)
        b2 = QPushButton("Open User Documentation folder")
        b2.clicked.connect(open_docs_folder)
        row.addWidget(b2)
        row.addStretch(1)
        pv.addLayout(row)
        outer.addWidget(f)
        self.ksel = "kG3"
        return w

    def kselect(self, k):
        self.ksel = "k" + k if ("k" + k) in core.K100_CODE else k
        self.kcells[k].setChecked(True)
        self.fill_kbd()

    def k_prof_changed(self):
        if self.loading:
            return
        p = self.page()
        if p:
            p["k100"] = self.k_prof.currentData()
            self.save(p, "K100 profile %s" % p["k100"])

    def fill_kbd(self):
        p = self.page()
        if not p:
            return
        seen = self.k100_seen()
        self.k_prof.setCurrentIndex(max(0, self.k_prof.findData(p.get("k100"))))
        for k, cell in self.kcells.items():
            bid = "k" + k
            if k in self.KBD_CKB:
                who, what = "ckb", self.KBD_CKB[k][0]
            elif bid not in seen:
                who, what = "todo", "Not set up"
            else:
                b = (p.get("keys") or {}).get(bid) or {"do": "pass"}
                who = "vb"
                what = "Not chosen" if b.get("unset") else core.binding_text(b, short=True)
            cell.setText("%s\n%s" % (k, what.replace("&", "&&")))
            set_prop(cell, "blocked", "true" if who != "vb" or what in ("Normal", "Blocked", "Not chosen") else "false")
            set_prop(cell, "needs", "true" if who == "todo" else "false")
            set_prop(cell, "ckb", "true" if who == "ckb" else "false")
            set_prop(cell, "vbkey", "true" if who == "vb" else "false")
        k = self.ksel[1:] if self.ksel in core.K100_CODE else self.ksel
        self.kcells[k].setChecked(True)
        ckb = k in self.KBD_CKB
        self.k_card.setVisible(ckb)
        self.editor.setVisible(not ckb)
        if ckb:
            self.k_card_name.setText(k)
            self.k_card_text.setText("This key is %s. The keyboard types it by itself, so VerseBind can't change "
                                     "it per app." % self.KBD_CKB[k][1])
            self.k_note.setText("<b>&#9888; Changed in ckb-next, not here.</b> To change %s, or to let VerseBind "
                                "handle it per app instead (make it send a spare F key), see <b>Hardware setup by "
                                "hand \u203a Corsair K100 RGB</b> or <b>Help \u203a Keyboard and ckb-next</b>." % k)
            self.k_note.setVisible(True)
        elif self.ksel not in seen:
            self.k_note.setText("<b>&#9888; One step by hand first.</b> In ckb-next, set %s to send <b>%s</b> in "
                                "both profiles (Desktop and Star Citizen), then press %s once. After that VerseBind "
                                "knows it's set up, and you can choose what it does on each app page here. How: "
                                "<b>Hardware setup by hand \u203a Corsair K100 RGB</b>, or <b>Help \u203a Keyboard "
                                "and ckb-next</b>." % (k, core.btn_sends(self.ksel), k))
            self.k_note.setVisible(True)
            self.fill_editor()
        else:
            self.k_note.setVisible(False)
            self.fill_editor()

    # ---------- DPI and polling ----------
    def build_dpi(self):
        from PySide6.QtWidgets import QSpinBox, QRadioButton
        f, pv = panel("DPI stages (1 to 5, 100–20000)")
        self.stage_rows = []
        self.stage_grp = QButtonGroup(self)
        for i in range(5):
            row = QHBoxLayout()
            r = QRadioButton("Stage %d" % (i + 1))
            r.clicked.connect(lambda _c=False: self.dpi_changed())
            self.stage_grp.addButton(r, i)
            row.addWidget(r)
            sp = QSpinBox()
            sp.setRange(100, 20000)
            sp.setSingleStep(50)
            sp.setFixedWidth(84)                      # 1.2.1: the number only, "DPI" written after it
            sp.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            sp.editingFinished.connect(self.dpi_changed)
            row.addWidget(sp)
            row.addWidget(label("DPI"))
            row.addSpacing(10)
            x = QPushButton("Remove")
            x.setProperty("plain", True)
            x.clicked.connect(lambda _c=False, n=i: self.remove_stage(n))
            row.addWidget(x)
            row.addStretch(1)
            holder = QWidget()
            holder.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            pv.addWidget(holder)
            self.stage_rows.append((holder, r, sp, x))
        row = QHBoxLayout()
        self.add_stage = QPushButton("+ Add stage")
        self.add_stage.clicked.connect(self.more_stage)
        row.addWidget(self.add_stage)
        row.addSpacing(20)
        row.addWidget(label("Polling rate"))
        self.polling = QComboBox()
        for hz in core.POLLING_CHOICES:
            self.polling.addItem("%d Hz" % hz, hz)
        self.polling.activated.connect(lambda _i: self.dpi_changed())
        row.addWidget(self.polling)
        row.addStretch(1)
        pv.addLayout(row)
        pv.addWidget(label("The ticked stage is used when this app gets focus; the DPI buttons behind the wheel step "
                           "through the stages. DPI is sent to the mouse's live settings, so nothing is written to its "
                           "memory; the stage list and polling rate are written to the VerseBind profile only when "
                           "they differ from what is there.", "dim", wrap=True))
        return f

    def dpi_values(self):
        p = self.page()
        return p, list(p["dpi"]["stages"]), int(p["dpi"]["active"])

    def dpi_changed(self):
        if self.loading:
            return
        p = self.page()
        if not p:
            return
        n = len(p["dpi"]["stages"])
        stages = [self.stage_rows[i][2].value() for i in range(n)]
        act = max(0, self.stage_grp.checkedId()) + 1
        p["dpi"] = {"stages": stages, "active": min(act, n), "polling": self.polling.currentData()}
        self.save(p, "DPI %s (stage %d), %d Hz" % ("/".join(map(str, stages)), p["dpi"]["active"],
                                                  p["dpi"]["polling"]))

    def more_stage(self):
        p = self.page()
        if p and len(p["dpi"]["stages"]) < 5:
            p["dpi"]["stages"].append(min(20000, p["dpi"]["stages"][-1] * 2))
            self.save(p, "DPI stage added")

    def remove_stage(self, n):
        p = self.page()
        if p and len(p["dpi"]["stages"]) > 1:
            p["dpi"]["stages"].pop(n)
            p["dpi"]["active"] = min(p["dpi"]["active"], len(p["dpi"]["stages"]))
            self.save(p, "DPI stage %d removed" % (n + 1))

    # ---------- Lighting ----------
    def build_light(self):
        from PySide6.QtWidgets import QSlider as Slider
        f, pv = panel("Lighting zones")
        self.zone_w = {}
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(8)
        for i, (z, name) in enumerate(core.LIGHT_ZONES):
            g.addWidget(label(name), i, 0)
            eff = QComboBox()
            for k, n in core.LIGHT_EFFECTS:
                eff.addItem(n, k)
            eff.activated.connect(lambda _i: self.light_changed())
            g.addWidget(eff, i, 1)
            sw = QPushButton("")
            sw.setProperty("plain", True)
            sw.setFixedSize(34, 26)
            sw.setToolTip("Pick the colour")
            sw.clicked.connect(lambda _c=False, zone=z: self.pick_colour(zone))
            g.addWidget(sw, i, 2)
            g.addWidget(label("Brightness"), i, 3)
            sl = Slider(Qt.Horizontal)
            sl.setRange(0, 255)
            sl.setMinimumWidth(120)
            sl.sliderReleased.connect(self.light_changed)
            g.addWidget(sl, i, 4)
            self.zone_w[z] = (eff, sw, sl)
        g.setColumnStretch(4, 1)
        pv.addLayout(g)
        row = QHBoxLayout()
        b = QPushButton("Same as the logo for every zone")
        b.clicked.connect(self.same_all)
        row.addWidget(b)
        row.addStretch(1)
        pv.addLayout(row)
        pv.addWidget(label("Light by state (anti-AFK amber pulse, emergency-stop red pulse) is switched on or off in "
                           "Settings › Mouse (Naga).", "dim", wrap=True))
        return f

    def light_changed(self):
        if self.loading:
            return
        p = self.page()
        if not p:
            return
        for z, (eff, sw, sl) in self.zone_w.items():
            p["light"][z] = {"effect": eff.currentData(), "colour": sw.property("colour") or "#ffffff",
                             "bright": sl.value()}
        self.save(p, "lighting changed")

    def pick_colour(self, zone):
        from PySide6.QtWidgets import QColorDialog
        eff, sw, sl = self.zone_w[zone]
        c = QColorDialog.getColor(QColor(sw.property("colour") or "#ffffff"), self, "Colour of the %s" % zone)
        if c.isValid():
            sw.setProperty("colour", c.name())
            eff.setCurrentIndex(eff.findData("static"))
            self.light_changed()

    def same_all(self):
        p = self.page()
        if p:
            for z, _n in core.LIGHT_ZONES:
                p["light"][z] = dict(p["light"]["logo"])
            self.save(p, "every zone like the logo")

    # ---------- When it is used ----------
    def build_rules(self):
        f, pv = panel("When this page is used")
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(6)
        g.addWidget(label("Page name"), 0, 0)
        self.r_name = QLineEdit()
        self.r_name.setMaxLength(core.APP_NAME_MAX)
        self.r_name.editingFinished.connect(self.rules_changed)
        g.addWidget(self.r_name, 0, 1, 1, 2)
        g.addWidget(label("Window name (class)"), 1, 0)
        self.r_window = QLineEdit()
        self.r_window.editingFinished.connect(self.rules_changed)
        g.addWidget(self.r_window, 1, 1)
        self.r_pick = QPushButton("Pick a window…")
        self.r_pick.clicked.connect(self.pick)
        g.addWidget(self.r_pick, 1, 2)
        # 1.3.0: the K100 profile is set on the Keyboard (K100) part of the page
        g.setColumnStretch(1, 1)
        pv.addLayout(g)
        self.r_note = label("Not sure what to type? Help › Finding an app's window name.", "dim", wrap=True)
        pv.addWidget(self.r_note)
        self.r_afk = QCheckBox("Anti-AFK is allowed while this app runs")
        self.r_afk.clicked.connect(lambda _c=False: self.rules_changed())
        pv.addWidget(self.r_afk)
        n = label("also Click & Hold and sprint: this app counts as a game (anti-AFK only nudges while it is focused)",
                  "dim", wrap=True)
        n.setContentsMargins(30, 0, 0, 0)
        pv.addWidget(n)
        self.r_afk_sc = label("Star Citizen is the game, so anti-AFK is always allowed on this page.", "dim",
                              wrap=True)
        self.r_afk_sc.setContentsMargins(30, 0, 0, 0)
        pv.addWidget(self.r_afk_sc)
        return f

    def pick(self):
        d = PickWindow(self.win)
        if d.exec() == QDialog.Accepted and d.result_class:
            self.r_window.setText(d.result_class)
            self.rules_changed()

    def rules_changed(self):
        if self.loading:
            return
        p = self.page()
        if not p:
            return
        apps = apps_of(self.win.last)
        name = " ".join(self.r_name.text().split()) or p["name"]
        if any(q["id"] != p["id"] and q["name"].lower() == name.lower() for q in apps):
            QMessageBox.information(self, "VerseBind", "There is already a page called %s." % name)
            name = p["name"]
        window = self.r_window.text().strip().lower() if p["id"] != "desktop" else ""
        if window and any(q["id"] != p["id"] and q["window"] == window for q in apps):
            QMessageBox.information(self, "VerseBind", "Another page already uses the window %s." % window)
            window = p["window"]
        p.update(name=name, window=window, k100=p.get("k100"),
                 antiafk=bool(self.r_afk.isChecked()) if p["id"] != "desktop" else False)
        self.save(p, "window %s, K100 %s, anti-AFK %s" % (window or "-", p["k100"], "allowed" if p["antiafk"] else
                                                          "not allowed"))

    # ---------- page buttons ----------
    def delete(self):
        p = self.page()
        if not p or p["id"] == "desktop":
            return
        # 1.5.3: points to Backup and restore (Export was replaced by backups in 1.4)
        if QMessageBox.question(self, "VerseBind", "Delete the %s page? A backup (Settings \u203a General \u203a "
                                "Backup and restore) can bring it back." % p["name"]) != QMessageBox.Yes:
            return
        if self.win.set_apps([a for a in apps_of(self.win.last) if a["id"] != p["id"]]):
            log_line("App page deleted: %s" % p["name"])
            self.win.go("Apps")

    # ---------- showing it ----------
    def update_from(self, st):
        if not st:
            return
        p = self.page()
        if p is None:
            if self.page_id != "desktop":
                self.page_id = "desktop"
                p = self.page()
            if p is None:
                return
        live = (st.get("naga_live") or {}).get("last")
        if live and live.get("seq") != getattr(self, "last_seq", None):
            self.last_seq = live.get("seq")
            on_this = live.get("page") == p["name"]
            self.tester.setText("Last: <b>%s</b> sent %s → %s%s" % (
                html.escape(live["name"]), html.escape(live["sends"]), html.escape(live["result"]),
                "" if on_this else " <i>(on the %s page, the one in use)</i>" % html.escape(live.get("page") or "")))
            # 1.4.0 (Nov 27): never jump on the Desktop page (the click on a tile is itself a left-button
            # press there, so the editor ended on "Left"); elsewhere jump only for the keypad and the tilts
            if self.isVisible() and on_this and p["id"] != "desktop" and live.get("bid") in self.cells and \
                    live["bid"] not in core.POINTER_BTNS and live["bid"] != self.sel:
                self.select(live["bid"])
        key = json.dumps(p, sort_keys=True)
        if key == self.shown:
            return
        self.shown = key
        self.loading = True
        set_head_text(self.head, "Settings · %s" % p["name"])
        self.del_btn.setVisible(p["id"] != "desktop")
        if p["id"] == "desktop":
            self.where.setText("Used when no other app is focused.")
        elif p["window"]:
            self.where.setText("Used while %s has focus." % p["window"])
        else:
            self.where.setText("No window name yet, so this page is never used: set it under When it is used\u2026 (right).")
        for bid, cell in self.cells.items():
            b = p["bindings"].get(bid) or {"do": "pass"}
            short = "Not chosen" if b.get("unset") else core.binding_text(b, short=True)
            cell.setText("%s\n%s" % (core.BTN_SHORT[bid], short))
            cell.setToolTip("%s: %s" % (core.BTN_NAME[bid], core.binding_text(b)))
            set_prop(cell, "blocked", "true" if b.get("do") in ("off", "pass", "onmouse") else "false")
        self.cells[self.sel].setChecked(True)
        d = p["dpi"]
        n = len(d["stages"])
        for i, (holder, r, sp, x) in enumerate(self.stage_rows):
            holder.setVisible(i < n)
            if i < n:
                sp.setValue(d["stages"][i])
                r.setChecked(i + 1 == d["active"])
            x.setEnabled(n > 1)
        self.add_stage.setEnabled(n < 5)
        self.polling.setCurrentIndex(max(0, self.polling.findData(d["polling"])))
        for z, (eff, sw, sl) in self.zone_w.items():
            lt = p["light"][z]
            eff.setCurrentIndex(max(0, eff.findData(lt["effect"])))
            sw.setProperty("colour", lt["colour"])
            sw.setStyleSheet("background:%s;border:1px solid %s;border-radius:6px;" % (
                lt["colour"] if lt["effect"] == "static" else "qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ff5a5f,"
                "stop:0.3 #ffd27a,stop:0.6 #6fe39a,stop:1 #4d9bff)" if lt["effect"] == "spectrum" else "#111111",
                C("accent").name()))
            sl.setValue(lt["bright"])
        self.r_name.setText(p["name"])
        self.r_name.setEnabled(p["id"] != "desktop")
        self.r_window.setText(p["window"])
        self.r_window.setEnabled(p["id"] != "desktop")
        self.r_pick.setEnabled(p["id"] != "desktop")
        self.r_afk.setChecked(bool(p["antiafk"]) or p["id"] == "sc")
        # 1.5.0 (Nov 29): Star Citizen is the game, so it is always allowed there (ticked, greyed)
        self.r_afk.setEnabled(p["id"] not in ("desktop", "sc"))
        self.r_afk_sc.setVisible(p["id"] == "sc")
        self.loading = False
        self.fill_editor()
        self.fill_kbd()


# --------------------------------------------------------------------------
# Help page (R38)
# --------------------------------------------------------------------------

def keys_html(s):
    """The Keys and buttons topic, from the same key table as the Keys and buttons page (R53)."""
    rows = core.key_rows(s)
    kb = [r for r in rows if not r[0].startswith(("Naga", "Tilt", "Tab")) and " together" not in r[0]]
    mouse = [r for r in rows if r not in kb]

    def items(rs):
        return "\n".join("<li><b>%s</b>: in the game: %s · on the desktop: %s</li>" % tuple(
            html.escape(x) for x in r[:3]) for r in rs)
    return """
<h3>Keys and buttons</h3>
<p>NumLk, G3 and G4 light green when on and red when off, while the keyboard is in the Star Citizen profile.
G1, G2, G5 and G6 show what you wrote for them under Settings, Other G keys.</p>
<h4>Keyboard (%s)</h4>
<ul>
%s
</ul>
<h4>Mouse (%s)</h4>
<ul>
%s
</ul>
<p>Every Naga button is set on the app pages (Settings &rsaquo; Apps): the Star Citizen page is used in the game,
the Desktop page everywhere else. The pointer's movement never goes through VerseBind's rules. If VerseBind stops
for any reason, the keypad and tilt go straight back to sending the mouse's own keys (F13&ndash;F24 and the two
tilt keys of VerseBind's layout).</p>
""" % (html.escape(core.KEYBOARD["name"]), items(kb), html.escape(core.MOUSE["name"]), items(mouse))


def help_index(name):
    """The Help topic's number by its name (1.3.0)."""
    return next((i for i, (t, _h) in enumerate(help_topics(core.DEFAULT_SETTINGS)) if t == name), 0)


def docs_folder():
    """1.3.0: this version's user documents (~/VerseBind/Version x.y.z/User Documentation, or the main folder
    chosen when installing)."""
    base = os.path.join(os.path.expanduser("~"), "VerseBind")
    try:
        with open(os.path.join(HERE, "install-record.json")) as f:
            base = json.load(f).get("docs_folder") or base
    except (OSError, ValueError, AttributeError):
        pass
    folder = os.path.join(base, "Version " + core.version_lines()[1], "User Documentation")
    return folder if os.path.isdir(folder) else base


def open_docs_folder():
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtCore import QUrl
    QDesktopServices.openUrl(QUrl.fromLocalFile(docs_folder()))


TROUBLE_OPEN = set()             # 1.4.0: which answers are open in Help > If something goes wrong


def trouble_html(colour):
    """1.4.0 (Nov 27): larger headings with space between them; a click opens or closes the answer."""
    items = [
        ("Keyboard stuck in the Star Citizen profile", """(blue outside the game): press Ctrl+Shift+Esc. That always
puts it back in the Desktop profile. Then start VerseBind again from the KDE menu."""),
        ("Mouse not responding", "press Ctrl+Shift+Esc, then unplug the Naga and plug it back in."),
        ("Keypad types nothing, or tilt or keypad wrong", """check that the Naga's profile light is %s (the
VerseBind profile). VerseBind puts it back by itself while "Keep the mouse on the VerseBind profile" is on; the
Status page's Mouse panel shows the profile. If the keys are wrong, run the check on Settings &rsaquo; Mouse (Naga)
(<b>Check the VerseBind profile now</b>), or <code>versebind mouse check</code>. VerseBind can only put its layout
on the mouse while <b>Allow writing to the mouse's memory</b> is ticked there (off by default; tested on the Naga
Left-Handed Edition only). Ctrl+Shift+Esc always gives the keypad back to the mouse.""" % colour),
        ("Synapse shows a place as \u201cSelect a profile\u201d", """(Windows): Synapse lost track of that place.
Pick the right profile in its dropdown in Synapse's On-Board Memory panel. VerseBind never writes profile names,
which is what Synapse goes by."""),
        ("VerseBind won't start, or broke after a Bazzite upgrade", """VerseBind checks itself at every login and
shows a notification if something is wrong; click it for the fix. Or, in a terminal, run
<code>versebind check --fix</code>: it explains each problem step by step and offers the safe fixes. The
"VerseBind rebuild guide" in your VerseBind documents covers setting everything up again from scratch."""),
    ]
    out = ["<h3>If something goes wrong</h3><p>Click a problem to see what to do; click it again to close it.</p>"]
    for i, (head, body) in enumerate(items):
        is_open = i in TROUBLE_OPEN
        out.append("<p style='margin-top:18px;margin-bottom:4px'><a href='fold:%d' style='text-decoration:none'>"
                   "<span style='font-size:17px;font-weight:700;color:%s'>%s</span>&nbsp;&nbsp;<span style='font-size:17px;"
                   "font-weight:700;color:%s'>%s</span></a></p>" % (
                       i, THEME["t"]["c"].get("accent", "#ff9a3c"), "\u25be" if is_open else "\u25b8",
                       C("text").name(), head))
        if is_open:
            out.append("<p style='margin-left:26px;margin-top:2px'>%s</p>" % body)
    return "\n".join(out)


def help_topics(s):
    sa, ev, mv = core.fmt_secs(s["afk_start_after_s"]), core.fmt_secs(s["afk_every_s"]), s["afk_move"]
    sprint = " + ".join(core.key_choice_name(k) for k in core.hold_keys(s)[0])
    click = core.key_choice_name(core.hold_keys(s)[1])
    front = "on" if s["bring_game_front"] else "off"
    sc_page, desk = core.game_page(s), core.desktop_page(s)
    up, down = core.scroll_thumbs(sc_page)
    up, down = up or "-", down or "-"
    speed = next((b.get("rate") for b in sc_page["bindings"].values() if b.get("do") == "repeat"), 9)
    tilt = core.binding_text(desk["bindings"]["tl"])
    colour = core.MOUSE["profile_colours"][core.MOUSE["vb_profile"]]
    pages = ", ".join(html.escape(p["name"]) for p in (s.get("apps") or [desk, sc_page]))
    return [
        ("Emergency stop", """
<h3>Emergency stop</h3>
<p><b>Ctrl+Shift+Esc</b> stops VerseBind at once: it lets go of everything it is holding, puts the keyboard
back in the Desktop profile and gives the Naga's keypad and tilt back to the mouse. With <b>Light by state</b> on
(Settings &rsaquo; Mouse (Naga)), the Naga's lights pulse red until VerseBind starts again. KDE runs it, so it works even
if VerseBind's window is frozen and even while the game is in front. The <b>Emergency stop</b> button at the top
of this page does the same.</p>
<p>A watchdog also looks after the engine: if it stops responding for about 5 seconds, it is closed and started
again (at most twice a minute; after that it stays off and says so).</p>
<p>VerseBind doesn't restart after an emergency stop. Start it again from the KDE menu.</p>
<p>In the Hangar theme the window stays for about 2 seconds while its hazard stripe flashes red (everything has
already stopped by then); in every other theme it closes at once.</p>"""),
        ("Keys and buttons", keys_html(s)),
        ("How anti-AFK works", """
<h3>How anti-AFK works</h3>
<p>Turn it on with <b>G4</b> in the game or the <b>Turn on</b> button on the Status page. Once on, it stays on.</p>
<p>When you haven't touched the mouse or keyboard for <b>%(sa)s</b> while Star Citizen is focused, it moves the
mouse in a small circle <b>%(mv)s units</b> across, ending where it started, then again every <b>%(ev)s</b> while you
stay away. Any real input from you (the Naga's keypad and tilt included) starts the countdown again and anti-AFK
stays on; touching anything during a nudge stops it at once.</p>
<p>Alt+Tab out and it waits (it never moves the mouse on the desktop). Quitting the game turns it off. While it is
on, the PC won't lock the screen or sleep, even if the game isn't running yet.</p>
<p>The defaults are 15 s to start, a nudge every 30 s and a nudge amount of 20 units, and you can change all three
under Settings.</p>""" % {"sa": sa, "ev": ev, "mv": mv}),
        ("Key lights", """
<h3>Key lights</h3>
<p>In the Star Citizen profile NumLk, G3 and G4 are <b>green when on</b> and <b>red when off</b>. VerseBind sends
them again every time the keyboard switches into the Star Citizen profile.</p>
<p><b>Switching out</b> (Alt+Tab or G6): the keyboard goes to the Desktop profile's normal lighting (white, G1 red;
NumLk, G3 and G4 unlit). Click &amp; Hold and sprint turn off; anti-AFK stays on and waits.</p>
<p><b>Switching back</b>: the Star Citizen lighting returns; NumLk and G3 red; G4 green if anti-AFK is still on.
After a G6 switch, the keyboard follows once you click into the game, unless "Bring Star Citizen to the front when
I switch to its activity" is on in Settings (now %(front)s).</p>
<p><b>Quitting the game</b>: the keyboard stays in the Desktop profile, anti-AFK turns off, and the next game
starts with all three red.</p>""" % {"front": front}),
        ("Keyboard and ckb-next", """
<h3>Keyboard and ckb-next</h3>
<p>Each app page has a <b>Keyboard (K100)</b> part (Settings &rsaquo; Apps &rsaquo; an app &rsaquo; Keyboard
(K100)). It sets which ckb-next profile the K100 uses for that app, and what NumLk, G2, G3, G4 and G5 do in it.</p>
<p><b>How it works.</b> In ckb-next, each of those keys sends a spare key nothing else uses (G3 F13, G4 F14,
NumLk F15, G2 F16, G5 F17). VerseBind watches for it and does what the focused app's page says: the same choices as
the mouse buttons (see <b>What a key or button can do</b>). VerseBind only listens to the
K100, so the app also gets the spare key; games don't use F13 to F17, so that does no harm.</p>
<p><b>Done by hand in ckb-next</b> (VerseBind can't change these; the steps are in <i>Hardware setup by hand</i>,
section <i>Corsair K100 RGB</i>, in the <i>User Documentation</i> folder of your VerseBind documents):</p>
<ul>
<li><b>G2 and G5</b> aren't set up yet. Once, in both ckb-next profiles (Desktop and Star Citizen), set G2 to send
F16 and G5 to send F17, then press each once. After that VerseBind knows they're set up and you can give them a job on
any app page.</li>
<li><b>G1, G6 and F10</b> are macros the keyboard types by itself (G1 mute, G6 activity switch, F10 Call for
Landing in the game). To change one, change it in ckb-next; to let VerseBind handle it per app instead, make it send a
spare key there first.</li>
<li>Key colours, the light bar, and turning the Windows key off in the game.</li>
<li>A new ckb-next profile for a new game (then pick it on that game's page).</li>
</ul>
<p>The NumLk, G3 and G4 lights stay VerseBind's: green when Click &amp; Hold, sprint or anti-AFK is on, red when
off, in the Star Citizen profile.</p>"""),
        ("Changing settings", """
<h3>Changing settings</h3>
<p>Right now: anti-AFK starts after <b>%(sa)s</b>, nudges every <b>%(ev)s</b>, nudge amount <b>%(mv)s units</b>.
Sprint holds <b>%(sprint)s</b>; Click &amp; Hold holds <b>%(click)s</b>. Naga scroll buttons in the game:
up <b>%(up)s</b>, down <b>%(down)s</b>, at <b>%(speed)s</b> clicks a second. Tilt left on the desktop:
<b>%(tilt)s</b>. Bring the game to the front after an activity switch: <b>%(front)s</b>. Theme:
<b>%(theme)s</b>. App pages: <b>%(pages)s</b>.</p>
<p>Settings opens in the left column: <b>General</b> (timing and options), <b>Keyboard (K100)</b>, <b>Mouse
(Naga)</b>, <b>Apps</b> (one page per app, with its Naga bindings, DPI and lighting) and <b>Themes</b>. Changes
are saved automatically. The keys ckb-next sends (F10, G1, G2, G5, G6) are changed in ckb-next, not in VerseBind;
Settings only says what G1, G2, G5 and G6 do.</p>""" % {
            "sa": sa, "ev": ev, "mv": mv, "sprint": sprint, "click": click, "front": front, "up": up, "down": down,
            "speed": speed, "tilt": html.escape(tilt), "theme": html.escape(s.get("theme", "")), "pages": pages}),
        # Nov 22: a reminder of what the X does and what Quit VerseBind does
        ("Closing and quitting", """
<h3>Closing and quitting</h3>
<p>VerseBind has two parts: the <b>engine</b>, which does all the work in the background (the binds, the key
lights, the Naga keypad, anti-AFK), and this <b>window</b>, which only shows what the engine is doing and lets
you change settings.</p>
<p><b>The X</b> in the top right corner closes the window only. The engine keeps running, so everything keeps
working: your binds, the key lights, the Naga keypad, and anti-AFK if it is on. If anti-AFK is on, VerseBind asks
first whether to keep it running or quit. Open the window again from the KDE menu (or run
<code>versebind window</code>); it opens where you left it. Closing the window from the taskbar, with Alt+F4 or
by logging out does the same as the X, without asking.</p>
<p><b>Quit VerseBind</b> (the button at the bottom of the menu, or at the right of the tab bar in the Gaming and
Hangar themes) stops both the engine and the window. Anti-AFK, Click &amp; Hold and sprint stop, the keyboard goes
back to its Desktop profile, and the Naga keypad sends its own keys again (F13&ndash;F24). Start VerseBind again from the KDE menu
(or run <code>versebind start</code>). If you have \"Start VerseBind when I log in\" on, it also starts by itself at
the next login.</p>
<p><b>Ctrl+Shift+Esc</b> (the emergency stop) also stops everything, at once and without asking, even if the
window is frozen.</p>
<p>In the Black Hole theme, Quit VerseBind (here or in the tray icon's menu) pulls the window into the black hole
as it closes; the X has no effect, and opening the window from the tray brings it back out of the hole. See
<b>Themes and their effects</b>.</p>"""),
        ("Themes and their effects", themes_help_html()),
        ("Mouse and its profile", """
<h3>Mouse and its profile</h3>
<p>Under Bazzite the Naga always stays on its <b><span style="color:#ff5a5f">VerseBind</span></b> profile (the
%(colour)s light). VerseBind writes its own button layout onto that profile once (the thumb buttons send F13 to
F24, the tilts two keys no keyboard of yours has), then turns each button into what the focused app's page says.
DPI and lighting are sent to the mouse's live settings when an app gets focus, so nothing is written to its
memory.</p>
<p><b>Writing to the mouse's memory is off until you allow it</b> (Settings &rsaquo; Mouse (Naga) &rsaquo; Writing to
the mouse's memory). The commands were worked out on one Razer Naga Left-Handed Edition (USB 1532:008D) and could
damage a profile slot on another model, so turning it on asks you to confirm a warning, and a mouse with another USB
ID is refused unless a second setting allows it. Use at your own risk. With writing off, VerseBind still reads the
mouse and sends DPI and lighting live, but stores nothing: the layout, the stored DPI stages and polling rate, and the
Danger zone buttons wait until writing is allowed.</p>
<p>At every start VerseBind runs a <b>mouse profile integrity check</b>: if another program (Synapse on Windows, say) changed the VerseBind
profile, VerseBind puts its layout back (it saves a backup of the mouse first; with writing off it only reports
the difference). Only the VerseBind profile is checked; the other profiles are never touched. If the mouse is on
another profile (after another program changed it, or after the button underneath was pressed), VerseBind switches it back and says so on the Status page for 5
seconds.</p>
<p>The profiles stored on the mouse and the mouse self-test are on the Test screen, <b>Mouse (Naga)</b> tab. The
settings are under Settings &rsaquo; Mouse (Naga).</p>""" % {"colour": colour}),
        ("App pages", """
<h3>App pages</h3>
<p>Each app has its own page under <b>Settings &rsaquo; Apps</b>: bindings for every Naga button, DPI stages and
polling, and lighting. The <b>Desktop</b> page is used whenever no other app has focus. Pages now: %(pages)s.</p>
<p><b>Add an app</b> asks for a name, the app's window name, and which page to copy settings from, or
<b>None</b> to start clean. Bindings change instantly; DPI and lighting follow the app when it gets focus.</p>
<p>On a page, click a button in the picture, then choose what it does (all the choices are in <b>What a key or button
can do</b>). The <b>live button tester</b> under it shows what the last press did; on the other pages, pressing a
keypad button or tilt also selects it (not on the Desktop page, where you use the mouse to click). Changes are
saved at once, and a backup follows a minute later.</p>
<p>Tick <b>Anti-AFK is allowed while this app runs</b> (the When it is used… button) for another game: anti-AFK,
Click &amp; Hold and sprint then work there too.</p>""" % {"pages": pages}),
        ("Finding an app's window name", """
<h3>Finding an app's window name</h3>
<p>Each app page is used while a window with its <b>window name</b> (KDE calls it the <i>window class</i>) has
focus. Star Citizen's is <code>starcitizen.exe</code>. Three ways to find another app's name, easiest first:</p>
<p><b>1. Let VerseBind pick it up</b></p>
<ol><li>Start the app and leave its window open.</li>
<li>In VerseBind: Settings &rsaquo; Apps &rsaquo; Add an app (or an app page's <b>When it is used</b> tab), click
<b>Pick&hellip;</b></li>
<li>Within 5 seconds, click once inside the app's window. VerseBind fills in its window name.</li></ol>
<p><b>2. Ask KDE</b></p>
<ol><li>Click the app's window so it has focus, then press <b>Alt+F3</b> (or right-click its title bar).</li>
<li>Choose <b>More Actions &rsaquo; Configure Special Window Settings&hellip;</b></li>
<li>The field <b>Window class (application)</b> holds the name. Copy it, then close the dialog with <b>Cancel</b>
so nothing changes.</li></ol>
<p><b>3. Watch the Activity log</b></p>
<p>Turn on <b>Settings &rsaquo; General &rsaquo; Log the focused window's name</b>. Every Alt+Tab then adds a line
such as <code>Focus: elitedangerous64.exe</code>.</p>
<p><b>Tips:</b> Windows games under Wine or Proton usually show the game's <b>.exe</b> name in lower case.
Launchers are separate windows (Star Citizen's is <code>rsi launcher.exe</code>): use the game's own window.
Upper or lower case doesn't matter.</p>"""),
        ("Backups", """
<h3>Backups</h3>
<p>All backups are on <b>Settings &rsaquo; General</b>, panel <b>Backup and restore</b>. A backup is
one file with everything: every app page (its keyboard and mouse parts), VerseBind's own settings, ckb-next's
profiles, and a copy of the newest backup of the Naga's own memory.</p>
<p><b>Automatic backups</b> are made a minute after any change to VerseBind's settings or app pages (a burst of changes
makes one backup), when ckb-next's profiles change, and when a new VerseBind version starts for the first time. A short
message in the window says so. The newest 10 are kept. <b>Make a full backup now</b> makes one any time; those are
never deleted. They all go in <code>~/VerseBind/Backups</code>, which Pika Backup copies too.</p>
<p><b>Restore&hellip;</b> opens the newest backup (or choose another) and asks what to bring back: everything, the
keyboard (ckb-next's profiles and the keyboard part of every page), the mouse (the mouse part of every page), single
app pages, or VerseBind's own settings. It lists what will change before anything happens. VerseBind first backs up
how things are now, so <b>Undo the last restore</b> can put it back. Restoring ckb-next's profiles closes ckb-next for
a moment and starts it again.</p>
<p>Before VerseBind writes anything to the mouse's own memory it also saves a backup of the whole mouse in
<code>~/.local/share/versebind/naga-backups</code> (or run <code>versebind mouse backup</code>).</p>"""),
        ("What a key or button can do", """
<h3>What a key or button can do</h3>
<p>On each app page, every Naga button and every K100 special key that VerseBind handles (NumLk, G2, G3, G4, G5)
can:</p>
<ul>
<li style="margin-bottom:12px"><b>Press a key or key combination</b>, for as long as you hold it.</li>
<li style="margin-bottom:12px"><b>Hold a key or combination down until pressed again</b>, for example auto-run holding W. Like Sprint, it also
lets go when you tap one of those keys yourself, and when the app loses focus.</li>
<li style="margin-bottom:12px"><b>Repeat a key or combination while held</b>, at a speed you choose (per second).</li>
<li style="margin-bottom:12px"><b>Type a sequence of keys, with pauses</b>: up to 12 steps, each a key or combination, then a wait in seconds.
Pressing again while it's still typing is ignored.</li>
<li style="margin-bottom:12px"><b>Click a mouse button</b>, <b>repeat a mouse button or the wheel while held</b>, <b>hold a mouse button while
held</b>, or <b>toggle a hold</b> (press once to hold, again to let go).</li>
<li style="margin-bottom:12px"><b>One thing on a quick tap, another when held</b> (you choose how long counts as held, 0.2 to 1.5 seconds): each
can press a key, hold a key until pressed again, click, send a media key or run a VerseBind action. The tap's job
happens when you let go.</li>
<li style="margin-bottom:12px"><b>Change DPI</b> (Naga buttons), send a <b>media key</b>, or run a <b>VerseBind action</b>: Copy, Paste,
anti-AFK, Click &amp; Hold, Sprint (you choose the keys it holds on that page) or Emergency stop.</li>
<li style="margin-bottom:12px"><b>Do nothing</b> (blocked), or <b>pass through unchanged</b>.</li>
</ul>
<p><b>Another K100 key.</b> VerseBind can only act on a K100 key that ckb-next makes send a spare key. G2 (F16) and
G5 (F17) are ready for that; see <b>Keyboard and ckb-next</b>. More keys can be made available the same way: the customizing guide on the project page
(https://github.com/Used2BCoder/VerseBind) shows how.</p>"""),
        ("If something goes wrong", trouble_html(colour)),
        ("Terminal commands", terminal_html()),
        ("Log file", """
<h3>Log file</h3>
<p>VerseBind writes what it did, and any errors, to:</p>
<p><code>%s</code></p>
<h4>What goes in it</h4>
<p>Starts and stops, which app page is in use and when the keyboard profile switches, the mouse checks and repairs,
anti-AFK turning on and off, settings and app pages changed, backups made, and every warning or error. Your
ordinary typing is never written there: not the keys shown on the Test screen, nor the Naga keypad's number
keys.</p>
<h4>How big it gets</h4>
<p>When the log reaches 1 MB (about 10,000 lines) VerseBind renames it
<code>versebind.log.1</code> and starts a fresh one. It keeps the 3 newest old logs (<code>.1</code> is the newest,
<code>.3</code> the oldest); when a fourth would be made, the oldest is deleted. So the logs never take more than
about 4 MB, and the oldest lines are the ones that go.</p>
<h4>Other records</h4>
<p>The setup check keeps its newest report in <code>check-report.txt</code> and the 20 before it in
<code>check-reports/</code>, in the same folder; older ones are deleted. VerseBind's services also write a few lines
to the system journal (<code>journalctl --user -u versebind-engine</code>), which Bazzite trims by itself.</p>
<h4>Asking for help</h4>
<p>If something goes wrong, run <code>versebind log 200</code> in a terminal (the last 200 lines; change the number
for more) and copy what it shows, or send the file itself.</p>""" % LOG_FILE),
        ("About VerseBind", """
<h3>About VerseBind</h3>
<p><i>The Linux tools my keyboard and mouse makers never bothered to write.</i></p>
<p>VerseBind gives the Corsair keyboard and the Razer mouse the key-bound functions requested for the Star Citizen
game, and adds an Anti-AFK functionality to prevent inactivity disconnects when away from the game.</p>
<table cellspacing="0" cellpadding="0" style="margin-top:39px;margin-bottom:12px">
<tr><td style="padding-right:18px">Version:</td><td>%s</td></tr>
<tr><td style="padding-right:18px">Build:</td><td>%s</td></tr>
<tr><td style="padding-right:18px">Date:</td><td>%s</td></tr>
</table>
<h4>What makes it work</h4>
<ul>
<li style="margin-bottom:10px"><b>Hardware:</b> Corsair K100 RGB keyboard; Razer Naga Left-Handed Edition mouse.</li>
<li style="margin-bottom:10px"><b>Software:</b> Bazzite; ckb-next.</li>
<li style="margin-bottom:10px"><b>Bazzite and Linux tools:</b> KDE Plasma (Wayland); KWin (focus script); Linux input system (evdev and
uinput); D-Bus; systemd user service; Python with Qt (PySide6).</li>
<li style="margin-bottom:10px"><b>Fonts in the themes:</b> Exo 2, Josefin Sans, Nunito Sans, Chakra Petch, Inter, Oxanium, Michroma, Saira Condensed,
Saira Stencil One, Big Shoulders Display, Sora, Unbounded, IBM Plex Mono, JetBrains Mono, Share Tech Mono and Space Mono (SIL Open Font License); Syncopate (Apache License 2.0).</li>
<li style="margin-bottom:10px"><b>Also involved:</b> Star Citizen on Linux (Star Citizen LUG setup, Wine); Claude (helped
design, test and build VerseBind).</li>
</ul>
<h4>Author and licence</h4>
<p>By Used2BCoder. Free software under the MIT licence: Copyright (c) 2026 Used2BCoder. Provided as-is, without
warranty of any kind. It was built and tested on one PC (Bazzite, KDE Plasma on Wayland, a Corsair K100 RGB and a
Razer Naga Left-Handed Edition); adapting it to other hardware is up to you.</p>
<p>Project page, source and the customizing guide: <a href="https://github.com/Used2BCoder/VerseBind">https://github.com/Used2BCoder/VerseBind</a></p>""" % core.version_lines()),
    ]



# Help > Terminal commands: each command has a copy mark; one click puts it on the clipboard (Nov 20)
TERMINAL_COMMANDS = core.TERMINAL_COMMANDS      # 1.1.0: shared with the Terminal commands document
COPY_URL = "vb-copy"


def terminal_html():
    from urllib.parse import quote
    out = ["""
<h3>Terminal commands</h3>
<p>Type these in a terminal (Konsole), or click the copy mark next to a command and paste it with Ctrl+Shift+V.
If <code>versebind</code> isn't found, use <code>~/.local/bin/versebind</code> instead.</p>"""]
    for head, rows in TERMINAL_COMMANDS:
        # the section headings in the same colour as the descriptions, so they stand apart from the
        # commands (Nov 20, all themes)
        out.append("<h4 style=\"color:%s\">%s</h4>\n<table cellspacing=\"0\" cellpadding=\"4\">"
                   % (C("help_text").name(), head))
        for cmd, desc in rows:
            # 1.2.1 (Nov 26): a command inside a description keeps its colour but loses the
            # highlight box, which looked like a glitch in the middle of a sentence (all themes)
            desc = desc.replace("<code>", '<code style="background-color:transparent">')
            out.append('<tr><td width="22"><a href="copy:%s"><img src="%s" width="16" height="16"></a></td>'
                       '<td><code>%s</code></td><td>%s</td></tr>' % (quote(cmd), COPY_URL + "-" + THEME["t"]["name"].replace(" ", ""), html.escape(cmd), desc))
        out.append("</table>")
    return "\n".join(out)


def copy_icon(colour, size=32):
    """Two overlapping rounded squares, in the theme's accent colour."""
    from PySide6.QtGui import QImage
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    w = size * 0.09
    p.setPen(QPen(colour, w))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(size * 0.30, size * 0.08, size * 0.58, size * 0.58), size * 0.1, size * 0.1)
    p.setBrush(QColor(0, 0, 0, 0))
    p.drawRoundedRect(QRectF(size * 0.10, size * 0.32, size * 0.58, size * 0.58), size * 0.1, size * 0.1)
    p.end()
    return img


class HelpBrowser(QTextBrowser):
    """Help text. Hovering a copy mark shows the usual tooltip saying what it copies (Nov 20)."""

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.tip_for = None

    def mouseMoveEvent(self, ev):
        from urllib.parse import unquote
        from PySide6.QtWidgets import QToolTip
        href = self.anchorAt(ev.position().toPoint())
        if href.startswith("copy:"):
            if href != self.tip_for:
                self.tip_for = href
                QToolTip.showText(ev.globalPosition().toPoint(),
                                  "Copy to the clipboard:\n%s" % unquote(href[5:]), self.viewport())
        elif self.tip_for:
            self.tip_for = None
            QToolTip.hideText()
        super().mouseMoveEvent(ev)

    def loadResource(self, kind, url):
        if url.toString().startswith(COPY_URL):        # one name per theme, so a theme change redraws it
            return copy_icon(C("accent"))
        return super().loadResource(kind, url)


class HelpPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        head = QHBoxLayout()
        head.addWidget(label("Help", "pagehead"), 1)
        stop = QPushButton("Emergency stop")
        stop.setObjectName("estop")
        stop.setToolTip("Same as Ctrl+Shift+Esc: stops VerseBind and lets go of everything. No question asked.")
        stop.clicked.connect(emergency_stop)
        head.addWidget(stop)
        v.addLayout(head)
        # 1.2.0 (Nov 25): the topics are in the left column now; the text uses the full width
        body = QHBoxLayout()
        body.setSpacing(12)
        f, pv = panel()
        self.text = HelpBrowser()
        self.text.setOpenExternalLinks(False)
        self.text.setOpenLinks(False)
        self.text.anchorClicked.connect(self.on_link)
        pv.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.to_keys = QPushButton("Open the full table")
        self.to_keys.clicked.connect(lambda: self.win.go("Keys and buttons"))
        self.to_settings = QPushButton("Go to Settings")
        self.to_settings.clicked.connect(self.go_settings)
        row.addWidget(self.to_keys)
        row.addWidget(self.to_settings)
        row.addStretch(1)
        pv.addLayout(row)
        body.addWidget(f, 1)
        v.addLayout(body, 1)
        self.settings = core.DEFAULT_SETTINGS
        self.current = 0
        self.show_topic(0)

    def go_settings(self):
        name = help_topics(self.settings)[self.current][0]
        self.win.go({"App pages": "Apps", "Backups": "Apps", "What a key or button can do": "Apps",
                     "Mouse and its profile": "Mouse (Naga)"}.get(name, "General"))

    def on_link(self, url):
        from urllib.parse import unquote
        u = url.toString()
        if u.startswith("fold:"):
            i = int(u[5:])
            TROUBLE_OPEN.symmetric_difference_update({i})
            pos = self.text.verticalScrollBar().value()
            self.show_topic(self.current)
            self.text.verticalScrollBar().setValue(pos)
            return
        if u.startswith("copy:"):
            cmd = unquote(u[5:])
            QApplication.clipboard().setText(cmd)
            self.win.toasts.show_text("Copied: %s" % cmd)

    def apply_theme(self, t):
        self.text.document().setDefaultStyleSheet(t["help_css"])
        self.show_topic(self.current)

    def show_topic(self, n):
        topics = help_topics(self.settings)
        n = max(0, min(len(topics) - 1, int(n)))
        if n != self.current:
            TROUBLE_OPEN.clear()            # 1.5.0 (Nov 29): leaving the topic folds its answers back up
        self.current = n
        name, html_text = topics[n]
        self.text.document().setDefaultStyleSheet(THEME["t"]["help_css"])
        self.text.setHtml(html_text)
        self.to_keys.setVisible(name == "Keys and buttons")
        self.to_settings.setVisible(name in ("How anti-AFK works", "Changing settings", "App pages",
                                             "Backups", "What a key or button can do", "Mouse and its profile"))
        if hasattr(self.win, "update_nav"):
            self.win.update_nav()

    def update_from(self, st):
        if st and st["settings"] != {k: self.settings.get(k) for k in st["settings"]}:
            self.settings = dict(core.DEFAULT_SETTINGS, **st["settings"])
            self.show_topic(self.current)


# --------------------------------------------------------------------------
# Toasts (pop-ups bottom-right inside the window)
# --------------------------------------------------------------------------

class Toasts(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.lay.addStretch(1)

    def show_text(self, text):
        f = QFrame()
        f.setObjectName("toast")
        h = QHBoxLayout(f)
        h.setContentsMargins(12, 8, 12, 8)
        t = QLabel(text)
        t.setObjectName("toasttext")
        t.setWordWrap(True)
        h.addWidget(t)
        self.lay.addWidget(f, 0, Qt.AlignRight)      # 1.4.0: in the window first, so its style (font) applies
        # as wide as the text (Nov 20); a long one stops at 320 px and wraps, never cut off
        f.ensurePolished()
        t.ensurePolished()
        inner = min(320 - 24, t.fontMetrics().horizontalAdvance(text) + 6)
        f.setFixedWidth(inner + 24)
        t.setFixedWidth(inner)
        # 1.4.0: measured with the label's own font, so a two-line toast is never cut to one line
        t.setFixedHeight(t.fontMetrics().boundingRect(0, 0, inner, 2000, Qt.TextWordWrap, text).height() + 2)
        f.setFixedHeight(max(36, t.height() + 16))
        while self.lay.count() > 4:
            w = self.lay.itemAt(1).widget()
            self.lay.removeWidget(w)
            w.deleteLater()
        QTimer.singleShot(6000, f.deleteLater)
        self.place()
        self.raise_()

    def place(self):
        p = self.parentWidget()
        w, h = 340, 420
        self.setGeometry(p.width() - w - 14, p.height() - h - 14, w, h)


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class ActivityPage(QWidget):
    """Recent activity: what the engine did lately, newest first (moved off the Status page, Nov 18)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.addWidget(label("Activity log", "pagehead"))
        v.addWidget(label("What VerseBind did lately, newest first: profile switches, toggles, nudges, start-up. "
                          "The full log is %s (or run: versebind log 200)." % LOG_FILE, "dim", wrap=True, sel=True))
        f, pv = panel()
        self.recent = QPlainTextEdit()
        self.recent.setReadOnly(True)
        pv.addWidget(self.recent)
        v.addWidget(f, 1)
        self.last_recent = None

    def update_from(self, st):
        recent = (st or {}).get("recent", [])
        if st and recent != self.last_recent:
            self.last_recent = recent
            self.recent.setPlainText("\n".join(reversed(recent)))


SESSION = {"ending": False}


PAGES = ["Status", "Settings", "Keys and buttons", "Test screen", "Help", "Activity log"]
# 1.2.0 (Nov 25): Settings and Help open and close in the left column, one at a time
SETTINGS_SUBS = ["General", "Keyboard (K100)", "Mouse (Naga)", "Apps", "Themes"]
GROUPS = {"Settings": SETTINGS_SUBS + ["App"], "Help": ["Help"]}
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".config", "versebind", "settings.json")
EDGE = 5                     # px around the window that resize it


def saved_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def saved_size():
    """The size the user last left the window at (saved by the engine), or None."""
    try:
        sz = saved_settings().get("window_size") or {}
        w, h = int(sz["w"]), int(sz["h"])
        if 600 <= w <= 6000 and 360 <= h <= 4000:
            return w, h
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def make_palette(t):
    pal = QPalette()
    p = t["palette"]
    for role, key in ((QPalette.Window, "window"), (QPalette.WindowText, "text"), (QPalette.Base, "base"),
                      (QPalette.AlternateBase, "base"), (QPalette.Text, "text"), (QPalette.Button, "button"),
                      (QPalette.ButtonText, "text"), (QPalette.ToolTipBase, "base"), (QPalette.ToolTipText, "text"),
                      (QPalette.Highlight, "highlight"), (QPalette.HighlightedText, "hightext"),
                      (QPalette.PlaceholderText, "muted")):
        pal.setColor(role, QColor(p[key]))
    return pal


THEME_EFFECTS = [
    ("KDE native", "follows KDE's own colour scheme (light or dark) and accent colour, within about a second of "
                   "a change in System Settings"),
    ("Gaming", "the window's edge glows in your K100's colour along the top and your Naga's along the bottom; "
               "it follows each profile switch and your lighting settings"),
    ("Sci-fi cockpit", "boots up every time the window appears and when you pick the theme; a device that drops out flashes SIGNAL LOST "
                       "round its panel (amber NO SIGNAL FROM ckb-next when only ckb-next has stopped)"),
    ("Hangar", "blast doors open every time the window appears and when you pick the theme; an amber beacon turns on the Anti-AFK card while "
               "anti-AFK is on; the hazard stripe flashes red on an emergency stop"),
    ("Cosmos", "the sky follows the time of day (sun from 6 AM to 6 PM, moon at night); a saved backup sends a "
               "big shooting star across"),
    ("Planetfall", "a day on the planet by the session clock (4 hours: 2 of daylight, 2 of night); shooting "
                   "stars at night, a UFO by day"),
    ("Black Hole", "the disk spins faster and brighter while anti-AFK is on; Quit VerseBind pulls the window "
                   "into the black hole; opening it from the tray, or picking the theme, brings it back out"),
    ("Supernova", "every Settings change sends a shock wave from the star, sized by the change; a profile "
                  "switch, a saved backup or a restore flashes the star with two big rings"),
    ("Widget-like", "the Status page looks like separate desktop widgets: after 4 seconds without a click "
                    "only the boxes stay; a click on a box brings the window back, a click between them goes "
                    "to whatever is behind; the scroll bar fades with the frame. Picking the theme fades the title bar and menu "
                    "out and back once as a preview"),
    ("Aurora Drift", "no extra effect (its aurora already moves)"),
]


def themes_help_html():
    """Help › Themes and their effects (1.5.0)."""
    rows = "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % (html.escape(n), html.escape(w))
                   for n, w in THEME_EFFECTS)
    return """
<h3>Themes and their effects</h3>
<p>Pick a theme under <b>Settings &rsaquo; Themes</b>: it changes straight away and is remembered. Since 1.5 each
theme has something of its own:</p>
<table cellspacing="0" cellpadding="0">%s</table>
<p><b>Never in the game.</b> None of it moves while Star Citizen is focused, so it never costs the game anything;
it carries on when you come back. The Gaming glow keeps its colours but doesn't change while you play.</p>
<p><b>Turning them off.</b> Settings &rsaquo; Themes &rsaquo; <b>Theme effects</b> turns them all off (KDE native
then stays light with its own blue, and Widget-like's Status page looks like the other pages).</p>
<p><b>Widget-like, clear Status page.</b> On the Status page the window is see-through between the boxes. After 4
seconds without a click the title bar, the menu and the window's edge fade out too, so only the boxes stay, like
widgets on the desktop. A click in a gap goes to whatever is behind; a click on a box brings the whole window back
(and the 4 seconds start again). The other pages look normal.</p>
<p><b>Emergency stop in Hangar.</b> Ctrl+Shift+Esc still stops everything at once; the window then stays for about
2 seconds while its hazard stripe flashes red, and closes.</p>""" % rows


def gaming_glow_colours(st):
    """1.5.0 (Nov 29): the Gaming theme's edge glow: the K100's main key colour in its current ckb-next
    profile (top) and the Naga's colour on the current app page (bottom). The user's own colours only: a
    rainbow (spectrum) page shows the colour set on that page."""
    k = (ckb_lighting_cached().get(st.get("profile") or "") or {}).get("colour") or "#ffffff"
    n = "#ffffff"
    pid = (st.get("app_page") or {}).get("id")
    for pg in apps_of(st):
        if pg.get("id") == pid:
            lt = (pg.get("light") or {})
            zone = lt.get("logo") or next(iter(lt.values()), {}) if lt else {}
            if isinstance(zone, dict) and zone.get("colour") and zone.get("effect") != "off":
                n = zone["colour"]
            break
    return (QColor(k).name(), QColor(n).name())


class MainWindow(QWidget):
    def __init__(self, client, background):
        super().__init__()
        self.client = client
        self.last = None
        self.theme_name = None
        self.setObjectName("root")
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)       # rounded corners in the themes that have them
        if background:
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("VerseBind")
        self.setWindowIcon(app_icon())

        root = QVBoxLayout(self)
        root.setContentsMargins(EDGE, EDGE, EDGE, EDGE)      # the edges resize the window
        root.setSpacing(0)
        self.setMouseTracking(True)
        self.setMinimumSize(760, 400)
        self.titlebar = TitleBar(self)
        root.addWidget(self.titlebar)
        # Gaming: the brand and the page tabs run across the top instead of down a sidebar
        self.topbar = QFrame()
        self.topbar.setObjectName("topbar")
        self.top_lay = QHBoxLayout(self.topbar)
        self.top_lay.setContentsMargins(20, 0, 14, 0)
        self.top_lay.setSpacing(2)
        self.brand = QLabel()
        self.brand.setObjectName("brand")
        self.brand.setTextFormat(Qt.RichText)
        self.top_lay.addWidget(self.brand)
        self.brand_gap = QWidget()
        self.brand_gap.setFixedWidth(18)
        self.top_lay.addWidget(self.brand_gap)
        self.topbar.setVisible(False)
        root.addWidget(self.topbar)
        self.stripe = Stripe()
        self.stripe.setVisible(False)
        root.addWidget(self.stripe)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)

        side = Sidebar()
        self.side = side
        sv = QVBoxLayout(side)
        sv.setContentsMargins(8, 12, 8, 12)
        sv.setSpacing(3)
        self.side_head = QLabel("VERSEBIND")
        self.side_head.setObjectName("sidehead")
        self.side_sub = QLabel("")
        self.side_sub.setObjectName("sidesub")
        sv.addWidget(self.side_head)
        sv.addWidget(self.side_sub)
        self.nav_btns = {}
        self.subnav = {}                      # 1.2.0: "Settings" / "Help" -> (frame, layout) under its button
        self.sub_btns = []
        self.open_group = None
        self.apps_open = False
        self.cur = ("Status", None)
        for name in PAGES:
            b = NavButton(name)
            b.setProperty("class", "nav")
            b.setProperty("orig", name)
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False, n=name: self.nav_clicked(n))
            sv.addWidget(b)
            self.nav_btns[name] = b
            side.buttons.append(b)
            if name in GROUPS:
                f = QFrame()
                f.setObjectName("subnav")
                f.setProperty("group", name)          # 1.5.1: a theme can tint one group's box differently
                lay = QVBoxLayout(f)
                lay.setContentsMargins(4, 4, 4, 4)
                lay.setSpacing(1)
                f.setVisible(False)
                sv.addWidget(f)
                self.subnav[name] = (f, lay)
        sv.addStretch(1)
        quit_btn = QPushButton("Quit VerseBind")
        self.quit_btn = quit_btn
        self.side_lay = sv
        quit_btn.setObjectName("quit")
        quit_btn.setToolTip("Stops the engine and closes this window (R50)")
        quit_btn.clicked.connect(self.quit_all)
        sv.addWidget(quit_btn)
        body.addWidget(side)

        self.stack = QStackedWidget()
        general = SettingsPage(self, "general")
        self.pages = {"Status": StatusPage(self), "Settings": general, "General": general,
                      "Keyboard (K100)": SettingsPage(self, "keyboard"), "Mouse (Naga)": MouseSettingsPage(self),
                      "Apps": AppsPage(self), "App": AppPage(self), "Themes": SettingsPage(self, "themes"),
                      "Keys and buttons": KeysPage(self), "Test screen": TestPage(self), "Help": HelpPage(self),
                      "Activity log": ActivityPage(self)}
        for page in dict.fromkeys(self.pages.values()):
            self.stack.addWidget(page)
        self.build_subnav()
        body.addWidget(self.stack, 1)
        self.toasts = Toasts(self)
        self.event_seq = None
        self.theme_key = None
        self.from_tray = False
        self.fx = fx.FxController(self)             # 1.5.0: each theme's own effect

        self.t0 = time.monotonic()
        self.anim = QTimer(self)
        self.anim.timeout.connect(self.anim_frame)
        self.anim_t = 0.0
        start_theme = saved_settings().get("theme") or core.DEFAULT_SETTINGS["theme"]
        self.apply_theme(start_theme)

        self.tall = False
        self.client.command("window-tall off")       # a window that closed on the Settings page left it on
        self.go("Status")
        size = saved_size()
        self.resize(*(size or (980, 640)))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        QTimer.singleShot(50, self.refresh)
        if not size:
            QTimer.singleShot(150, self.fit_height)

    # ---- themes (R48) ----
    def apply_theme(self, name):
        t = themes.get(name)
        name = t["name"]
        key = (name, t.get("variant"))
        if key == self.theme_key:
            return
        self.theme_key = key                          # 1.5.0: KDE native's light/dark and accent count too
        picked = self.theme_name is not None and self.theme_name != name and self.isVisible()
        self.theme_name = name
        THEME["t"] = t
        app = QApplication.instance()
        app.setPalette(make_palette(t))
        qss = t["qss"].replace("@CHECK@", check_mark_file()).replace(
            "@CHECKDARK@", check_mark_file("#061433", "check-dark.svg"))
        self.setStyleSheet(qss + extra_qss(t))
        caps = t.get("caps")
        for w in self.findChildren(QLabel) + [b for b in self.nav_btns.values()]:
            orig = w.property("orig")
            if orig:
                up = caps and not (w.property("class") == "cardtitle" and t.get("cardtitle_case"))
                w.setText(orig.upper() if up else orig)
                f = w.font()
                f.setLetterSpacing(QFont.AbsoluteSpacing, t.get("head_spacing", 0) if caps else 0)
                w.setFont(f)
        for b in self.findChildren(QPushButton):
            if b.property("class") in ("helpnav", "nav") or b.objectName() in ("winbtn", "closebtn") or \
                    b.property("plain"):
                continue
            f = b.font()
            f.setCapitalization(QFont.AllUppercase if caps else QFont.MixedCase)
            f.setLetterSpacing(QFont.AbsoluteSpacing, (0 if b.property("tight") else 1.5) if caps else 0)
            b.setFont(f)
        for b in self.nav_btns.values():
            f = b.font()
            f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6 if caps else 0)
            b.setFont(f)
        self.pages["Keys and buttons"].apply_theme(t)
        self.place_nav(bool(t.get("topnav")))
        if t.get("topnav"):
            f = self.brand.font()
            f.setLetterSpacing(QFont.AbsoluteSpacing, t.get("brand_spacing", 2))
            self.brand.setFont(f)
            self.brand.setText(name_html(t, caps=True))
        self.stripe.setVisible(bool(t.get("stripe")))
        if t.get("topnav"):
            self.compact_nav(0)                            # fit the tabs again in the new theme's fonts
            QTimer.singleShot(0, self.fit_topnav)
        self.side.setFixedWidth(t.get("side_width", 178))
        QTimer.singleShot(0, self.fit_side)
        for lb in self.findChildren(QLabel):       # 1.5.0: Widget-like centres the Status box titles
            if lb.property("class") == "ghead":
                lb.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter if t.get("ghead_centre")
                                else Qt.AlignLeft | Qt.AlignVCenter)
        self.side_head.setVisible(bool(t.get("side_head")))
        self.side_head.setTextFormat(Qt.RichText)
        self.side_head.setText(name_html(t, caps=True))
        self.side_sub.setVisible(bool(t.get("side_head")))
        self.side_sub.setText(t.get("side_sub", ""))
        f = self.side_head.font()
        f.setLetterSpacing(QFont.AbsoluteSpacing, 4)
        self.side_head.setFont(f)
        self.titlebar.apply_theme(t)
        self.pages["Status"].apply_theme(t)
        self.pages["Help"].apply_theme(t)
        self.update_nav()
        self.fx.theme_changed()
        if picked:
            # 1.5.1 (Dec 1): picking a theme plays its start effect (Sci-fi boot-up, Hangar doors, Black
            # Hole out of the hole, Widget-like going clear), once the new look has been painted
            QTimer.singleShot(150, self, lambda: self.fx.on_show(picked=True))
        self.sync_anim()
        self.update()
        log_line("Theme: %s%s" % (name, " (%s, accent %s)" % ("dark" if t["variant"][0] else "light",
                                                                t["variant"][1]) if t.get("variant") else ""))

    def place_nav(self, top):
        """Move the page buttons and Quit between the sidebar and the top bar."""
        if getattr(self, "nav_top", None) == top:
            return
        self.nav_top = top
        if top:
            for b in self.nav_btns.values():
                self.top_lay.addWidget(b)
            self.top_lay.addStretch(1)
            self.top_lay.addWidget(self.quit_btn, 0, Qt.AlignVCenter)
        else:
            item = self.top_lay.itemAt(self.top_lay.count() - 2) if self.top_lay.count() > 2 else None
            if item is not None and item.spacerItem() is not None and self.top_lay.indexOf(self.quit_btn) >= 0:
                self.top_lay.removeItem(item)
            i = 2
            for name, b in self.nav_btns.items():
                self.side_lay.insertWidget(i, b)
                i += 1
                if name in self.subnav:
                    self.side_lay.insertWidget(i, self.subnav[name][0])
                    i += 1
            self.side_lay.addWidget(self.quit_btn)
        self.topbar.setVisible(top)
        self.side.setVisible(not top)
        if not top:
            self.compact_nav(0)
            for b in list(self.nav_btns.values()) + [self.quit_btn]:
                b.setMinimumWidth(0)                       # the sidebar sets its own width
        QTimer.singleShot(0, self.fit_topnav)

    def fit_side(self):
        """1.5.0 (Nov 29): the left column grows just enough for the longest Settings or Help entry
        ("What a key or button can do" lost its "do"), never narrower than the theme's own width."""
        if getattr(self, "nav_top", False):
            return
        base = THEME["t"].get("side_width", 178)
        sm = self.side_lay.contentsMargins()
        need = 0
        for b in self.sub_btns:
            b.ensurePolished()
            need = max(need, b.sizeHint().width())
        want = max(base, need + sm.left() + sm.right() + 4 + 4 + 6)
        if self.side.width() != want:
            self.side.setFixedWidth(want)

    def compact_nav(self, level):
        """Gaming's tab bar when the window is narrow (Nov 20: "Keys and buttons" was cut off):
        1 = tighter tabs and a short Quit, 2 = also no VERSEBIND name (the title bar shows it)."""
        if getattr(self, "nav_level", 0) == level:
            return
        self.nav_level = level
        for b in self.nav_btns.values():
            set_prop(b, "compact", "true" if level else "false")
        self.quit_btn.setText("Quit" if level else "Quit VerseBind")
        self.brand.setVisible(level < 2 and getattr(self, "nav_top", False))
        self.brand_gap.setVisible(level < 2)

    def fit_topnav(self):
        if not getattr(self, "nav_top", False):
            return
        m = self.top_lay.contentsMargins()
        room = self.topbar.width() - m.left() - m.right()
        for level in (0, 1, 2):
            self.compact_nav(level)
            for b in self.nav_btns.values():
                b.ensurePolished()
            widgets = list(self.nav_btns.values()) + [self.quit_btn]
            if level < 2:
                widgets += [self.brand, self.brand_gap]
            need = sum(w.sizeHint().width() for w in widgets) + self.top_lay.spacing() * (len(widgets) + 1) + 16
            if need <= room:
                break
        for b in list(self.nav_btns.values()) + [self.quit_btn]:
            b.setMinimumWidth(b.sizeHint().width())        # a tab is never squeezed below its text

    def sync_anim(self):
        """Animated backgrounds run only while the window is shown, and pause while Star Citizen is focused
        if that option is on (R48), so they never cost the game anything."""
        if not hasattr(self, "anim"):
            return
        t = THEME["t"]
        st = self.last or {}
        s = st.get("settings") or {}
        paused = bool(s.get("pause_animation", True)) and st.get("game") == "focused"
        want = t.get("animated") and self.isVisible() and not self.isMinimized() and not paused
        if want and not self.anim.isActive():
            self.anim.start(66)                 # about 15 frames a second
        elif not want and self.anim.isActive():
            self.anim.stop()

    def anim_frame(self):
        """One animation frame: repaint only what moves (Nov 20, 3-12), and nothing while the window isn't
        actually on screen (another activity, covered, minimised)."""
        h = self.windowHandle()
        if h is not None and not h.isExposed():
            return
        t = time.monotonic() - self.t0
        painter = THEME["t"]["paint"]
        if hasattr(painter, "dirty"):
            self.update(painter.dirty(self.rect(), t, self.anim_t))
        else:
            self.update()
        self.anim_t = t

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        themes.GAMING_STRIP[0] = self.titlebar.geometry().bottom() + 1     # where the title strip ends
        if self.side.isVisible():                                      # where the menu ends (Black Hole)
            last = self.nav_btns[PAGES[-1]]
            themes.NAV_END[0] = last.mapTo(self, last.rect().bottomLeft()).y()
            themes.QUIT_TOP[0] = self.quit_btn.mapTo(self, self.quit_btn.rect().topLeft()).y()
        THEME["t"]["paint"](p, self.rect(), time.monotonic() - self.t0)

    def theme_painter(self):
        return THEME["t"]["paint"]

    def showEvent(self, ev):
        super().showEvent(ev)
        self.sync_anim()
        if not ev.spontaneous():
            self.fx.on_show()                      # 1.5.0: Sci-fi boot-up, Hangar doors, out of the black hole

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self.anim.stop()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        self.sync_anim()

    def fit_height(self):
        """First-run height (Nov 18): the three cards and the whole Right now panel, nothing cut off.
        After that the window opens at whatever size it was left."""
        self.refresh()
        QApplication.instance().processEvents()
        f = self.pages["Status"].right_now
        y = f.mapTo(self, f.rect().bottomLeft()).y()
        self.resize(self.width(), max(400, min(y + 30 + EDGE, 1200)))

    # ---- resizing from the edges (the window draws its own frame, so KDE gives it none) ----
    def edges_at(self, pos):
        e = Qt.Edges()
        if pos.x() < EDGE:
            e |= Qt.LeftEdge
        if pos.x() >= self.width() - EDGE:
            e |= Qt.RightEdge
        if pos.y() < EDGE:
            e |= Qt.TopEdge
        if pos.y() >= self.height() - EDGE:
            e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, ev):
        e = self.edges_at(ev.position().toPoint())
        if e in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeFDiagCursor)
        elif e in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeBDiagCursor)
        elif e & (Qt.LeftEdge | Qt.RightEdge):
            self.setCursor(Qt.SizeHorCursor)
        elif e & (Qt.TopEdge | Qt.BottomEdge):
            self.setCursor(Qt.SizeVerCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(ev)

    def leaveEvent(self, ev):
        self.unsetCursor()
        super().leaveEvent(ev)

    def mousePressEvent(self, ev):
        e = self.edges_at(ev.position().toPoint())
        if ev.button() == Qt.LeftButton and e and self.windowHandle():
            self.windowHandle().startSystemResize(e)
            ev.accept()
            return
        super().mousePressEvent(ev)

    # ---- the left column (1.2.0): pages, and the Settings and Help groups ----
    def build_subnav(self):
        """(Re)build the entries under Settings (with the app pages) and Help."""
        for b in self.sub_btns:
            b.setParent(None)
            b.deleteLater()
        self.sub_btns = []
        apps = apps_of(self.last)
        self.subnav_key = [(p["id"], p["name"]) for p in apps]
        lay = self.subnav["Settings"][1]
        entries = []
        for name in SETTINGS_SUBS:
            if name == "Apps":
                entries.append(("Apps", None, "Apps", False))     # 1.2.1: no sub-menu; the Apps page has them all
            else:
                entries.append((name, None, name, False))
        for page, arg, text, deep in entries:
            b = NavButton(text)
            b.setProperty("class", "helpnav")
            b.setProperty("deep", "true" if deep else "false")
            b.setCheckable(True)
            b.vb_target = (page, arg)
            b.clicked.connect(lambda _c=False, t=(page, arg): self.sub_clicked(*t))
            lay.addWidget(b)
            self.sub_btns.append(b)
        hl = self.subnav["Help"][1]
        for i, (name, _h) in enumerate(help_topics(core.DEFAULT_SETTINGS)):
            b = NavButton({"Finding an app's window name": "Finding a window name"}.get(name, name))
            b.setToolTip(name)
            b.setProperty("class", "helpnav")
            b.setProperty("deep", "false")
            b.setCheckable(True)
            b.vb_target = ("Help", i)
            b.clicked.connect(lambda _c=False, n=i: self.go("Help", n))
            hl.addWidget(b)
            self.sub_btns.append(b)
        self.update_nav()
        QTimer.singleShot(0, self.fit_side)

    def nav_clicked(self, name):
        if name not in GROUPS:
            self.go(name)
            return
        if getattr(self, "nav_top", False):          # the Gaming theme's tab bar: a drop-down list
            menu = QMenu(self)
            if name == "Settings":
                for sub in SETTINGS_SUBS:
                    menu.addAction(sub).triggered.connect(lambda _c=False, n=sub: self.go(n))
            else:
                for i, (t, _h) in enumerate(help_topics(core.DEFAULT_SETTINGS)):
                    menu.addAction(t).triggered.connect(lambda _c=False, n=i: self.go("Help", n))
            b = self.nav_btns[name]
            menu.exec(b.mapToGlobal(b.rect().bottomLeft()))
            self.update_nav()
            return
        if self.open_group == name:
            self.open_group = None                    # click again to close (Nov 25)
        else:
            self.open_group = name                    # opening one closes the other, so the column always fits
            if self.cur[0] not in GROUPS[name]:
                self.go("General" if name == "Settings" else "Help")
        self.update_nav()

    def sub_clicked(self, page, arg):
        if page == "Apps" and arg is None:
            self.go("Apps")
            return
        if page == "Apps" and arg == "add":
            self.go("Apps")
            self.pages["Apps"].name.setFocus()
            return
        self.go(page, arg if page == "App" else None)

    def update_nav(self):
        if not hasattr(self, "subnav"):
            return
        top = getattr(self, "nav_top", False)
        caps = THEME["t"].get("caps")
        group = next((g for g, subs in GROUPS.items() if self.cur[0] in subs), None)
        for name, b in self.nav_btns.items():
            text = name.upper() if caps else name
            if name in GROUPS and not top:
                text += "  " + ("\u25be" if self.open_group == name else "\u25b8")
            if b.text() != text:
                b.setText(text)
            on = (name == self.cur[0]) or (name == group and (self.open_group != name or top))
            b.setChecked(on)
        for name, (f, _lay) in self.subnav.items():
            f.setVisible(not top and self.open_group == name)
        for b in self.sub_btns:
            page, arg = b.vb_target
            if page == "Help":
                on = self.cur[0] == "Help" and self.pages["Help"].current == arg
            elif page == "App":
                on = self.cur == ("App", arg)
            elif page == "Apps":
                on = self.cur[0] in ("Apps", "App")          # an app page lights "Apps" (no sub-menu since 1.2.1)
            else:
                on = self.cur[0] == page
            b.setChecked(on)
        self.side.update()

    def go(self, name, arg=None):
        if name == "Settings":
            name = "General"
        if name != "Help" and TROUBLE_OPEN:
            TROUBLE_OPEN.clear()            # 1.5.0 (Nov 29): Status (or any other page) folds them up
            self.pages["Help"].show_topic(self.pages["Help"].current)
        if name == "App":
            self.pages["App"].show_page(arg or "desktop")
        if name == "Help" and arg is not None:
            self.pages["Help"].show_topic(arg)
        if name == "Test screen" and arg:
            self.pages["Test screen"].show_tab(arg)
        self.cur = (name, arg if name == "App" else None)
        group = next((g for g, subs in GROUPS.items() if name in subs), None)
        if group and self.open_group not in (None, group):
            self.open_group = group
        elif group and self.open_group is None and not getattr(self, "nav_top", False):
            self.open_group = group
        elif group is None:
            self.open_group = None              # 1.4.0 (Nov 27): Status etc. close the Settings/Help list
        self.stack.setCurrentWidget(self.pages[name])
        self.update_nav()
        self.sync_tall()
        if hasattr(self, "fx"):
            self.fx.page_changed()

    def set_apps(self, apps):
        """Save the app pages (1.2.0). False (with a message) if the engine said no."""
        r = self.client.set("apps", apps)
        if not r.startswith("ok"):
            QMessageBox.warning(self, "VerseBind", "The app pages weren't saved: %s" % r)
            return False
        self.refresh()
        return True

    # ---- full height on every page but Status (Nov 18) ----
    def current_page(self):
        return next((n for n, p in self.pages.items() if p is self.stack.currentWidget()), "?")

    def tall_wanted(self):
        s = (self.last or {}).get("settings") or core.DEFAULT_SETTINGS
        # every page but Status at full height (Nov 18; was Settings only in 0.2.10)
        return self.stack.currentWidget() is not self.pages["Status"] and bool(s.get("tall_settings", True))

    def sync_tall(self):
        """Stretch to the monitor's full height on every page but Status; back to normal on Status.
        The window sets its own height; VerseBind's KWin script moves it to the top of the monitor
        and back (apps can't place themselves on Wayland)."""
        want = self.tall_wanted()
        if want == getattr(self, "tall", False):
            return
        if want:
            scr = self.screen() or QApplication.primaryScreen()
            if not scr:
                return
            self.normal_h = self.height()
            self.client.command("window-tall on")             # first, so the script knows why it grew
            self.tall = True
            self.resize(self.width(), max(self.normal_h, scr.availableGeometry().height()))
        else:
            self.client.command("window-tall off")            # first, so the script puts it back
            self.tall = False
            self.resize(self.width(), getattr(self, "normal_h", self.height()))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.toasts.place()
        if hasattr(self, "fx"):
            self.fx.overlay.sync()
            self.fx.widget_sync()
        if getattr(self, "nav_top", False):
            QTimer.singleShot(0, self.fit_topnav)

    def refresh(self):
        st = self.client.status()
        self.last = st
        if st:
            want = (st.get("settings") or {}).get("theme")
            themes.FX["kde_follow"] = bool((st.get("settings") or {}).get("theme_effects", True))
            if want:
                wt = themes.get(want)
                if (wt["name"], wt.get("variant")) != self.theme_key:
                    self.apply_theme(want)
        for p in dict.fromkeys(self.pages.values()):
            p.update_from(st)
        if st and [(p["id"], p["name"]) for p in apps_of(st)] != getattr(self, "subnav_key", None):
            self.build_subnav()
        self.sync_anim()
        self.fx.update_from(st, gaming_glow_colours(st) if st else None)
        if st is None:
            self.titlebar.set_badge(None)
            self.setWindowTitle("VerseBind — engine not running")
            return
        a = st["afk"]
        self.titlebar.set_badge(a)
        self.titlebar.badge.setVisible(bool(st["settings"].get("afk_badge", True)))   # 1.3.0 (Nov 26)
        if a["state"] == "off":
            title = "VerseBind — Anti-AFK off"
        elif a["state"] == "countdown":
            title = "VerseBind — Anti-AFK on · next nudge %s" % core.fmt_secs(a.get("next_s", 0))
        elif a["state"] == "nudging":
            title = "VerseBind — Anti-AFK on · nudging"
        else:
            title = "VerseBind — Anti-AFK on · waiting for game"
        self.setWindowTitle(title)                   # the taskbar keeps a plain-text status title (R22)
        if getattr(self, "tray", None) is not None:
            self.tray.setToolTip(title)
        if st.get("settings", {}).get("start_in_tray") != (getattr(self, "tray", None) is not None):
            self.sync_tray()
        evs = st.get("events", [])
        if self.event_seq is None:
            self.event_seq = evs[-1]["seq"] if evs else 0
        for e in evs:
            if e["seq"] > self.event_seq:
                self.event_seq = e["seq"]
                self.toasts.show_text(e["text"])

    def quit_all(self):
        r = QMessageBox.question(self, "Quit VerseBind",
                                 "Stop VerseBind completely? Anti-AFK, Click & Hold and sprint stop, the keyboard "
                                 "goes back to the Desktop profile and the Naga keypad sends its own keys.\n"
                                 "Start it again from the KDE menu.")
        if r != QMessageBox.Yes:
            return
        self.really_quit()

    # ---------------- system tray (1.1.0, Nov 24) ----------------
    def tray_setting(self):
        s = (self.last or {}).get("settings") or saved_settings()
        return bool(s.get("start_in_tray"))

    def sync_tray(self, on=None):
        """Tray icon while "Start VerseBind minimized in the system tray" is on."""
        if on is None:
            on = self.tray_setting()
        on = on and QSystemTrayIcon.isSystemTrayAvailable()
        tray = getattr(self, "tray", None)
        if on and tray is None:
            tray = QSystemTrayIcon(app_icon(), self)
            menu = QMenu()
            menu.addAction("Open VerseBind").triggered.connect(self.bring_up)
            menu.addSeparator()
            menu.addAction("Quit VerseBind…").triggered.connect(self.quit_from_tray)
            tray.setContextMenu(menu)
            tray.activated.connect(self.tray_clicked)
            tray.setToolTip(self.windowTitle())
            tray.show()
            self.tray, self.tray_menu = tray, menu
            log_line("Tray icon on")
        elif not on and tray is not None:
            tray.hide()
            tray.deleteLater()
            self.tray = None
            log_line("Tray icon off")
            if not self.isVisible():
                self.bring_up()                     # never left hidden with no way back
        QApplication.instance().setQuitOnLastWindowClosed(not on)

    def tray_clicked(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.bring_up()

    def quit_from_tray(self):
        self.bring_up()
        self.quit_all()

    def hide_to_tray(self):
        self.client.command("testscreen 0", timeout=0.5)
        log_line("Window hidden in the tray (VerseBind keeps running)")
        self.hide()

    def really_quit(self):
        self.quitting = True
        self.client.command("quit", timeout=2)
        systemctl("stop", "--no-block", ENGINE_UNIT)
        # 1.5.0: Black Hole pulls the window into the hole first (the engine has already stopped)
        self.fx.quit_effect(QApplication.instance().quit)

    def emergency_stop_seen(self):
        """1.5.0: the emergency stop script tells the window (SIGUSR1) after it has stopped the engine; Hangar
        flashes its hazard stripe red, then the window closes. Every other theme closes at once."""
        if getattr(self, "estopping", False):
            return
        self.estopping = True
        self.quitting = True
        log_line("Emergency stop: the window closes")
        self.fx.estop_effect(QApplication.instance().quit)

    def close_from_button(self):
        """Only VerseBind's own ✕ asks the anti-AFK question. A close from outside (KDE logout or shutdown,
        the taskbar, Alt+F4) never asks: KDE on Wayland gives no reliable sign that a logout is under way, and a
        question there holds up the logout (Nov 18). Closing the window never stops VerseBind anyway."""
        self.ask_on_close = True
        self.close()

    def closeEvent(self, ev):
        st = self.last
        ask = getattr(self, "ask_on_close", False)
        self.ask_on_close = False
        ending = SESSION["ending"] or QApplication.instance().isSavingSession()
        if getattr(self, "tray", None) is not None and not ending and not getattr(self, "quitting", False):
            ev.ignore()                              # 1.1.0: with the tray on, closing hides it there
            self.hide_to_tray()
            return
        if ending and getattr(self, "tray", None) is not None:
            QTimer.singleShot(0, QApplication.instance().quit)
        if ending or not ask:
            self.client.command("testscreen 0", timeout=0.5)
            log_line("Window closed%s (VerseBind keeps running)" % (": the KDE session is ending" if ending else
                                                                     " from outside VerseBind"))
            ev.accept()
            return
        if st and st["afk"]["state"] != "off":
            box = QMessageBox(self)
            box.setWindowTitle("VerseBind")
            box.setText("Anti-AFK is on. Keep it running with the window closed, or quit VerseBind?")
            keep = box.addButton("Keep running", QMessageBox.AcceptRole)
            quit_b = box.addButton("Quit VerseBind", QMessageBox.DestructiveRole)
            box.addButton(QMessageBox.Cancel)
            box.setDefaultButton(keep)
            box.exec()
            if box.clickedButton() is quit_b:
                ev.accept()
                self.really_quit()
                return
            if box.clickedButton() is not keep:
                ev.ignore()
                return
        self.client.command("testscreen 0")
        log_line("Window closed (VerseBind keeps running)")
        ev.accept()

    def bring_up(self):
        self.from_tray = not self.isVisible()        # 1.5.0: Black Hole comes back out of the hole
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self.showNormal()
        self.raise_()
        self.activateWindow()


LOGIN_WINDOW_S = 60          # 1.1.2: a start this soon after the desktop session began counts as a login start


def seconds_since_login():
    """Seconds since this desktop session's graphical-session.target came up, or None if unknown."""
    try:
        out = subprocess.run(["systemctl", "--user", "show", "graphical-session.target", "-p",
                              "ActiveEnterTimestampMonotonic", "--value"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, timeout=3).stdout.strip()
        usec = int(out or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if usec <= 0:
        return None
    return time.clock_gettime(time.CLOCK_MONOTONIC) - usec / 1e6


def login_start(argv):
    """Is this the start at login? 1.1.2 (the owner's test, Nov 24): Plasma's session restore reopens VerseBind at
    login as an app (app-versebind@….service) without --background, before VerseBind's own login service; so a
    start within a minute of the session beginning counts as a login start too."""
    if "--background" in argv:
        return True, "--background"
    since = seconds_since_login()
    if since is not None and 0 <= since < LOGIN_WINDOW_S:
        return True, "%.0f s after the session began" % since
    return False, ""


def main():
    background, why = login_start(sys.argv)
    app = QApplication(sys.argv)
    app.setApplicationName("VerseBind")
    app.setDesktopFileName("versebind")
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(True)
    app.setStyle("Fusion")                    # the themes bring their own colours, whatever KDE's scheme is
    themes.load_fonts()

    # Never let KDE's session restore reopen the window: VerseBind starts it itself at
    # login (a restored copy opened on the wrong monitor and blocked the login start).
    def no_restore(manager):
        manager.setRestartHint(QSessionManager.RestartHint.RestartNever)
        SESSION["ending"] = True              # KDE is logging out or shutting down: close without asking
    app.commitDataRequest.connect(no_restore)
    app.saveStateRequest.connect(no_restore)

    def on_term(*_a):
        SESSION["ending"] = True
        app.quit()
    signal.signal(signal.SIGTERM, on_term)
    estop_seen = [False]
    signal.signal(signal.SIGUSR1, lambda *_a: estop_seen.__setitem__(0, True))   # 1.5.0: emergency stop
    tick = QTimer()                           # lets Python see the signal while Qt is running
    tick.timeout.connect(lambda: None)
    tick.start(500)

    # One window only: a second start just raises the first.
    name = "versebind-window-%d" % os.getuid()
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(300):
        # 1.1.2: a login start that finds a copy already running doesn't pull the window forward
        sock.write(b"login" if background else b"raise")
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)

    try:
        client = EngineClient()
    except Exception as e:
        QMessageBox.critical(None, "VerseBind", "A Python part is missing (%s).\nRun: versebind check" % e)
        return 1
    if not background and client.status() is None:
        start_engine()

    log_line("Window opened (%s, pid %d)" % ("at login: " + why if background else "from the menu or a command",
                                              os.getpid()))
    win = MainWindow(client, background)

    def check_estop():
        if estop_seen[0]:
            estop_seen[0] = False
            win.emergency_stop_seen()
    tick.timeout.connect(check_estop)
    tick.setInterval(100)

    def another_start():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForReadyRead(300)
        what = bytes(conn.readAll()).strip()
        if what == b"login":
            log_line("VerseBind's login start found this window already running: left as it is")
        else:
            win.bring_up()
    server.newConnection.connect(another_start)

    win.sync_tray()
    if background and win.tray_setting() and getattr(win, "tray", None) is None:
        # the panel (and its tray) may not be up yet at login: wait up to 30 s before showing the window
        log_line("Login start with the tray setting on: waiting for KDE's system tray")
        tries = [0]

        def wait_tray():
            tries[0] += 1
            win.sync_tray()
            if getattr(win, "tray", None) is not None:
                log_line("Started in the tray (Settings > Start VerseBind minimized in the system tray)")
                return
            if tries[0] >= 30:
                log_line("No system tray after 30 s: showing the window")
                win.show()
                return
            QTimer.singleShot(1000, wait_tray)
        QTimer.singleShot(1000, wait_tray)
    elif background and getattr(win, "tray", None) is not None:
        log_line("Started in the tray (Settings > Start VerseBind minimized in the system tray)")
    else:
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
