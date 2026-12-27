# ----- theme: palettes, fonts, scale, stylesheet -----

from PySide6.QtGui import QColor, QFont, QFontDatabase

PALETTES = {
    "MATRIX": dict(BG="#030604", PANEL="#07100a", PANEL2="#0b1a10", BORDER="#16391f", BORDER_HI="#2c6b3b",
                   GREEN="#39ff6a", GREEN_MID="#27c552", GREEN_DIM="#1d7f3a", GREEN_DK="#0d3a1b",
                   TEXT="#a9f5bb", MUTED="#4f7d5a", ORANGE="#ff8c1a", ORANGE_DK="#7a3f06",
                   RED="#ff3d3d", CYAN="#4de8ff"),
    "AMBER": dict(BG="#060402", PANEL="#0f0a04", PANEL2="#1a1207", BORDER="#3a2a10", BORDER_HI="#6b4c1c",
                  GREEN="#ffb02e", GREEN_MID="#d98f1c", GREEN_DIM="#8a5a12", GREEN_DK="#3a2606",
                  TEXT="#ffd9a0", MUTED="#7d6340", ORANGE="#ff5a36", ORANGE_DK="#6e2412",
                  RED="#ff2f2f", CYAN="#ffe9a8"),
    "ICE": dict(BG="#020509", PANEL="#06101a", PANEL2="#0a1a2a", BORDER="#13324d", BORDER_HI="#24608f",
                GREEN="#4de8ff", GREEN_MID="#2bb7d6", GREEN_DIM="#1a6f8a", GREEN_DK="#0b2e3d",
                TEXT="#bdf3ff", MUTED="#4d7486", ORANGE="#ff4fd8", ORANGE_DK="#6b1f5b",
                RED="#ff3d6a", CYAN="#b6ff4d"),
    "BLOOD": dict(BG="#070202", PANEL="#120505", PANEL2="#1d0808", BORDER="#3d1212", BORDER_HI="#7a2424",
                  GREEN="#ff3b3b", GREEN_MID="#d42a2a", GREEN_DIM="#8a1a1a", GREEN_DK="#3d0b0b",
                  TEXT="#ffc2c2", MUTED="#865050", ORANGE="#ffd23d", ORANGE_DK="#6b5410",
                  RED="#ffffff", CYAN="#4de8ff"),
    "VAPOR": dict(BG="#07030b", PANEL="#110818", PANEL2="#1b0d26", BORDER="#3a1a52", BORDER_HI="#6b33a0",
                  GREEN="#ff71ce", GREEN_MID="#d45aae", GREEN_DIM="#8a3a74", GREEN_DK="#3d1033",
                  TEXT="#f7d0ff", MUTED="#7d5a8f", ORANGE="#01cdfe", ORANGE_DK="#0b5a6e",
                  RED="#ff3d3d", CYAN="#05ffa1"),
    "MONO": dict(BG="#050505", PANEL="#0d0d0d", PANEL2="#161616", BORDER="#2a2a2a", BORDER_HI="#555555",
                 GREEN="#e8e8e8", GREEN_MID="#bdbdbd", GREEN_DIM="#7a7a7a", GREEN_DK="#2e2e2e",
                 TEXT="#d0d0d0", MUTED="#6e6e6e", ORANGE="#ff3d3d", ORANGE_DK="#5e1616",
                 RED="#ff3d3d", CYAN="#8ad4ff"),
}

# current palette
BG        = "#030604"
PANEL     = "#07100a"
PANEL2    = "#0b1a10"
BORDER    = "#16391f"
BORDER_HI = "#2c6b3b"
GREEN     = "#39ff6a"
GREEN_MID = "#27c552"
GREEN_DIM = "#1d7f3a"
GREEN_DK  = "#0d3a1b"
TEXT      = "#a9f5bb"
MUTED     = "#4f7d5a"
ORANGE    = "#ff8c1a"
ORANGE_DK = "#7a3f06"
RED       = "#ff3d3d"
CYAN      = "#4de8ff"

PALETTE = "MATRIX"
SCALE = 1.0          # ui zoom
ANIM_MS = 33         # ms per frame

_family = None
_font_cache = {}


def apply_palette(name):
    global PALETTE
    if name not in PALETTES:
        name = "MATRIX"
    PALETTE = name
    globals().update(PALETTES[name])


def set_scale(value):
    global SCALE
    SCALE = max(0.6, min(2.2, round(float(value), 2)))
    _font_cache.clear()


def px(v):
    """px at the current zoom"""
    return v * SCALE


def ipx(v):
    return int(round(v * SCALE))


def mono_family():
    global _family
    if _family is None:
        fams = set(QFontDatabase.families())
        _family = next((f for f in ("Cascadia Mono", "Cascadia Code", "Consolas", "Courier New")
                        if f in fams), "monospace")
    return _family


def font(size=10, bold=False):
    """mono font, cached (don't change it)"""
    key = (size, bold, SCALE)
    f = _font_cache.get(key)
    if f is None:
        f = QFont(mono_family())
        f.setPointSizeF(max(5.0, size * SCALE))
        f.setBold(bold)
        f.setStyleHint(QFont.StyleHint.Monospace)
        _font_cache[key] = f
    return f


def qc(hex_color, alpha=255):
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return c


def colorref(hex_color):
    """#rrggbb -> win32 color"""
    c = QColor(hex_color)
    return c.red() | (c.green() << 8) | (c.blue() << 16)


def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def stylesheet():
    f = mono_family()

    def pt(v):
        return f"{v * SCALE:.1f}pt"

    def pxs(v):
        return f"{max(1, round(v * SCALE))}px"

    return f"""
* {{ font-family: "{f}"; font-size: {pt(10)}; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QWidget#rootCompact {{ background: {BG}; border: 1px solid {BORDER_HI}; }}
QWidget {{ background: transparent; }}
QWidget#floatwin {{ background: {BG}; border: 1px solid {BORDER_HI}; }}
QFrame#panel {{ background: {PANEL}; border: 1px solid {BORDER}; }}
QLabel#h1 {{ color: {GREEN}; font-size: {pt(15)}; font-weight: bold; letter-spacing: 2px; }}
QLabel#h2 {{ color: {ORANGE}; font-size: {pt(10)}; font-weight: bold; letter-spacing: 2px; }}
QLabel#muted, QLabel#hint {{ color: {MUTED}; }}
QLabel#hint {{ font-size: {pt(8)}; }}
QLabel#group {{ color: {GREEN_DIM}; font-weight: bold; font-size: {pt(8)}; padding-top: 4px; }}
QLabel#live {{ color: {GREEN}; font-size: {pt(8.5)}; }}
QLabel#liveWarn {{ color: {ORANGE}; font-size: {pt(8.5)}; }}
QLabel#liveBad {{ color: {RED}; font-size: {pt(8.5)}; }}
QToolTip {{ background: {PANEL2}; color: {GREEN}; border: 1px solid {ORANGE}; padding: 4px; }}

QWidget#header {{ background: {BG}; }}
QFrame#nav {{ background: {PANEL}; border: none; border-right: 1px solid {BORDER}; }}
QLabel#navinfo, QLabel#cap {{ color: {MUTED}; font-size: {pt(7.5)}; border: none; }}
QWidget#statusbar {{ background: {PANEL}; border-top: 1px solid {BORDER}; }}
QLabel#status {{ color: {GREEN}; font-size: {pt(8)}; border: none; }}
QLabel#statusR {{ color: {MUTED}; font-size: {pt(8)}; border: none; }}
QWidget#strip {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}
QLabel#stripTitle {{ color: {GREEN}; font-size: {pt(8)}; font-weight: bold; letter-spacing: 1px; }}
QFrame#banner {{ background: {PANEL2}; border: 1px solid {ORANGE_DK}; }}
QLabel#bannerText {{ color: {ORANGE}; font-size: {pt(8.5)}; }}
QLabel#pillOk, QLabel#pillWarn, QLabel#pillInfo {{ color: {BG}; font-weight: bold; padding: 3px 6px; font-size: {pt(8.5)}; }}
QLabel#pillOk {{ background: {GREEN}; }}
QLabel#pillWarn {{ background: {ORANGE}; }}
QLabel#pillInfo {{ background: {CYAN}; }}
QDialog#neon {{ background: {PANEL}; border: 1px solid {ORANGE}; }}
QFrame#sep {{ background: {ORANGE_DK}; border: none; }}

QPushButton {{
    background: {PANEL}; color: {GREEN}; border: 1px solid {GREEN_DIM};
    padding: {pxs(6)} {pxs(14)}; letter-spacing: 1px;
}}
QPushButton:hover {{ border-color: {ORANGE}; color: {ORANGE}; background: {PANEL2}; }}
QPushButton:pressed {{ background: {ORANGE}; color: {BG}; }}
QPushButton:checked {{ background: {GREEN_DK}; color: {GREEN}; border-color: {GREEN}; }}
QPushButton:disabled {{ color: {GREEN_DK}; border-color: {GREEN_DK}; }}
QPushButton#danger {{ color: {ORANGE}; border-color: {ORANGE_DK}; }}
QPushButton#danger:hover {{ background: {ORANGE}; color: {BG}; }}
QPushButton#small {{ padding: {pxs(3)} {pxs(9)}; font-size: {pt(8.5)}; }}
QPushButton#mini {{ padding: 0px {pxs(6)}; border: none; color: {MUTED}; background: transparent; font-size: {pt(9)}; }}
QPushButton#mini:hover {{ color: {ORANGE}; }}
QPushButton#mini:checked {{ color: {GREEN}; background: transparent; }}
QPushButton#nav {{
    text-align: left; border: none; border-left: 3px solid transparent;
    padding: {pxs(10)} {pxs(14)}; color: {MUTED}; background: transparent; font-weight: bold;
}}
QPushButton#nav:hover {{ color: {GREEN}; background: {PANEL2}; }}
QPushButton#nav:checked {{ color: {GREEN}; border-left: 3px solid {ORANGE}; background: {PANEL2}; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: {pxs(13)}; height: {pxs(13)}; border: 1px solid {GREEN_DIM}; background: {BG}; }}
QCheckBox::indicator:hover {{ border-color: {ORANGE}; }}
QCheckBox::indicator:checked {{ background: {GREEN}; border-color: {GREEN}; }}
QCheckBox:disabled {{ color: {MUTED}; }}
QCheckBox::indicator:disabled {{ border-color: {GREEN_DK}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QTimeEdit, QComboBox, QPlainTextEdit {{
    background: {BG}; border: 1px solid {BORDER}; padding: {pxs(4)} {pxs(6)};
    selection-background-color: {ORANGE}; selection-color: {BG};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QComboBox:focus {{ border-color: {GREEN_MID}; }}
QComboBox QAbstractItemView {{ background: {PANEL}; border: 1px solid {GREEN_DIM};
    selection-background-color: {GREEN_DK}; selection-color: {GREEN}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox::down-arrow {{ image: none; border-left: 4px solid transparent; border-right: 4px solid transparent;
    border-top: 6px solid {GREEN}; width: 0; height: 0; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 14px; background: {PANEL2}; border: none; }}

QSlider::groove:horizontal {{ height: 4px; background: {GREEN_DK}; }}
QSlider::handle:horizontal {{ background: {ORANGE}; width: 10px; margin: -6px 0; }}
QSlider::sub-page:horizontal {{ background: {GREEN_MID}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: {BG}; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {GREEN_DK}; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {GREEN_DIM}; }}
QScrollBar:horizontal {{ background: {BG}; height: 8px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {GREEN_DK}; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QMenu {{ background: {PANEL}; border: 1px solid {GREEN_DIM}; padding: 3px; }}
QMenu::item {{ padding: {pxs(4)} {pxs(18)} {pxs(4)} {pxs(22)}; }}
QMenu::item:selected {{ background: {GREEN_DK}; color: {GREEN}; }}
QMenu::item:disabled {{ color: {ORANGE}; font-weight: bold; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 3px 6px; }}
QMenu::indicator {{ width: {pxs(10)}; height: {pxs(10)}; border: 1px solid {GREEN_DIM}; margin-left: 6px; }}
QMenu::indicator:checked {{ background: {GREEN}; border-color: {GREEN}; }}
"""
