"""VerseBind 1.5.0: each theme's own effect (Nov 29, 2026; "FINAL 1.5.0 SCOPE").

The window owns one FxController. It keeps versebind_themes.FX up to date for the background painters
(Planetfall's day, Supernova's shock waves, Cosmos's sky and shooting star, Black Hole's disk, Widget-like's
clear Status page) and draws the effects that sit on top of the window in an overlay:

  Gaming          the window's edge glows in the K100's colour along the top and the Naga's along the bottom
  Sci-fi cockpit  boot-up every time the window appears; SIGNAL LOST brackets when a device drops out
  Hangar          blast doors every time the window appears; amber beacon while anti-AFK is on;
                  the hazard stripe flashes red on an emergency stop
  Black Hole      a full quit spirals the window into the black hole; opening from the tray brings it back out
  Widget-like     the Status page goes clear after a few seconds without a click; gaps click through

Rules : nothing moves while Star Citizen is focused, nothing costs the game anything, and
Settings › Themes › Theme effects turns them all off.
"""

import math
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QWidget

import versebind_themes as themes

FX = themes.FX

WIDGET_CLEAR_S = 4.0         # Widget-like: seconds on Status with no click before it goes clear (request: 3-5, 4)
WIDGET_FADE_S = 0.7
BOOT_PIECE_S = 0.5           # Sci-fi: each piece flickers on over this long
DOORS_S = 1.6                # Hangar
BH_IN_S = 1.9                # Black Hole: into the hole (quit)
BH_OUT_S = 1.3               # Black Hole: back out (opened from the tray)
GLOW_FADE_S = 1.0            # Gaming: the glow changes colour over about a second
ESTOP_FLASH_S = 2.1          # Hangar: the stripe flashes six times


def ease_out(k):
    return 1 - (1 - k) ** 3


def ease_in(k):
    return k ** 2.4


def ease_in_out(k):
    return 4 * k ** 3 if k < 0.5 else 1 - (-2 * k + 2) ** 3 / 2


def mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(int(a.red() + (b.red() - a.red()) * k), int(a.green() + (b.green() - a.green()) * k),
                  int(a.blue() + (b.blue() - a.blue()) * k))


def boot_level(k):
    """Sci-fi: how far a piece has come on, k = 0..1 of its flicker (steps, like an old screen)."""
    for at, lvl in ((0.2, 0.0), (0.3, 0.8), (0.45, 0.1), (0.55, 0.9), (1.0, 0.3)):
        if k < at:
            return lvl
    return 1.0


def change_size(old, new):
    """Supernova: how big a Settings change is: "small" (a tick box, an edit), "medium" (a number or slider),
    "large" (an app page added or deleted), or None for no change worth a wave."""
    if not isinstance(old, dict) or not isinstance(new, dict):
        return None
    size = None
    rank = {None: 0, "small": 1, "medium": 2, "large": 3}
    for k in set(old) | set(new):
        if k in ("theme", "window_place", "window_size") or old.get(k) == new.get(k):
            continue
        a, b = old.get(k), new.get(k)
        if k == "apps":
            ids_a = {p.get("id") for p in a or [] if isinstance(p, dict)}
            ids_b = {p.get("id") for p in b or [] if isinstance(p, dict)}
            s = "large" if ids_a != ids_b else "small"
        elif isinstance(b, bool) or isinstance(a, bool):
            s = "small"
        elif isinstance(b, (int, float)):
            s = "medium"
        else:
            s = "small"
        if rank[s] > rank[size]:
            size = s
    return size


SHOCK_SIZES = {"small": (132, 1.2, 2), "medium": (270, 1.6, 3), "large": (540, 2.2, 4)}


class FxOverlay(QWidget):
    """Everything drawn on top of the window. Hidden whenever nothing needs it, so it costs nothing then."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.mode = None            # "bh_in", "bh_out", "boot", "doors"
        self.t0 = 0.0
        self.pix = None
        self.pieces = []            # boot: (QRect, delay)
        self.boot_end = 0.0
        self.done = None
        self.glow = None            # Gaming: (k100 colour, naga colour) as shown
        self.glow_from = None
        self.glow_to = None
        self.glow_t0 = 0.0
        self.lost = []              # Sci-fi: (QRect, text, colour)
        self.beacon = None          # Hangar: QPointF
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.hide()

    # ---- what is showing ----
    def theme(self):
        return self.win.theme_name

    def needed(self):
        if self.mode:
            return True
        if not FX.get("effects"):
            return False
        return bool((self.theme() == "Gaming" and self.glow) or self.lost or self.beacon)

    def moving(self):
        if self.mode:
            return True
        if not FX.get("on"):
            return False
        return bool(self.lost or self.beacon or (self.glow_to and self.glow != self.glow_to))

    def sync(self):
        want = self.needed()
        if want:
            self.setGeometry(self.win.rect())
            if not self.isVisible():
                self.show()
            self.raise_()
        elif self.isVisible():
            self.hide()
        if self.moving() and self.isVisible():
            if not self.timer.isActive():
                self.timer.start(33)
        elif self.timer.isActive():
            self.timer.stop()

    def tick(self):
        now = time.monotonic()
        if self.mode:
            k = now - self.t0
            length = {"bh_in": BH_IN_S + 0.75, "bh_out": BH_OUT_S + 0.1, "doors": DOORS_S + 0.05,
                      "boot": self.boot_end + 0.05}[self.mode]
            self.update()
            if k >= length:
                done, self.done = self.done, None
                self.mode, self.pix, self.pieces = None, None, []
                self.update()
                self.sync()
                if done:
                    done()
            return
        if self.glow_to and self.glow != self.glow_to:
            k = (now - self.glow_t0) / GLOW_FADE_S
            if k >= 1 or not FX.get("on"):
                self.glow = self.glow_to
            else:
                self.glow = tuple(mix(a, b, ease_in_out(k)).name() for a, b in zip(self.glow_from, self.glow_to))
            self.update_edges()
        for r, _t, _c in self.lost:
            self.update(r.adjusted(-4, -4, 4, 4))
        if self.beacon is not None:
            self.update(QRect(int(self.beacon.x()) - 64, int(self.beacon.y()) - 64, 128, 128))
        self.sync()

    def update_edges(self):
        w, h, b = self.width(), self.height(), 24
        for r in (QRect(0, 0, w, b), QRect(0, h - b, w, b), QRect(0, 0, b, h), QRect(w - b, 0, b, h)):
            self.update(r)

    # ---- starting effects ----
    def start(self, mode, done=None, pix=None, pieces=None):
        self.mode, self.t0, self.done, self.pix = mode, time.monotonic(), done, pix
        if pieces is not None:
            self.pieces = pieces
            self.boot_end = (max(d for _r, d in pieces) if pieces else 0) + BOOT_PIECE_S
        self.sync()
        self.update()

    def set_glow(self, colours):
        if colours == self.glow_to:
            return
        if self.glow is None or not FX.get("on"):
            self.glow = self.glow_to = colours
            self.update_edges()
        else:
            self.glow_from, self.glow_to, self.glow_t0 = self.glow, colours, time.monotonic()
        self.sync()

    # ---- painting ----
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        now = time.monotonic()
        if self.mode in ("bh_in", "bh_out"):
            self.paint_hole(p, now - self.t0)
            return
        if self.mode == "boot":
            self.paint_boot(p, now - self.t0)
        if FX.get("effects") and self.theme() == "Gaming" and self.glow:
            self.paint_glow(p, ev.rect())
        if self.lost:
            self.paint_lost(p, now)
        if self.beacon is not None:
            self.paint_beacon(p, now)
        if self.mode == "doors":
            self.paint_doors(p, now - self.t0)

    def paint_glow(self, p, area):
        """Gaming (Nov 29): the edge glows in the K100's colour along the top and the Naga's along the
        bottom, blending down the sides; the user's own colours only, at the first mockup's strength."""
        w, h, band = self.width(), self.height(), 22
        if QRect(band, band, w - 2 * band, h - 2 * band).contains(area):
            return
        k, n = (QColor(c) for c in self.glow)
        for i in range(band):
            a = 0.8 * (1 - i / band) ** 1.7
            g = QLinearGradient(0, 0, 0, h)
            for at, c in ((0, k), (0.2, k), (0.62, n), (1, n)):
                cc = QColor(c)
                cc.setAlphaF(a)
                g.setColorAt(at, cc)
            p.setPen(QPen(QBrush(g), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(i + 0.6, i + 0.6, w - 2 * i - 1.2, h - 2 * i - 1.2))
        g = QLinearGradient(0, 0, 0, h)
        for at, c in ((0, k), (0.2, k), (0.62, n), (1, n)):
            g.setColorAt(at, c)
        p.setPen(QPen(QBrush(g), 2))
        p.drawRect(QRectF(1, 1, w - 2, h - 2))

    def paint_hole(self, p, k_s):
        """Black Hole: the whole window turns and shrinks into the hole (quit), or comes back out (from the tray),
        with a flash as it crosses the event horizon."""
        w, h = self.width(), self.height()
        c = themes.BlackHoleSky.centre(w, h)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        if self.mode == "bh_in":
            k = min(1.0, k_s / BH_IN_S)
            e = ease_in(k)
            ang, sc = 540 * e, 1 - e
            op = 1.0 if k < 0.6 else max(0.0, 1 - (k - 0.6) / 0.4)
            pop = (k_s - (BH_IN_S - 0.15)) / 1.0
        else:
            k = min(1.0, k_s / BH_OUT_S)
            e = ease_out(k)
            ang, sc = -540 * (1 - e), e
            op = min(1.0, k / 0.25)
            pop = k_s / 1.0
        if self.pix is not None and sc > 0.002 and op > 0.002:
            p.save()
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.translate(c)
            p.rotate(ang)
            p.scale(sc, sc)
            p.translate(-c)
            p.setOpacity(op)
            p.drawPixmap(0, 0, self.pix)
            p.restore()
        if 0 <= pop < 1:
            r = 60 * (0.2 + 2.4 * pop)
            a = pop / 0.3 if pop < 0.3 else 1 - (pop - 0.3) / 0.7
            g = QRadialGradient(c, r)
            g.setColorAt(0, QColor(255, 241, 214, int(242 * a)))
            g.setColorAt(0.4, QColor(255, 154, 60, int(128 * a)))
            g.setColorAt(0.7, QColor(255, 154, 60, 0))
            g.setColorAt(1, QColor(255, 154, 60, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(g))
            p.drawEllipse(c, r, r)

    def paint_boot(self, p, k_s):
        """Sci-fi cockpit: title bar, menu and panels flicker on in turn with a scan line (about 2.5 s)."""
        hidden = QRegion(self.rect())
        lit = []
        for r, d in self.pieces:
            hidden -= QRegion(r)
            lvl = boot_level(max(0.0, (k_s - d) / BOOT_PIECE_S))
            if lvl < 1.0:
                lit.append((r, lvl))
        paint = self.win.theme_painter()
        t = time.monotonic() - self.win.t0
        if k_s < self.boot_end - BOOT_PIECE_S:            # what isn't in a panel comes on with the last one
            p.save()
            p.setClipRegion(hidden)
            paint(p, self.rect(), t)
            p.restore()
        for r, lvl in lit:                                # each piece covered by the background until it is on
            p.save()
            p.setClipRect(r)
            p.setOpacity(1 - lvl)
            paint(p, self.rect(), t)
            p.restore()
        k = k_s / 1.6
        if k < 1:
            y = -4 + (self.height() + 4) * k
            col = QColor("#5fd8ff")
            g = QLinearGradient(0, y - 20, 0, y + 20)
            g.setColorAt(0, QColor(95, 216, 255, 0))
            g.setColorAt(0.5, QColor(95, 216, 255, int(150 * (1 - 0.4 * k))))
            g.setColorAt(1, QColor(95, 216, 255, 0))
            p.fillRect(QRectF(0, y - 20, self.width(), 40), QBrush(g))
            col.setAlphaF(1 - 0.4 * k)
            p.fillRect(QRectF(0, y - 1.5, self.width(), 3), col)

    def paint_lost(self, p, now):
        """Sci-fi cockpit: a device's panel flashes its corner brackets with SIGNAL LOST until it is back."""
        on = int(now / 0.25) % 2 == 0
        f = QFont(self.font())
        f.setPixelSize(13)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 2)
        for r, text, colour in self.lost:
            col = QColor(colour)
            col.setAlphaF(1.0 if on else 0.15)
            p.setPen(QPen(col, 3, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
            p.setBrush(Qt.NoBrush)
            x0, y0, x1, y1, s = r.left() - 3, r.top() - 3, r.right() + 3, r.bottom() + 3, 16
            for (ax, ay), (dx, dy) in (((x0, y0), (1, 1)), ((x1, y0), (-1, 1)), ((x0, y1), (1, -1)),
                                       ((x1, y1), (-1, -1))):
                p.drawPolyline([QPointF(ax + dx * s, ay), QPointF(ax, ay), QPointF(ax, ay + dy * s)])
            band = QRectF(r.left(), r.center().y() - 13, r.width(), 26)
            bg = QColor(col.red() // 6, col.green() // 10, 0)
            bg.setAlphaF(0.75 if on else 0.4)
            p.fillRect(band, bg)
            p.setFont(f)
            p.setPen(col)
            p.drawText(band, Qt.AlignCenter, text)

    def paint_beacon(self, p, now):
        """Hangar: an amber rotating beacon on the Anti-AFK card while anti-AFK is on."""
        c = self.beacon
        p.save()
        p.translate(c)
        p.rotate((now % 1.2) / 1.2 * 360.0)
        g = QConicalGradient(QPointF(0, 0), 0)
        for at, a in ((0, 0.95), (70 / 360, 0), (0.5 - 0.0001, 0), (0.5, 0.95), (250 / 360, 0), (1, 0)):
            g.setColorAt(at, QColor(255, 176, 0, int(255 * a)))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        path = QPainterPath()
        path.addEllipse(QPointF(0, 0), 57, 57)
        p.setOpacity(0.75)
        p.drawPath(path)
        p.setOpacity(1.0)
        p.restore()
        glow = QRadialGradient(c, 24)
        glow.setColorAt(0, QColor(255, 176, 0, 180))
        glow.setColorAt(1, QColor(255, 176, 0, 0))
        p.setBrush(QBrush(glow))
        p.drawEllipse(c, 24, 24)
        lamp = QRadialGradient(QPointF(c.x() - 2, c.y() - 3), 12)
        lamp.setColorAt(0, QColor("#fff3c4"))
        lamp.setColorAt(0.55, QColor("#ffb000"))
        lamp.setColorAt(1, QColor("#b36b00"))
        p.setBrush(QBrush(lamp))
        p.drawEllipse(c, 11, 11)

    def paint_doors(self, p, k_s):
        """Hangar: the blast doors open when the window appears (about 1.5 s)."""
        w, h = self.width(), self.height()
        k = k_s / DOORS_S
        e = 0.0 if k < 0.15 else ease_in_out(min(1.0, (k - 0.15) / 0.85))
        half = w / 2.0
        off = half * 1.04 * e
        for side in (-1, 1):
            x = (0 if side < 0 else half) + side * off
            r = QRectF(x, 0, half + 1, h)
            p.save()
            p.setClipRect(r)
            y = 0
            while y < h:
                p.fillRect(QRectF(x, y, half + 1, 58), QColor("#2a2d31"))
                p.fillRect(QRectF(x, y + 58, half + 1, 4), QColor("#24272b"))
                y += 62
            p.setPen(QPen(QColor("#4a4e54"), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r.adjusted(1, 1, -1, -1))
            ex = x + half - 26 if side < 0 else x            # the hazard edge where the doors meet
            edge = QRectF(ex, 0, 26, h)
            p.setClipRect(edge)
            p.fillRect(edge, QColor("#111111"))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f2c200"))
            yy = -40
            while yy < h + 40:
                path = QPainterPath()
                path.moveTo(ex, yy)
                path.lineTo(ex + 26, yy - 26)
                path.lineTo(ex + 26, yy - 26 + 14 * 1.414)
                path.lineTo(ex, yy + 14 * 1.414)
                path.closeSubpath()
                p.drawPath(path)
                yy += 28 * 1.414
            p.restore()


class FxController(QObject):
    """Keeps FX up to date from the engine's status and the window, and starts the effects."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.overlay = FxOverlay(win)
        self.prev_settings = None
        self.prev_profile = None
        self.last_shock = 0.0
        self.clear_timer = QTimer(self)
        self.clear_timer.setSingleShot(True)
        self.clear_timer.timeout.connect(self.go_clear)
        self.fade = QTimer(self)
        self.fade.timeout.connect(self.fade_step)
        self.fade_from = self.fade_to = 1.0
        self.fade_t0 = 0.0
        self.clear = False
        self.stripe_timer = QTimer(self)
        self.stripe_timer.timeout.connect(self.stripe_step)
        from PySide6.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self)

    # ---- the switch and the game ----
    def settings(self):
        return ((self.win.last or {}).get("settings")) or {}

    def effects_on(self):
        return bool(self.settings().get("theme_effects", True))

    def game_focused(self):
        return (self.win.last or {}).get("game") == "focused"

    def theme(self):
        return self.win.theme_name

    def shown(self):
        h = self.win.windowHandle()
        return self.win.isVisible() and not self.win.isMinimized() and (h is None or h.isExposed())

    def live(self):
        """Effects may move now: switched on, window on screen, Star Citizen not focused."""
        return FX["effects"] and not self.game_focused() and self.shown()

    # ---- from the engine's status (twice a second) ----
    def update_from(self, st, glow=None):
        FX["effects"] = self.effects_on()
        FX["kde_follow"] = FX["effects"]
        FX["on"] = FX["effects"] and not self.game_focused()
        if not st:
            FX["afk"] = False
            self.overlay.lost, self.overlay.beacon = [], None
            self.overlay.sync()
            return
        a = (st.get("afk") or {}).get("state", "off")
        FX["afk"] = a != "off"
        since = st.get("game_running_since")
        FX["session_s"] = max(0.0, (st.get("now") or time.time()) - since) if since else 0.0
        theme = self.theme()
        live = self.live()
        # Supernova and Cosmos: settings changes and big events
        s = st.get("settings") or {}
        big = False
        for e in self.new_events(st):
            text = e.get("text") or ""
            if text.startswith("Backup saved") or text.startswith("Restored "):
                big = True
                if text.startswith("Backup saved") and live and theme == "Cosmos":
                    FX["star_t0"] = time.monotonic()
        prof = st.get("profile")
        if self.prev_profile not in (None, "unknown") and prof not in (None, "unknown") and prof != self.prev_profile:
            big = True
        self.prev_profile = prof
        size = change_size(self.prev_settings, s) if self.prev_settings is not None else None
        self.prev_settings = dict(s)
        if live and theme == "Supernova":
            if big:
                self.shock("big")
            elif size:
                self.shock(size)
        # Gaming
        if theme == "Gaming" and glow:
            self.overlay.set_glow(glow)
        # Sci-fi cockpit: SIGNAL LOST
        on_status = self.win.current_page() == "Status"
        lost = []
        if FX["effects"] and theme == "Sci-fi cockpit" and on_status:
            sp = self.win.pages["Status"]
            if not st.get("naga"):
                lost.append((self.rect_of(sp.mouse_panel.frame), "SIGNAL LOST · NAGA NOT FOUND", "#ff5a5a"))
            kb = getattr(sp.gadgets, "kb_frame", None)
            if kb is not None and kb.isVisible():
                if not st.get("k100"):
                    lost.append((self.rect_of(kb), "SIGNAL LOST · K100 NOT FOUND", "#ff5a5a"))
                elif not st.get("ckb_running"):
                    lost.append((self.rect_of(kb), "NO SIGNAL FROM ckb-next", "#ffb43a"))
        lost = [x for x in lost if x[0].isValid() and x[0].width() > 20]
        if lost != self.overlay.lost:
            for r, _t, _c in self.overlay.lost:
                self.overlay.update(r.adjusted(-6, -6, 6, 6))
            self.overlay.lost = lost
        # Hangar: the beacon
        bc = None
        if FX["effects"] and theme == "Hangar" and on_status and FX["afk"]:
            card = self.win.pages["Status"].g4
            if card.isVisible():
                r = self.rect_of(card)
                bc = QPointF(r.right() - 58, r.top() + 50)
        if bc != self.overlay.beacon:
            if self.overlay.beacon is not None:
                b = self.overlay.beacon
                self.overlay.update(QRect(int(b.x()) - 64, int(b.y()) - 64, 128, 128))
            self.overlay.beacon = bc
        self.overlay.sync()
        self.widget_sync()

    def new_events(self, st):
        """The engine's messages that arrived since the last look (the window shows them as toasts too)."""
        evs = st.get("events") or []
        seen = getattr(self, "event_seq", None)
        self.event_seq = evs[-1]["seq"] if evs else (seen or 0)
        if seen is None:
            return []
        return [e for e in evs if e["seq"] > seen]

    def rect_of(self, w):
        tl = w.mapTo(self.win, w.rect().topLeft())
        return QRect(tl.x(), tl.y(), w.width(), w.height())

    # ---- Supernova ----
    def shock(self, size):
        now = time.monotonic()
        if size == "big":
            diag = math.hypot(self.win.width(), self.win.height())
            FX["shocks"].append({"t0": now, "r": diag * 0.95, "dur": 2.6, "w": 6, "flash": True})
            FX["shocks"].append({"t0": now + 0.25, "r": diag * 0.68, "dur": 2.2, "w": 3})
        else:
            r, dur, w = SHOCK_SIZES[size]
            FX["shocks"].append({"t0": now, "r": r, "dur": dur, "w": w})
        del FX["shocks"][:-8]
        self.win.update()

    # ---- the window appears / quits / emergency stop ----
    def on_show(self, picked=False):
        """Sci-fi boot-up, Hangar doors or Black Hole (out of the hole) every time the window appears (opening
        from the tray included); never while it starts hidden in the tray, never on a page change.
        1.5.1 (Dec 1): also when the theme is picked in Settings > Themes (picked=True). Widget-like:
        the clear look starts counting down at once, as if you had just clicked (it used to wait for a click)."""
        if picked:
            FX["effects"] = self.effects_on()
        if self.theme() == "Widget-like":
            self.widget_sync()
            if picked:
                self.widget_preview()
            else:
                self.widget_wake()
        if not FX.get("effects") or self.game_focused() or self.overlay.mode:
            return
        theme = self.theme()
        if theme == "Sci-fi cockpit":
            self.overlay.start("boot", pieces=self.boot_pieces())
        elif theme == "Hangar":
            self.overlay.start("doors")
        elif theme == "Black Hole" and (picked or getattr(self.win, "from_tray", False)):
            self.overlay.hide()
            pix = self.win.grab()
            self.overlay.start("bh_out", pix=pix)
        self.win.from_tray = False

    def boot_pieces(self):
        out = []
        d = 0.15
        tb = self.win.titlebar
        if tb.isVisible():
            out.append((self.rect_of(tb), d))
            d += 0.22
        for w in (self.win.topbar, self.win.side):
            if w.isVisible():
                out.append((self.rect_of(w), d))
                d += 0.22
        page = self.win.stack.currentWidget()
        frames = [f for f in page.findChildren(QFrame) if f.property("class") in ("panel", "gadget", "card")
                  and f.isVisible()]
        frames = [f for f in frames if not any(g is not f and g.isAncestorOf(f) for g in frames)]
        rects = sorted((self.rect_of(f) for f in frames), key=lambda r: (r.top() // 20, r.left()))
        vis = QRect(0, 0, self.win.width(), self.win.height())
        rects = [r for r in rects if r.intersects(vis)]
        step = min(0.22, 1.6 / max(1, len(rects)))
        for r in rects:
            out.append((r, d))
            d += step
        return out

    def quit_effect(self, then):
        """Black Hole: a full quit pulls the window into the hole. Anything else quits straight away."""
        if FX.get("effects") and self.theme() == "Black Hole" and self.shown() and not self.game_focused():
            self.overlay.hide()
            pix = self.win.grab()
            self.overlay.start("bh_in", done=then, pix=pix)
            return
        then()

    def estop_effect(self, then):
        """Hangar: the hazard stripe flashes red on an emergency stop (the engine has already stopped)."""
        if FX.get("effects") and self.theme() == "Hangar" and self.win.stripe.isVisible() and self.shown():
            FX["stripe_red_until"] = time.monotonic() + ESTOP_FLASH_S
            self.stripe_timer.start(50)
            QTimer.singleShot(int(ESTOP_FLASH_S * 1000) + 100, then)
            return
        then()

    def stripe_step(self):
        self.win.stripe.update()
        if time.monotonic() > FX.get("stripe_red_until", 0) + 0.1:
            self.stripe_timer.stop()

    # ---- Widget-like: the clear Status page ----
    def widget_active(self):
        return FX.get("effects") and self.theme() == "Widget-like" and self.win.current_page() == "Status"

    def widget_preview(self):
        """1.5.1 (Dec 1): picking Widget-like on Settings > Themes. The clear look belongs to Status only,
        so nothing happened until you clicked your way there. Now the title bar and menu fade out and back once
        right where you are, as a preview (about 3 seconds); on Status the usual 4 seconds then apply."""
        if not FX.get("effects") or self.widget_active():
            return
        self.preview_until = time.monotonic() + 2 * WIDGET_FADE_S + 1.8
        self.fade_go(0.0)
        QTimer.singleShot(int((WIDGET_FADE_S + 1.6) * 1000), self,
                          lambda: (self.theme() == "Widget-like" and not self.widget_active() and self.fade_go(1.0)))

    def widget_sync(self):
        if not self.widget_active():
            if time.monotonic() < getattr(self, "preview_until", 0):
                return                                   # 1.5.1: the preview after picking Widget-like
            if FX.get("widget_page") is not None or self.clear or FX.get("widget_chrome", 1) < 1:
                self.widget_reset()
            return
        st = self.win.stack
        tl = st.mapTo(self.win, st.rect().topLeft())
        page = QRectF(tl.x(), tl.y(), st.width(), st.height())
        if FX.get("widget_page") != page:
            FX["widget_page"] = page
            self.win.update()
        if not self.clear_timer.isActive() and not self.clear and not self.fade.isActive():
            self.clear_timer.start(int(WIDGET_CLEAR_S * 1000))
        if self.clear:
            self.set_mask()

    def widget_reset(self):
        self.clear_timer.stop()
        self.fade.stop()
        self.clear = False
        FX["widget_page"] = None
        self.set_chrome(1.0)
        self.win.clearMask()
        self.win.update()

    def widget_wake(self):
        """A click: bring the window back (if clear) and start the few seconds again."""
        if not self.widget_active():
            return
        self.clear_timer.start(int(WIDGET_CLEAR_S * 1000))
        if self.clear or FX.get("widget_chrome", 1) < 1:
            self.clear = False
            self.win.clearMask()
            self.fade_go(1.0)

    def go_clear(self):
        if not self.widget_active():
            return
        self.clear = True
        self.fade_go(0.0)
        self.set_mask()

    def fade_go(self, to):
        self.fade_from, self.fade_to, self.fade_t0 = FX.get("widget_chrome", 1.0), to, time.monotonic()
        if not FX.get("on"):
            self.set_chrome(to)
            return
        self.fade.start(30)

    def fade_step(self):
        k = min(1.0, (time.monotonic() - self.fade_t0) / WIDGET_FADE_S)
        self.set_chrome(self.fade_from + (self.fade_to - self.fade_from) * ease_in_out(k))
        if k >= 1:
            self.fade.stop()

    def chrome_widgets(self):
        """The parts that fade: title bar, menu and (1.5.1, Dec 1) the Status page's scroll bar."""
        out = [self.win.titlebar, self.win.side]
        sa = getattr(self.win.pages["Status"], "scroll_area", None)
        if sa is not None:
            out.append(sa.verticalScrollBar())
        return out

    def set_chrome(self, a):
        FX["widget_chrome"] = a
        for w in self.chrome_widgets():
            eff = w.graphicsEffect()
            if a >= 0.999:
                if eff is not None:
                    w.setGraphicsEffect(None)
                continue
            if not isinstance(eff, QGraphicsOpacityEffect):
                eff = QGraphicsOpacityEffect(w)
                w.setGraphicsEffect(eff)
            eff.setOpacity(a)
        self.win.update()

    def set_mask(self):
        """While clear, only the boxes take clicks: a click in a gap goes to whatever is behind."""
        page = self.win.pages["Status"]
        reg = QRegion()
        for f in page.findChildren(QFrame):
            if not f.isVisible():
                continue
            if f.property("class") in ("panel", "gadget", "card") or f.objectName() in ("warn", "bad", "toast"):
                reg += QRegion(self.rect_of(f))
        for f in self.win.toasts.findChildren(QFrame):
            if f.isVisible():
                reg += QRegion(self.rect_of(f))
        page_r = self.rect_of(self.win.stack)
        reg &= QRegion(page_r)
        if reg.isEmpty():
            reg = QRegion(page_r)
        if getattr(self, "mask_now", None) != reg:
            self.mask_now = reg
            self.win.setMask(reg)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget) and obj.window() is self.win:
            self.widget_wake()
        return False

    def page_changed(self):
        self.widget_sync()
        if self.widget_active():
            self.widget_wake()
        self.overlay.sync()

    def theme_changed(self):
        self.widget_reset()
        self.overlay.glow = self.overlay.glow_to = None
        self.overlay.lost, self.overlay.beacon = [], None
        if self.overlay.mode in ("boot", "doors"):
            self.overlay.mode = None
        self.overlay.sync()
        self.widget_sync()
