"""VerseBind themes (Stage 3, R48).

Each theme is a Qt style sheet, a set of colours for the parts VerseBind paints itself
(the anti-AFK dial, the Status gadgets, the sidebar), a style sheet for the Help text,
and a background painter. Themes are built one at a time; the ones not built yet are
listed in core.THEMES and greyed out in Settings.

Fonts are bundled in fonts/ next to this file (R38: works offline):
  Exo 2, Josefin Sans, Nunito Sans, Chakra Petch, Inter, Oxanium, Michroma, Saira Condensed, Saira Stencil One,
  Big Shoulders Display, Sora, Unbounded,
  IBM Plex Mono, JetBrains Mono, Share Tech Mono and Space Mono
  (SIL Open Font License), Syncopate (Apache License 2.0).
"""

import math
import os
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: F401
from PySide6.QtGui import (QBrush, QColor, QFontDatabase, QLinearGradient, QPainterPath, QPen,
                           QRadialGradient)

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")
_fonts_loaded = []


def load_fonts():
    """Register the bundled fonts with Qt once. Returns the family names found."""
    if _fonts_loaded:
        return _fonts_loaded
    families = set()
    if os.path.isdir(FONT_DIR):
        for name in sorted(os.listdir(FONT_DIR)):
            if name.lower().endswith((".ttf", ".otf")):
                fid = QFontDatabase.addApplicationFont(os.path.join(FONT_DIR, name))
                if fid >= 0:
                    families.update(QFontDatabase.applicationFontFamilies(fid))
    _fonts_loaded.extend(sorted(families) or ["(none)"])
    return _fonts_loaded


# 1.5.0 (Nov 29): each theme's own effect. The window keeps this up to date; the painters read it.
#   effects   Settings › Themes › Theme effects is on (the still parts: Cosmos's sky, Planetfall's daylight)
#   on        effects on and Star Citizen isn't focused (the moving parts)
#   afk       anti-AFK is on (Black Hole: the disk spins faster and brighter)
#   session_s the session clock in seconds (Planetfall's day)
#   shocks    Supernova's extra shock waves: {"t0": monotonic, "r": radius, "dur": s, "w": width, "flash": bool}
#   star_t0   Cosmos: when the big shooting star (backup saved) started (monotonic)
#   widget_page  Widget-like: the page area (QRectF) while the Status page shows, else None
#   widget_chrome Widget-like: how much of the window's own background, edge, title bar and menu shows (0..1)
FX = {"effects": True, "on": True, "kde_follow": True, "stripe_red_until": 0.0, "afk": False, "session_s": 0.0, "shocks": [], "star_t0": None,
      "widget_page": None, "widget_chrome": 1.0}


def qc(s):
    """'#rrggbb' or 'rgba(r,g,b,a)' (a 0..1) -> QColor."""
    s = s.strip()
    if s.startswith("rgba"):
        r, g, b, a = [float(x) for x in s[s.index("(") + 1:s.index(")")].split(",")]
        c = QColor(int(r), int(g), int(b))
        c.setAlphaF(a)
        return c
    return QColor(s)


# ==========================================================================
# KDE native (the Stage 1-2 look, unchanged apart from the Stage 3 review changes)
# ==========================================================================

KDE_QSS = """
QWidget { color: #232629; font-family: "Noto Sans", sans-serif; font-size: 13px; }
QLabel { background: transparent; }
QFrame#titlebar { background: #ffffff; border-bottom: 1px solid #c9ced3; }
QLabel#title { color: #1f6fae; font-size: 21px; font-weight: 600; }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 16px; min-width: 32px; min-height: 26px;
    color: #31363b; background: transparent; padding: 0; }
QPushButton#winbtn:hover { background: #dce6f0; }
QPushButton#closebtn:hover { background: #da4453; color: white; }
QFrame#sidebar { background: #fcfcfc; border-right: 1px solid #c9ced3; }
QLabel#sidehead, QLabel#sidesub { max-height: 0px; }
QPushButton.nav { text-align: left; border: none; border-radius: 4px; padding: 9px 14px; font-size: 14px;
    background: transparent; }
QPushButton.nav:hover { background: #e3edf6; }
QPushButton.nav:checked { background: #1f6fae; color: white; }
QPushButton.helpnav { text-align: left; border: none; border-radius: 4px; padding: 8px 12px; font-size: 13px;
    background: transparent; }
QPushButton.helpnav:hover { background: #e3edf6; }
QPushButton.helpnav:checked { background: #1f6fae; color: white; }
QFrame.panel, QFrame.gadget { background: #ffffff; border: 1px solid #c9ced3; border-radius: 6px; }
QFrame.card { background: #ffffff; border: 1px solid #c9ced3; border-radius: 8px; }
QFrame.card[nudge="true"] { border: 2px solid #f39c1f; background: #fff4e0; }
QLabel.head { color: #1f6fae; font-weight: 600; font-size: 14px; }
QLabel.ghead { color: #1f6fae; font-weight: 600; font-size: 12px; }
QLabel.pagehead { color: #1f6fae; font-weight: 600; font-size: 18px; }
QLabel.key { color: #5d6a75; }
QLabel.dim { color: #5d6a75; }
QLabel.cardtitle { font-weight: 600; font-size: 15px; }
QLabel.keycap { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fdfdfd, stop:1 #dfe3e7);
    border: 1px solid #9aa3ab; border-bottom: 4px solid #8a939b; border-radius: 6px; font-weight: 700;
    font-size: 13px; color: #31363b; min-width: 46px; max-width: 46px; min-height: 30px; max-height: 30px; }
QLabel.corner { font-size: 11px; font-weight: 700; color: #7f8c8d; }
QLabel.corner[st="on"] { color: #1e8f4e; }
QLabel.corner[st="afk"] { color: #b07800; }
QLabel.gbig { font-size: 24px; font-weight: 600; }
QLabel.gsub { color: #5d6a75; font-size: 11px; }
QFrame.gdiv { background: #e3e6e8; max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { border: 1px solid #9aa3ab; border-bottom: 3px solid #8a939b; border-radius: 5px; font-weight: 700;
    font-size: 11px; padding: 4px 0; }
QLabel.lamp[st="on"] { background: #27ae60; color: white; border-color: #1e8f4e; }
QLabel.lamp[st="off"] { background: #f2c4c9; color: #6b1520; border-color: #da4453; }
QLabel.lamp[st="desk"] { background: #f7f7f7; color: #5d6a75; }
QLabel.holdpill { border: 1px dashed #9aa3ab; border-radius: 4px; padding: 3px 6px; font-size: 11px; color: #5d6a75; }
QLabel.holdpill[st="on"] { background: #1f6fae; color: white; border-style: solid; border-color: #1f6fae; }
QPushButton { color: #232629; background: #fcfcfc; border: 1px solid #b0b8bf; border-radius: 4px; padding: 5px 12px; }
QPushButton:hover { border-color: #1f6fae; }
QPushButton:disabled { color: #a0a8ae; border-color: #d5d9dc; }
QPushButton:checked { background: #1f6fae; color: white; border-color: #1f6fae; }
QPushButton#quit { color: #da4453; }
QPushButton#estop { color: #da4453; border-color: #da4453; padding: 3px 10px; font-size: 12px; }
QPushButton#primary { background: #1f6fae; color: white; border-color: #1f6fae; }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; }
QFrame#bad { background: #fde8ea; border: 1px solid #da4453; border-radius: 6px; }
QFrame#toast { background: #31363b; border-radius: 6px; }
QLabel#toasttext { color: #fcfcfc; }
QPlainTextEdit, QTextBrowser { color: #232629; background: #ffffff; border: none; }
QPlainTextEdit { font-family: "Noto Sans Mono", monospace; font-size: 11px; }
QLineEdit, QComboBox { background: #ffffff; border: 1px solid #b0b8bf; border-radius: 4px; padding: 4px 6px; }
QTableWidget { background: #ffffff; border: 1px solid #c9ced3; gridline-color: #e3e6e8; }
QHeaderView::section { background: #f2f4f5; border: none; border-bottom: 1px solid #c9ced3; padding: 6px;
    font-weight: 600; color: #31363b; }
QFrame.tile { background: #ffffff; border: 1px solid #c9ced3; border-radius: 6px; }
QFrame.tile[st="ok"] { background: #e6f5ec; border: 1px solid #27ae60; }
QFrame.tile[st="stutter"] { background: #fff1dc; border: 1px solid #f39c1f; }
QFrame.tile[st="grey"] { background: #f2f3f4; border: 1px dashed #c9ced3; }
QSlider::groove:horizontal { height: 4px; background: #c9ced3; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #1f6fae; border-radius: 2px; }
QSlider::handle:horizontal { background: #ffffff; border: 1px solid #1f6fae; width: 16px; margin: -7px 0;
    border-radius: 8px; }
QCheckBox { spacing: 10px; }
QCheckBox::indicator { width: 18px; height: 18px; border: 2px solid #5d6a75; border-radius: 4px; background: #ffffff; }
QCheckBox::indicator:hover { border-color: #1f6fae; }
QCheckBox::indicator:checked { background: #1f6fae; border-color: #1f6fae; image: url(@CHECK@); }
QFrame#holdbar { background: #e3edf6; border: 2px solid #1f6fae; border-radius: 6px; }
QFrame#holdbar[on="true"] { background: #1f6fae; }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #ffffff; }
QFrame#holdbar[on="true"] QCheckBox::indicator { border-color: #ffffff; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QDialog { background: #eff0f1; }
"""

KDE_HELP_CSS = """
h3 { color: #1f6fae; font-size: 17px; }
h4 { color: #1f6fae; font-size: 14px; margin-top: 24px; margin-bottom: 4px; }
p, li, td { font-size: 13px; }
code { font-family: "Noto Sans Mono", monospace; background-color: #eef1f4; color: #1d2a36; }
td { padding: 4px 8px 4px 0; vertical-align: top; }
"""


def paint_kde(p, rect, t, game_focused=False):
    p.fillRect(rect, QColor("#eff0f1"))
    p.setPen(QPen(QColor("#9aa3ab"), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5))


KDE_NATIVE = {
    "name": "KDE native",
    "subnav_plain": True,          # 1.5.1 (Dec 1): no box behind the open sub-menu
    "light": True,             # 1.5.0: the dark-text theme (a dark KDE colour scheme makes it False)
    "qss": KDE_QSS,
    "help_css": KDE_HELP_CSS,
    "paint": paint_kde,
    "animated": False,
    "upgraded": False,
    "radius": 0,
    "caps": False,
    "head_spacing": 0,
    "palette": {"window": "#eff0f1", "text": "#232629", "base": "#ffffff", "button": "#fcfcfc",
                "highlight": "#1f6fae", "hightext": "#ffffff", "muted": "#7f8c8d"},
    "c": {"accent": "#1f6fae", "accent2": "#1f6fae", "text": "#232629", "muted": "#5d6a75",
          "on": "#1e8f4e", "afk": "#b07800", "off": "#7f8c8d", "good": "#27ae60", "warn": "#c98a00",
          "bad": "#da4453", "track": "#d5d9dc", "nudge": "#f39c1f", "help_text": "#232629"},
    "side_width": 178,
    "side_head": False,
    "variant": (False, "#1f6fae"),
    "name_colours": ("#232629", "#1f6fae"),
}


# ==========================================================================
# Cosmos (the owner's favourite, the default): nebula, stars, a comet, a ringed planet
# ==========================================================================

COSMOS_QSS = """
QWidget { color: #f4efff; font-family: "Exo 2", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #f4efff; background: #0b1630; border: 1px solid #8fb8ff; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid rgba(150,190,255,46); }
QLabel#title { font-family: "Syncopate"; font-size: 20px; font-weight: 700;
    color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7ee8ff, stop:0.5 #8fb8ff, stop:1 #ff9ad0); }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 15px; min-width: 30px; min-height: 26px;
    color: #cfe0ff; background: transparent; padding: 0; border-radius: 13px; }
QPushButton#winbtn:hover { background: rgba(143,184,255,46); }
QPushButton#closebtn:hover { background: #d0466a; color: white; }
QFrame#sidebar { background: transparent; border-right: 1px solid rgba(150,190,255,72); }
QLabel#sidehead { font-family: "Syncopate"; font-weight: 700; font-size: 17px; padding: 2px 8px 0 8px;
    color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffffff, stop:1 #8fb8ff); }
QLabel#sidesub { font-family: "Space Mono"; font-size: 10px; color: #b3c8ea; padding: 0 8px 12px 8px; }
QPushButton.nav { text-align: left; border: none; border-radius: 19px; padding: 0 12px 0 30px; min-height: 38px;
    font-family: "Syncopate"; font-weight: 700; font-size: 10px; color: #b3c8ea; background: transparent; }
QPushButton.nav:hover { color: #f4efff; }
QPushButton.nav:checked { background: rgba(143,184,255,46); color: #ffffff; border: 1px solid rgba(143,184,255,128); }
QPushButton.helpnav { text-align: left; font-family: "Exo 2"; font-weight: 400; font-size: 13px; color: #b3c8ea;
    border: none; border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px;
    min-height: 18px; }
QPushButton.helpnav:hover { color: #f4efff; }
QPushButton.helpnav:checked { color: #ffffff; font-weight: 700; border-left: 3px solid #8fb8ff;
    background: transparent; }
QFrame.panel, QFrame.gadget { background: rgba(8,18,46,170); border: 1px solid rgba(150,190,255,72);
    border-radius: 18px; }
QFrame.card { background: rgba(8,18,46,170); border: 1px solid rgba(150,190,255,72); border-radius: 18px; }
QFrame.card[nudge="true"] { border: 1px solid #ffd479; background: rgba(90,70,20,150); }
QLabel.head { font-family: "Syncopate"; font-weight: 700; font-size: 12px; color: #8fb8ff; }
QLabel.ghead { font-family: "Syncopate"; font-weight: 700; font-size: 11px; color: #8fb8ff; }
QLabel.pagehead { font-family: "Syncopate"; font-weight: 700; font-size: 16px; color: #7ee8ff; }
QLabel.key { color: #b3c8ea; }
QLabel.dim { color: #b3c8ea; }
QLabel.cardtitle { font-family: "Syncopate"; font-weight: 700; font-size: 15px; }
QLabel.keycap { font-family: "Space Mono"; font-size: 12px; color: #f4efff; background: transparent;
    border: 1px solid rgba(150,190,255,72); border-bottom: 3px solid rgba(150,190,255,72); border-radius: 10px;
    padding: 2px 8px; }
QLabel.corner { font-family: "Space Mono"; font-size: 13px; font-weight: 700; color: #ff86b0; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "Space Mono"; font-size: 28px; color: #f4efff; }
QLabel.gsub { color: #b3c8ea; font-size: 12px; }
QFrame.gdiv { background: rgba(255,255,255,36); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "Space Mono"; border: 1px solid rgba(150,190,255,72); border-bottom: 3px solid rgba(150,190,255,72);
    border-radius: 10px; font-size: 11px; font-weight: 700; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #7ee8c4; border-color: #7ee8c4; color: #04140c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #cfe0ff; border-radius: 14px; padding: 4px 6px; font-size: 11px; color: #cfe0ff; }
QLabel.holdpill[st="on"] { background: #cfe0ff; color: #02050c; border-style: solid; }
QPushButton { font-family: "Syncopate"; font-weight: 700; font-size: 10px; color: #f4efff; background: transparent;
    border: 1px solid rgba(150,190,255,72); border-radius: 15px; padding: 7px 14px; }
QPushButton:hover { border-color: #8fb8ff; }
QPushButton:disabled { color: rgba(179,200,234,110); border-color: rgba(150,190,255,40); }
QPushButton:checked { background: #8fb8ff; color: #061433; border-color: #8fb8ff; }
QPushButton#quit { color: #ff86b0; border-color: rgba(255,134,176,110); }
QPushButton#estop { color: #ff86b0; border-color: #ff86b0; }
QPushButton#gbtn { font-size: 9px; padding: 6px 2px; }
QPushButton#primary { color: #061433; border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7ee8ff, stop:1 #8fb8ff); }
QPushButton#primary:disabled { background: rgba(143,184,255,60); color: rgba(6,20,51,140); }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(120,20,50,190); border: 1px solid #ff86b0; border-radius: 12px; }
QFrame#toast { background: rgba(8,18,46,235); border: 1px solid #8fb8ff; border-radius: 12px; }
QLabel#toasttext { color: #f4efff; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #f4efff; background: transparent; border: none;
    selection-background-color: #8fb8ff; selection-color: #061433; }
QPlainTextEdit { font-family: "Space Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #f4efff; background: rgba(14,30,70,140); border: 1px solid rgba(150,190,255,110);
    border-radius: 6px; padding: 5px 8px; font-size: 13px; selection-background-color: #8fb8ff;
    selection-color: #061433; }
QComboBox QAbstractItemView { color: #f4efff; background: #0b1630; selection-background-color: #8fb8ff;
    selection-color: #061433; border: 1px solid #8fb8ff; }
QTableWidget { color: #f4efff; background: rgba(8,18,46,170); border: 1px solid rgba(150,190,255,72);
    border-radius: 10px; gridline-color: rgba(150,190,255,46); font-size: 13px; }
QHeaderView::section { font-family: "Syncopate"; font-weight: 700; font-size: 10px; color: #f4efff;
    background: rgba(14,30,70,200); border: none; border-bottom: 1px solid rgba(150,190,255,72); padding: 8px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid rgba(150,190,255,72); border-radius: 12px; }
QFrame.tile[st="ok"] { background: rgba(30,80,70,140); border: 1px solid #7ee8c4; }
QFrame.tile[st="stutter"] { background: rgba(90,70,20,140); border: 1px solid #ffd479; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed rgba(150,190,255,60); }
QSlider::groove:horizontal { height: 4px; background: rgba(150,190,255,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7ee8ff, stop:1 #8fb8ff);
    border-radius: 2px; }
QSlider::handle:horizontal { background: #f4efff; border: 2px solid #8fb8ff; width: 14px; margin: -7px 0;
    border-radius: 9px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #8fb8ff; border-radius: 5px;
    background: rgba(14,30,70,140); }
QCheckBox::indicator:hover { border-color: #7ee8ff; }
QCheckBox::indicator:checked { background: #8fb8ff; border-color: #8fb8ff; image: url(@CHECKDARK@); }
QFrame#holdbar { background: rgba(14,30,70,150); border: 1px solid #8fb8ff; border-radius: 14px; }
QFrame#holdbar[on="true"] { background: rgba(143,184,255,210); }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #061433; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(143,184,255,90); border-radius: 3px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #0b1630; }
QMessageBox { background: #0b1630; }
"""

COSMOS_HELP_CSS = """
h3 { font-family: "Syncopate"; color: #7ee8ff; font-size: 15px; font-weight: 700; text-transform: uppercase; }
h4 { font-family: "Syncopate"; color: #8fb8ff; font-size: 11px; font-weight: 700; margin-top: 26px; margin-bottom: 6px; text-transform: uppercase; }
p, li, td { font-size: 13.5px; color: #f4efff; }
b { color: #ffffff; }
i { color: #7ee8ff; }
code { font-family: "Space Mono"; color: #7ee8ff; background-color: #0e1e46; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


class CosmosSky:
    """The painted background: nebula glow, stars (some twinkling), a comet every 9 s, a ringed
    planet in the bottom-left corner and a small moon. Positions scale with the window."""

    NEBULAE = [  # centre x, y (fraction), radius x, y (fraction), colour
        (0.18, 0.22, 0.60, 0.50, (40, 110, 255, 0.55)),
        (0.82, 0.30, 0.55, 0.45, (0, 190, 255, 0.35)),
        (0.60, 0.90, 0.70, 0.55, (255, 70, 150, 0.35)),
        (0.35, 0.70, 0.40, 0.35, (60, 90, 255, 0.35)),
    ]
    STAR_COLOURS = ["#ffffff", "#ffe9c7", "#dfe8ff", "#d8e6ff"]
    RINGS = [  # outer diameter, width, colour (back and front alike)
        (360, 10, (200, 180, 150, 0.28)),
        (424, 30, (250, 220, 175, 0.80)),
        (492, 28, (235, 205, 165, 0.60)),
        (474, 2, (8, 14, 30, 0.55)),
        (516, 2, (255, 235, 210, 0.35)),
    ]

    def __init__(self):
        rnd = random.Random(1110)                      # the same sky every time
        self.still = [(rnd.random(), rnd.random(), rnd.choice((0.6, 0.9, 1.2, 1.6)), rnd.choice(self.STAR_COLOURS))
                      for _ in range(150)]
        # Nov 20 (request: "the stars never twinkle"): fewer, bigger twinkling stars with a soft glow,
        # fading almost out and back, each at its own pace
        self.twinkle = [(rnd.random(), rnd.random(), rnd.uniform(2.0, 3.0), rnd.choice(self.STAR_COLOURS),
                         rnd.random() * math.tau, rnd.uniform(2.2, 5.0)) for _ in range(28)]
        self.cache = None
        self.cache_key = None

    # Nov 20 (3-12: about 18 % of a core): the still parts are drawn once per window size into a cached
    # image; each frame only the twinkling stars and the comet are drawn, and only their small areas
    # of the window are repainted (dirty()).
    def _static(self, rect, dpr):
        from PySide6.QtGui import QImage, QPainter
        key = (rect.width(), rect.height(), dpr)
        if self.cache_key == key:
            return self.cache
        img = QImage(int(rect.width() * dpr), int(rect.height() * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = rect.width(), rect.height()
        shape = self.shape(QRectF(0, 0, w, h))
        p.setClipPath(shape)
        p.fillRect(QRectF(0, 0, w, h), QColor("#040a1a"))
        p.setPen(Qt.NoPen)
        for cx, cy, rx, ry, (cr, cg, cb, ca) in self.NEBULAE:
            p.save()
            p.translate(cx * w, cy * h)
            p.scale(rx * w, ry * h)
            g = QRadialGradient(QPointF(0, 0), 1.0)
            c0 = QColor(cr, cg, cb)
            c0.setAlphaF(ca)
            c1 = QColor(cr, cg, cb)
            c1.setAlphaF(0)
            g.setColorAt(0, c0)
            g.setColorAt(0.7, c1)
            g.setColorAt(1, c1)
            p.setBrush(QBrush(g))
            p.drawEllipse(QPointF(0, 0), 1.0, 1.0)
            p.restore()
        for x, y, size, col in self.still:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x * w, y * h), size / 2 + 0.3, size / 2 + 0.3)
        self.planet(p, h)
        self.moonlet(p, w, h)
        p.setClipping(False)
        p.setPen(QPen(qc("rgba(150,190,255,0.45)"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0, 0, w, h).adjusted(0.5, 0.5, -0.5, -0.5), 22.0, 22.0)
        p.end()
        self.cache, self.cache_key = img, key
        return img

    @staticmethod
    def shape(r):
        path = QPainterPath()
        path.addRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 22.0, 22.0)
        return path

    # ---- 1.5.0 (Nov 29): the sky follows the real time of day, and a backup brings a big shooting star ----
    @staticmethod
    def day_minute():
        lt = time.localtime()
        return lt.tm_hour * 60 + lt.tm_min

    @staticmethod
    def sky_at(minute):
        """(day, p, s): day 06:00-18:00; p = how far the sun (or the moon, at night) is across; s = its height 0..1."""
        hr = minute / 60.0
        day_p = (hr - 6) / 12.0
        day = 0 <= day_p <= 1
        pp = day_p if day else ((hr + 24 - 18) % 24) / 12.0
        return day, pp, math.sin(math.pi * pp)

    def _sky(self, w, h, dpr, minute):
        """The time-of-day layer (tint, sunrise/sunset glow, sun or moon), drawn once a minute."""
        from PySide6.QtGui import QImage, QPainter
        key = (w, h, dpr, minute)
        if getattr(self, "sky_key", None) == key:
            return self.sky_img
        img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(self.shape(QRectF(0, 0, w, h)))
        p.setPen(Qt.NoPen)
        day, pp, sh = self.sky_at(minute)
        if day:
            g = QLinearGradient(0, 0, 0, h)
            a = sh * 0.9
            g.setColorAt(0, QColor(70, 120, 210, int(255 * 0.55 * a)))
            g.setColorAt(0.6, QColor(90, 140, 220, int(255 * 0.25 * a)))
            g.setColorAt(1, QColor(90, 140, 220, 0))
            p.fillRect(QRectF(0, 0, w, h), QBrush(g))
            dusk = (1 - sh) * 0.8
            if dusk > 0.01:
                p.save()
                p.translate(w * (0.85 if pp > 0.5 else 0.15), h)
                p.scale(w * 0.8, h * 0.5)
                rg = QRadialGradient(QPointF(0, 0), 1.0)
                rg.setColorAt(0, QColor(255, 140, 80, int(255 * 0.55 * dusk)))
                rg.setColorAt(0.7, QColor(255, 140, 80, 0))
                rg.setColorAt(1, QColor(255, 140, 80, 0))
                p.setBrush(QBrush(rg))
                p.drawRect(QRectF(-1, -1, 2, 2))
                p.restore()
        else:
            p.fillRect(QRectF(0, 0, w, h), QColor(2, 4, 15, int(255 * 0.45)))
        bx, by = (80 + pp * 840) * w / 1000.0, (520 - sh * 430) * h / 930.0
        c = QPointF(bx, by)
        if day:
            glow = QRadialGradient(c, 105)
            glow.setColorAt(0, QColor(255, 212, 121, 150))
            glow.setColorAt(0.33, QColor(255, 212, 121, 90))
            glow.setColorAt(1, QColor(255, 212, 121, 0))
            p.setBrush(QBrush(glow))
            p.drawEllipse(c, 105, 105)
            sg = QRadialGradient(c, 35)
            sg.setColorAt(0, QColor("#fffbe8"))
            sg.setColorAt(0.45, QColor("#ffd479"))
            sg.setColorAt(0.72, QColor(255, 180, 80, 0))
            sg.setColorAt(1, QColor(255, 180, 80, 0))
            p.setBrush(QBrush(sg))
            p.drawEllipse(c, 35, 35)
        else:
            glow = QRadialGradient(c, 53)
            glow.setColorAt(0.4, QColor(233, 246, 255, 90))
            glow.setColorAt(1, QColor(233, 246, 255, 0))
            p.setBrush(QBrush(glow))
            p.drawEllipse(c, 53, 53)
            disc = QPainterPath()
            disc.addEllipse(c, 23, 23)
            p.fillPath(disc, QColor("#b9c9d6"))
            p.save()
            p.setClipPath(disc)
            p.setBrush(QColor("#e9f6ff"))
            p.drawEllipse(QPointF(bx - 12, by - 4), 23, 23)
            p.restore()
        p.end()
        self.sky_key, self.sky_img = key, img
        return img

    STAR_S = 1.4

    def big_star(self, p, w, h):
        t0 = FX.get("star_t0")
        if t0 is None:
            return
        k = (time.monotonic() - t0) / self.STAR_S
        if k < 0 or k >= 1:
            return
        e = k * k * (3 - 2 * k) * 0.5 + k * k * 0.5          # ease in
        sx, sy = w * 0.96, h * 60 / 930.0
        dx, dy = -760 * w / 1000.0, 250 * h / 930.0
        x, y = sx + dx * e, sy + dy * e
        op = k / 0.08 if k < 0.08 else 1 - (k - 0.08) / 0.92
        ang = math.degrees(math.atan2(dy, dx))
        p.save()
        p.translate(x, y)
        p.rotate(ang)                                         # along the way it moves; the head in front
        g = QLinearGradient(0, 0, -260, 0)
        g.setColorAt(0, QColor(255, 246, 214, int(255 * op)))
        g.setColorAt(0.3, QColor(255, 255, 255, int(255 * op)))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        glow = QLinearGradient(0, 0, -260, 0)
        glow.setColorAt(0, QColor(255, 230, 160, int(150 * op)))
        glow.setColorAt(1, QColor(255, 230, 160, 0))
        p.setBrush(QBrush(glow))
        p.drawRoundedRect(QRectF(-260, -7, 266, 14), 7, 7)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(-260, -2, 262, 4), 2, 2)
        p.restore()

    def __call__(self, p, rect, t, game_focused=False):
        w, h = rect.width(), rect.height()
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        p.drawImage(QPointF(rect.x(), rect.y()), self._static(rect, dpr))
        if FX.get("effects"):
            p.drawImage(QPointF(rect.x(), rect.y()), self._sky(w, h, dpr, self.day_minute()))
        p.save()
        p.setClipPath(self.shape(rect), Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        for x, y, size, col, off, period in self.twinkle:
            k = 0.5 + 0.5 * math.cos(t / period * math.tau + off)       # 0..1
            k = k * k                                                   # long dim spells, short bright peaks
            cx, cy = x * w, y * h
            glow = QRadialGradient(QPointF(cx, cy), size * 2.6)
            c = QColor(col)
            c.setAlphaF(0.55 * k)
            c0 = QColor(col)
            c0.setAlphaF(0)
            glow.setColorAt(0, c)
            glow.setColorAt(1, c0)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(cx, cy), size * 2.6, size * 2.6)
            core = QColor(col)
            core.setAlphaF(0.08 + 0.92 * k)
            p.setBrush(core)
            p.drawEllipse(QPointF(cx, cy), size / 2, size / 2)
        self.comet(p, w, h, t)
        if FX.get("on"):
            self.big_star(p, w, h)
        p.restore()

    def dirty(self, rect, t, last_t):
        """The parts of the window that change between two frames: the twinkling stars and the comet.
        1.5.0: the whole window once a minute (the sky) and while the big shooting star crosses."""
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QRegion
        w, h = rect.width(), rect.height()
        minute = self.day_minute()
        t0 = FX.get("star_t0")
        star = t0 is not None and time.monotonic() - t0 < self.STAR_S + 0.2
        if minute != getattr(self, "dirty_minute", minute) or star:
            self.dirty_minute = minute
            return QRegion(QRect(0, 0, int(w), int(h)))
        self.dirty_minute = minute
        reg = QRegion()
        for x, y, size, _c, _o, _p in self.twinkle:
            r = int(size * 2.6) + 2
            reg += QRect(int(x * w) - r, int(y * h) - r, 2 * r, 2 * r)
        for tt in (t, last_t):
            box = self.comet_box(w, h, tt)
            if box:
                reg += box
        return reg

    @staticmethod
    def comet_box(w, h, t):
        from PySide6.QtCore import QRect
        k = (t % 9.0) / 9.0
        if k > 0.36:
            return None
        f = min(k, 0.35) / 0.35
        x0, y0 = -160 + w * (1150 / 960) * f, 70 + 370 * (w / 960) * f
        return QRect(int(x0) - 4, int(y0) - 4, 150 + 8, 60)

    @staticmethod
    def comet(p, w, h, t):
        k = (t % 9.0) / 9.0
        if k > 0.35:
            return
        f = k / 0.35
        alpha = min(1.0, f / 0.14) * (1 - f) * 0.95
        sx = w * (1150 / 960)
        x0, y0 = -160 + sx * f, 70 + 370 * (w / 960) * f
        p.save()
        p.translate(x0, y0)
        p.rotate(18)
        g = QLinearGradient(0, 0, 150, 0)
        c = QColor("#ffffff")
        c.setAlphaF(0)
        g.setColorAt(0, c)
        c2 = QColor("#ffffff")
        c2.setAlphaF(alpha)
        g.setColorAt(1, c2)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(0, -1, 150, 2), 1, 1)
        p.restore()

    def planet(self, p, h):
        cx, cy = -80 + 150, h + 95 - 150            # left -80, bottom -95, 300 x 300
        p.save()
        p.setOpacity(0.85)
        self.rings(p, cx, cy, back=True)
        g = QRadialGradient(QPointF(cx - 150 + 96, cy - 150 + 90), 300 * 0.75)
        for at, col in ((0, "#ffd8a8"), (0.35, "#e0789a"), (0.65, "#2f5fb0"), (1, "#0c1a3e")):
            g.setColorAt(at, QColor(col))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), 150, 150)
        shade = QRadialGradient(QPointF(cx - 40, cy - 40), 210)
        shade.setColorAt(0.55, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 150))
        p.setBrush(QBrush(shade))
        p.drawEllipse(QPointF(cx, cy), 150, 150)
        self.rings(p, cx, cy, back=False)
        p.restore()

    def rings(self, p, cx, cy, back):
        for d, width, (r, g, b, a) in self.RINGS:
            p.save()
            p.translate(cx, cy)
            p.rotate(-16)
            p.scale(1, 0.22)
            big = d
            p.setClipRect(QRectF(-big, -big, 2 * big, big) if back else QRectF(-big, 0, 2 * big, big))
            c = QColor(r, g, b)
            c.setAlphaF(a)
            p.setPen(QPen(c, width))
            p.setBrush(Qt.NoBrush)
            rad = (d - width) / 2
            p.drawEllipse(QPointF(0, 0), rad, rad)
            p.restore()

    @staticmethod
    def moonlet(p, w, h):
        cx, cy = w - 70 - 17, h - 80 + 17 - 60
        g = QRadialGradient(QPointF(cx - 5, cy - 7), 20)
        for at, col in ((0, "#e9f6ff"), (0.6, "#7ea0c8"), (1, "#253456")):
            g.setColorAt(at, QColor(col))
        p.save()
        p.setOpacity(0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), 17, 17)
        p.restore()


COSMOS = {
    "name": "Cosmos",
    "subnav_plain": True,          # 1.5.1 (Dec 1): no dark box behind the open sub-menu
    "qss": COSMOS_QSS,
    "help_css": COSMOS_HELP_CSS,
    "paint": CosmosSky(),
    "animated": True,
    "upgraded": True,
    "radius": 22,
    "caps": True,
    "head_spacing": 2.0,
    "title_spacing": 6.0,
    "palette": {"window": "#040a1a", "text": "#f4efff", "base": "#0b1630", "button": "#0e1e46",
                "highlight": "#8fb8ff", "hightext": "#061433", "muted": "#b3c8ea"},
    "c": {"accent": "#8fb8ff", "accent2": "#7ee8ff", "text": "#f4efff", "muted": "#b3c8ea",
          "on": "#6fe39a", "afk": "#ffd27a", "off": "#ff86b0", "good": "#7ee8c4", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "rgba(150,190,255,0.18)", "nudge": "#ffd479",
          "help_text": "#f4efff", "sun0": "#fff6d6", "sun1": "#ffd479", "sun2": "#ff9a4d", "moon": "#e9f6ff",
          "dot": "#b3c8ea", "dot_on": "#ffd479", "line0": "#7ee8ff", "line1": "#ff9ad0"},
    "side_width": 206,
    "side_head": True,
    "side_sub": "NAVIGATING THE 'VERSE",
    "nav_dots": True,
}

THEMES = {"KDE native": KDE_NATIVE, "Cosmos": COSMOS}


def get(name):
    """The theme by name; a theme not built yet falls back to KDE native. 1.5.0: KDE native follows KDE's own
    colour scheme (light or dark) and accent colour while theme effects are on."""
    t = THEMES.get(name) or KDE_NATIVE
    if t is KDE_NATIVE and FX.get("kde_follow", True):
        return kde_live()
    return t


# ---- 1.5.0 (Nov 29): KDE native follows KDE's colour scheme and accent colour ----
KDEGLOBALS = os.path.join(os.path.expanduser("~"), ".config", "kdeglobals")
KDE_DARK = [("#eff0f1", "#202326"), ("#ffffff", "#2a2e32"), ("#fcfcfc", "#31363b"), ("#fdfdfd", "#2d3136"),
            ("#f7f7f7", "#2a2e32"), ("#f2f4f5", "#2f3338"), ("#f2f3f4", "#2f3338"), ("#eef1f4", "#2f3338"),
            ("#e3e6e8", "#3a4046"), ("#dfe3e7", "#3a4046"), ("#e3edf6", "#26394a"), ("#dce6f0", "#26394a"),
            ("#c9ced3", "#4d5257"), ("#d5d9dc", "#4d5257"), ("#232629", "#fcfcfc"), ("#31363b", "#eff0f1"),
            ("#5d6a75", "#a1a9b1"), ("#9aa3ab", "#7f8c8d"), ("#8a939b", "#7f8c8d"), ("#a0a8ae", "#7f8c8d"),
            ("#b0b8bf", "#7f8c8d"), ("#1d2a36", "#dce6f0"),
            # 1.5.0 build: the light tints (nudge card, OFF lamps, problems, test tiles) in dark versions
            ("#fff4e0", "#4a3a1e"), ("#f2c4c9", "#5a2a31"), ("#6b1520", "#ffd0d5"), ("#fde8ea", "#4a2328"),
            ("#e6f5ec", "#1f3d2b"), ("#fff1dc", "#4a3a1e")]
KDE_BASE_ACCENT = "#1f6fae"
_KDE = {"mtime": None, "scheme": (False, None), "variants": {}}


def _kde_rgb(text):
    """'61,174,233' or '#3daee9' -> '#3daee9', else None."""
    text = (text or "").strip()
    if text.startswith("#") and len(text) in (7, 9):
        return "#" + text[-6:].lower()
    parts = [x.strip() for x in text.split(",")]
    if len(parts) >= 3:
        try:
            r, g, b = (max(0, min(255, int(x))) for x in parts[:3])
            return "#%02x%02x%02x" % (r, g, b)
        except ValueError:
            return None
    return None


def kde_scheme_from_text(text):
    """(dark, accent) from the text of ~/.config/kdeglobals: dark when the window background is dark; the accent
    is KDE's own accent colour ([General] AccentColor), else the selection colour; None if KDE gives none."""
    group, vals = None, {}
    for line in (text or "").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1]
            continue
        if "=" in line and group:
            k, v = line.split("=", 1)
            vals[(group, k.strip())] = v.strip()
    bg = _kde_rgb(vals.get(("Colors:Window", "BackgroundNormal")))
    dark = False
    if bg:
        c = QColor(bg)
        dark = (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) < 128
    acc = _kde_rgb(vals.get(("General", "AccentColor"))) or \
        _kde_rgb(vals.get(("Colors:Selection", "BackgroundNormal")))
    return dark, acc


def kde_scheme():
    """KDE's colour scheme, read again only when kdeglobals changes (the window asks about twice a second)."""
    try:
        mt = os.path.getmtime(KDEGLOBALS)
    except OSError:
        return (False, None)
    if mt != _KDE["mtime"]:
        try:
            with open(KDEGLOBALS, encoding="utf-8", errors="replace") as f:
                _KDE["scheme"] = kde_scheme_from_text(f.read())
        except OSError:
            _KDE["scheme"] = (False, None)
        _KDE["mtime"] = mt
    return _KDE["scheme"]


def kde_recolour(text, dark, acc):
    import re
    text = text.replace(KDE_BASE_ACCENT, "@ACC@")
    if dark:
        for a, b in KDE_DARK:
            text = re.sub(re.escape(a), "@@" + b[1:], text, flags=re.I)
        text = text.replace("@@", "#")
    return text.replace("@ACC@", acc)


def kde_accent_for(dark, acc):
    """The accent as KDE native uses it: KDE's own colour on a dark scheme; on a light scheme a colour that is
    too pale for text is made darker, so links and headings stay readable."""
    if not acc:
        return "#3daee9" if dark else KDE_BASE_ACCENT
    c = QColor(acc)
    if not dark and c.lightness() > 120:
        c = c.darker(100 + int((c.lightness() - 110) * 1.1))
    return c.name()


def _paint_kde_dark(p, rect, t, game_focused=False):
    p.fillRect(rect, QColor("#202326"))
    p.setPen(QPen(QColor("#4d5257"), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5))


def kde_variant(dark, acc):
    """KDE native in a light or dark scheme with an accent colour (cached)."""
    a2 = kde_accent_for(dark, acc)
    key = (bool(dark), a2)
    v = _KDE["variants"].get(key)
    if v is not None:
        return v
    if not dark and a2 == KDE_BASE_ACCENT:
        v = KDE_NATIVE
    else:
        v = dict(KDE_NATIVE)
        v["qss"] = kde_recolour(KDE_NATIVE["qss"], dark, a2)
        v["help_css"] = kde_recolour(KDE_NATIVE["help_css"], dark, a2)
        v["palette"] = {k: kde_recolour(x, dark, a2) for k, x in KDE_NATIVE["palette"].items()}
        v["c"] = {k: kde_recolour(x, dark, a2) for k, x in KDE_NATIVE["c"].items()}
        v["light"] = not dark
        if dark:
            v["paint"] = _paint_kde_dark
        v["name_colours"] = ("#fcfcfc" if dark else "#232629", a2)
    v["variant"] = key
    _KDE["variants"][key] = v
    return v


def kde_live():
    dark, acc = kde_scheme()
    return kde_variant(dark, acc)


# ==========================================================================
# Aurora Drift (one of the author's favourites): aurora curtains over an icy moon
# ==========================================================================

AURORA_QSS = """
QWidget { color: #effffa; font-family: "Nunito Sans", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #effffa; background: #04182a; border: 1px solid #5fe8c0; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid rgba(125,255,196,46); }
QLabel#title { font-family: "Josefin Sans"; font-size: 19px; font-weight: 300;
    color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7dffc4, stop:0.6 #8fdcff, stop:1 #b8c8ff); }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 15px; min-width: 30px; min-height: 26px;
    color: #d8fff0; background: transparent; padding: 0; border-radius: 13px; }
QPushButton#winbtn:hover { background: rgba(95,232,192,46); }
QPushButton#closebtn:hover { background: #d0466a; color: white; }
QFrame#sidebar { background: transparent; border-right: 1px solid rgba(125,255,196,77); }
QLabel#sidehead { font-family: "Josefin Sans"; font-weight: 600; font-size: 19px; color: #effffa; padding: 2px 8px 0 8px; }
QLabel#sidesub { font-family: "IBM Plex Mono"; font-size: 10px; font-weight: 600; color: #d8fff2; padding: 0 8px 14px 8px; }
QPushButton.nav { text-align: left; border: none; border-radius: 22px; padding: 0 12px 0 30px; min-height: 44px;
    font-family: "Josefin Sans"; font-weight: 800; font-size: 16px; color: #ffffff; background: transparent; }
QPushButton.nav:checked { background: rgba(95,232,192,41); border: 1px solid rgba(125,255,196,115); }
QPushButton.helpnav { text-align: left; font-family: "Nunito Sans"; font-weight: 800; font-size: 14px; color: #ffffff;
    border: none; border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px;
    min-height: 20px; }
QPushButton.helpnav:checked { border-left: 3px solid #7dffc4; background: transparent; color: #ffffff; }
QFrame.panel, QFrame.gadget { background: rgba(4,20,30,148); border: 1px solid rgba(125,255,196,77);
    border-radius: 16px; }
QFrame.card { background: rgba(4,20,30,148); border: 1px solid rgba(125,255,196,77); border-radius: 16px; }
QFrame.card[nudge="true"] { border: 1px solid #ffe08a; background: rgba(80,70,20,150); }
QLabel.head { font-family: "Josefin Sans"; font-weight: 600; font-size: 12px; color: #5fe8c0; }
QLabel.ghead { font-family: "Josefin Sans"; font-weight: 600; font-size: 12px; color: #5fe8c0; }
QLabel.pagehead { font-family: "Josefin Sans"; font-weight: 600; font-size: 17px; color: #8fdcff; }
QLabel.key { color: #a9d6cc; }
QLabel.dim { color: #a9d6cc; }
QLabel.cardtitle { font-family: "Josefin Sans"; font-weight: 600; font-size: 16px; }
QLabel.keycap { font-family: "IBM Plex Mono"; font-size: 14px; font-weight: 700; color: #7dffc4;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #14384a, stop:1 #0a2230);
    border: 1px solid #030e16; border-bottom: 6px solid #030e16; border-radius: 7px; padding: 3px 8px 0 8px;
    min-width: 40px; min-height: 28px; }
QLabel.corner { font-family: "Josefin Sans"; font-size: 14px; font-weight: 700; color: #ff8ea0; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "IBM Plex Mono"; font-size: 28px; color: #effffa; }
QLabel.gsub { color: #a9d6cc; font-size: 12px; }
QFrame.gdiv { background: rgba(255,255,255,36); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "IBM Plex Mono"; border: 1px solid rgba(125,255,196,77); border-bottom: 3px solid rgba(125,255,196,77);
    border-radius: 10px; font-size: 11px; font-weight: 700; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #7dffc4; border-color: #7dffc4; color: #02261a; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #d8fff0; border-radius: 14px; padding: 4px 6px; font-size: 11px; color: #d8fff0; }
QLabel.holdpill[st="on"] { background: #d8fff0; color: #02261a; border-style: solid; }
QPushButton { font-family: "Josefin Sans"; font-weight: 600; font-size: 12px; color: #effffa; background: transparent;
    border: 1px solid rgba(125,255,196,77); border-radius: 16px; padding: 7px 14px; }
QPushButton:hover { border-color: #5fe8c0; }
QPushButton:disabled { color: rgba(169,214,204,110); border-color: rgba(125,255,196,40); }
QPushButton:checked { background: #5fe8c0; color: #02261a; border-color: #5fe8c0; }
QPushButton#quit { color: #ff8ea0; border-color: rgba(255,142,160,110); }
QPushButton#estop { color: #ff8ea0; border-color: #ff8ea0; }
QPushButton#gbtn { font-size: 10px; padding: 6px 2px; }
QPushButton#primary { color: #02261a; border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7dffc4, stop:1 #8fdcff); }
QPushButton#primary:disabled { background: rgba(95,232,192,60); color: rgba(2,38,26,140); }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(120,20,50,190); border: 1px solid #ff8ea0; border-radius: 12px; }
QFrame#toast { background: rgba(4,24,42,235); border: 1px solid #5fe8c0; border-radius: 12px; }
QLabel#toasttext { color: #effffa; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #effffa; background: transparent; border: none;
    selection-background-color: #5fe8c0; selection-color: #02261a; }
QPlainTextEdit { font-family: "IBM Plex Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #effffa; background: rgba(10,34,48,160); border: 1px solid rgba(125,255,196,110);
    border-radius: 6px; padding: 5px 8px; font-size: 13px; selection-background-color: #5fe8c0;
    selection-color: #02261a; }
QComboBox QAbstractItemView { color: #effffa; background: #04182a; selection-background-color: #5fe8c0;
    selection-color: #02261a; border: 1px solid #5fe8c0; }
QTableWidget { color: #effffa; background: rgba(4,20,30,170); border: 1px solid rgba(125,255,196,77);
    border-radius: 10px; gridline-color: rgba(125,255,196,46); font-size: 13px; }
QHeaderView::section { font-family: "Josefin Sans"; font-weight: 600; font-size: 12px; color: #effffa;
    background: rgba(10,40,52,210); border: none; border-bottom: 1px solid rgba(125,255,196,77); padding: 8px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid rgba(125,255,196,77); border-radius: 12px; }
QFrame.tile[st="ok"] { background: rgba(20,80,60,140); border: 1px solid #7dffc4; }
QFrame.tile[st="stutter"] { background: rgba(80,70,20,140); border: 1px solid #ffe08a; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed rgba(125,255,196,60); }
QSlider::groove:horizontal { height: 4px; background: rgba(125,255,196,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7dffc4, stop:1 #8fdcff);
    border-radius: 2px; }
QSlider::handle:horizontal { background: #effffa; border: 2px solid #5fe8c0; width: 14px; margin: -7px 0;
    border-radius: 9px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #5fe8c0; border-radius: 5px;
    background: rgba(10,34,48,160); }
QCheckBox::indicator:hover { border-color: #7dffc4; }
QCheckBox::indicator:checked { background: #5fe8c0; border-color: #5fe8c0; image: url(@CHECKDARK@); }
QFrame#holdbar { background: rgba(10,34,48,160); border: 1px solid #5fe8c0; border-radius: 14px; }
QFrame#holdbar[on="true"] { background: rgba(95,232,192,215); }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #02261a; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(95,232,192,90); border-radius: 3px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #04182a; }
QMessageBox { background: #04182a; }
"""

AURORA_HELP_CSS = """
h3 { font-family: "Josefin Sans"; color: #8fdcff; font-size: 17px; font-weight: 600; text-transform: uppercase; }
h4 { font-family: "Josefin Sans"; color: #5fe8c0; font-size: 13px; font-weight: 600; margin-top: 26px;
     margin-bottom: 6px; text-transform: uppercase; }
p, li, td { font-size: 14px; color: #effffa; }
b { color: #ffffff; }
i { color: #8fdcff; }
code { font-family: "IBM Plex Mono"; color: #7dffc4; background-color: #0a2230; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


class AuroraSky:
    """Night sky with stars, three aurora curtains swaying on the left, and the icy ground of a moon along
    the bottom (cracks, craters, frost that glitters, a glow from the aurora). Still parts are cached; each
    frame draws the curtains, the ground on top of them, and the twinkles (Nov 20 lesson from Cosmos)."""

    MOCK_W, MOCK_H = 952.0, 620.0            # the mockup window the positions come from
    STAR_COLOURS = ["#ffffff", "#ffe9c7", "#dfe8ff", "#d8e6ff"]
    # left, top, width, height, period s, direction, stripes (on, off) or None, gradient stops
    CURTAINS = [
        (-120, 40, 560, 520, 9.0, 1, (18, 12),
         [(0, (80, 255, 170, 0)), (0.10, (80, 255, 170, 0)), (0.55, (80, 255, 170, 0.55)),
          (0.80, (40, 200, 255, 0.25)), (1, (40, 200, 255, 0))]),
        (40, 0, 480, 520, 12.0, -1, (12, 14),
         [(0, (60, 220, 255, 0)), (0.50, (60, 220, 255, 0.45)), (0.80, (60, 120, 255, 0.20)), (1, (60, 120, 255, 0))]),
        (-200, 120, 420, 520, 15.0, 1, None,
         [(0, (140, 255, 200, 0)), (0.55, (140, 255, 200, 0.40)), (1, (140, 255, 200, 0))]),
    ]
    LINEAE = [(180, 30, 620, 90, -4, (150, 104, 82, 0.55), 2.0), (520, 48, 540, 70, 5, (130, 90, 75, 0.45), 2.0),
              (330, 70, 700, 110, -2, (160, 115, 95, 0.40), 1.5)]
    CRATERS = [(250, 30, 58, 19), (360, 22, 30, 10), (470, 44, 74, 24), (610, 26, 40, 13), (720, 52, 90, 29),
               (840, 34, 46, 15), (980, 40, 64, 20), (1080, 60, 36, 12), (560, 70, 24, 8), (300, 64, 40, 13)]
    RIDGE = [(0, 100), (6, 40), (9, 70), (14, 25), (19, 60), (24, 35), (30, 80), (36, 30), (41, 55), (47, 20), (53, 50),
             (58, 28), (64, 65), (70, 32), (76, 58), (82, 26), (88, 62), (94, 38), (100, 70), (100, 100)]

    def __init__(self):
        rnd = random.Random(2024)
        self.still = [(rnd.random(), rnd.random() * 0.8, rnd.choice((0.6, 0.9, 1.2, 1.6)), rnd.choice(self.STAR_COLOURS))
                      for _ in range(110)]
        self.twinkle = [(rnd.random(), rnd.random() * 0.75, rnd.uniform(2.0, 2.8), rnd.choice(self.STAR_COLOURS),
                         rnd.random() * math.tau, rnd.uniform(2.4, 5.0)) for _ in range(20)]
        self.sparkle = [(rnd.uniform(240, 1170), rnd.uniform(6, 106), rnd.random() * math.tau, rnd.uniform(3.0, 5.0))
                        for _ in range(40)]
        self.back = self.ground = self.glow = None
        self.key = None
        self.curtain_imgs = None
        self.layer = None                    # the curtains, composed at a third of the size
        self.layer_t = None
    CURTAIN_STEP = 1 / 15.0                 # smooth, every frame (Nov 20: fine as long as the game pays nothing)
    LAYER_SCALE = 3

    # ---------- geometry ----------
    def ground_box(self, w, h):
        """The ground: an ellipse 1.47 window-widths wide whose top sits 105 px above the window's bottom."""
        sx = w / self.MOCK_W
        return QRectF(-200 * sx, h - 105, 1400 * sx, 600)

    def curtain_transform(self, i, w, h, t):
        from PySide6.QtGui import QTransform
        left, top, cw, ch, period, direction, _s, _g = self.CURTAINS[i]
        sy = (h - 105) / (self.MOCK_H - 105)
        v = (1 - math.cos(direction * t / period * math.tau)) / 2          # 0..1..0, eased
        skew = math.radians(-8 + 16 * v)
        ox, oy = left + cw / 2 + 40 * v, (top + ch) * sy                   # bottom centre, as in the mockup
        tr = QTransform()
        tr.translate(ox, oy)
        tr.shear(-math.tan(skew), 0)
        tr.translate(-cw / 2, -ch * sy)
        tr.scale(1, sy)
        return tr

    # ---------- cached layers ----------
    def _build(self, w, h, dpr):
        from PySide6.QtGui import QImage, QPainter, QPolygonF
        key = (w, h, dpr)
        if key == self.key:
            return
        self.key = key

        def new_image():
            img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.transparent)
            return img

        shape = self.shape(QRectF(0, 0, w, h))
        # back: sky gradient and still stars
        back = new_image()
        p = QPainter(back)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(shape)
        g = QLinearGradient(0, 0, 0, h)
        for at, col in ((0, "#020a14"), (0.55, "#04182a"), (1, "#0a2236")):
            g.setColorAt(at, QColor(col))
        p.fillRect(QRectF(0, 0, w, h), QBrush(g))
        p.setPen(Qt.NoPen)
        for x, y, size, col in self.still:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x * w, y * h), size / 2 + 0.3, size / 2 + 0.3)
        p.end()
        self.back = back

        # curtains: drawn small and scaled up smoothly, which gives the soft blur of the mockup
        self.curtain_imgs = []
        for left, top, cw, ch, _p, _d, stripes, stops in self.CURTAINS:
            k = 6
            small = QImage(max(1, cw // k), max(1, ch // k), QImage.Format_ARGB32_Premultiplied)
            small.fill(Qt.transparent)
            q = QPainter(small)
            q.setRenderHint(QPainter.Antialiasing)
            sw, sh = small.width(), small.height()
            path = QPainterPath()                                  # rounded top (border-radius 50% 50% 0 0)
            path.moveTo(0, sh)
            path.lineTo(0, sh / 2)
            path.arcTo(QRectF(0, 0, sw, sh), 180, -180)
            path.lineTo(sw, sh)
            path.closeSubpath()
            lg = QLinearGradient(0, 0, 0, sh)
            for at, (r, gg, b, a) in stops:
                c = QColor(r, gg, b)
                c.setAlphaF(a)
                lg.setColorAt(at, c)
            q.fillPath(path, QBrush(lg))
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)    # soft sides, like the blur
            side = QLinearGradient(0, 0, sw, 0)
            side.setColorAt(0, QColor(0, 0, 0, 0))
            side.setColorAt(0.18, QColor(0, 0, 0, 255))
            side.setColorAt(0.82, QColor(0, 0, 0, 255))
            side.setColorAt(1, QColor(0, 0, 0, 0))
            q.fillRect(QRectF(0, 0, sw, sh), QBrush(side))
            q.setCompositionMode(QPainter.CompositionMode_SourceOver)
            if stripes:                                            # the rays
                on, off = stripes
                q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
                x = 0.0
                while x < sw:
                    q.fillRect(QRectF(x, 0, on / k, sh), QColor(0, 0, 0, 255))
                    q.fillRect(QRectF(x + on / k, 0, off / k, sh), QColor(0, 0, 0, 90))
                    x += (on + off) / k
            q.end()
            self.curtain_imgs.append(small.scaled(cw, ch, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))

        # ground (drawn over the curtains every frame)
        ground = new_image()
        p = QPainter(ground)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(shape)
        box = self.ground_box(w, h)
        sx = box.width() / 1400
        ell = QPainterPath()
        ell.addEllipse(box)
        p.setClipPath(ell, Qt.IntersectClip)
        p.save()
        p.translate(box.center().x(), box.top())
        p.scale(980 * sx, 180)
        rg = QRadialGradient(QPointF(0, 0), 1.0)
        for at, col in ((0, "#dfeef6"), (0.18, "#b4cbd9"), (0.40, "#7d97ab"), (0.62, "#46607a"), (0.85, "#1b2e42"),
                        (1, "#1b2e42")):
            rg.setColorAt(at, QColor(col))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(rg))
        p.drawRect(QRectF(-2, -1, 4, 6))
        p.restore()
        poly = QPolygonF([QPointF(box.left() + box.width() * x / 100, box.top() + 40 * y / 100) for x, y in self.RIDGE])
        rl = QLinearGradient(0, box.top(), 0, box.top() + 40)
        rl.setColorAt(0, QColor(255, 255, 255, 140))
        rl.setColorAt(1, QColor(200, 225, 240, 0))
        p.setOpacity(0.55)
        p.setBrush(QBrush(rl))
        p.drawPolygon(poly)
        p.setOpacity(1)
        p.setBrush(Qt.NoBrush)
        for lx, ly, lw, lh, rot, (r, gg, b, a), width in self.LINEAE:
            c = QColor(r, gg, b)
            c.setAlphaF(a)
            p.save()
            p.translate(box.left() + (lx + lw / 2) * sx, box.top() + ly + lh / 2)
            p.rotate(rot)
            p.setPen(QPen(c, width))
            p.drawArc(QRectF(-lw * sx / 2, -lh / 2, lw * sx, lh), 30 * 16, 120 * 16)
            p.restore()
        p.setPen(Qt.NoPen)
        for cx, cy, cw, chh in self.CRATERS:
            rect = QRectF(box.left() + cx * sx, box.top() + cy, cw * sx, chh)
            cg = QRadialGradient(QPointF(rect.center().x(), rect.top() + rect.height() * 0.6), rect.width() / 2)
            for at, col in ((0, (30, 50, 70, 0.65)), (0.55, (70, 95, 115, 0.5)), (0.72, (235, 245, 250, 0.75)),
                            (0.78, (235, 245, 250, 0)), (1, (235, 245, 250, 0))):
                c = QColor(*col[:3])
                c.setAlphaF(col[3])
                cg.setColorAt(at, c)
            p.save()
            p.translate(rect.center())
            p.scale(1, rect.height() / rect.width())
            p.translate(-rect.center())
            p.setBrush(QBrush(cg))
            p.drawEllipse(QPointF(rect.center().x(), rect.center().y()), rect.width() / 2, rect.width() / 2)
            p.restore()
        p.setClipping(False)
        p.setClipPath(shape)
        p.setPen(QPen(QColor(220, 255, 245, 200), 1.2))           # the bright rim where ice meets sky
        p.setBrush(Qt.NoBrush)
        p.drawArc(box, 0, 180 * 16)
        p.end()
        self.ground = ground
        # the aurora's glow on the ice, drawn once; each frame only fades it
        glow = new_image()
        p = QPainter(glow)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(shape)
        ell = QPainterPath()
        ell.addEllipse(box)
        p.setClipPath(ell, Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        for fx, fw, col in ((0.25, 0.45, (110, 255, 190, 0.28)), (0.60, 0.40, (80, 220, 255, 0.20))):
            p.save()
            p.translate(box.left() + box.width() * fx, box.top())
            p.scale(box.width() * fw, 120)
            gg = QRadialGradient(QPointF(0, 0), 1.0)
            c = QColor(*col[:3])
            c.setAlphaF(col[3])
            c0 = QColor(*col[:3])
            c0.setAlphaF(0)
            gg.setColorAt(0, c)
            gg.setColorAt(0.7, c0)
            gg.setColorAt(1, c0)
            p.setBrush(QBrush(gg))
            p.drawEllipse(QPointF(0, 0), 1.0, 1.0)
            p.restore()
        p.end()
        self.glow = glow
        self.layer_t = None

    @staticmethod
    def shape(r):
        path = QPainterPath()
        path.addRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 16.0, 16.0)
        return path

    # ---------- each frame ----------
    def __call__(self, p, rect, t, game_focused=False):
        w, h = rect.width(), rect.height()
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        self._build(w, h, dpr)
        p.drawImage(QPointF(0, 0), self.back)
        p.save()                      # no per-frame clipping: the cached layers are already rounded
        p.setPen(Qt.NoPen)
        for x, y, size, col, off, period in self.twinkle:
            k = 0.5 + 0.5 * math.cos(t / period * math.tau + off)
            k = k * k
            cx, cy = x * w, y * h
            glow = QRadialGradient(QPointF(cx, cy), size * 2.6)
            c = QColor(col)
            c.setAlphaF(0.5 * k)
            c0 = QColor(col)
            c0.setAlphaF(0)
            glow.setColorAt(0, c)
            glow.setColorAt(1, c0)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(cx, cy), size * 2.6, size * 2.6)
            core = QColor(col)
            core.setAlphaF(0.08 + 0.92 * k)
            p.setBrush(core)
            p.drawEllipse(QPointF(cx, cy), size / 2, size / 2)
        from PySide6.QtGui import QPainter as _P
        layer = self._layer(w, h, t)
        p.setCompositionMode(_P.CompositionMode_Screen)
        p.setRenderHint(_P.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, w, h), layer)
        p.setRenderHint(_P.SmoothPixmapTransform, False)
        p.setCompositionMode(_P.CompositionMode_SourceOver)
        p.drawImage(QPointF(0, 0), self.ground)
        # aurora glow on the ice, pulsing, and the frost glittering
        box = self.ground_box(w, h)
        p.setOpacity(0.7 + 0.3 * (1 - math.cos(self.curtain_time(t) / 9.0 * math.tau)) / 2)
        p.setCompositionMode(_P.CompositionMode_Screen)
        p.drawImage(QPointF(0, 0), self.glow)
        p.setCompositionMode(_P.CompositionMode_SourceOver)
        p.setOpacity(1)
        sx = box.width() / 1400
        for gx, gy, off, period in self.sparkle:
            k = 0.5 + 0.5 * math.cos(t / period * math.tau + off)
            c = QColor(255, 255, 255)
            c.setAlphaF(0.15 + 0.75 * k * k)
            p.setBrush(c)
            p.drawEllipse(QPointF(box.left() + gx * sx, box.top() + gy), 1.0, 1.0)
        p.restore()
        p.setClipping(False)
        p.setPen(QPen(qc("rgba(125,255,196,0.40)"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), 16.0, 16.0)

    def curtain_time(self, t):
        return math.floor(t / self.CURTAIN_STEP) * self.CURTAIN_STEP

    def _layer(self, w, h, t):
        """The three curtains, composed at a third of the size (they are soft anyway) and only when they
        have moved (5 times a second)."""
        from PySide6.QtGui import QImage, QPainter
        ct = self.curtain_time(t)
        k = self.LAYER_SCALE
        if self.layer is not None and self.layer_t == ct and self.layer.width() == max(1, int(w / k)):
            return self.layer
        img = QImage(max(1, int(w / k)), max(1, int(h / k)), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.SmoothPixmapTransform)
        q.scale(1 / k, 1 / k)
        q.setCompositionMode(QPainter.CompositionMode_Screen)
        for i, cimg in enumerate(self.curtain_imgs):
            q.save()
            q.setTransform(self.curtain_transform(i, w, h, ct), True)
            q.drawImage(QPointF(0, 0), cimg)
            q.restore()
        q.resetTransform()                                   # round the corners once, here
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        q.setRenderHint(QPainter.Antialiasing)
        q.fillPath(self.shape(QRectF(0, 0, w / k, h / k)), QColor(0, 0, 0, 255))
        q.end()
        self.layer, self.layer_t = img, ct
        return img

    def dirty(self, rect, t, last_t):
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QRegion
        w, h = rect.width(), rect.height()
        reg = QRegion()
        for x, y, size, _c, _o, _p in self.twinkle:
            r = int(size * 2.6) + 2
            reg += QRect(int(x * w) - r, int(y * h) - r, 2 * r, 2 * r)
        box = self.ground_box(w, h)
        sx = box.width() / 1400
        for gx, gy, _o, _p in self.sparkle:
            reg += QRect(int(box.left() + gx * sx) - 2, int(box.top() + gy) - 2, 4, 4)
        if self.curtain_time(t) != self.curtain_time(last_t):       # the curtains and the ice glow moved
            for i, (_l, _t, cw, ch, *_rest) in enumerate(self.CURTAINS):
                for tt in (t, last_t):
                    reg += self.curtain_transform(i, w, h, self.curtain_time(tt)).mapRect(
                        QRectF(0, 0, cw, ch)).toAlignedRect().adjusted(-4, -4, 4, 4)
            reg += QRect(0, int(box.top()) - 2, int(w), 125)
        return reg & QRect(0, 0, int(w), int(h))


AURORA = {
    "name": "Aurora Drift",
    # 1.5.1 (Dec 1): the box behind Settings matches the one behind Help (the aurora is dimmer up there,
    # so the same tint looked darker): a lighter tint for the Settings group only
    "subnav_tint": {"Settings": "rgba(0,0,0,92)"},
    "qss": AURORA_QSS,
    "help_css": AURORA_HELP_CSS,
    "paint": AuroraSky(),
    "animated": True,
    "upgraded": True,
    "radius": 16,
    "caps": True,
    "head_spacing": 3.0,
    "title_spacing": 10.0,
    "palette": {"window": "#04182a", "text": "#effffa", "base": "#04182a", "button": "#0a2230",
                "highlight": "#5fe8c0", "hightext": "#02261a", "muted": "#a9d6cc"},
    "c": {"accent": "#5fe8c0", "accent2": "#8fdcff", "text": "#effffa", "muted": "#a9d6cc",
          "on": "#6fe39a", "afk": "#7dffc4", "off": "#ff8ea0", "good": "#7dffc4", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "rgba(125,255,196,0.18)", "nudge": "#ffe08a",
          "wave0": "#7dffc4", "wave1": "#8fdcff", "hill": "#3c5468", "help_text": "#effffa",
          "dot": "#5fe8c0", "dot_on": "#7dffc4", "line0": "#7dffc4", "line1": "#8fdcff"},
    "badge": (125, 255, 196),
    "side_width": 224,
    "side_head": True,
    "side_sub": "UNDER THE LIGHTS",
    "nav_dots": "tick",
    "outline_text": True,
    "dial": "wave",
}

THEMES["Aurora Drift"] = AURORA


# ==========================================================================
# Gaming: dark esports dashboard, neon green, cut corners, tabs across the top. No moving background.
# ==========================================================================

GAMING_QSS = """
QWidget { color: #e6eaee; font-family: "Inter", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #e6eaee; background: #14181d; border: 1px solid #2ef2a8; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid #1a1f25; }
QLabel#title { font-family: "Chakra Petch"; font-size: 18px; font-weight: 700; color: #2ef2a8; }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 24px;
    color: #a9b2bb; background: transparent; padding: 0; }
QPushButton#winbtn:hover { background: #1b2027; color: #ffffff; }
QPushButton#closebtn:hover { background: #ff5a76; color: #1a0306; }
QFrame#topbar { background: #0f1215; border-bottom: 1px solid #1a1f25; }
QLabel#brand { font-family: "Chakra Petch"; font-weight: 700; font-size: 22px; color: #ffffff; }
QPushButton.nav { font-family: "Chakra Petch"; font-weight: 600; font-size: 14px; color: #9aa4ad;
    background: transparent; border: none; border-bottom: 3px solid transparent; border-radius: 0;
    padding: 0 12px; min-height: 55px; max-height: 55px; }
QPushButton.nav:hover { color: #ffffff; }
QPushButton.nav:checked { color: #ffffff; background: transparent; border-bottom: 3px solid #2ef2a8; }
QPushButton.nav[compact="true"] { padding: 0 7px; }
QPushButton.helpnav { text-align: left; font-family: "Inter"; font-size: 13px; color: #a9b2bb; border: none;
    border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px;
    min-height: 18px; }
QPushButton.helpnav:hover { color: #ffffff; }
QPushButton.helpnav:checked { border-left: 3px solid #2ef2a8; background: #14181d; color: #ffffff; font-weight: 600; }
QFrame.panel, QFrame.gadget { background: #14181d; border: 1px solid #232a31; border-radius: 0; }
QFrame.card { background: transparent; border: none; }
QLabel.head { font-family: "Chakra Petch"; font-weight: 600; font-size: 15px; color: #ffffff; }
QLabel.ghead { font-family: "Chakra Petch"; font-weight: 600; font-size: 12px; color: #2ef2a8; }
QLabel.pagehead { font-family: "Chakra Petch"; font-weight: 600; font-size: 17px; color: #ffffff; }
QLabel.key { color: #9aa4ad; }
QLabel.dim { color: #a9b2bb; font-size: 13px; }
QLabel.cardtitle { font-family: "Chakra Petch"; font-weight: 700; font-size: 20px; color: #ffffff; }
QLabel.keycap { font-family: "JetBrains Mono"; font-size: 14px; font-weight: 700; color: #2ef2a8;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2b323a, stop:1 #1a1f25);
    border: 1px solid #0c0f12; border-bottom: 6px solid #0c0f12; border-radius: 7px; padding: 3px 8px 0 8px;
    min-width: 40px; min-height: 28px; }
QLabel.corner { font-family: "Chakra Petch"; font-size: 14px; font-weight: 700; color: #ff5a76; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "JetBrains Mono"; font-size: 26px; color: #ffffff; }
QLabel.gsub { color: #9aa4ad; font-size: 12px; }
QFrame.gdiv { background: rgba(255,255,255,30); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "JetBrains Mono"; border: 1px solid #232a31; border-bottom: 3px solid #232a31;
    border-radius: 5px; font-size: 11px; font-weight: 700; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #2ef2a8; border-color: #2ef2a8; color: #04140c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #5b6670; border-radius: 0; padding: 5px 4px; font-size: 11px; color: #e6eaee;
    background: #14181d; }
QLabel.holdpill[st="on"] { background: #e6eaee; color: #0c0e11; border-style: solid; border-color: #e6eaee; }
QPushButton { font-family: "Chakra Petch"; font-weight: 600; font-size: 13px; color: #e6eaee; background: #1b2027;
    border: 1px solid #39424c; border-radius: 0; padding: 8px 14px; }
QPushButton:hover { border-color: #2ef2a8; }
QPushButton:disabled { color: #5b6670; border-color: #262d34; }
QPushButton:checked { background: #2ef2a8; color: #05110c; border-color: #2ef2a8; }
QPushButton#quit { color: #ff5a76; border-color: #5a2733; background: transparent; padding: 4px 10px; font-size: 11px; }
QPushButton#quit:hover { border-color: #ff5a76; }
QPushButton#estop { color: #ff5a76; border-color: #5a2733; background: transparent; font-size: 11px; padding: 5px 10px; }
QPushButton#estop:hover { border-color: #ff5a76; }
QPushButton#gbtn { font-size: 11px; padding: 5px 10px; }
QPushButton#primary { background: #2ef2a8; color: #05110c; border: 1px solid #2ef2a8; }
QPushButton#primary:hover { background: #8bffd1; border-color: #8bffd1; }
QPushButton#primary:disabled { background: #1d4d3c; color: #0c2a20; border-color: #1d4d3c; }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: #2a0f15; border: 1px solid #ff5a76; }
QFrame#toast { background: #14181d; border: 1px solid #2ef2a8; border-radius: 0; }
QLabel#toasttext { color: #e6eaee; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #e6eaee; background: transparent; border: none;
    selection-background-color: #2ef2a8; selection-color: #05110c; }
QPlainTextEdit { font-family: "JetBrains Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #e6eaee; background: #0f1215; border: 1px solid #39424c; border-radius: 4px;
    padding: 5px 8px; font-size: 13px; selection-background-color: #2ef2a8; selection-color: #05110c; }
QLineEdit:focus, QComboBox:focus { border-color: #2ef2a8; }
QComboBox QAbstractItemView { color: #e6eaee; background: #14181d; selection-background-color: #2ef2a8;
    selection-color: #05110c; border: 1px solid #2ef2a8; }
QTableWidget { color: #e6eaee; background: #14181d; border: 1px solid #232a31; gridline-color: #1f252c;
    font-size: 13px; }
QHeaderView::section { font-family: "Chakra Petch"; font-weight: 600; font-size: 13px; color: #ffffff;
    background: #1b2027; border: none; border-bottom: 1px solid #232a31; padding: 8px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: #1b2027; border: 1px solid #39424c; border-radius: 0; }
QFrame.tile[st="ok"] { background: #0f2a20; border: 1px solid #2ef2a8; }
QFrame.tile[st="stutter"] { background: #2a2210; border: 1px solid #ffb547; }
QFrame.tile[st="grey"] { background: #0f1215; border: 1px dashed #39424c; }
QSlider::groove:horizontal { height: 4px; background: #232a31; }
QSlider::sub-page:horizontal { background: #2ef2a8; }
QSlider::handle:horizontal { background: #2ef2a8; border: 2px solid #0c0e11; width: 12px; margin: -7px 0; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #39424c; border-radius: 2px; background: #0f1215; }
QCheckBox::indicator:hover { border-color: #2ef2a8; }
QCheckBox::indicator:checked { background: #2ef2a8; border-color: #2ef2a8; image: url(@CHECKDARK@); }
QFrame#holdbar { background: #0f1215; border: 1px solid #2ef2a8; }
QFrame#holdbar[on="true"] { background: #2ef2a8; }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #05110c; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #39424c; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #2ef2a8; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #0c0e11; }
QMessageBox { background: #0c0e11; }
"""

GAMING_HELP_CSS = """
h3 { font-family: "Chakra Petch"; color: #ffffff; font-size: 19px; font-weight: 700; }
h4 { font-family: "Chakra Petch"; color: #2ef2a8; font-size: 14px; font-weight: 600; margin-top: 26px;
     margin-bottom: 6px; text-transform: uppercase; }
p, li, td { font-size: 14px; color: #d3d9de; }
b { color: #ffffff; }
i { color: #8bffd1; }
code { font-family: "JetBrains Mono"; color: #2ef2a8; background-color: #0c0e11; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


GAMING_STRIP = [40]           # height of the title strip; the window sets it to where the title bar ends


def paint_gaming(p, rect, t, game_focused=False):
    """Still background: the dark window with a thin border and rounded corners, and the darker title
    strip. Nothing moves, so it costs nothing between repaints."""
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    path = QPainterPath()
    path.addRoundedRect(r, 10, 10)
    p.fillPath(path, QColor("#0c0e11"))
    p.save()
    p.setClipPath(path)
    p.fillRect(QRectF(r.left(), r.top(), r.width(), GAMING_STRIP[0]), QColor("#08090b"))
    p.restore()
    p.setPen(QPen(QColor("#232a31"), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


GAMING = {
    "name": "Gaming",
    "qss": GAMING_QSS,
    "help_css": GAMING_HELP_CSS,
    "paint": paint_gaming,
    "animated": False,
    "upgraded": True,
    "radius": 0,
    "caps": True,
    "head_spacing": 1.5,
    "title_spacing": 3.0,
    "palette": {"window": "#0c0e11", "text": "#e6eaee", "base": "#0f1215", "button": "#1b2027",
                "highlight": "#2ef2a8", "hightext": "#05110c", "muted": "#9aa4ad"},
    "c": {"accent": "#2ef2a8", "accent2": "#8bffd1", "text": "#ffffff", "muted": "#9aa4ad",
          "on": "#6fe39a", "afk": "#2ef2a8", "off": "#ff5a76", "good": "#2ef2a8", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "#232a31", "nudge": "#ffb547",
          "card": "#14181d", "card_edge": "#232a31", "card_nudge": "#1d1910", "help_text": "#d3d9de"},
    "badge": (255, 181, 71),
    "badge_text": "#1a1000",
    "badge_radius": 0,
    "topnav": True,            # tabs across the top instead of a sidebar
    "brand": "VERSE<span style='color:#2ef2a8'>BIND</span>",
    "chamfer": 18,             # the cards' cut corners (top right and bottom left)
    "dial": "ring",
    "scroll_side": True,       # scroll dial with its state beside it (not one of the centred ones, Nov 19)
    "gbtn_centre": True,       # Open test screen centred under Device health (Nov 19)
    "cardtitle_case": True,    # card titles keep normal case; headings, tabs and buttons are capitals
    "mono": "JetBrains Mono",
    "key_col_mono": True,
}

THEMES["Gaming"] = GAMING


# ==========================================================================
# Sci-fi cockpit: a ship's console. Navy with a faint blueprint grid, cyan lines, amber readouts,
# corner brackets on cards and panels, numbered menu. No moving background.
# ==========================================================================

SCIFI_QSS = """
QWidget { color: #d6ecf7; font-family: "Inter", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #d6ecf7; background: #071a2b; border: 1px solid #5fd8ff; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid #12324a; }
QLabel#title { font-family: "Oxanium"; font-size: 18px; font-weight: 700; color: #5fd8ff; }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 24px;
    color: #8fc6de; background: transparent; padding: 0; }
QPushButton#winbtn:hover { background: rgba(95,216,255,26); color: #ffffff; }
QPushButton#closebtn:hover { background: #ff6b6b; color: #1a0306; }
QFrame#sidebar { background: rgba(3,9,18,180); border-right: 1px solid #12324a; }
QLabel#sidehead { font-family: "Oxanium"; font-weight: 700; font-size: 20px; color: #ffffff; padding: 2px 8px 0 8px; }
QLabel#sidesub { font-family: "Share Tech Mono"; font-size: 11px; color: #6fa9c4; padding: 0 8px 14px 8px; }
QPushButton.nav { text-align: left; font-family: "Oxanium"; font-weight: 600; font-size: 13px; color: #8fc6de;
    background: transparent; border: 1px solid transparent; border-radius: 0; padding: 0 10px 0 38px; min-height: 38px; }
QPushButton.nav:hover { color: #ffffff; border-color: #12324a; }
QPushButton.nav:checked { color: #02101a; background: #5fd8ff; border-color: #5fd8ff; }
QPushButton.helpnav { text-align: left; font-family: "Share Tech Mono"; font-size: 13px; color: #8fc6de;
    border: 1px solid transparent; border-radius: 0; background: transparent; padding: 7px 10px; min-height: 18px; }
QPushButton.helpnav:hover { color: #ffffff; border-color: #12324a; }
QPushButton.helpnav:checked { color: #ffb547; border: 1px solid #ffb547; background: transparent; }
QFrame.panel, QFrame.card { background: rgba(8,24,40,217); border: 1px solid #1b4561; border-radius: 0; }
QFrame.gadget { background: rgba(8,24,40,217); border: 1px solid #1b4561; border-radius: 0; }
QFrame.card[nudge="true"] { border: 1px solid #ffb547; background: rgba(40,28,8,230); }
QLabel.head { font-family: "Oxanium"; font-weight: 600; font-size: 13px; color: #5fd8ff; }
QLabel.ghead { font-family: "Oxanium"; font-weight: 600; font-size: 12px; color: #5fd8ff; }
QLabel.pagehead { font-family: "Oxanium"; font-weight: 600; font-size: 17px; color: #ffffff; }
QLabel.key { color: #7fb3cc; font-family: "Share Tech Mono"; font-size: 13px; }
QLabel.dim { color: #9cc3d6; font-size: 13px; }
QLabel.cardtitle { font-family: "Oxanium"; font-weight: 700; font-size: 19px; color: #ffffff; }
QLabel.cardline { font-family: "Share Tech Mono"; font-size: 14px; color: #ffb547; }
QLabel.keycap { font-family: "Share Tech Mono"; font-size: 14px; font-weight: 700; color: #5fd8ff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #12304a, stop:1 #0a1c2c);
    border: 1px solid #040b13; border-bottom: 6px solid #040b13; border-radius: 7px; padding: 3px 8px 0 8px;
    min-width: 40px; min-height: 28px; }
QLabel.corner { font-family: "Share Tech Mono"; font-size: 15px; color: #ff6b6b; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "Share Tech Mono"; font-size: 28px; color: #ffffff; }
QLabel.gsub { color: #8aaebf; font-size: 12px; }
QFrame.gdiv { background: rgba(255,255,255,30); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "Share Tech Mono"; border: 1px solid #1b4561; border-bottom: 3px solid #1b4561;
    border-radius: 5px; font-size: 12px; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #4cf0a0; border-color: #4cf0a0; color: #04140c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #4f7f99; border-radius: 0; padding: 5px 4px; font-size: 11px; color: #d6ecf7;
    background: #071322; }
QLabel.holdpill[st="on"] { background: #d6ecf7; color: #050d18; border-style: solid; border-color: #d6ecf7; }
QPushButton { font-family: "Oxanium"; font-weight: 600; font-size: 12px; color: #5fd8ff; background: transparent;
    border: 1px solid #2f6f90; border-radius: 0; padding: 8px 14px; }
QPushButton:hover { background: rgba(95,216,255,26); }
QPushButton:disabled { color: #3d6378; border-color: #173246; }
QPushButton:checked { background: #5fd8ff; color: #02101a; border-color: #5fd8ff; }
QPushButton#quit { color: #ff6b6b; border-color: #6b2b2b; }
QPushButton#quit:hover { border-color: #ff6b6b; background: transparent; }
QPushButton#estop { color: #ff6b6b; border-color: #6b2b2b; font-size: 11px; padding: 5px 10px; }
QPushButton#estop:hover { border-color: #ff6b6b; background: transparent; }
QPushButton#gbtn { font-size: 11px; padding: 5px 10px; }
QPushButton#primary { color: #5fd8ff; border: 1px solid #2f6f90; }
QPushButton#primary[on="true"] { background: #5fd8ff; color: #02101a; border-color: #5fd8ff; }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(60,12,20,220); border: 1px solid #ff6b6b; }
QFrame#toast { background: #071a2b; border: 1px solid #5fd8ff; border-radius: 0; }
QLabel#toasttext { color: #d6ecf7; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #d6ecf7; background: transparent; border: none;
    selection-background-color: #5fd8ff; selection-color: #02101a; }
QPlainTextEdit { font-family: "Share Tech Mono"; font-size: 12px; }
QLineEdit, QComboBox { color: #d6ecf7; background: #030912; border: 1px solid #2f6f90; border-radius: 0;
    padding: 5px 8px; font-size: 13px; selection-background-color: #5fd8ff; selection-color: #02101a; }
QLineEdit:focus, QComboBox:focus { border-color: #5fd8ff; }
QComboBox QAbstractItemView { color: #d6ecf7; background: #071a2b; selection-background-color: #5fd8ff;
    selection-color: #02101a; border: 1px solid #5fd8ff; }
QTableWidget { color: #d6ecf7; background: rgba(8,24,40,217); border: 1px solid #1b4561; gridline-color: #102c42;
    font-size: 13px; }
QHeaderView::section { font-family: "Share Tech Mono"; font-size: 13px; color: #5fd8ff;
    background: #0a2133; border: none; border-bottom: 1px solid #1b4561; padding: 8px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: rgba(3,9,18,130); border: 1px solid #1b4561; border-radius: 0; }
QFrame.tile[st="ok"] { background: rgba(10,40,62,230); border: 1px solid #5fd8ff; }
QFrame.tile[st="stutter"] { background: rgba(40,28,8,230); border: 1px solid #ffb547; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed #1b4561; }
QSlider::groove:horizontal { height: 4px; background: #163650; }
QSlider::sub-page:horizontal { background: #5fd8ff; }
QSlider::handle:horizontal { background: #5fd8ff; border: 2px solid #050d18; width: 12px; margin: -7px 0; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #2f6f90; border-radius: 0; background: #030912; }
QCheckBox::indicator:hover { border-color: #5fd8ff; }
QCheckBox::indicator:checked { background: #5fd8ff; border-color: #5fd8ff; image: url(@CHECKDARK@); }
QFrame#holdbar { background: #030912; border: 1px solid #5fd8ff; }
QFrame#holdbar[on="true"] { background: #5fd8ff; }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #02101a; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #1b4561; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #5fd8ff; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #050d18; }
QMessageBox { background: #050d18; }
"""

SCIFI_HELP_CSS = """
h3 { font-family: "Oxanium"; color: #ffffff; font-size: 18px; font-weight: 700; }
h4 { font-family: "Oxanium"; color: #5fd8ff; font-size: 13px; font-weight: 600; margin-top: 26px;
     margin-bottom: 6px; text-transform: uppercase; }
p, li, td { font-size: 14px; color: #cfe5f0; }
b { color: #ffffff; }
i { color: #ffb547; }
code { font-family: "Share Tech Mono"; color: #ffb547; background-color: #030912; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


GRID_ALPHA = 0.07           # Nov 20: the grid has to show everywhere, panels included


class SciFiConsole:
    """Still background: navy with a faint 24 px blueprint grid, the darker title strip and a thin square
    border. Drawn once per window size and kept; nothing moves."""

    def __init__(self):
        self.cache = None
        self.key = None

    def __call__(self, p, rect, t, game_focused=False):
        from PySide6.QtGui import QImage, QPainter
        w, h = rect.width(), rect.height()
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        key = (w, h, dpr, GAMING_STRIP[0])
        if key != self.key:
            img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            q = QPainter(img)
            q.fillRect(QRectF(0, 0, w, h), QColor("#050d18"))
            grid = QColor(95, 216, 255)
            grid.setAlphaF(GRID_ALPHA)
            q.setPen(QPen(grid, 1))
            x = 0
            while x < w:
                q.drawLine(x, 0, x, h)
                x += 24
            y = 0
            while y < h:
                q.drawLine(0, y, w, y)
                y += 24
            q.fillRect(QRectF(0, 0, w, GAMING_STRIP[0]), QColor("#030912"))
            q.setPen(QPen(QColor("#1b4561"), 1))
            q.drawRect(QRectF(0.5, 0.5, w - 1, h - 1))
            q.end()
            self.cache, self.key = img, key
        p.drawImage(QPointF(0, 0), self.cache)


SCIFI = {
    "name": "Sci-fi cockpit",
    "qss": SCIFI_QSS,
    "help_css": SCIFI_HELP_CSS,
    "paint": SciFiConsole(),
    "animated": False,
    "upgraded": True,
    "radius": 0,
    "caps": True,
    "head_spacing": 2.5,
    "title_spacing": 4.0,
    "palette": {"window": "#050d18", "text": "#d6ecf7", "base": "#030912", "button": "#071322",
                "highlight": "#5fd8ff", "hightext": "#02101a", "muted": "#8aaebf"},
    "c": {"accent": "#5fd8ff", "accent2": "#ffb547", "text": "#ffffff", "muted": "#8aaebf",
          "on": "#6fe39a", "afk": "#ffb547", "off": "#ff6b6b", "good": "#5fd8ff", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "#163650", "nudge": "#ffb547", "ring": "#ffb547",
          "bracket": "#5fd8ff", "code": "#8fc6de", "code_on": "#02101a", "help_text": "#cfe5f0"},
    "badge": (255, 181, 71),
    "badge_text": "#1a1000",
    "badge_radius": 0,
    "side_width": 214,
    "side_head": True,
    "side_sub": "FLIGHT SYSTEMS ONLINE",
    "nav_codes": True,         # 01 STATUS ... 06 ACTIVITY LOG
    "brackets": 14,            # cyan corner brackets on cards and panels
    "grid": 24,                # the blueprint grid, drawn on the panels too so it runs through everything
    "dial": "ring",
    "ring_font": ("Share Tech Mono", 14, False),
    "gbtn_centre": True,       # Open test screen centred under Device health (Nov 19)
    "cardtitle_case": True,
    "mono": "Share Tech Mono",
    "key_col_mono": True,
    "key_col": "#ffb547",      # the key column in amber, as in the mockup
}

THEMES["Sci-fi cockpit"] = SCIFI


# ==========================================================================
# Hangar: a ship hangar. Graphite panels, safety yellow, a hazard stripe under the tab bar,
# stencil lettering. A plain theme (no gadgets or dial, like KDE native), no moving background.
# ==========================================================================

HANGAR_QSS = """
QWidget { color: #eceae4; font-family: "Inter", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #eceae4; background: #2a2d31; border: 1px solid #f2c200; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid #4a4e54; }
QLabel#title { font-family: "Saira Condensed"; font-size: 19px; font-weight: 700; color: #f2c200; }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 24px;
    color: #b9b6ae; background: transparent; padding: 0; border-radius: 2px; }
QPushButton#winbtn:hover { background: #383c41; color: #ffffff; }
QPushButton#closebtn:hover { background: #ff7a66; color: #111111; }
QFrame#topbar { background: #191b1d; border-bottom: 1px solid #4a4e54; }
QLabel#brand { font-family: "Saira Stencil One"; font-size: 24px; color: #eceae4; }
QPushButton.nav { font-family: "Saira Condensed"; font-weight: 600; font-size: 15px; color: #b9b6ae;
    background: transparent; border: none; border-bottom: 3px solid transparent; border-radius: 0;
    padding: 0 12px; min-height: 53px; max-height: 53px; }
QPushButton.nav:hover { color: #eceae4; }
QPushButton.nav:checked { color: #eceae4; background: transparent; border-bottom: 3px solid #f2c200; }
QPushButton.nav[compact="true"] { padding: 0 7px; }
QPushButton.helpnav { text-align: left; font-family: "Inter"; font-size: 13px; color: #b9b6ae; border: none;
    border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px;
    min-height: 18px; }
QPushButton.helpnav:hover { color: #eceae4; }
QPushButton.helpnav:checked { border-left: 3px solid #f2c200; background: #2a2d31; color: #eceae4; font-weight: 700; }
QFrame.panel, QFrame.gadget { background: #2a2d31; border: 1px solid #4a4e54; border-radius: 2px; }
QFrame.card { background: #2a2d31; border: 1px solid #4a4e54; border-radius: 2px; }
QFrame.card[nudge="true"] { border: 1px solid #f2c200; background: #2f2a12; }
QLabel.head { font-family: "Saira Condensed"; font-weight: 700; font-size: 16px; color: #eceae4; }
QLabel.ghead { font-family: "Saira Condensed"; font-weight: 700; font-size: 14px; color: #eceae4; }
QLabel.pagehead { font-family: "Saira Condensed"; font-weight: 700; font-size: 20px; color: #f2c200; }
QLabel.key { color: #b9b6ae; }
QLabel.dim { color: #b9b6ae; font-size: 13px; }
QLabel.cardtitle { font-family: "Saira Condensed"; font-weight: 700; font-size: 20px; color: #eceae4; }
QLabel.keycap { font-family: "IBM Plex Mono"; font-size: 13px; color: #eceae4; background: transparent;
    border: 1px solid #4a4e54; border-bottom: 3px solid #4a4e54; border-radius: 2px; padding: 2px 8px; }
QLabel.corner { font-family: "Saira Condensed"; font-size: 15px; font-weight: 700; color: #ff7a66; }
QLabel.corner[st="on"] { color: #8fdc7e; }
QLabel.corner[st="afk"] { color: #f2c200; }
QLabel.gbig { font-family: "IBM Plex Mono"; font-size: 26px; color: #eceae4; }
QLabel.gsub { color: #b9b6ae; font-size: 12px; }
QFrame.gdiv { background: #383c41; max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "IBM Plex Mono"; border: 1px solid #4a4e54; border-bottom: 3px solid #4a4e54;
    border-radius: 2px; font-size: 11px; font-weight: 700; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #8fdc7e; border-color: #8fdc7e; color: #10200c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #d8d5cd; border-radius: 2px; padding: 4px 6px; font-size: 11px; color: #d8d5cd; }
QLabel.holdpill[st="on"] { background: #d8d5cd; color: #121314; border-style: solid; }
QPushButton { font-family: "Saira Condensed"; font-weight: 600; font-size: 14px; color: #eceae4; background: transparent;
    border: 1px solid #4a4e54; border-radius: 2px; padding: 6px 13px; }
QPushButton:hover { border-color: #f2c200; }
QPushButton:disabled { color: #6f6d68; border-color: #383c41; }
QPushButton:checked { background: #f2c200; color: #111111; border-color: #f2c200; }
QPushButton#quit { color: #ff7a66; border-color: #ff7a66; }
QPushButton#estop { color: #ff7a66; border-color: #ff7a66; padding: 4px 10px; font-size: 13px; }
QPushButton#gbtn { font-size: 12px; padding: 5px 10px; }
QPushButton#primary { background: #f2c200; color: #111111; border: 1px solid #f2c200; }
QPushButton#primary:hover { background: #ffd633; border-color: #ffd633; }
QPushButton#primary:disabled { background: #5c4f12; color: #2a2405; border-color: #5c4f12; }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: #3a1d19; border: 1px solid #ff7a66; border-radius: 2px; }
QFrame#toast { background: #2a2d31; border: 1px solid #f2c200; border-radius: 2px; }
QLabel#toasttext { color: #eceae4; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #eceae4; background: transparent; border: none;
    selection-background-color: #f2c200; selection-color: #111111; }
QPlainTextEdit { font-family: "IBM Plex Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #eceae4; background: #1d1f22; border: 1px solid #4a4e54; border-radius: 2px;
    padding: 5px 8px; font-size: 13px; selection-background-color: #f2c200; selection-color: #111111; }
QLineEdit:focus, QComboBox:focus { border-color: #f2c200; }
QComboBox QAbstractItemView { color: #eceae4; background: #2a2d31; selection-background-color: #f2c200;
    selection-color: #111111; border: 1px solid #f2c200; }
QTableWidget { color: #eceae4; background: #2a2d31; border: 1px solid #4a4e54; border-radius: 2px;
    gridline-color: #383c41; font-size: 13px; }
QHeaderView::section { font-family: "Saira Condensed"; font-weight: 700; font-size: 14px; color: #eceae4;
    background: #1d1f22; border: none; border-bottom: 1px solid #4a4e54; padding: 7px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid #4a4e54; border-radius: 2px; }
QFrame.tile[st="ok"] { background: #22301f; border: 1px solid #8fdc7e; }
QFrame.tile[st="stutter"] { background: #2f2a12; border: 1px solid #f2c200; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed #4a4e54; }
QSlider::groove:horizontal { height: 4px; background: #4a4e54; border-radius: 1px; }
QSlider::sub-page:horizontal { background: #f2c200; border-radius: 1px; }
QSlider::handle:horizontal { background: #f2c200; border: 2px solid #202225; width: 12px; margin: -7px 0;
    border-radius: 2px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #8a8d92; border-radius: 2px; background: #1d1f22; }
QCheckBox::indicator:hover { border-color: #f2c200; }
QCheckBox::indicator:checked { background: #f2c200; border-color: #f2c200; image: url(@CHECKDARK@); }
QFrame#holdbar { background: #1d1f22; border: 1px solid #f2c200; border-radius: 2px; }
QFrame#holdbar[on="true"] { background: #f2c200; }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #111111; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #4a4e54; min-height: 30px; border-radius: 2px; }
QScrollBar::handle:vertical:hover { background: #f2c200; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #202225; }
QMessageBox { background: #202225; }
"""

HANGAR_HELP_CSS = """
h3 { font-family: "Saira Condensed"; color: #eceae4; font-size: 20px; font-weight: 700; text-transform: uppercase; }
h4 { font-family: "Saira Condensed"; color: #f2c200; font-size: 15px; font-weight: 700; margin-top: 26px;
     margin-bottom: 6px; text-transform: uppercase; }
p, li, td { font-size: 14px; color: #eceae4; }
b { color: #ffffff; }
i { color: #f2c200; }
code { font-family: "IBM Plex Mono"; color: #f2c200; background-color: #1d1f22; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


def paint_hangar(p, rect, t, game_focused=False):
    """Still background: graphite window, darker title strip, thin border, barely rounded corners."""
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    path = QPainterPath()
    path.addRoundedRect(r, 2, 2)
    p.fillPath(path, QColor("#202225"))
    p.save()
    p.setClipPath(path)
    p.fillRect(QRectF(r.left(), r.top(), r.width(), GAMING_STRIP[0]), QColor("#151618"))
    p.restore()
    p.setPen(QPen(QColor("#4a4e54"), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


HANGAR = {
    "name": "Hangar",
    "qss": HANGAR_QSS,
    "help_css": HANGAR_HELP_CSS,
    "paint": paint_hangar,
    "animated": False,
    "upgraded": False,          # no gadgets or dial (R48): Right now keeps the Naga, K100 and profile rows
    "radius": 2,
    "caps": True,
    "head_spacing": 1.0,
    "title_spacing": 1.5,
    "palette": {"window": "#202225", "text": "#eceae4", "base": "#1d1f22", "button": "#2a2d31",
                "highlight": "#f2c200", "hightext": "#111111", "muted": "#b9b6ae"},
    "c": {"accent": "#f2c200", "accent2": "#f2c200", "text": "#eceae4", "muted": "#b9b6ae",
          "on": "#8fdc7e", "afk": "#f2c200", "off": "#ff7a66", "good": "#8fdc7e", "warn": "#f2c200",
          "bad": "#ff7a66", "track": "#4a4e54", "nudge": "#f2c200", "help_text": "#eceae4"},
    "badge": (242, 194, 0),
    "badge_text": "#111111",
    "badge_radius": 2,
    "topnav": True,
    "brand": "VERSEBIND",
    "brand_spacing": 1,
    "stripe": True,            # the hazard stripe under the tab bar
    "mono": "IBM Plex Mono",
    "key_col_mono": True,
    "key_col": "#f2c200",
}

THEMES["Hangar"] = HANGAR


# ==========================================================================
# Planetfall: high orbit on the dawn side. A planet's horizon along the bottom with city lights and a
# glowing atmosphere, the sun rising on the horizon with a lens flare, twinkling stars above.
# ==========================================================================

PLANETFALL_QSS = """
QWidget { color: #f2f9ff; font-family: "Exo 2", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #f2f9ff; background: #04122a; border: 1px solid #6fd3ff; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid rgba(111,211,255,51); }
QLabel#title { font-family: "Michroma"; font-size: 16px; color: #e9f6ff; }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 26px;
    color: #cfe9ff; background: transparent; padding: 0; border-radius: 4px; }
QPushButton#winbtn:hover { background: rgba(111,211,255,40); }
QPushButton#closebtn:hover { background: #ff8a7a; color: #1a0603; }
QFrame#sidebar { background: transparent; border-right: 1px solid rgba(111,211,255,82); }
QLabel#sidehead { font-family: "Michroma"; font-size: 15px; color: #ffffff; padding: 4px 8px 0 8px; }
QLabel#sidesub { font-family: "Share Tech Mono"; font-size: 11px; color: #7fc4e8; padding: 2px 8px 16px 8px; }
QPushButton.nav { text-align: left; font-family: "Michroma"; font-size: 10px; color: #a9cbe2; background: transparent;
    border: 1px solid transparent; border-radius: 2px; padding: 0 10px 0 36px; min-height: 38px; }
QPushButton.nav:hover { color: #f2f9ff; }
QPushButton.nav:checked { color: #ffffff; background: rgba(111,211,255,36); border: 1px solid rgba(111,211,255,140); }
QPushButton.helpnav { text-align: left; font-family: "Exo 2"; font-size: 13px; color: #a9cbe2; border: none;
    border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px; min-height: 18px; }
QPushButton.helpnav:hover { color: #f2f9ff; }
QPushButton.helpnav:checked { border-left: 3px solid #6fd3ff; background: transparent; color: #ffffff;
    font-weight: 700; }
QFrame.panel, QFrame.gadget { background: rgba(4,18,36,165); border: 1px solid rgba(111,211,255,82); border-radius: 6px; }
QFrame.card { background: rgba(4,18,36,165); border: 1px solid rgba(111,211,255,82); border-radius: 6px; }
QFrame.card[nudge="true"] { border: 1px solid #ffcf7a; background: rgba(80,60,20,150); }
QLabel.head { font-family: "Michroma"; font-size: 11px; color: #6fd3ff; }
QLabel.ghead { font-family: "Michroma"; font-size: 10px; color: #6fd3ff; }
QLabel.pagehead { font-family: "Michroma"; font-size: 15px; color: #ffcf7a; }
QLabel.key { color: #a9cbe2; }
QLabel.dim { color: #a9cbe2; font-size: 13px; }
QLabel.cardtitle { font-family: "Michroma"; font-size: 13px; color: #f2f9ff; }
QLabel.keycap { font-family: "Share Tech Mono"; font-size: 14px; font-weight: 700; color: #9fe3ff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #14324f, stop:1 #0a1d31);
    border: 1px solid #020a14; border-bottom: 6px solid #020a14; border-radius: 7px; padding: 3px 8px 0 8px;
    min-width: 40px; min-height: 28px; }
QLabel.corner { font-family: "Michroma"; font-size: 12px; color: #ff8a7a; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "Share Tech Mono"; font-size: 28px; color: #f2f9ff; }
QLabel.gsub { color: #a9cbe2; font-size: 12px; }
QFrame.gdiv { background: rgba(255,255,255,36); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "Share Tech Mono"; border: 1px solid rgba(111,211,255,82); border-bottom: 3px solid rgba(111,211,255,82);
    border-radius: 5px; font-size: 12px; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #7fe3b0; border-color: #7fe3b0; color: #04140c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #cfe9ff; border-radius: 4px; padding: 4px 6px; font-size: 11px; color: #cfe9ff; }
QLabel.holdpill[st="on"] { background: #cfe9ff; color: #01040a; border-style: solid; }
QPushButton { font-family: "Michroma"; font-size: 10px; color: #f2f9ff; background: transparent;
    border: 1px solid rgba(111,211,255,82); border-radius: 4px; padding: 8px 13px; }
QPushButton:hover { border-color: #6fd3ff; }
QPushButton:disabled { color: rgba(169,203,226,110); border-color: rgba(111,211,255,40); }
QPushButton:checked { background: #6fd3ff; color: #021626; border-color: #6fd3ff; }
QPushButton#quit { color: #ff8a7a; border-color: rgba(255,138,122,130); }
QPushButton#estop { color: #ff8a7a; border-color: #ff8a7a; padding: 5px 10px; }
QPushButton#gbtn { font-size: 9px; padding: 6px 2px; }
QPushButton#primary { background: #6fd3ff; color: #021626; border: none; }
QPushButton#primary:hover { background: #9fe3ff; }
QPushButton#primary:disabled { background: rgba(111,211,255,60); color: rgba(2,22,38,140); }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(110,30,25,190); border: 1px solid #ff8a7a; border-radius: 6px; }
QFrame#toast { background: rgba(4,18,36,235); border: 1px solid #6fd3ff; border-radius: 6px; }
QLabel#toasttext { color: #f2f9ff; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #f2f9ff; background: transparent; border: none;
    selection-background-color: #6fd3ff; selection-color: #021626; }
QPlainTextEdit { font-family: "Share Tech Mono"; font-size: 12px; }
QLineEdit, QComboBox { color: #f2f9ff; background: rgba(8,30,56,150); border: 1px solid rgba(111,211,255,110);
    border-radius: 4px; padding: 5px 8px; font-size: 13px; selection-background-color: #6fd3ff;
    selection-color: #021626; }
QComboBox QAbstractItemView { color: #f2f9ff; background: #04122a; selection-background-color: #6fd3ff;
    selection-color: #021626; border: 1px solid #6fd3ff; }
QTableWidget { color: #f2f9ff; background: rgba(4,18,36,170); border: 1px solid rgba(111,211,255,82);
    border-radius: 4px; gridline-color: rgba(111,211,255,46); font-size: 13px; }
QHeaderView::section { font-family: "Michroma"; font-size: 10px; color: #f2f9ff; background: rgba(8,30,56,200);
    border: none; border-bottom: 1px solid rgba(111,211,255,82); padding: 8px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid rgba(111,211,255,82); border-radius: 4px; }
QFrame.tile[st="ok"] { background: rgba(20,70,60,115); border: 1px solid #7fe3b0; }
QFrame.tile[st="stutter"] { background: rgba(80,60,20,115); border: 1px solid #ffcf7a; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed rgba(111,211,255,60); }
QSlider::groove:horizontal { height: 4px; background: rgba(111,211,255,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: #6fd3ff; border-radius: 2px; }
QSlider::handle:horizontal { background: #f2f9ff; border: 2px solid #6fd3ff; width: 14px; margin: -7px 0;
    border-radius: 9px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #6fd3ff; border-radius: 4px;
    background: rgba(8,30,56,150); }
QCheckBox::indicator:hover { border-color: #9fe3ff; }
QCheckBox::indicator:checked { background: #6fd3ff; border-color: #6fd3ff; image: url(@CHECKDARK@); }
QFrame#holdbar { background: rgba(8,30,56,150); border: 1px solid #6fd3ff; border-radius: 6px; }
QFrame#holdbar[on="true"] { background: rgba(111,211,255,215); }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #021626; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(111,211,255,90); border-radius: 3px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #04122a; }
QMessageBox { background: #04122a; }
"""

PLANETFALL_HELP_CSS = """
h3 { font-family: "Michroma"; color: #ffcf7a; font-size: 12px; text-transform: uppercase; }
h4 { font-family: "Michroma"; color: #6fd3ff; font-size: 10px; margin-top: 26px; margin-bottom: 6px;
     text-transform: uppercase; }
p, li, td { font-size: 14px; color: #f2f9ff; }
b { color: #ffffff; }
i { color: #ffcf7a; }
code { font-family: "Share Tech Mono"; color: #ffcf7a; background-color: #08203a; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


class PlanetfallSky:
    """The view from orbit. Positions come from the mockup (a 952 x 620 window) and stay anchored to the
    bottom, so the horizon sits at the same height above the bottom whatever the window size. Everything
    but the twinkling stars is drawn once per window size."""

    MOCK_W = 952.0
    HORIZON = 190                   # the planet's top is this far above the window's bottom (430 of 620)
    STAR_COLOURS = ["#ffffff", "#ffe9c7", "#dfe8ff", "#d8e6ff"]

    def __init__(self):
        rnd = random.Random(4321)
        self.still = [(rnd.random(), rnd.random() * 0.62, rnd.choice((0.6, 0.9, 1.2, 1.6)), rnd.choice(self.STAR_COLOURS))
                      for _ in range(120)]
        self.twinkle = [(rnd.random(), rnd.random() * 0.58, rnd.uniform(2.0, 2.8), rnd.choice(self.STAR_COLOURS),
                         rnd.random() * math.tau, rnd.uniform(2.6, 5.0)) for _ in range(24)]
        self.lights = [(rnd.uniform(1300, 1900), rnd.uniform(20, 140), rnd.uniform(0.75, 0.95),
                        rnd.randint(190, 230)) for _ in range(70)]
        self.cache = None
        self.key = None
        self.rnd = random.Random()
        self.ufo = self.star = None
        self.ufo_next = self.star_next = 0.0

    @staticmethod
    def shape(r):
        path = QPainterPath()
        path.addRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 6.0, 6.0)
        return path

    def planet_box(self, w, h):
        cx = 500 * w / self.MOCK_W                # the planet's centre stays near the middle of the window
        return QRectF(cx - 1100, h - self.HORIZON, 2200, 2200)

    def _static(self, w, h, dpr):
        """1.5.0: three still layers, drawn once per window size: the sky (with its stars; the daylight covers them), the planet (with
        its atmosphere) and the city lights (which fade out by day). The fixed sun on the horizon is gone: the
        day cycle has its own sun."""
        from PySide6.QtGui import QImage, QPainter
        key = (w, h, dpr)
        if key == self.key:
            return self.cache

        def layer():
            img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing)
            q.setClipPath(self.shape(QRectF(0, 0, w, h)))
            return img, q

        sky, p = layer()
        # sky: a soft blue glow at the top centre
        p.fillRect(QRectF(0, 0, w, h), QColor("#020812"))
        p.save()
        p.translate(w / 2, 0)
        p.scale(w * 0.9, h * 0.6)
        g = QRadialGradient(QPointF(0, 0), 1.0)
        g.setColorAt(0, QColor("#071a33"))
        g.setColorAt(0.7, QColor("#020812"))
        g.setColorAt(1, QColor("#020812"))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawRect(QRectF(-1, -1, 2, 2))
        p.restore()
        p.setPen(Qt.NoPen)
        for x, y, size, col in self.still:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x * w, y * h), size / 2 + 0.3, size / 2 + 0.3)
        p.end()
        planet, p = layer()
        # the planet, lit from the sun's side
        box = self.planet_box(w, h)
        disc = QPainterPath()
        disc.addEllipse(box)
        light = QPointF(box.left() + 660, box.top() + 44)
        pg = QRadialGradient(light, 2649)
        for at, col in ((0, "#3fa7d9"), (0.06, "#1d6fa8"), (0.14, "#0d3a66"), (0.24, "#061c35"), (0.40, "#03101f"),
                        (1, "#03101f")):
            pg.setColorAt(at, QColor(col))
        p.fillPath(disc, QBrush(pg))
        p.save()
        p.setClipPath(disc, Qt.IntersectClip)
        # the atmosphere seen from inside: a soft glow just under the rim
        inner = QRadialGradient(box.center(), 1100)
        inner.setColorAt(0.97, QColor(120, 220, 255, 0))
        inner.setColorAt(1.0, QColor(120, 220, 255, 90))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(inner))
        p.drawEllipse(box)
        p.restore()
        # the atmosphere's glow above the rim, and the bright rim itself
        rim = box.adjusted(0, -12, 0, -12)
        for width, alpha in ((22, 30), (12, 55), (6, 90)):
            p.setPen(QPen(QColor(120, 220, 255, alpha), width))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(rim.adjusted(0, width / 2, 0, width / 2))
        p.setPen(QPen(QColor(200, 245, 255, 204), 1.5))
        p.drawEllipse(box.adjusted(0, -1, 0, -1))
        p.setClipping(False)
        p.setPen(QPen(QColor(111, 211, 255, 82), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(self.shape(QRectF(0, 0, w, h)))
        p.end()
        lights, p = layer()
        p.setClipPath(disc, Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        for lx, ly, a, gch in self.lights:     # city lights on the night side
            c = QColor(255, gch, 140)
            c.setAlphaF(a)
            p.setBrush(c)
            p.drawEllipse(QPointF(box.left() + lx, box.top() + ly), 1.0, 1.0)
        p.end()
        self.cache, self.key = {"sky": sky, "planet": planet, "lights": lights}, key
        return self.cache

    # ---- 1.5.0 (Nov 29): a day on the planet, by the session clock ----
    DAY_S = 4 * 3600.0          # one full day: 2 h of daylight (sunrise on the left, noon, sunset on the right)
    LIGHT_S = 2 * 3600.0        # then 2 h of night

    def day(self):
        """(day_p, s): day_p = 0..1 across the daylight (-1 at night), s = the sun's height 0..1."""
        if not FX.get("effects"):
            return -1.0, 0.0
        m = (FX.get("session_s") or 0.0) % self.DAY_S
        if m >= self.LIGHT_S:
            return -1.0, 0.0
        dp = m / self.LIGHT_S
        return dp, math.sin(math.pi * dp)

    def _daylayer(self, w, h, dpr, dp, sh):
        """The daylight sky and the sunrise/sunset glow (a few hundred steps a day, drawn once each)."""
        from PySide6.QtGui import QImage, QPainter
        q = int(round(dp * 400))
        key = (w, h, dpr, q)
        if getattr(self, "day_key", None) == key:
            return self.day_img
        img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(self.shape(QRectF(0, 0, w, h)))
        p.setPen(Qt.NoPen)
        sky = (sh ** 0.8) * 0.95
        g = QLinearGradient(0, 0, 0, h)
        for at, (r, gg, b, a) in ((0, (47, 111, 184, 1)), (0.4, (93, 159, 224, 1)), (0.7, (159, 207, 243, 1)),
                                  (0.8, (160, 210, 245, 0))):
            g.setColorAt(at, QColor(r, gg, b, int(255 * a * sky)))
        g.setColorAt(1, QColor(160, 210, 245, 0))
        p.fillRect(QRectF(0, 0, w, h), QBrush(g))
        warm = (1 - sh) * 0.6
        if warm > 0.01:
            p.save()
            p.translate(w * (0.82 if dp > 0.5 else 0.16), h * 0.8)
            p.scale(w * 0.7, h * 0.4)
            rg = QRadialGradient(QPointF(0, 0), 1.0)
            rg.setColorAt(0, QColor(255, 160, 90, int(255 * 0.85 * warm)))
            rg.setColorAt(0.45, QColor(255, 110, 80, int(255 * 0.35 * warm)))
            rg.setColorAt(0.75, QColor(255, 110, 80, 0))
            rg.setColorAt(1, QColor(255, 110, 80, 0))
            p.setBrush(QBrush(rg))
            p.drawRect(QRectF(-1, -1, 2, 2))
            p.restore()
        p.end()
        self.day_key, self.day_img = key, img
        return img

    def sun_pos(self, w, h, dp, sh):
        return QPointF((155 + dp * 690) * w / 1000.0, h - self.HORIZON - 6 - sh * 600 * min(1.0, h / 930.0))

    # shooting stars at night (random angles, every 3-7 s); a UFO by day on random curved paths, sometimes hovering
    def _visitors(self, t, w, h, daylight):
        rnd = self.rnd
        if daylight:
            self.star = None
            if self.ufo is None and t >= self.ufo_next:
                left = rnd.random() < 0.5
                y0, y1 = rnd.uniform(40, 420), rnd.uniform(40, 420)
                self.ufo = {"t0": t, "dur": rnd.uniform(6, 11), "hover": rnd.uniform(0.3, 0.7) if rnd.random() < 0.5
                            else -1, "p": [(-60 if left else 1060, y0), (rnd.uniform(150, 850), rnd.uniform(20, 460)),
                                           (rnd.uniform(150, 850), rnd.uniform(20, 460)), (1060 if left else -60, y1)]}
            if self.ufo is not None and t - self.ufo["t0"] >= self.ufo["dur"]:
                self.ufo, self.ufo_next = None, t + rnd.uniform(1.5, 4)
        else:
            self.ufo = None
            if self.star is None and t >= self.star_next:
                a = rnd.uniform(14, 40)
                self.star = {"t0": t, "dur": rnd.uniform(0.7, 1.1), "x": rnd.uniform(220, 780),
                             "y": rnd.uniform(30, 300), "a": a if rnd.random() < 0.6 else 180 - a,
                             "len": rnd.uniform(260, 420)}
            if self.star is not None and t - self.star["t0"] >= self.star["dur"]:
                self.star, self.star_next = None, t + rnd.uniform(3, 7)

    def _ufo_at(self, t, w, h):
        u = self.ufo
        if u is None:
            return None
        k = (t - u["t0"]) / u["dur"]
        if not 0 <= k < 1:
            return None
        hv = u["hover"]
        if hv > 0:
            wd = 0.12
            if hv < k < hv + wd:
                k = hv
            elif k >= hv + wd:
                k = hv + (k - hv - wd) / (1 - hv - wd) * (1 - hv)
        k = min(1.0, k)
        uu = 1 - k
        pts = u["p"]
        x = uu ** 3 * pts[0][0] + 3 * uu * uu * k * pts[1][0] + 3 * uu * k * k * pts[2][0] + k ** 3 * pts[3][0]
        y = uu ** 3 * pts[0][1] + 3 * uu * uu * k * pts[1][1] + 3 * uu * k * k * pts[2][1] + k ** 3 * pts[3][1]
        bob = -3 + 3 * math.cos((t - u["t0"]) / 1.6 * math.tau)
        return QPointF(x * w / 1000.0, y * h / 930.0 + bob)

    def _star_at(self, t, w, h):
        st = self.star
        if st is None:
            return None
        k = (t - st["t0"]) / st["dur"]
        if not 0 <= k < 1:
            return None
        r = math.radians(st["a"])
        x = st["x"] + math.cos(r) * st["len"] * k
        y = st["y"] + math.sin(r) * st["len"] * k
        op = k / 0.15 if k < 0.15 else ((1 - k) / 0.4 if k > 0.6 else 1.0)
        return QPointF(x * w / 1000.0, y * h / 930.0), st["a"], op

    @staticmethod
    def draw_ufo(p, c):
        p.save()
        p.translate(c.x() - 37, c.y() - 18)
        p.setPen(Qt.NoPen)
        dome = QColor("#bfe6ff")
        dome.setAlphaF(0.85)
        p.setBrush(dome)
        p.drawEllipse(QPointF(37, 13), 13, 10)
        p.setBrush(QColor("#9aa6b5"))
        p.drawEllipse(QPointF(37, 21), 35, 9)
        p.setBrush(QColor("#c9d2dc"))
        p.drawEllipse(QPointF(37, 19), 35, 5)
        for x, y, col in ((16, 22, "#ffd36a"), (30, 25, "#7dffb0"), (44, 25, "#ffd36a"), (58, 22, "#7dffb0")):
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x, y), 2.2, 2.2)
        p.restore()

    @staticmethod
    def draw_star(p, c, ang, op):
        p.save()
        p.translate(c)
        p.rotate(ang)
        g = QLinearGradient(-160, 0, 0, 0)
        g.setColorAt(0, QColor(255, 255, 255, 0))
        g.setColorAt(1, QColor(255, 255, 255, int(255 * op)))
        glow = QLinearGradient(-160, 0, 0, 0)
        glow.setColorAt(0, QColor(191, 230, 255, 0))
        glow.setColorAt(1, QColor(191, 230, 255, int(110 * op)))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawRoundedRect(QRectF(-160, -4, 164, 8), 4, 4)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(-160, -1, 160, 2), 1, 1)
        p.restore()

    def __call__(self, p, rect, t, game_focused=False):
        w, h = rect.width(), rect.height()
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        L = self._static(w, h, dpr)
        dp, sh = self.day()
        sky = (sh ** 0.8) * 0.95 if dp >= 0 else 0.0
        p.drawImage(QPointF(0, 0), L["sky"])
        if dp >= 0:
            p.drawImage(QPointF(0, 0), self._daylayer(w, h, dpr, dp, sh))
            c = self.sun_pos(w, h, dp, sh)
            p.save()
            p.setPen(Qt.NoPen)
            glow = QRadialGradient(c, 88)
            glow.setColorAt(0, QColor(255, 220, 140, 140))
            glow.setColorAt(0.32, QColor(255, 220, 140, 90))
            glow.setColorAt(1, QColor(255, 220, 140, 0))
            p.setBrush(QBrush(glow))
            p.drawEllipse(c, 88, 88)
            sg = QRadialGradient(c, 28)
            sg.setColorAt(0, QColor("#fffbe8"))
            sg.setColorAt(0.45, QColor("#ffd98a"))
            sg.setColorAt(0.72, QColor(255, 200, 110, 0))
            sg.setColorAt(1, QColor(255, 200, 110, 0))
            p.setBrush(QBrush(sg))
            p.drawEllipse(c, 28, 28)
            p.restore()
        p.drawImage(QPointF(0, 0), L["planet"])
        if sky < 0.98:
            p.setOpacity(1.0 - sky)                       # the city lights go out by day
            p.drawImage(QPointF(0, 0), L["lights"])
            p.setOpacity(1.0)
        if sky > 0.01:                                    # the planet's day side
            p.save()
            p.setClipPath(self.shape(QRectF(0, 0, w, h)), Qt.IntersectClip)
            p.setOpacity(sky)
            p.translate(w * 0.5, h * 1.18)
            p.scale(w * 1.2, h * 0.55)
            pg = QRadialGradient(QPointF(0, 0), 1.0)
            pg.setColorAt(0, QColor(120, 200, 150, int(255 * 0.85)))
            pg.setColorAt(0.45, QColor(80, 160, 220, int(255 * 0.75)))
            pg.setColorAt(0.62, QColor(80, 160, 220, 0))
            pg.setColorAt(1, QColor(80, 160, 220, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(pg))
            p.drawRect(QRectF(-1, -1, 2, 2))
            p.restore()
        p.save()
        p.setPen(Qt.NoPen)
        star_k = 1.0 - sky
        for x, y, size, col, off, period in self.twinkle:
            if star_k < 0.03:
                break
            k = 0.5 + 0.5 * math.cos(t / period * math.tau + off)
            k = k * k * star_k
            cx, cy = x * w, y * h
            glow = QRadialGradient(QPointF(cx, cy), size * 2.6)
            c = QColor(col)
            c.setAlphaF(0.5 * k)
            c0 = QColor(col)
            c0.setAlphaF(0)
            glow.setColorAt(0, c)
            glow.setColorAt(1, c0)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(cx, cy), size * 2.6, size * 2.6)
            core = QColor(col)
            core.setAlphaF(0.08 + 0.92 * k)
            p.setBrush(core)
            p.drawEllipse(QPointF(cx, cy), size / 2, size / 2)
        if FX.get("on"):
            self._visitors(t, w, h, sh > 0.3 and dp >= 0)
            s_ = self._star_at(t, w, h)
            if s_:
                self.draw_star(p, *s_)
            u = self._ufo_at(t, w, h)
            if u is not None:
                self.draw_ufo(p, u)
        p.restore()

    def dirty(self, rect, t, last_t):
        """The twinkling stars, the shooting star or the UFO (where it is and where it was), and the whole window
        whenever the daylight moves on a step (a few hundred times a day)."""
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QRegion
        w, h = rect.width(), rect.height()
        dp, sh = self.day()
        step = (int(round(dp * 400)) if dp >= 0 else -1, round(sh, 3) if dp >= 0 else -1)
        if step != getattr(self, "dirty_step", step):
            self.dirty_step = step
            return QRegion(QRect(0, 0, int(w), int(h)))
        self.dirty_step = step
        reg = QRegion()
        for x, y, size, _c, _o, _p in self.twinkle:
            r = int(size * 2.6) + 2
            reg += QRect(int(x * w) - r, int(y * h) - r, 2 * r, 2 * r)
        if FX.get("on"):
            self._visitors(t, w, h, sh > 0.3 and dp >= 0)
            for tt in (t, last_t):
                s_ = self._star_at(tt, w, h)
                if s_:
                    c = s_[0]
                    reg += QRect(int(c.x()) - 172, int(c.y()) - 172, 344, 344)
                u = self._ufo_at(tt, w, h)
                if u is not None:
                    reg += QRect(int(u.x()) - 44, int(u.y()) - 28, 88, 56)
        return reg & QRect(0, 0, int(w), int(h))


PLANETFALL = {
    "name": "Planetfall",
    "subnav_plain": True,          # 1.2.1: no dark box behind the open sub-menu (Nov 26)
    "qss": PLANETFALL_QSS,
    "help_css": PLANETFALL_HELP_CSS,
    "paint": PlanetfallSky(),
    "animated": True,
    "upgraded": True,
    "radius": 6,
    "caps": True,
    "head_spacing": 1.0,
    "title_spacing": 7.0,
    "palette": {"window": "#020812", "text": "#f2f9ff", "base": "#04122a", "button": "#08203a",
                "highlight": "#6fd3ff", "hightext": "#021626", "muted": "#a9cbe2"},
    "c": {"accent": "#6fd3ff", "accent2": "#ffcf7a", "text": "#f2f9ff", "muted": "#a9cbe2",
          "on": "#6fe39a", "afk": "#ffcf7a", "off": "#ff8a7a", "good": "#7fe3b0", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "rgba(111,211,255,0.18)", "nudge": "#ffcf7a",
          "dot": "#6fd3ff", "dot_on": "#ffcf7a", "help_text": "#f2f9ff"},
    "badge": (255, 207, 122),
    "badge_text": "#2a1800",
    "badge_radius": 4,
    "side_width": 226,
    "side_head": True,
    "side_sub": "ORBIT · DAWN SIDE",
    "nav_dots": "line",
    "topline": True,           # a thin cyan glow along the top of cards and panels
    "dial": "planet",
    "mono": "Share Tech Mono",
    "key_col_mono": True,
    "key_col": "#ffcf7a",
}

THEMES["Planetfall"] = PLANETFALL


# ==========================================================================
# Black Hole: a black hole with a spinning accretion disk, its light bent over the top (lensing), a bright
# photon ring and light streaks; black and orange; menu text outlined like Aurora Drift (Nov 19).
# ==========================================================================

NAV_END = [400]                 # where the menu's last item ends (set by the window); the hole sits below it
QUIT_TOP = [None]               # where the sidebar's Quit button starts (set by the window)

BLACKHOLE_QSS = """
QWidget { color: #fff4e8; font-family: "Sora", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #fff4e8; background: #140904; border: 1px solid #ff9a3c; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid rgba(255,154,60,56); }
QLabel#title { font-family: "Big Shoulders Display"; font-size: 22px; font-weight: 800;
    color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #fff1d6, stop:0.5 #ffb14a, stop:1 #ff6a1f); }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 26px;
    color: #ffd9b0; background: transparent; padding: 0; border-radius: 13px; }
QPushButton#winbtn:hover { background: rgba(255,154,60,46); }
QPushButton#closebtn:hover { background: #ff6a5a; color: #1a0306; }
QFrame#sidebar { background: transparent; border-right: 1px solid rgba(255,154,60,77); }
QLabel#sidehead { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 22px; color: #fff1d6; padding: 4px 8px 0 8px; }
QLabel#sidesub { font-family: "IBM Plex Mono"; font-size: 10px; font-weight: 700; color: #ffe0c0; padding: 2px 8px 16px 8px; }
QPushButton.nav { text-align: left; font-family: "Big Shoulders Display"; font-weight: 800; font-size: 16px;
    color: #ffffff; background: transparent; border: 1px solid transparent; border-radius: 19px;
    padding: 0 12px 0 36px; min-height: 38px; }
QPushButton.nav:checked { background: rgba(255,154,60,41); border: 1px solid rgba(255,154,60,153); }
QPushButton.helpnav { text-align: left; font-family: "Sora"; font-size: 13px; color: #d9b89a; border: none;
    border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px; min-height: 18px; }
QPushButton.helpnav:hover { color: #fff4e8; }
QPushButton.helpnav:checked { border-left: 3px solid #ff9a3c; background: rgba(12,6,4,158); color: #fff4e8; font-weight: 600; }
QFrame.panel, QFrame.gadget { background: rgba(12,6,4,170); border: 1px solid rgba(255,154,60,77); border-radius: 10px; }
QFrame.card { background: rgba(12,6,4,170); border: 1px solid rgba(255,154,60,77); border-radius: 10px; }
QFrame.card[nudge="true"] { border: 1px solid #ffd27a; background: rgba(80,50,10,170); }
QLabel.head { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 15px; color: #ff9a3c; }
QLabel.ghead { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 14px; color: #ff9a3c; }
QLabel.pagehead { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 20px; color: #ffd27a; }
QLabel.key { color: #d9b89a; }
QLabel.dim { color: #d9b89a; font-size: 13px; }
QLabel.cardtitle { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 22px; color: #fff4e8; }
QLabel.keycap { font-family: "IBM Plex Mono"; font-size: 14px; font-weight: 700; color: #ffb14a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2a160c, stop:1 #140904);
    border: 1px solid #050201; border-bottom: 6px solid #050201; border-radius: 7px; padding: 3px 8px 0 8px;
    min-width: 40px; min-height: 28px; }
QLabel.corner { font-family: "Big Shoulders Display"; font-size: 16px; font-weight: 800; color: #ff6a5a; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "IBM Plex Mono"; font-size: 28px; color: #fff4e8; }
QLabel.gsub { color: #d9b89a; font-size: 11px; }
QLabel.dhname { font-size: 13px; }
QFrame.gdiv { background: rgba(255,255,255,36); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "IBM Plex Mono"; border: 1px solid rgba(255,154,60,77); border-bottom: 3px solid rgba(255,154,60,77);
    border-radius: 5px; font-size: 11px; font-weight: 700; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #8fe3a8; border-color: #8fe3a8; color: #04140c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #ffd9b0; border-radius: 14px; padding: 4px 6px; font-size: 11px; color: #ffd9b0; }
QLabel.holdpill[st="on"] { background: #ffd9b0; color: #1f0a00; border-style: solid; }
QPushButton { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 14px; color: #fff4e8;
    background: transparent; border: 1px solid rgba(255,154,60,77); border-radius: 16px; padding: 6px 14px; }
QPushButton:hover { border-color: #ff9a3c; }
QPushButton:disabled { color: rgba(217,184,154,110); border-color: rgba(255,154,60,40); }
QPushButton:checked { background: #ff9a3c; color: #1f0a00; border-color: #ff9a3c; }
QPushButton#quit { color: #ff6a5a; border-color: rgba(255,106,90,130); }
QPushButton#estop { color: #ff6a5a; border-color: #ff6a5a; }
QPushButton#gbtn { font-size: 12px; padding: 5px 2px; }
QPushButton#primary { color: #1f0a00; border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffd27a, stop:1 #ff6a1f); }
QPushButton#primary:disabled { background: rgba(255,154,60,60); color: rgba(31,10,0,140); }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(110,25,15,190); border: 1px solid #ff6a5a; border-radius: 10px; }
QFrame#toast { background: rgba(20,10,5,235); border: 1px solid #ff9a3c; border-radius: 10px; }
QLabel#toasttext { color: #fff4e8; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #fff4e8; background: transparent; border: none;
    selection-background-color: #ff9a3c; selection-color: #1f0a00; }
QPlainTextEdit { font-family: "IBM Plex Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #fff4e8; background: rgba(30,15,8,170); border: 1px solid rgba(255,154,60,110);
    border-radius: 6px; padding: 5px 8px; font-size: 13px; selection-background-color: #ff9a3c;
    selection-color: #1f0a00; }
QComboBox QAbstractItemView { color: #fff4e8; background: #140904; selection-background-color: #ff9a3c;
    selection-color: #1f0a00; border: 1px solid #ff9a3c; }
QTableWidget { color: #fff4e8; background: rgba(12,6,4,180); border: 1px solid rgba(255,154,60,77);
    border-radius: 6px; gridline-color: rgba(255,154,60,46); font-size: 13px; }
QHeaderView::section { font-family: "Big Shoulders Display"; font-weight: 800; font-size: 14px; color: #fff4e8;
    background: rgba(40,20,10,210); border: none; border-bottom: 1px solid rgba(255,154,60,77); padding: 7px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid rgba(255,154,60,77); border-radius: 8px; }
QFrame.tile[st="ok"] { background: rgba(20,60,40,115); border: 1px solid #8fe3a8; }
QFrame.tile[st="stutter"] { background: rgba(80,50,10,115); border: 1px solid #ffd27a; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed rgba(255,154,60,60); }
QSlider::groove:horizontal { height: 4px; background: rgba(255,154,60,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffd27a, stop:1 #ff6a1f);
    border-radius: 2px; }
QSlider::handle:horizontal { background: #fff1d6; border: 2px solid #ff9a3c; width: 14px; margin: -7px 0;
    border-radius: 9px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #ff9a3c; border-radius: 5px;
    background: rgba(30,15,8,170); }
QCheckBox::indicator:hover { border-color: #ffd27a; }
QCheckBox::indicator:checked { background: #ff9a3c; border-color: #ff9a3c; image: url(@CHECKDARK@); }
QFrame#holdbar { background: rgba(30,15,8,170); border: 1px solid #ff9a3c; border-radius: 14px; }
QFrame#holdbar[on="true"] { background: rgba(255,154,60,215); }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #1f0a00; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(255,154,60,90); border-radius: 3px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #140904; }
QMessageBox { background: #140904; }
"""

BLACKHOLE_HELP_CSS = """
h3 { font-family: "Big Shoulders Display"; color: #ffd27a; font-size: 21px; font-weight: 800; text-transform: uppercase; }
h4 { font-family: "Big Shoulders Display"; color: #ff9a3c; font-size: 15px; font-weight: 800; margin-top: 26px;
     margin-bottom: 6px; text-transform: uppercase; }
p, li, td { font-size: 14px; color: #fff4e8; }
b { color: #ffffff; }
i { color: #ffb14a; }
code { font-family: "IBM Plex Mono"; color: #ffd27a; background-color: #2a160c; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


class BlackHoleSky:
    """Stars, a faint orange glow, and the black hole as in the films (Nov 22: \"like the image you see in
    movies\"): a black shadow with a thin bright photon ring, the accretion disk seen almost edge-on as a white-hot
    band crossing in front of the shadow's lower half, and the far side of the disk bent up and over the shadow
    (and under it) by the hole's gravity, as a glowing halo. Streaks in the disk and the halo turn slowly.
    Its centre is 100 px from the left, half way between the end of the menu and the top of the Quit button, then
    10 px lower (Nov 19, Nov 20, Nov 22), so it keeps that spot when the window is resized. The still parts are cached;
    each frame draws only the turning streaks (two small rotated images) and the shadow over them."""

    STAR_COLOURS = ["#ffffff", "#ffe9c7", "#dfe8ff", "#d8e6ff"]
    R = 52                  # the shadow's radius
    DISK_IN, DISK_OUT = 1.35, 3.9      # the disk, in shadow radii
    HALO_OUT = 1.8          # the halo's outer edge, in shadow radii
    FLAT = 0.2             # how flat the disk looks (seen almost edge-on)
    TILT = -4.0             # degrees
    HALO_X = 1.08           # the halo is a little wider than tall
    PERIOD = 14.0           # the disk's streaks go round once in this many seconds
    HALO_PERIOD = 22.0

    def __init__(self):
        rnd = random.Random(777)
        self.still = [(rnd.random(), rnd.random(), rnd.choice((0.6, 0.9, 1.2, 1.6)), rnd.choice(self.STAR_COLOURS))
                      for _ in range(130)]
        self.twinkle = [(rnd.random(), rnd.random(), rnd.uniform(2.0, 2.8), rnd.choice(self.STAR_COLOURS),
                         rnd.random() * math.tau, rnd.uniform(2.6, 5.0)) for _ in range(24)]
        self.cache = None
        self.key = None
        self.parts = None

    @staticmethod
    def shape(r):
        path = QPainterPath()
        path.addRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 10.0, 10.0)
        return path

    @staticmethod
    def centre(w, h):
        # Nov 19: half way between the end of the menu and the bottom, then 30 px lower. Nov 20 (B-1):
        # the sidebar now has the Quit button at the bottom, so "the bottom" is the top of that button.
        # Nov 22 : the film-style halo's bright part starts lower than the old lensing arc, which left a
        # big gap under "Activity log", so it sits 20 px higher than before (10 px lower, not 30)
        bottom = QUIT_TOP[0] if QUIT_TOP[0] else h
        return QPointF(100, (NAV_END[0] + bottom) / 2 + 10)

    # ---------- the parts, drawn once (each centred in its own image) ----------
    @staticmethod
    def _image(wd, ht):
        from PySide6.QtGui import QImage
        img = QImage(int(wd), int(ht), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        return img

    def _streaks(self, r_in, r_out, n, seed, alpha):
        """Thin arcs at random radii and angles: the turbulence in the disk or halo (turned each frame)."""
        from PySide6.QtGui import QPainter
        rnd = random.Random(seed)
        size = int(2 * r_out + 8)
        img = self._image(size // 2, size // 2)               # drawn at half size, then enlarged: soft streaks
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(size / 4, size / 4)
        p.scale(0.5, 0.5)
        cols = [(255, 255, 255), (255, 236, 200), (255, 190, 110), (255, 130, 50)]
        for _ in range(n):
            k = rnd.random() ** 1.6                                   # more of them near the inside
            r = r_in + (r_out - r_in) * k
            c = QColor(*cols[min(3, int(k * 4 + rnd.random() * 0.8))])
            c.setAlphaF(alpha * (1 - 0.75 * k) * rnd.uniform(0.35, 1.0))
            p.setPen(QPen(c, rnd.uniform(1.5, 4.5), Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), int(rnd.uniform(0, 360) * 16), int(rnd.uniform(20, 140) * 16))
        p.end()
        return img.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

    def _disk_half(self, half):
        """The disk's glow, flattened and tilted; \"back\" (above the middle) or \"front\" (below)."""
        from PySide6.QtGui import QPainter
        R = self.R
        ro, ri = self.DISK_OUT * R, self.DISK_IN * R
        img = self._image(2 * ro + 20, 2 * ro + 20)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(img.width() / 2, img.height() / 2)
        p.rotate(self.TILT)
        p.scale(1, self.FLAT)
        p.setClipRect(QRectF(-ro - 2, -ro - 2, 2 * ro + 4, ro + 2) if half == "back" else
                      QRectF(-ro - 2, 0, 2 * ro + 4, ro + 2))
        g = QRadialGradient(QPointF(0, 0), ro)
        a = ri / ro
        for at, (r, gg, b, al) in ((0, (255, 255, 255, 0)), (a - 0.03, (255, 255, 255, 0)), (a, (255, 252, 245, 255)),
                                   (a + 0.08, (255, 240, 215, 245)), (0.58, (255, 190, 110, 200)),
                                   (0.78, (255, 120, 45, 110)), (1, (200, 50, 10, 0))):
            c = QColor(r, gg, b)
            c.setAlphaF(al / 255)
            g.setColorAt(max(0.0, at), c)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(0, 0), ro, ro)
        p.end()
        return img

    def _halo(self):
        """The far side of the disk, bent around the shadow: brightest over the top."""
        from PySide6.QtGui import QConicalGradient, QPainter
        R = self.R
        ro = self.HALO_OUT * R
        img = self._image(2 * ro * self.HALO_X + 10, 2 * ro + 10)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(img.width() / 2, img.height() / 2)
        p.scale(self.HALO_X, 1)
        g = QRadialGradient(QPointF(0, 0), ro)
        for at, (r, gg, b, al) in ((0, (255, 255, 255, 0)), (0.96 / self.HALO_OUT, (255, 255, 255, 0)),
                                   (1.0 / self.HALO_OUT, (255, 252, 242, 255)), (1.18 / self.HALO_OUT, (255, 232, 190, 245)),
                                   (1.38 / self.HALO_OUT, (255, 180, 95, 180)), (1.6 / self.HALO_OUT, (255, 125, 45, 80)),
                                   (1, (255, 100, 30, 0))):
            c = QColor(r, gg, b)
            c.setAlphaF(al / 255)
            g.setColorAt(at, c)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(0, 0), ro, ro)
        mask = QConicalGradient(QPointF(0, 0), 0)           # brighter over the top than at the sides and under
        for at, al in ((0, 0.75), (0.25, 1.0), (0.5, 0.75), (0.75, 0.5), (1, 0.75)):
            c = QColor(0, 0, 0)
            c.setAlphaF(al)
            mask.setColorAt(at, c)
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.drawRect(QRectF(-ro, -ro, 2 * ro, 2 * ro))
        p.fillRect(QRectF(-ro - 2, -ro - 2, 2 * ro + 4, 2 * ro + 4), QBrush(mask))
        p.end()
        return img

    def _shadow(self):
        """The black shadow and its thin photon ring."""
        from PySide6.QtGui import QPainter
        R = self.R
        size = int(2 * R + 24)
        img = self._image(size, size)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(size / 2, size / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0))
        p.drawEllipse(QPointF(0, 0), R, R)
        p.setBrush(Qt.NoBrush)
        for width, col in ((7, (255, 150, 60, 50)), (3.5, (255, 205, 140, 150)), (1.6, (255, 250, 238, 255))):
            p.setPen(QPen(QColor(*col), width))
            p.drawEllipse(QPointF(0, 0), R + 1, R + 1)
        p.end()
        return img

    def _parts(self):
        if self.parts is None:
            R = self.R
            self.parts = {
                "back": self._disk_half("back"), "front": self._disk_half("front"), "halo": self._halo(),
                "shadow": self._shadow(),
                "disk_streaks": self._streaks(self.DISK_IN * R, self.DISK_OUT * R * 0.92, 420, 31, 0.6),
                "halo_streaks": self._streaks(1.04 * R, 1.65 * R, 160, 47, 0.45),
            }
        return self.parts

    def _static(self, w, h, dpr):
        from PySide6.QtGui import QImage, QPainter
        c = self.centre(w, h)
        key = (w, h, dpr, round(c.y()))
        if key == self.key:
            return self.cache
        parts = self._parts()
        img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(self.shape(QRectF(0, 0, w, h)))
        g = QRadialGradient(c, max(w, h) * 0.9)
        g.setColorAt(0, QColor("#1a0c05"))
        g.setColorAt(0.35, QColor("#060302"))
        g.setColorAt(0.7, QColor("#000000"))
        g.setColorAt(1, QColor("#000000"))
        p.fillRect(QRectF(0, 0, w, h), QBrush(g))
        p.setPen(Qt.NoPen)
        for x, y, size, col in self.still:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x * w, y * h), size / 2 + 0.3, size / 2 + 0.3)
        glow = QRadialGradient(c, 300)                              # the warm glow all round
        glow.setColorAt(0, QColor(255, 140, 50, 80))
        glow.setColorAt(0.6, QColor(255, 140, 50, 0))
        glow.setColorAt(1, QColor(255, 140, 50, 0))
        p.setBrush(QBrush(glow))
        p.drawEllipse(c, 300, 300)
        p.save()                                                    # a long soft glow along the disk
        p.translate(c)
        p.rotate(self.TILT)
        p.scale(1, 0.16)
        band = QRadialGradient(QPointF(0, 0), self.DISK_OUT * self.R * 1.3)
        band.setColorAt(0, QColor(255, 170, 90, 120))
        band.setColorAt(1, QColor(255, 120, 40, 0))
        p.setBrush(QBrush(band))
        p.drawEllipse(QPointF(0, 0), self.DISK_OUT * self.R * 1.3, self.DISK_OUT * self.R * 1.3)
        p.restore()
        bloom = QRadialGradient(c, self.R * 2.6)                    # the light spilling round the shadow
        bloom.setColorAt(0.35, QColor(255, 190, 120, 110))
        bloom.setColorAt(0.6, QColor(255, 150, 70, 45))
        bloom.setColorAt(1, QColor(255, 140, 50, 0))
        p.setBrush(QBrush(bloom))
        p.drawEllipse(c, self.R * 2.6, self.R * 2.6)
        for name in ("halo", "back"):                               # what lies behind the shadow
            part = parts[name]
            p.drawImage(QPointF(c.x() - part.width() / 2, c.y() - part.height() / 2), part)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 154, 60, 77), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(self.shape(QRectF(0, 0, w, h)))
        p.end()
        self.cache, self.key = img, key
        return img

    def _turning(self, p, c, img, angle, flat, half=None):
        """A streak image, turned by angle, then flattened (the disk) or widened (the halo)."""
        from PySide6.QtGui import QPainter
        p.save()
        p.translate(c)
        if flat:
            p.rotate(self.TILT)
            p.scale(1, self.FLAT)
            ro = img.width() / 2
            p.setClipRect(QRectF(-ro, -ro, 2 * ro, ro) if half == "back" else QRectF(-ro, 0, 2 * ro, ro),
                          Qt.IntersectClip)
        else:
            p.scale(self.HALO_X, 1)
        p.rotate(angle)
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.drawImage(QPointF(-img.width() / 2, -img.height() / 2), img)
        p.restore()

    def __call__(self, p, rect, t, game_focused=False):
        from PySide6.QtGui import QPainter
        w, h = rect.width(), rect.height()
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        p.drawImage(QPointF(0, 0), self._static(w, h, dpr))
        parts = self._parts()
        c = self.centre(w, h)
        p.save()
        p.setClipPath(self.shape(QRectF(0, 0, w, h)), Qt.IntersectClip)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        for x, y, size, col, off, period in self.twinkle:
            k = 0.5 + 0.5 * math.cos(t / period * math.tau + off)
            k = k * k
            cx, cy = x * w, y * h
            glow = QRadialGradient(QPointF(cx, cy), size * 2.6)
            cc = QColor(col)
            cc.setAlphaF(0.5 * k)
            c0 = QColor(col)
            c0.setAlphaF(0)
            glow.setColorAt(0, cc)
            glow.setColorAt(1, c0)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(cx, cy), size * 2.6, size * 2.6)
            dot = QColor(col)
            dot.setAlphaF(0.08 + 0.92 * k)
            p.setBrush(dot)
            p.drawEllipse(QPointF(cx, cy), size / 2, size / 2)
        disk_angle, halo_angle, boost = self.spin(t)                # the near side moves left to right
        self._turning(p, c, parts["halo_streaks"], halo_angle, False)
        self._turning(p, c, parts["disk_streaks"], disk_angle, True, "back")
        if boost > 0.02:                                            # 1.5.0: brighter while anti-AFK is on
            p.setOpacity(0.85 * boost)
            self._turning(p, c, parts["disk_streaks"], disk_angle, True, "back")
            p.setOpacity(1.0)
        for name in ("shadow", "front"):
            part = parts[name]
            p.drawImage(QPointF(c.x() - part.width() / 2, c.y() - part.height() / 2), part)
        self._turning(p, c, parts["disk_streaks"], disk_angle, True, "front")
        if boost > 0.02:
            p.setOpacity(0.85 * boost)
            self._turning(p, c, parts["disk_streaks"], disk_angle, True, "front")
            self._turning(p, c, parts["halo_streaks"], halo_angle, False)
            p.setOpacity(1.0)
        p.restore()

    FAST = 5.6              # 1.5.0: how much faster the disk turns while anti-AFK is on (14 s -> 2.5 s a turn)

    def spin(self, t):
        """1.5.0 (Nov 29): the disk's and halo's angles. While anti-AFK is on the disk speeds up (and
        brightens) over about a second, and eases back when it goes off. Returns (disk, halo, boost 0..1)."""
        last = getattr(self, "spin_t", None)
        if last is None:
            self.spin_t, self.disk_deg, self.halo_deg, self.boost = t, 0.0, 0.0, 0.0
            self.disk_deg = -360.0 * (t % self.PERIOD) / self.PERIOD
            self.halo_deg = 360.0 * (t % self.HALO_PERIOD) / self.HALO_PERIOD
            last = t
        dt = t - last
        if dt < 0 or dt > 1.0:
            dt = 0.0
        want = 1.0 if (FX.get("afk") and FX.get("on")) else 0.0
        self.boost += (want - self.boost) * min(1.0, dt / 0.8)
        if abs(want - self.boost) < 0.01:
            self.boost = want
        speed = 1.0 + (self.FAST - 1.0) * self.boost
        self.disk_deg = (self.disk_deg - 360.0 * dt * speed / self.PERIOD) % 360.0
        self.halo_deg = (self.halo_deg + 360.0 * dt * (1.0 + 0.6 * self.boost) / self.HALO_PERIOD) % 360.0
        self.spin_t = t
        return self.disk_deg, self.halo_deg, self.boost

    def dirty(self, rect, t, last_t):
        """The black hole (disk, halo and shadow) and the twinkling stars."""
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QRegion
        w, h = rect.width(), rect.height()
        c = self.centre(w, h)
        hw = int(self.DISK_OUT * self.R) + 8
        hh = int(self.HALO_OUT * self.R * 1.0) + 8
        reg = QRegion(QRect(int(c.x()) - hw, int(c.y()) - hh, 2 * hw, 2 * hh))
        for x, y, size, _c, _o, _p in self.twinkle:
            r = int(size * 2.6) + 2
            reg += QRect(int(x * w) - r, int(y * h) - r, 2 * r, 2 * r)
        return reg & QRect(0, 0, int(w), int(h))


BLACKHOLE = {
    "name": "Black Hole",
    "qss": BLACKHOLE_QSS,
    "help_css": BLACKHOLE_HELP_CSS,
    "paint": BlackHoleSky(),
    "animated": True,
    "upgraded": True,
    "radius": 10,
    "caps": True,
    "head_spacing": 2.5,
    "title_spacing": 8.0,
    "palette": {"window": "#000000", "text": "#fff4e8", "base": "#140904", "button": "#2a160c",
                "highlight": "#ff9a3c", "hightext": "#1f0a00", "muted": "#d9b89a"},
    "c": {"accent": "#ff9a3c", "accent2": "#ffd27a", "text": "#fff4e8", "muted": "#d9b89a",
          "on": "#6fe39a", "afk": "#ffd27a", "off": "#ff6a5a", "good": "#8fe3a8", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "rgba(255,154,60,0.18)", "nudge": "#ffd27a",
          "dot": "#ff9a3c", "dot_on": "#fff1d6", "help_text": "#fff4e8"},
    "badge": (255, 154, 60),
    "badge_text": "#1f0a00",
    "badge_radius": 8,
    "side_width": 214,
    "side_head": True,
    "side_sub": "EVENT HORIZON",
    "nav_dots": "line",
    "outline_text": True,      # bright white, extra bold menu text with a dark outline (Nov 19)
    "outline_help": False,     # ... the menu only; the Help topics stay plain
    "outline_left": 36,
    "dial": "spiral",
    "dial_size": (148, 166, 20),   # 148 px and 20 px higher (Nov 19); 18 px under it for the countdown
    "dh_px": 12,               # Device health: Sora is wide, so "Connected" is a size smaller to fit (Nov 20)
    "dial_fill": (210, 68 / 110.0),  # Nov 20 : bigger, as wide as the card allows (up to 210 px)
    "mono": "IBM Plex Mono",
    "key_col_mono": True,
    "key_col": "#ffd27a",
}

THEMES["Black Hole"] = BLACKHOLE


# ==========================================================================
# Supernova: a star blowing apart. A pulsing white-hot core, slowly turning rays, shock waves racing out one
# after another, debris and stars; red, orange and gold.
# ==========================================================================

SUPERNOVA_QSS = """
QWidget { color: #fff4ec; font-family: "Inter", "Noto Sans", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #fff4ec; background: #1a0408; border: 1px solid #ff7a45; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid rgba(255,120,80,64); }
QLabel#title { font-family: "Unbounded"; font-size: 17px; font-weight: 800;
    color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffffff, stop:0.35 #ffd27a, stop:0.7 #ff7a45, stop:1 #ff3d5a); }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 26px;
    color: #ffe0c8; background: transparent; padding: 0; border-radius: 13px; }
QPushButton#winbtn:hover { background: rgba(255,122,69,46); }
QPushButton#closebtn:hover { background: #ff5a78; color: #1a0306; }
QFrame#sidebar { background: transparent; border-right: 1px solid rgba(255,120,80,87); }
QLabel#sidehead { font-family: "Unbounded"; font-weight: 800; font-size: 15px; color: #fff3c4; padding: 4px 8px 0 8px; }
QLabel#sidesub { font-family: "JetBrains Mono"; font-size: 11px; color: #e69a80; padding: 2px 8px 16px 8px; }
QPushButton.nav { text-align: left; font-family: "Unbounded"; font-weight: 500; font-size: 10px; color: #e6b8a8;
    background: transparent; border: 1px solid transparent; border-radius: 19px; padding: 0 10px 0 36px; min-height: 38px; }
QPushButton.nav:hover { color: #fff4ec; }
QPushButton.nav:checked { color: #ffffff; background: rgba(255,122,69,51); border: 1px solid rgba(255,180,120,153); }
QPushButton.helpnav { text-align: left; font-family: "Inter"; font-size: 13px; color: #e6b8a8; border: none;
    border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 8px 10px; min-height: 18px; }
QPushButton.helpnav:hover { color: #fff4ec; }
QPushButton.helpnav:checked { border-left: 3px solid #ff7a45; background: rgba(26,6,10,158); color: #fff4ec; font-weight: 600; }
QFrame.panel, QFrame.gadget { background: rgba(26,6,10,170); border: 1px solid rgba(255,120,80,87); border-radius: 8px; }
QFrame.card { background: rgba(26,6,10,170); border: 1px solid rgba(255,120,80,87); border-radius: 8px; }
QFrame.card[nudge="true"] { border: 1px solid #ffd27a; background: rgba(80,50,10,170); }
QLabel.head { font-family: "Unbounded"; font-weight: 800; font-size: 11px; color: #ff7a45; }
QLabel.ghead { font-family: "Unbounded"; font-weight: 800; font-size: 10px; color: #ff7a45; }
QLabel.pagehead { font-family: "Unbounded"; font-weight: 800; font-size: 15px; color: #ffd27a; }
QLabel.key { color: #e6b8a8; }
QLabel.dim { color: #e6b8a8; font-size: 13px; }
QLabel.cardtitle { font-family: "Unbounded"; font-weight: 800; font-size: 14px; color: #fff4ec; }
QLabel.keycap { font-family: "JetBrains Mono"; font-size: 14px; font-weight: 700; color: #ffd27a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3a1214, stop:1 #1e0709);
    border: 1px solid #0a0203; border-bottom: 6px solid #0a0203; border-radius: 7px; padding: 3px 8px 0 8px;
    min-width: 40px; min-height: 28px; }
QLabel.corner { font-family: "Unbounded"; font-size: 12px; font-weight: 700; color: #ff5a78; }
QLabel.corner[st="on"] { color: #6fe39a; }
QLabel.corner[st="afk"] { color: #ffd27a; }
QLabel.gbig { font-family: "JetBrains Mono"; font-size: 26px; color: #fff4ec; }
QLabel.gsub { color: #e6b8a8; font-size: 11px; }
QFrame.gdiv { background: rgba(255,255,255,36); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "JetBrains Mono"; border: 1px solid rgba(255,120,80,87); border-bottom: 3px solid rgba(255,120,80,87);
    border-radius: 5px; font-size: 11px; font-weight: 700; padding: 6px 0; }
QLabel.lamp[st="on"] { background: #8fe3b0; border-color: #8fe3b0; color: #04140c; }
QLabel.lamp[st="off"] { background: rgba(190,55,70,97); border-color: rgba(225,90,105,140); color: #ffd9dd; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #ffe0c8; border-radius: 14px; padding: 4px 6px; font-size: 11px; color: #ffe0c8; }
QLabel.holdpill[st="on"] { background: #ffe0c8; color: #2a0c00; border-style: solid; }
QPushButton { font-family: "Unbounded"; font-weight: 700; font-size: 10px; color: #fff4ec; background: transparent;
    border: 1px solid rgba(255,120,80,87); border-radius: 16px; padding: 8px 14px; }
QPushButton:hover { border-color: #ff7a45; }
QPushButton:disabled { color: rgba(230,184,168,110); border-color: rgba(255,120,80,40); }
QPushButton:checked { background: #ff7a45; color: #2a0c00; border-color: #ff7a45; }
QPushButton#quit { color: #ff5a78; border-color: rgba(255,90,120,130); }
QPushButton#estop { color: #ff5a78; border-color: #ff5a78; }
QPushButton#gbtn { font-size: 9px; padding: 6px 2px; }
QPushButton#primary { color: #2a0c00; border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffd27a, stop:0.5 #ff7a45, stop:1 #ff3d5a); }
QPushButton#primary:disabled { background: rgba(255,122,69,60); color: rgba(42,12,0,140); }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(110,20,30,190); border: 1px solid #ff5a78; border-radius: 8px; }
QFrame#toast { background: rgba(30,8,12,235); border: 1px solid #ff7a45; border-radius: 8px; }
QLabel#toasttext { color: #fff4ec; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #fff4ec; background: transparent; border: none;
    selection-background-color: #ff7a45; selection-color: #2a0c00; }
QPlainTextEdit { font-family: "JetBrains Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #fff4ec; background: rgba(60,14,16,140); border: 1px solid rgba(255,120,80,110);
    border-radius: 6px; padding: 5px 8px; font-size: 13px; selection-background-color: #ff7a45;
    selection-color: #2a0c00; }
QComboBox QAbstractItemView { color: #fff4ec; background: #1a0408; selection-background-color: #ff7a45;
    selection-color: #2a0c00; border: 1px solid #ff7a45; }
QTableWidget { color: #fff4ec; background: rgba(26,6,10,180); border: 1px solid rgba(255,120,80,87);
    border-radius: 6px; gridline-color: rgba(255,120,80,46); font-size: 13px; }
QHeaderView::section { font-family: "Unbounded"; font-weight: 700; font-size: 10px; color: #fff4ec;
    background: rgba(60,14,16,200); border: none; border-bottom: 1px solid rgba(255,120,80,87); padding: 8px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid rgba(255,120,80,87); border-radius: 6px; }
QFrame.tile[st="ok"] { background: rgba(20,60,40,115); border: 1px solid #8fe3b0; }
QFrame.tile[st="stutter"] { background: rgba(80,50,10,115); border: 1px solid #ffd27a; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed rgba(255,120,80,60); }
QSlider::groove:horizontal { height: 4px; background: rgba(255,120,80,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffd27a, stop:1 #ff3d5a);
    border-radius: 2px; }
QSlider::handle:horizontal { background: #fff3c4; border: 2px solid #ff7a45; width: 14px; margin: -7px 0;
    border-radius: 9px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 2px solid #ff7a45; border-radius: 5px;
    background: rgba(60,14,16,140); }
QCheckBox::indicator:hover { border-color: #ffd27a; }
QCheckBox::indicator:checked { background: #ff7a45; border-color: #ff7a45; image: url(@CHECKDARK@); }
QFrame#holdbar { background: rgba(60,14,16,140); border: 1px solid #ff7a45; border-radius: 14px; }
QFrame#holdbar[on="true"] { background: rgba(255,122,69,215); }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #2a0c00; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(255,122,69,90); border-radius: 3px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #1a0408; }
QMessageBox { background: #1a0408; }
"""

SUPERNOVA_HELP_CSS = """
h3 { font-family: "Unbounded"; color: #ffd27a; font-size: 15px; font-weight: 700; text-transform: uppercase; }
h4 { font-family: "Unbounded"; color: #ff7a45; font-size: 11px; font-weight: 800; margin-top: 26px; margin-bottom: 6px;
     text-transform: uppercase; }
p, li, td { font-size: 14px; color: #fff4ec; }
b { color: #ffffff; }
i { color: #ffb347; }
code { font-family: "JetBrains Mono"; color: #ffd27a; background-color: #3c0e10; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


class SupernovaSky:
    """The supernova's centre is 110 px from the left. Its height is half way between its original spot (470 px
    from the top) and the Black Hole rule (half way between the end of the menu and the top of the Quit button,
    then 30 px lower): Nov 19 ("excellent"), with the Quit button rule from Nov 20. The whole star is
    drawn at 60 % strength, as in the mockup. Still parts are cached; each frame draws the turning rays, the
    pulsing core and the shock waves."""

    STAR_COLOURS = ["#ffffff", "#ffe9c7", "#dfe8ff", "#d8e6ff"]
    DEBRIS = ["#ff3d5a", "#ffd27a", "#ff6a3c", "#ffffff"]
    WAVES = [(0.0, (255, 190, 120)), (1.5, (255, 120, 80)), (3.0, (255, 70, 90))]   # head start s, colour
    WAVE_S = 4.5
    PULSE_S = 2.4
    RAYS_S = 40.0

    def __init__(self):
        rnd = random.Random(1987)
        self.still = [(rnd.random(), rnd.random(), rnd.choice((0.6, 0.9, 1.2, 1.6)), rnd.choice(self.STAR_COLOURS))
                      for _ in range(120)]
        self.twinkle = [(rnd.random(), rnd.random(), rnd.uniform(2.0, 2.8), rnd.choice(self.STAR_COLOURS),
                         rnd.random() * math.tau, rnd.uniform(2.6, 5.0)) for _ in range(24)]
        self.debris = [(rnd.uniform(-320, 320), rnd.uniform(-240, 290), rnd.choice((1.0, 1.5, 2.0)),
                        rnd.choice(self.DEBRIS)) for _ in range(90)]
        self.cache = None
        self.key = None
        self.rays = None

    @staticmethod
    def shape(r):
        path = QPainterPath()
        path.addRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 8.0, 8.0)
        return path

    @staticmethod
    def centre(w, h):
        bottom = QUIT_TOP[0] if QUIT_TOP[0] else h
        return QPointF(110, (470 + (NAV_END[0] + bottom) / 2 + 30) / 2)

    def _static(self, w, h, dpr):
        from PySide6.QtGui import QImage, QPainter
        c = self.centre(w, h)
        key = (w, h, dpr, round(c.y()))
        if key == self.key:
            return self.cache
        img = QImage(int(w * dpr), int(h * dpr), QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipPath(self.shape(QRectF(0, 0, w, h)))
        g = QRadialGradient(c, max(w, h) * 0.95)
        g.setColorAt(0, QColor("#3a0a10"))
        g.setColorAt(0.30, QColor("#1a0408"))
        g.setColorAt(0.65, QColor("#070104"))
        g.setColorAt(1, QColor("#070104"))
        p.fillRect(QRectF(0, 0, w, h), QBrush(g))
        p.setPen(Qt.NoPen)
        for x, y, size, col in self.still:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(x * w, y * h), size / 2 + 0.3, size / 2 + 0.3)
        p.setOpacity(0.7)
        for dx, dy, size, col in self.debris:
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(c.x() + dx, c.y() + dy), size, size)
        p.setOpacity(1)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 120, 80, 87), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(self.shape(QRectF(0, 0, w, h)))
        p.end()
        self.cache, self.key = img, key
        return img

    def _rays(self):
        """About 26 thin rays (2 degrees on, 12 off), fading in from the core and out by 170 px; drawn once."""
        from PySide6.QtGui import QImage, QPainter
        if self.rays is not None:
            return self.rays
        img = QImage(340, 340, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(170, 170)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 220, 150, 89))
        a = 0.0
        while a < 360:
            path = QPainterPath()
            path.moveTo(0, 0)
            path.arcTo(QRectF(-170, -170, 340, 340), -a, -2)
            path.closeSubpath()
            p.drawPath(path)
            a += 14
        far = 240.0
        mask = QRadialGradient(QPointF(0, 0), far)
        mask.setColorAt(0, QColor(0, 0, 0, 0))
        mask.setColorAt(0.12, QColor(0, 0, 0, 0))
        mask.setColorAt(0.20, QColor(0, 0, 0, 255))
        mask.setColorAt(0.70, QColor(0, 0, 0, 0))
        mask.setColorAt(1, QColor(0, 0, 0, 0))
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        p.fillRect(QRectF(-170, -170, 340, 340), QBrush(mask))
        p.end()
        self.rays = img
        return img

    def wave(self, i, t):
        """Wave i at time t: (radius, opacity). Each grows from 0.4x to 5.5x of 60 px over 4.5 s, easing out."""
        head, _col = self.WAVES[i]
        k = ((t + head) % self.WAVE_S) / self.WAVE_S
        e = 1 - (1 - k) ** 2                                  # ease-out
        return 60 * (0.4 + 5.1 * e), 0.95 * (1 - e)

    def __call__(self, p, rect, t, game_focused=False):
        from PySide6.QtGui import QPainter
        w, h = rect.width(), rect.height()
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        p.drawImage(QPointF(0, 0), self._static(w, h, dpr))
        c = self.centre(w, h)
        p.save()
        p.setClipPath(self.shape(QRectF(0, 0, w, h)), Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        for x, y, size, col, off, period in self.twinkle:
            k = 0.5 + 0.5 * math.cos(t / period * math.tau + off)
            k = k * k
            cx, cy = x * w, y * h
            glow = QRadialGradient(QPointF(cx, cy), size * 2.6)
            cc = QColor(col)
            cc.setAlphaF(0.5 * k)
            c0 = QColor(col)
            c0.setAlphaF(0)
            glow.setColorAt(0, cc)
            glow.setColorAt(1, c0)
            p.setBrush(QBrush(glow))
            p.drawEllipse(QPointF(cx, cy), size * 2.6, size * 2.6)
            dot = QColor(col)
            dot.setAlphaF(0.08 + 0.92 * k)
            p.setBrush(dot)
            p.drawEllipse(QPointF(cx, cy), size / 2, size / 2)
        p.setBrush(Qt.NoBrush)
        for i, (_head, (r, g, b)) in enumerate(self.WAVES):     # the shock waves
            rad, op = self.wave(i, t)
            op *= 0.6
            if op < 0.04:                                    # all but gone: not worth drawing
                continue
            for width, alpha in ((11, 0.25), (3, 0.8)):
                col = QColor(r, g, b)
                col.setAlphaF(alpha * op)
                p.setPen(QPen(col, width))
                p.drawEllipse(c, rad, rad)
        self.shock_waves(p, c, w, h)
        p.setPen(Qt.NoPen)
        p.setOpacity(0.6)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.save()                                                # the rays, turning once every 40 s
        p.translate(c)
        p.rotate(360.0 * (t % self.RAYS_S) / self.RAYS_S)
        p.drawImage(QPointF(-170, -170), self._rays())
        p.restore()
        pulse = 1 + 0.12 * (0.5 - 0.5 * math.cos(t / self.PULSE_S * math.tau))   # the core, swelling and easing back
        core = QRadialGradient(c, 50 * pulse)
        core.setColorAt(0, QColor("#ffffff"))
        core.setColorAt(0.25, QColor("#fff3c4"))
        core.setColorAt(0.45, QColor("#ffb347"))
        core.setColorAt(0.65, QColor(255, 80, 40, 128))
        core.setColorAt(0.75, QColor(255, 80, 40, 0))
        core.setColorAt(1, QColor(255, 80, 40, 0))
        p.setBrush(QBrush(core))
        p.drawEllipse(c, 50 * pulse, 50 * pulse)
        p.setOpacity(1)
        p.restore()

    # 1.5.0 (Nov 29): an extra, brighter shock wave from the star on every Settings change, sized by the
    # change, and on big events a flash of the star and two big rings. The slow waves above never change.
    SHOCK = (255, 236, 190)

    @staticmethod
    def live_shocks(now=None):
        now = time.monotonic() if now is None else now
        FX["shocks"] = [x for x in FX["shocks"] if now - x["t0"] < x["dur"]]
        return FX["shocks"]

    def shock_waves(self, p, c, w, h):
        now = time.monotonic()
        for x in self.live_shocks(now):
            k = (now - x["t0"]) / x["dur"]
            if k < 0:
                continue
            e = 1 - (1 - k) ** 3
            rad = 9 + x["r"] * e
            op = 1.0 - 0.45 * min(1, k / 0.7) if k < 0.7 else 0.55 * (1 - k) / 0.3
            if x.get("flash") and k < 0.45:
                f = k / 0.45
                fr = 60 * (0.3 + 1.9 * f)
                g = QRadialGradient(c, fr)
                g.setColorAt(0, QColor(255, 250, 235, int(230 * (1 - f))))
                g.setColorAt(0.5, QColor(255, 200, 120, int(120 * (1 - f))))
                g.setColorAt(1, QColor(255, 160, 80, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawEllipse(c, fr, fr)
                p.setBrush(Qt.NoBrush)
            for width, alpha in ((x["w"] * 4, 0.22), (x["w"], 0.95)):
                col = QColor(*self.SHOCK)
                col.setAlphaF(max(0.0, min(1.0, alpha * op)))
                p.setPen(QPen(col, width))
                p.drawEllipse(c, rad, rad)

    def dirty(self, rect, t, last_t):
        """The rays and core every frame; each wave's ring (now and a frame ago) as a band of four strips; the stars.
        1.5.0: the whole window while an extra shock wave runs (and once more after it, to clear it)."""
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QRegion
        w, h = rect.width(), rect.height()
        if self.live_shocks() or getattr(self, "shock_was", False):
            self.shock_was = bool(FX["shocks"])
            return QRegion(QRect(0, 0, int(w), int(h)))
        c = self.centre(w, h)
        cx, cy = int(c.x()), int(c.y())
        reg = QRegion(QRect(cx - 172, cy - 172, 344, 344))
        for i in range(len(self.WAVES)):
            r0, op0 = self.wave(i, last_t)
            r1, op1 = self.wave(i, t)
            if max(op0, op1) * 0.6 < 0.04 and r1 >= r0:
                continue
            lo, hi = int(min(r0, r1)) - 10, int(max(r0, r1)) + 10
            if r1 < r0:                                         # the wave started again: clear the old ring too
                lo = int(min(r0, r1)) - 10
            reg += QRect(cx - hi, cy - hi, 2 * hi, hi - lo)         # top strip
            reg += QRect(cx - hi, cy + lo, 2 * hi, hi - lo)         # bottom strip
            reg += QRect(cx - hi, cy - hi, hi - lo, 2 * hi)         # left strip
            reg += QRect(cx + lo, cy - hi, hi - lo, 2 * hi)         # right strip
        for x, y, size, _c, _o, _p in self.twinkle:
            r = int(size * 2.6) + 2
            reg += QRect(int(x * w) - r, int(y * h) - r, 2 * r, 2 * r)
        return reg & QRect(0, 0, int(w), int(h))


SUPERNOVA = {
    "name": "Supernova",
    "subnav_plain": True,          # 1.2.1: no dark box behind the open sub-menu (Nov 26)
    "qss": SUPERNOVA_QSS,
    "help_css": SUPERNOVA_HELP_CSS,
    "paint": SupernovaSky(),
    "animated": True,
    "upgraded": True,
    "radius": 8,
    "caps": True,
    "head_spacing": 1.5,
    "title_spacing": 6.0,
    "palette": {"window": "#070104", "text": "#fff4ec", "base": "#1a0408", "button": "#3c0e10",
                "highlight": "#ff7a45", "hightext": "#2a0c00", "muted": "#e6b8a8"},
    "c": {"accent": "#ff7a45", "accent2": "#ffd27a", "text": "#fff4ec", "muted": "#e6b8a8",
          "on": "#6fe39a", "afk": "#ffd27a", "off": "#ff5a78", "good": "#8fe3b0", "warn": "#ffd86a",
          "bad": "#ff8a8a", "track": "rgba(255,120,80,0.18)", "nudge": "#ffd27a",
          "dot": "#ff7a45", "dot_on": "#fff3c4", "help_text": "#fff4ec"},
    "badge": (255, 179, 71),
    "badge_text": "#2a0c00",
    "badge_radius": 6,
    "side_width": 226,
    "side_head": True,
    "side_sub": "STELLAR COLLAPSE",
    "nav_dots": "line",
    "dial": "nova",
    "mono": "JetBrains Mono",
    "key_col_mono": True,
    "key_col": "#ffd27a",
}

THEMES["Supernova"] = SUPERNOVA


# ==========================================================================
# Widget-like (1.5.0, Nov 29): the look of KDE Plasma's desktop widgets on his Gaming activity
# (Memory Usage, Total CPU Use, GPU Monitor, temperatures, Network Speed): slate-grey panels with a thin light
# edge and small rounded corners, Breeze blue, centred widget titles, ring gauges, thin coloured bars, plain
# Noto Sans (KDE's own font, already on Bazzite; Inter if it's missing). The wallpaper plays no part: the
# window is a plain dark charcoal. A still theme (no animation).
# ==========================================================================

WIDGET_QSS = """
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(252,252,252,70); border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3daee9; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QWidget { color: #fcfcfc; font-family: "Noto Sans", "Inter", sans-serif; font-size: 14px; }
QLabel { background: transparent; }
QToolTip { color: #fcfcfc; background: #31363b; border: 1px solid #3daee9; }
QFrame#titlebar { background: transparent; border-bottom: 1px solid rgba(255,255,255,26); }
QLabel#title { font-family: "Noto Sans"; font-size: 17px; font-weight: 600; color: #fcfcfc; }
QPushButton#winbtn, QPushButton#closebtn { border: none; font-size: 14px; min-width: 30px; min-height: 26px;
    color: #c8ccd0; background: transparent; padding: 0; border-radius: 4px; }
QPushButton#winbtn:hover { background: rgba(61,174,233,60); color: #ffffff; }
QPushButton#closebtn:hover { background: #da4453; color: #ffffff; }
QFrame#sidebar { background: transparent; border-right: 1px solid rgba(255,255,255,26); }
QLabel#sidehead { font-family: "Noto Sans"; font-weight: 700; font-size: 20px; color: #fcfcfc; padding: 4px 8px 0 8px; }
QLabel#sidesub { font-family: "Noto Sans"; font-size: 11px; color: #a1a9b1; padding: 2px 8px 16px 8px; }
QPushButton.nav { text-align: left; font-family: "Noto Sans"; font-weight: 500; font-size: 15px;
    color: #eff0f1; background: transparent; border: 1px solid transparent; border-radius: 6px;
    padding: 0 12px 0 14px; min-height: 36px; }
QPushButton.nav:hover { background: rgba(255,255,255,14); }
QPushButton.nav:checked { background: rgba(61,174,233,46); border: 1px solid rgba(61,174,233,170); color: #ffffff; }
QPushButton.helpnav { text-align: left; font-family: "Noto Sans"; font-size: 13px; color: #a1a9b1; border: none;
    border-left: 3px solid transparent; border-radius: 0; background: transparent; padding: 7px 10px; min-height: 18px; }
QPushButton.helpnav:hover { color: #fcfcfc; }
QPushButton.helpnav:checked { border-left: 3px solid #3daee9; background: rgba(61,174,233,30); color: #fcfcfc; font-weight: 600; }
QFrame.panel, QFrame.gadget { background: #2c3034; border: 1px solid rgba(255,255,255,30); border-radius: 6px; }
QFrame.card { background: #2c3034; border: 1px solid rgba(255,255,255,30); border-radius: 6px; }
QFrame.card[nudge="true"] { border: 1px solid #f67400; background: #3a3127; }
QLabel.head { font-family: "Noto Sans"; font-weight: 600; font-size: 15px; color: #fcfcfc; }
QLabel.ghead { font-family: "Noto Sans"; font-weight: 500; font-size: 15px; color: #fcfcfc; }
QLabel.pagehead { font-family: "Noto Sans"; font-weight: 600; font-size: 19px; color: #fcfcfc; }
QLabel.key { color: #a1a9b1; }
QLabel.dim { color: #a1a9b1; font-size: 13px; }
QLabel.cardtitle { font-family: "Noto Sans"; font-weight: 600; font-size: 19px; color: #fcfcfc; }
QLabel.keycap { font-family: "Noto Sans Mono", "JetBrains Mono"; font-size: 13px; font-weight: 600; color: #fcfcfc;
    background: #232629; border: 1px solid rgba(255,255,255,40); border-bottom: 3px solid rgba(255,255,255,40);
    border-radius: 4px; padding: 2px 8px; min-width: 34px; }
QLabel.corner { font-family: "Noto Sans"; font-size: 14px; font-weight: 600; color: #ed6a6a; }
QLabel.corner[st="on"] { color: #5ec13b; }
QLabel.corner[st="afk"] { color: #3daee9; }
QLabel.gbig { font-family: "Noto Sans"; font-size: 30px; font-weight: 300; color: #fcfcfc; }
QLabel.gsub { color: #a1a9b1; font-size: 12px; }
QLabel.dhname { font-size: 13px; }
QFrame.gdiv { background: rgba(255,255,255,30); max-height: 1px; min-height: 1px; border: none; }
QLabel.lamp { font-family: "Noto Sans"; border: 1px solid rgba(255,255,255,40); border-radius: 5px;
    font-size: 11px; font-weight: 700; padding: 5px 0; }
QLabel.lamp[st="on"] { background: #5ec13b; border-color: #5ec13b; color: #0d1a08; }
QLabel.lamp[st="off"] { background: rgba(218,68,83,90); border-color: rgba(237,106,106,150); color: #ffe0e3; }
QLabel.lamp[st="desk"] { background: #e8ecef; border-color: #ffffff; color: #1b1e20; }
QLabel.holdpill { border: 1px dashed #a1a9b1; border-radius: 4px; padding: 4px 6px; font-size: 11px; color: #c8ccd0; }
QLabel.holdpill[st="on"] { background: #3daee9; color: #0b1a22; border: 1px solid #3daee9; }
QPushButton { font-family: "Noto Sans"; font-weight: 500; font-size: 13px; color: #fcfcfc;
    background: #31363b; border: 1px solid rgba(255,255,255,46); border-radius: 4px; padding: 6px 14px; }
QPushButton:hover { border-color: #3daee9; background: #353b41; }
QPushButton:disabled { color: rgba(161,169,177,120); border-color: rgba(255,255,255,20); background: #2a2e32; }
QPushButton:checked { background: rgba(61,174,233,70); color: #ffffff; border-color: #3daee9; }
QPushButton#quit { color: #ed6a6a; border-color: rgba(237,106,106,130); background: transparent; }
QPushButton#estop { color: #ed6a6a; border-color: #ed6a6a; background: transparent; }
QPushButton#gbtn { font-size: 12px; padding: 5px 4px; }
QPushButton#primary { color: #0b1a22; border: 1px solid #3daee9; background: #3daee9; font-weight: 600; }
QPushButton#primary:hover { background: #5cbdf0; }
QPushButton#primary:disabled { background: rgba(61,174,233,60); color: rgba(11,26,34,140); }
QFrame#warn { background: #fff3c4; border: 2px solid #e0a800; border-radius: 6px; }
QFrame#warn QLabel { color: #3a2a00; font-size: 13px; }
QFrame#bad { background: rgba(218,68,83,60); border: 1px solid #da4453; border-radius: 6px; }
QFrame#toast { background: #31363b; border: 1px solid #3daee9; border-radius: 6px; }
QLabel#toasttext { color: #fcfcfc; font-size: 13px; }
QPlainTextEdit, QTextBrowser { color: #fcfcfc; background: transparent; border: none;
    selection-background-color: #3daee9; selection-color: #0b1a22; }
QPlainTextEdit { font-family: "Noto Sans Mono", "JetBrains Mono"; font-size: 11px; }
QLineEdit, QComboBox { color: #fcfcfc; background: #232629; border: 1px solid rgba(255,255,255,46);
    border-radius: 4px; padding: 5px 8px; font-size: 13px; selection-background-color: #3daee9;
    selection-color: #0b1a22; }
QLineEdit:focus, QComboBox:focus { border-color: #3daee9; }
QComboBox QAbstractItemView { color: #fcfcfc; background: #31363b; selection-background-color: #3daee9;
    selection-color: #0b1a22; border: 1px solid #3daee9; }
QTableWidget { color: #fcfcfc; background: #2c3034; border: 1px solid rgba(255,255,255,30); border-radius: 6px;
    gridline-color: rgba(255,255,255,20); font-size: 13px; }
QHeaderView::section { font-family: "Noto Sans"; font-weight: 600; font-size: 13px; color: #fcfcfc;
    background: #31363b; border: none; border-bottom: 2px solid #3daee9; padding: 7px 6px; }
QTableCornerButton::section { background: transparent; border: none; }
QFrame.tile { background: transparent; border: 1px solid rgba(255,255,255,40); border-radius: 5px; }
QFrame.tile[st="ok"] { background: rgba(94,193,59,40); border: 1px solid #5ec13b; }
QFrame.tile[st="stutter"] { background: rgba(246,116,0,40); border: 1px solid #f67400; }
QFrame.tile[st="grey"] { background: transparent; border: 1px dashed rgba(255,255,255,40); }
QSlider::groove:horizontal { height: 6px; background: #3b4045; border-radius: 3px; }
QSlider::sub-page:horizontal { background: #3daee9; border-radius: 3px; }
QSlider::handle:horizontal { background: #fcfcfc; border: 1px solid #3daee9; width: 14px; margin: -5px 0;
    border-radius: 8px; }
QCheckBox { spacing: 10px; font-size: 13px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid rgba(255,255,255,90); border-radius: 3px;
    background: #232629; }
QCheckBox::indicator:hover { border-color: #3daee9; }
QCheckBox::indicator:checked { background: #3daee9; border-color: #3daee9; image: url(@CHECKDARK@); }
QFrame#holdbar { background: #232629; border: 1px solid #3daee9; border-radius: 6px; }
QFrame#holdbar[on="true"] { background: #3daee9; }
QFrame#holdbar QCheckBox { font-weight: 700; font-size: 14px; }
QFrame#holdbar[on="true"] QCheckBox, QFrame#holdbar[on="true"] QLabel { color: #0b1a22; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,50); border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3daee9; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QDialog { background: #232629; }
QMessageBox { background: #232629; }
"""

WIDGET_HELP_CSS = """
h3 { font-family: "Noto Sans"; color: #fcfcfc; font-size: 20px; font-weight: 600; }
h4 { font-family: "Noto Sans"; color: #3daee9; font-size: 15px; font-weight: 600; margin-top: 24px; margin-bottom: 6px; }
p, li, td { font-size: 14px; color: #eff0f1; }
b { color: #ffffff; }
i { color: #7fc9f0; }
code { font-family: "Noto Sans Mono", "JetBrains Mono"; color: #7fc9f0; background-color: #232629; }
td { padding: 5px 10px 5px 0; vertical-align: top; }
"""


def paint_widget(p, rect, t, game_focused=False):
    """Still background: a plain dark charcoal window (no wallpaper), a thin light edge, small round corners."""
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    path = QPainterPath()
    path.addRoundedRect(r, 6, 6)
    page = FX.get("widget_page")
    if page is None:
        p.fillPath(path, QColor("#1b1e20"))
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        return
    # 1.5.0 (Nov 29): on the Status page the window is see-through between the boxes, like Plasma's own
    # widgets; after a few seconds without a click the title bar, the menu, the edge and this background go too
    a = max(0.0, min(1.0, FX.get("widget_chrome", 1.0)))
    if a <= 0.001:
        return
    hole = QPainterPath()
    hole.addRect(QRectF(page))
    bg = QColor("#1b1e20")
    bg.setAlphaF(a)
    p.fillPath(path.subtracted(hole), bg)
    p.setPen(QPen(QColor(255, 255, 255, int(30 * a)), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


WIDGET = {
    "name": "Widget-like",
    "qss": WIDGET_QSS,
    "help_css": WIDGET_HELP_CSS,
    "paint": paint_widget,
    "animated": False,
    "upgraded": True,
    "radius": 6,
    "caps": False,             # Plasma's widgets use normal case
    "head_spacing": 0.0,
    "title_spacing": 1.0,
    "palette": {"window": "#1b1e20", "text": "#fcfcfc", "base": "#232629", "button": "#31363b",
                "highlight": "#3daee9", "hightext": "#0b1a22", "muted": "#a1a9b1"},
    "c": {"accent": "#3daee9", "accent2": "#e93a9a", "text": "#fcfcfc", "muted": "#a1a9b1",
          "on": "#5ec13b", "afk": "#3daee9", "off": "#ed6a6a", "good": "#5ec13b", "warn": "#f6b44a",
          "bad": "#ed6a6a", "track": "#3b4045", "nudge": "#f67400", "help_text": "#eff0f1",
          "bar0": "#3daee9", "bar1": "#e93a9a", "bar2": "#5ec13b", "bar3": "#f08a4b",
          "dot": "#a1a9b1", "dot_on": "#3daee9"},
    "badge": (61, 174, 233),
    "badge_text": "#0b1a22",
    "badge_radius": 4,
    "side_width": 214,
    "side_head": True,
    "side_sub": "Desktop widgets",
    "dial": "gauge",           # a Plasma-style ring gauge (Memory Usage / Total CPU Use)
    "ghead_centre": True,      # Status box titles centred, like the widgets' titles
    "mono": "Noto Sans",
    "key_col_mono": False,
    "key_col": "#3daee9",
}

THEMES["Widget-like"] = WIDGET
