# ----- tiles: sensor tiles + the grid -----

import math
import os
import random
import time

from PySide6.QtCore import Qt, QRectF, QPointF, QRect, QPoint
from PySide6.QtGui import (QPainter, QPen, QBrush, QFont, QFontMetricsF, QPainterPath, QLinearGradient,
                         QDesktopServices)
from PySide6.QtWidgets import QWidget, QScrollArea, QFrame, QToolTip

from . import theme as T
from .widgets import Animated, spin_char

AL = Qt.AlignmentFlag
CYRILLIC = "ДФРСНКМТЕЖЮЯЩЫЙФЛБГЦЧШЗИ"

ASCII_DIGITS = {
    '0': ['█████', '█   █', '█   █', '█   █', '█████'],
    '1': ['  █  ', '  █  ', '  █  ', '  █  ', '  █  '],
    '2': ['█████', '    █', '█████', '█    ', '█████'],
    '3': ['█████', '    █', '█████', '    █', '█████'],
    '4': ['█   █', '█   █', '█████', '    █', '    █'],
    '5': ['█████', '█    ', '█████', '    █', '█████'],
    '6': ['█████', '█    ', '█████', '█   █', '█████'],
    '7': ['█████', '    █', '    █', '    █', '    █'],
    '8': ['█████', '█   █', '█████', '█   █', '█████'],
    '9': ['█████', '█   █', '█████', '    █', '█████'],
    ':': ['     ', '  █  ', '     ', '  █  ', '     '],
}


def fmt_power(w):
    return f"{w:.1f} W" if w is not None else "N/A"


def fmt_gb(b):
    return f"{b / 1024 ** 3:.1f} GB"


def fmt_rate(b):
    return f"{b / 1e6:.1f} MB/s"


# ----- drive usage -----
USE_FULL = 95           # % = maxed out
USE_PULSE = 1.4         # seconds per flash
USE_IDLE = 0.5          # % = idle noise


def pulse(t):
    """fade 1 -> 0.2 -> 1"""
    return 0.6 + 0.4 * math.cos(t * 2 * math.pi / USE_PULSE)


def pct_color(v):
    return T.ORANGE if v is not None and v >= 85 else T.GREEN


def ago(ts):
    if not ts:
        return "never"
    d = max(0, time.time() - ts)
    if d < 60:
        return f"{int(d)}s ago"
    if d < 3600:
        return f"{int(d // 60)}m ago"
    if d < 86400:
        return f"{int(d // 3600)}h ago"
    return f"{int(d // 86400)}d ago"


class Row:
    __slots__ = ("kind", "label", "value", "color", "sub", "frac", "series", "tip", "action",
                 "paint", "hfn", "values", "rpm", "use")

    def __init__(self, kind, **kw):
        self.kind = kind
        for k in self.__slots__[1:]:
            setattr(self, k, kw.get(k))


# ----- tile base -----

class Tile(Animated):
    key = ""
    title = ""

    def __init__(self, app):
        super().__init__(None)
        self.app = app
        self.host = None
        self.collapsed = False
        self.floating = False
        self.dragging = False
        self.drop_hint = 0
        self.snap = {}
        self._hits = []
        self._btns = []
        self._press = None
        self._hover_pos = None
        self._header_bottom = 0
        self._sig = None
        self._gtitle, self._gt_at = self.title, 0.0
        self.setMouseTracking(True)

    # ----- data / sizing -----
    def feed(self, snap):
        self.snap = snap
        self.check_size()

    def subtitle(self):
        return ""

    def accent(self):
        return T.GREEN

    def rows(self):
        return []

    def size_key(self):
        return None

    def pad(self):
        return T.px(12)

    def header_h(self):
        return T.px(30) + (T.px(13) if self.subtitle() else 0)

    def row_h(self, r, width):
        if r.hfn:
            return r.hfn(width)
        return T.px({"cores": 30, "drive": 40, "note": 21}.get(r.kind, 22))

    def content_height(self, width):
        h = self.header_h()
        if not self.collapsed:
            inner = width - 2 * self.pad()
            h += sum(self.row_h(r, inner) for r in self.rows()) + T.px(8)
        return int(math.ceil(h)) + 1

    def check_size(self):
        sig = (self.collapsed, bool(self.subtitle()), T.SCALE, self.size_key(),
               tuple((r.kind, r.hfn is not None) for r in (self.rows() if not self.collapsed else ())))
        if sig != self._sig:
            self._sig = sig
            if self.host is not None:
                self.host.tile_resized(self)

    def toggle_collapse(self):
        self.collapsed = not self.collapsed
        self.app.on_tile_collapsed(self)
        self.check_size()
        self.update()

    # ----- header -----
    def _title_text(self):
        if not self.app.store.get("glitch"):
            return self.title
        if self.t - self._gt_at > 0.08:
            self._gt_at = self.t
            chance = min(self.app.stress() / 100 * 0.30, 0.45)
            self._gtitle = "".join(random.choice(CYRILLIC) if c.isalpha() and random.random() < chance else c
                                   for c in self.title)
        return self._gtitle

    def _wave(self, n, off):
        if n <= 0:
            return ""
        if not self.app.store.get("waves"):
            return "─" * n
        t = self.t * 1.5
        out = []
        for i in range(n):
            w = math.sin(t + (i + off) * 0.4)
            out.append("╴" if w > 0.4 else "╶" if w < -0.4 else "─")
        return "".join(out)

    def paint_header(self, p, r):
        pad = self.pad()
        top, hh = r.top() + T.px(4), T.px(24)
        f = T.font(9.5, True)
        fm = QFontMetricsF(f)
        title = self._title_text()
        tw = fm.horizontalAdvance(title)
        base = top + hh / 2 + fm.ascent() / 2 - T.px(2)
        self._btns = []

        cf = T.font(9, True)
        p.setFont(cf)
        chev = QRectF(r.left() + T.px(6), top, T.px(16), hh)
        p.setPen(T.qc(T.MUTED))
        p.drawText(chev, AL.AlignCenter, "▸" if self.collapsed else "▾")
        self._btns.append((chev, self.toggle_collapse, "collapse / expand"))
        right = r.right() - pad
        if self.floating:
            dock = QRectF(r.right() - T.px(24), top, T.px(18), hh)
            p.setPen(T.qc(T.ORANGE))
            p.drawText(dock, AL.AlignCenter, "⇲")
            self._btns.append((dock, lambda: self.app.dock_tile(self), "dock back into the panel"))
            right = dock.left() - T.px(2)
        left = chev.right() + T.px(2)

        cx = (left + right) / 2
        gap = T.px(8)
        wf = T.font(9)
        cw = QFontMetricsF(wf).horizontalAdvance("─")
        nl = max(0, int((cx - tw / 2 - gap - left) / cw))
        nr = max(0, int((right - (cx + tw / 2 + gap)) / cw))
        p.setFont(wf)
        p.setPen(T.qc(T.GREEN_DIM))
        p.drawText(QPointF(cx - tw / 2 - gap - nl * cw, base), self._wave(nl, 0))
        p.drawText(QPointF(cx + tw / 2 + gap, base), self._wave(nr, nl + 6))
        p.setFont(f)
        p.setPen(T.qc(T.ORANGE))
        p.drawText(QPointF(cx - tw / 2, base), title)
        y = top + hh
        sub = self.subtitle()
        if sub:
            sf = T.font(7.5)
            p.setFont(sf)
            p.setPen(T.qc(T.MUTED))
            el = QFontMetricsF(sf).elidedText(sub, Qt.TextElideMode.ElideRight, r.width() - 2 * pad)
            p.drawText(QRectF(r.left() + pad, y - T.px(3), r.width() - 2 * pad, T.px(13)),
                       AL.AlignHCenter | AL.AlignVCenter, el)
            y += T.px(13)
        self._header_bottom = y
        return y + T.px(2)

    # ----- paint -----
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.fillRect(r, T.qc(T.PANEL))
        hover = self._hover_pos is not None
        p.setPen(T.qc(T.ORANGE if self.drop_hint else (T.BORDER_HI if hover else T.BORDER)))
        p.drawRect(r)
        p.fillRect(QRectF(r.left(), r.top(), T.px(3), r.height()), T.qc(self.accent()))
        y = self.paint_header(p, r)
        self._hits = []
        if not self.collapsed:
            pad = self.pad()
            inner = r.width() - 2 * pad
            for row in self.rows():
                h = self.row_h(row, inner)
                rr = QRectF(r.left() + pad, y, inner, h)
                if hover and (row.tip or row.action) and rr.contains(self._hover_pos):
                    p.fillRect(rr.adjusted(-pad / 2, 0, pad / 2, 0), T.qc(T.GREEN_DK, 80))
                p.save()
                getattr(self, "_row_" + row.kind)(p, row, rr)
                p.restore()
                if row.tip or row.action:
                    self._hits.append((rr, row.tip, row.action))
                y += h
        if self.dragging:
            p.fillRect(r, T.qc(T.BG, 150))
        if self.drop_hint:
            yy = r.top() + 1 if self.drop_hint < 0 else r.bottom() - T.px(3)
            p.fillRect(QRectF(r.left(), yy, r.width(), T.px(3)), T.qc(T.ORANGE))

    def _label_w(self):
        return QFontMetricsF(T.font(8.5, True)).horizontalAdvance("POWER") + T.px(12)

    def _label(self, p, rr, text, color=None):
        p.setFont(T.font(8.5, True))
        p.setPen(T.qc(color or T.MUTED))
        p.drawText(QRectF(rr.left(), rr.top(), self._label_w(), rr.height()), AL.AlignLeft | AL.AlignVCenter, text)

    def _seg_bar(self, p, r, frac, color, use=0.0, use_alpha=1.0):
        seg, gap = T.px(5), max(1.0, T.px(2))
        n = max(1, int((r.width() + gap) / (seg + gap)))
        sw = (r.width() - gap * (n - 1)) / n
        filled = max(0.0, min(1.0, frac)) * n
        used = max(1.0, min(1.0, use) * n) if use > 0 else 0        # drive usage
        dk, col, ucol = T.qc(T.GREEN_DK), T.qc(color), T.qc(T.CYAN)
        for i in range(n):
            cell = QRectF(r.left() + i * (sw + gap), r.top(), sw, r.height())
            p.fillRect(cell, dk)
            a = min(1.0, filled - i)
            if a > 0:
                col.setAlpha(int(255 * a))
                p.fillRect(cell, col)
            a = min(1.0, used - i)
            if a > 0:
                ucol.setAlpha(int(255 * a * use_alpha))
                p.fillRect(cell, ucol)

    def _row_bar(self, p, row, rr):
        lw = self._label_w()
        self._label(p, rr, row.label)
        pf = T.font(9, True)
        pw = QFontMetricsF(pf).horizontalAdvance("100%") + T.px(8)
        bh = T.px(10)
        br = QRectF(rr.left() + lw, rr.center().y() - bh / 2, max(10, rr.width() - lw - pw), bh)
        self._seg_bar(p, br, row.frac or 0, row.color or T.GREEN)
        p.setFont(pf)
        p.setPen(T.qc(row.color or T.GREEN))
        p.drawText(QRectF(br.right(), rr.top(), pw, rr.height()), AL.AlignRight | AL.AlignVCenter, row.value)

    def _row_kv(self, p, row, rr):
        lw = self._label_w()
        self._label(p, rr, row.label)
        vf = T.font(9.5, True)
        p.setFont(vf)
        p.setPen(T.qc(row.color or T.GREEN))
        x = rr.left() + lw
        p.drawText(QRectF(x, rr.top(), rr.width() - lw, rr.height()), AL.AlignLeft | AL.AlignVCenter, row.value)
        if row.sub:
            vw = QFontMetricsF(vf).horizontalAdvance(row.value) + T.px(8)
            sf = T.font(8)
            p.setFont(sf)
            p.setPen(T.qc(T.MUTED))
            room = rr.right() - (x + vw)
            el = QFontMetricsF(sf).elidedText(row.sub, Qt.TextElideMode.ElideRight, max(0, room))
            p.drawText(QRectF(x + vw, rr.top(), room, rr.height()), AL.AlignLeft | AL.AlignVCenter, el)

    def _row_spark(self, p, row, rr):
        lw = self._label_w()
        self._label(p, rr, row.label)
        vf = T.font(9.5, True)
        p.setFont(vf)
        p.setPen(T.qc(row.color or T.GREEN))
        x = rr.left() + lw
        vw = QFontMetricsF(vf).horizontalAdvance("000.0 W") + T.px(10)
        p.drawText(QRectF(x, rr.top(), vw, rr.height()), AL.AlignLeft | AL.AlignVCenter, row.value)
        area = QRectF(x + vw, rr.top() + T.px(4), rr.right() - (x + vw), rr.height() - T.px(8))
        if area.width() < 8:
            return
        bw, gap = T.px(4), max(1.0, T.px(1.5))
        n = max(1, int((area.width() + gap) / (bw + gap)))
        vals = (row.series or [])[-n:]
        p.fillRect(QRectF(area.left(), area.bottom() - 1, area.width(), 1), T.qc(T.GREEN_DK))
        if not vals:
            return
        lo, hi = min(vals), max(vals)
        for i, v in enumerate(vals):
            level = 0 if hi == lo else int((v - lo) / (hi - lo) * 7)
            h = area.height() * (level + 1) / 8
            xx = area.right() - (len(vals) - i) * (bw + gap) + gap
            col = T.GREEN if i == len(vals) - 1 else T.GREEN_DIM
            p.fillRect(QRectF(xx, area.bottom() - h, bw, h), T.qc(col))

    def _row_fan(self, p, row, rr):
        lw = self._label_w()
        self._label(p, rr, row.label)
        vf = T.font(9.5, True)
        p.setFont(vf)
        p.setPen(T.qc(row.color or T.GREEN))
        x = rr.left() + lw
        vw = QFontMetricsF(vf).horizontalAdvance("0000 RPM") + T.px(10)
        p.drawText(QRectF(x, rr.top(), vw, rr.height()), AL.AlignLeft | AL.AlignVCenter, row.value)
        ic = rr.height() * 0.8
        c = QPointF(x + vw + ic / 2, rr.center().y())
        spinning = bool(row.rpm)
        p.save()
        p.translate(c)
        p.rotate(getattr(self, "fan_angle", 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc(T.GREEN_MID if spinning else T.GREEN_DK))
        for _ in range(3):
            p.rotate(120)
            p.drawEllipse(QRectF(ic * 0.05, -ic * 0.13, ic * 0.42, ic * 0.26))
        p.setBrush(T.qc(T.BG))
        p.setPen(QPen(T.qc(T.GREEN_DIM), 1))
        p.drawEllipse(QPointF(0, 0), ic * 0.12, ic * 0.12)
        p.restore()
        track = QRectF(c.x() + ic / 2 + T.px(8), rr.top(), rr.right() - (c.x() + ic / 2 + T.px(8)), rr.height())
        if track.width() < 10:
            return
        cy = rr.center().y()
        p.setPen(QPen(T.qc(T.GREEN_DK), 1))
        p.drawLine(QPointF(track.left(), cy), QPointF(track.right(), cy))
        if not spinning:
            return
        norm = min(row.rpm / max(1, self.app.store.get("fan_max_rpm", 2200)), 1.0)
        dx = track.left() + norm * track.width()
        cycle = 2.2
        phase = (self.t % cycle) / cycle
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(T.qc(T.GREEN, int(220 * (1 - phase))), 1.2))
        rad = T.px(2) + phase * T.px(9)
        p.drawEllipse(QPointF(dx, cy), rad, rad)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc(T.GREEN))
        p.drawEllipse(QPointF(dx, cy), T.px(2.5), T.px(2.5))
        g = QLinearGradient(track.left(), 0, dx, 0)
        g.setColorAt(0, T.qc(T.GREEN, 0))
        g.setColorAt(1, T.qc(T.GREEN, 120))
        p.fillRect(QRectF(track.left(), cy - 0.5, dx - track.left(), 1.5), QBrush(g))

    def _row_cores(self, p, row, rr):
        lw = self._label_w()
        self._label(p, rr, row.label)
        vals = row.values or []
        if not vals:
            return
        area = QRectF(rr.left() + lw, rr.top() + T.px(4), rr.width() - lw, rr.height() - T.px(8))
        gap = max(1.0, T.px(2))
        bw = max(1.0, (area.width() - gap * (len(vals) - 1)) / len(vals))
        for i, v in enumerate(vals):
            cell = QRectF(area.left() + i * (bw + gap), area.top(), bw, area.height())
            p.fillRect(cell, T.qc(T.GREEN_DK, 140))
            h = area.height() * max(0.04, min(1.0, v / 100))
            p.fillRect(QRectF(cell.left(), cell.bottom() - h, bw, h),
                       T.qc(T.ORANGE if v >= 85 else T.GREEN_MID))

    def _row_drive(self, p, row, rr):
        top = QRectF(rr.left(), rr.top() + T.px(1), rr.width(), T.px(20))
        lw = self._label_w()
        self._label(p, top, row.label, T.GREEN)
        pf = T.font(9, True)
        pw = QFontMetricsF(pf).horizontalAdvance("100%") + T.px(8)
        bh = T.px(10)
        br = QRectF(top.left() + lw, top.center().y() - bh / 2, max(10, top.width() - lw - pw), bh)
        use = row.use or 0
        full = use >= USE_FULL
        self._seg_bar(p, br, row.frac or 0, row.color or T.GREEN,
                      1.0 if full else math.sqrt(use / 100), pulse(self.t) if full else 1.0)    # sqrt = light use shows
        p.setFont(pf)
        p.setPen(T.qc(row.color or T.GREEN))
        p.drawText(QRectF(br.right(), top.top(), pw, top.height()), AL.AlignRight | AL.AlignVCenter, row.value)
        sf = T.font(8)
        p.setFont(sf)
        p.setPen(T.qc(T.TEXT))
        p.drawText(QRectF(top.left() + lw, top.bottom(), rr.width() - lw, T.px(16)),
                   AL.AlignLeft | AL.AlignVCenter, row.sub or "")

    def _row_note(self, p, row, rr):
        sf = T.font(8.5)
        p.setFont(sf)
        p.setPen(T.qc(row.color or T.MUTED))
        el = QFontMetricsF(sf).elidedText(row.value or "", Qt.TextElideMode.ElideRight, rr.width())
        p.drawText(rr, AL.AlignLeft | AL.AlignVCenter, el)

    def _row_custom(self, p, row, rr):
        row.paint(p, rr)

    # ----- mouse -----
    def _host_call(self, name, gpos):
        if self.host is not None and hasattr(self.host, name):
            return getattr(self.host, name)(self, gpos)
        return False

    def mousePressEvent(self, e):
        pos = e.position()
        if e.button() == Qt.MouseButton.RightButton:
            self.app.tile_menu(self, e.globalPosition().toPoint())
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        for rect, fn, _ in self._btns:
            if rect.contains(pos):
                fn()
                return
        if pos.y() <= self._header_bottom:
            self._press = e.globalPosition()
            if self._host_call("on_header_press", e.globalPosition()):
                self._press = None
            return
        for rect, _, action in self._hits:
            if action and rect.contains(pos):
                action()
                return

    def mouseMoveEvent(self, e):
        if self._press is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self._host_call("on_header_move", e.globalPosition())
            return
        pos = e.position()
        self._hover_pos = pos
        tip, cur = None, Qt.CursorShape.ArrowCursor
        if pos.y() <= self._header_bottom:
            cur = Qt.CursorShape.SizeAllCursor
            for rect, _, t in self._btns:
                if rect.contains(pos):
                    tip, cur = t, Qt.CursorShape.PointingHandCursor
        else:
            for rect, t, action in self._hits:
                if rect.contains(pos):
                    tip = t() if callable(t) else t
                    if action:
                        cur = Qt.CursorShape.PointingHandCursor
                    break
        self.setCursor(cur)
        if tip:
            QToolTip.showText(e.globalPosition().toPoint(), tip, self)
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, e):
        if self._press is not None and e.button() == Qt.MouseButton.LeftButton:
            self._press = None
            self._host_call("on_header_release", e.globalPosition())

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() <= self._header_bottom:
            self.toggle_collapse()

    def leaveEvent(self, e):
        self._hover_pos = None
        self.unsetCursor()


# ----- tiles -----

class ClockTile(Tile):
    key, title = "clock", "CLOCK"

    def _text(self):
        s = self.app.store.settings
        now = time.localtime()
        if s.get("clock_24h", True):
            txt, ampm = time.strftime("%H:%M" + (":%S" if s.get("clock_seconds") else ""), now), ""
        else:
            txt = time.strftime("%I:%M" + (":%S" if s.get("clock_seconds") else ""), now)
            ampm = time.strftime("%p", now)
        return txt, ampm

    def _alert(self):
        s = self.app.store.settings
        return bool(s.get("clock_alert")) and time.strftime("%H:%M") == s.get("clock_alert_time", "21:11")

    def accent(self):
        return T.RED if self._alert() else T.GREEN

    def size_key(self):
        s = self.app.store.settings
        return (s.get("clock_24h"), s.get("clock_seconds"), s.get("clock_date"))

    def rows(self):
        rows = [Row("custom", hfn=self._clock_h, paint=self._paint_clock, tip=self._tip)]
        if self.app.store.get("clock_date"):
            rows.append(Row("custom", hfn=lambda w: T.px(18), paint=self._paint_date))
        return rows

    def _tip(self):
        up = self.snap.get("uptime", 0)
        d, rem = divmod(int(up), 86400)
        h, rem = divmod(rem, 3600)
        return f"{time.strftime('%A, %d %B %Y')}\nuptime {d}d {h:02d}h {rem // 60:02d}m"

    def _geom(self, w):
        txt, ampm = self._text()
        cols = sum(5 for _ in txt) + len(txt) - 1
        reserve = T.px(30) if ampm else 0
        cell = min(T.px(14), max(2.0, (w - reserve) / cols))
        return txt, ampm, cols, reserve, cell

    def _clock_h(self, w):
        return self._geom(w)[4] * 5 + T.px(14)

    def _paint_clock(self, p, rr):
        txt, ampm, cols, reserve, cell = self._geom(rr.width())
        total = cols * cell
        x0 = rr.center().x() - (total + reserve) / 2
        y0 = rr.top() + T.px(7)
        if self._alert():
            color = T.qc(T.RED, 255 if int(time.time() * 4) % 2 == 0 else 110)
        else:
            color = T.qc(T.GREEN)
        gap = max(1.0, cell * 0.12)
        path = QPainterPath()
        x = x0
        for ch in txt:
            glyph = ASCII_DIGITS.get(ch, ['     '] * 5)
            for ry, line in enumerate(glyph):
                for cx, c in enumerate(line):
                    if c == '█':
                        path.addRect(QRectF(x + cx * cell, y0 + ry * cell, cell - gap, cell - gap))
            x += 6 * cell
        glow = T.qc(color.name(), 45)
        p.setPen(QPen(glow, cell * 0.5))
        p.drawPath(path)
        p.fillPath(path, QBrush(color))
        if ampm:
            p.setFont(T.font(8, True))
            p.setPen(T.qc(T.ORANGE))
            p.drawText(QRectF(x0 + total + T.px(4), y0, reserve, cell * 5), AL.AlignLeft | AL.AlignBottom, ampm)

    def _paint_date(self, p, rr):
        p.setFont(T.font(8, True))
        p.setPen(T.qc(T.MUTED))
        p.drawText(rr, AL.AlignCenter, time.strftime("%a %d %b %Y").upper())


class CpuTile(Tile):
    key, title = "cpu", "CPU"

    def __init__(self, app):
        super().__init__(app)
        self.disp = 0.0

    def subtitle(self):
        return self.app.hub.cpu_name

    def tick(self, dt):
        self.disp += ((self.snap.get("cpu") or 0) - self.disp) * min(1.0, dt * 4)

    def accent(self):
        return self.app.temp_color(self.snap.get("cpu_temp"), T.GREEN)

    def rows(self):
        s, a = self.snap, self.app
        ex = a.store.get("extras")
        t, pk = s.get("cpu_temp"), a.hub.peak("cpu_temp")
        rows = [
            Row("bar", label="USAGE", frac=self.disp / 100, value=f"{self.disp:.0f}%",
                color=pct_color(self.disp), tip=lambda: a.stat_tip("cpu")),
            Row("kv", label="TEMP", value=a.fmt_temp(t), color=a.temp_color(t),
                sub=f"(peak {a.fmt_temp(pk)})" if pk is not None else "", tip=lambda: a.stat_tip("cpu_temp")),
            Row("spark", label="POWER", value=fmt_power(s.get("cpu_power")),
                series=a.hub.recent("cpu_power", 80), tip=lambda: a.stat_tip("cpu_power")),
        ]
        if ex.get("cpu_clock"):
            c = s.get("cpu_clock")
            rows.append(Row("kv", label="CLOCK", value=f"{c / 1000:.2f} GHz" if c else "N/A"))
        if ex.get("cpu_cores") and s.get("cores"):
            rows.append(Row("cores", label="CORES", values=s.get("cores"),
                            tip=lambda: "  ".join(f"{v:.0f}" for v in self.snap.get("cores", []))))
        return rows


class RamTile(Tile):
    key, title = "ram", "RAM"

    def __init__(self, app):
        super().__init__(app)
        self.disp = 0.0

    def tick(self, dt):
        self.disp += ((self.snap.get("ram") or 0) - self.disp) * min(1.0, dt * 4)

    def accent(self):
        return pct_color(self.snap.get("ram"))

    def rows(self):
        s, a = self.snap, self.app
        rows = [
            Row("bar", label="USAGE", frac=self.disp / 100, value=f"{self.disp:.0f}%",
                color=pct_color(self.disp), tip=lambda: a.stat_tip("ram")),
            Row("kv", label="USED", value=f"{fmt_gb(s.get('ram_used', 0))}",
                sub=f"/ {fmt_gb(s.get('ram_total', 0))}  ·  {fmt_gb(s.get('ram_total', 0) - s.get('ram_used', 0))} free"),
        ]
        if a.store.get("extras").get("ram_commit"):
            c = s.get("commit")
            rows.append(Row("kv", label="COMMIT", value=f"{c / 1024:.1f} GB" if c else "N/A"))
        return rows


class GpuTile(Tile):
    key, title = "gpu", "GPU"

    def __init__(self, app):
        super().__init__(app)
        self.disp = 0.0
        self.fan_angle = 0.0

    def subtitle(self):
        return self.app.hub.gpu_name

    def tick(self, dt):
        self.disp += ((self.snap.get("gpu") or 0) - self.disp) * min(1.0, dt * 4)
        self.fan_angle = (self.fan_angle + dt * (self.snap.get("gpu_fan") or 0) * 0.24) % 360

    def accent(self):
        return self.app.temp_color(self.snap.get("gpu_temp"), T.GREEN)

    def rows(self):
        s, a = self.snap, self.app
        ex = a.store.get("extras")
        t, pk = s.get("gpu_temp"), a.hub.peak("gpu_temp")
        g = s.get("gpu")
        fan = s.get("gpu_fan")
        rows = [
            Row("bar", label="USAGE", frac=self.disp / 100, value=f"{self.disp:.0f}%" if g is not None else "N/A",
                color=pct_color(self.disp), tip=lambda: a.stat_tip("gpu")),
            Row("kv", label="TEMP", value=a.fmt_temp(t), color=a.temp_color(t),
                sub=f"(peak {a.fmt_temp(pk)})" if pk is not None else "", tip=lambda: a.stat_tip("gpu_temp")),
            Row("spark", label="POWER", value=fmt_power(s.get("gpu_power")),
                series=a.hub.recent("gpu_power", 80), tip=lambda: a.stat_tip("gpu_power")),
            Row("fan", label="FAN", value=f"{fan} RPM" if fan else "N/A", rpm=fan,
                tip=lambda: a.stat_tip("gpu_fan")),
        ]
        if ex.get("gpu_clocks"):
            cc, mc = s.get("gpu_core_clock"), s.get("gpu_mem_clock")
            rows.append(Row("kv", label="CLOCK", value=f"{cc:.0f} MHz" if cc else "N/A",
                            sub=f"mem {mc:.0f} MHz" if mc else ""))
        if ex.get("gpu_vram"):
            v = s.get("vram")
            rows.append(Row("kv", label="VRAM", value=f"{v / 1024:.2f} GB" if v else "N/A", tip=lambda: a.stat_tip("vram")))
        if ex.get("gpu_fan_pct"):
            fp = s.get("gpu_fan_pct")
            rows.append(Row("kv", label="DUTY", value=f"{fp:.0f}%" if fp is not None else "N/A"))
        if ex.get("gpu_fps"):
            f = s.get("fps")
            rows.append(Row("kv", label="FPS", value=f"{f:.0f}" if f else "--", sub="" if f else "no 3D app"))
        return rows


class StorageTile(Tile):
    key, title = "storage", "STORAGE"

    def __init__(self, app):
        super().__init__(app)
        self.use = {}           # usage % per drive

    def tick(self, dt):
        new = {}
        for dev, u in self.app.hub.disk_use.items():
            old, v = self.use.get(dev, 0.0), u[0] if u[0] >= USE_IDLE else 0.0
            new[dev] = old + (v - old) * min(1.0, dt * (6 if v > old else 2))       # fast up, slow down
        self.use = new

    def _use(self, dev):
        v = self.use.get(dev, 0.0)
        return v if v >= USE_IDLE / 2 and self.app.store.get("drive_usage") else 0

    def _tip(self, d):
        txt = f"{d['mount']}  ·  {d['fs']}\n{d['used'] // 1024 ** 3}GB used\n"
        u = self.app.hub.disk_use.get(d["dev"])
        if u:
            txt += f"usage {u[0]:.1f}%\nread {fmt_rate(u[1])}   write {fmt_rate(u[2])}\n"
        return txt + "click to open"

    def disks(self):
        hidden = {d.upper().rstrip("\\") for d in self.app.store.get("drives_hidden", [])}
        return [d for d in self.snap.get("disks", []) if d["dev"].upper().rstrip("\\") not in hidden]

    def size_key(self):
        return len(self.disks())

    def accent(self):
        return T.ORANGE if any(d["pct"] >= 90 for d in self.disks()) else T.GREEN

    def rows(self):
        ds = self.disks()
        if not ds:
            return [Row("note", value="no drives to show")]
        out = []
        for d in ds:
            col = T.RED if d["pct"] >= 95 else pct_color(d["pct"])
            out.append(Row("drive", label=d["dev"].rstrip("\\") + "\\", frac=d["pct"] / 100, value=f"{d['pct']:.0f}%",
                           color=col, sub=f"{d['free'] // 1024 ** 3}GB free / {d['total'] // 1024 ** 3}GB total",
                           use=self._use(d["dev"]), tip=lambda d=d: self._tip(d),
                           action=lambda m=d["mount"]: os.startfile(m)))
        return out


class NeoTile(Tile):
    key, title = "neocities", "NEOCITIES"

    def __init__(self, app):
        super().__init__(app)
        self.disp = None

    def subtitle(self):
        n = self.app.neo
        dom = (n.info or {}).get("domain")
        if not n.username:
            return ""
        return f"{n.username}.neocities.org" + (f"  ·  {dom}" if dom else "")

    def tick(self, dt):
        v = self.app.neo.views
        if v is None:
            self.disp = None
        elif self.disp is None:
            self.disp = float(v)
        else:
            self.disp += (v - self.disp) * min(1.0, dt * 3)
            if abs(v - self.disp) < 0.5:
                self.disp = float(v)

    def accent(self):
        st = self.app.neo.state
        return T.RED if st == "error" else T.ORANGE if st == "fetching" else T.GREEN

    def size_key(self):
        n = self.app.neo
        return (n.views is None, len(f"{n.views or 0:,}"), n.state == "error" and n.views is None,
                self.app.store.get("neo_show_hits"))

    def rows(self):
        a, n = self.app, self.app.neo
        user = n.username
        settings = lambda: a.open_settings("neocities")
        if not a.store.get("neo_enabled") or not user:
            return [Row("note", value="tracker off -- click to enter your username", color=T.ORANGE, action=settings),
                    Row("note", value="neocities.org/api · no API key needed")]
        if n.views is None:
            if n.state == "error":
                return [Row("note", value=f"✗ {n.error}", color=T.RED, action=settings),
                        Row("note", value="click to change the username", action=settings)]
            return [Row("note", value=f"{spin_char(self.t)} fetching {user} …", color=T.ORANGE)]
        rows = [Row("custom", hfn=self._nix_h, paint=self._paint_nix, action=a.open_site,
                    tip=f"{n.views:,} views -- click to open the site")]
        rows.append(Row("kv", label="TODAY", value=f"+{a.neo_today:,}", sub="since first sync today"))
        if a.store.get("neo_show_hits") and n.hits is not None:
            rows.append(Row("kv", label="HITS", value=f"{n.hits:,}", sub="total page loads"))
        if n.state == "error":
            rows.append(Row("kv", label="SYNC", value="retrying", color=T.ORANGE, sub=n.error, tip=n.error))
        else:
            every = max(60, int(a.store.get("neo_interval", 120)))
            rows.append(Row("kv", label="SYNC", value=ago(n.fetched_at),
                            sub=f"every {every // 60}m" if every >= 60 else f"every {every}s",
                            action=n.refresh_now, tip="click to refresh now"))
        return rows

    def _nix_geom(self, w):
        txt = f"{int(round(self.disp if self.disp is not None else (self.app.neo.views or 0))):,}"
        digits = sum(1 for c in txt if c.isdigit())
        commas = len(txt) - digits
        bw = min(T.px(30), w / max(1, digits + commas * 0.45 + digits * 0.12))
        return txt, bw, bw * 1.45

    def _nix_h(self, w):
        return self._nix_geom(w)[2] + T.px(12)

    def _paint_nix(self, p, rr):
        txt, bw, bh = self._nix_geom(rr.width())
        step, cw = bw * 1.12, bw * 0.45
        total = sum(cw if c == "," else step for c in txt) - (step - bw)
        x = rr.center().x() - total / 2
        y = rr.top() + T.px(6)
        f = QFont(T.mono_family())
        f.setPixelSize(max(6, int(bh * 0.7)))
        f.setBold(True)
        p.setFont(f)
        for c in txt:
            if c == ",":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(T.qc(T.ORANGE, 200))
                p.drawEllipse(QPointF(x + cw / 2, y + bh * 0.86), bw * 0.07, bw * 0.07)
                x += cw
                continue
            box = QRectF(x, y, bw, bh)
            g = QLinearGradient(0, box.top(), 0, box.bottom())
            g.setColorAt(0, T.qc(T.ORANGE_DK, 90))
            g.setColorAt(1, T.qc(T.BG, 255))
            p.setBrush(QBrush(g))
            p.setPen(QPen(T.qc(T.ORANGE_DK), 1))
            p.drawRoundedRect(box, bw * 0.14, bw * 0.14)
            p.setPen(T.qc(T.ORANGE, 60))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                p.drawText(box.translated(dx, dy), AL.AlignCenter, c)
            p.setPen(T.qc(T.ORANGE))
            p.drawText(box, AL.AlignCenter, c)
            p.fillRect(QRectF(box.left() + 2, box.center().y(), bw - 4, 1), T.qc(T.BG, 120))
            x += step


TILE_CLASSES = {c.key: c for c in (ClockTile, CpuTile, RamTile, GpuTile, NeoTile, StorageTile)}


# ----- drag ghost -----

class DragGhost(QWidget):
    """see-through copy of a dragged tile"""

    def __init__(self, tile, grab_offset):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.pix = tile.grab()
        self.off = grab_offset
        self.outside = None
        self.resize(tile.size())
        self.set_outside(False)

    def set_outside(self, outside):
        if outside != self.outside:
            self.outside = outside
            self.setWindowOpacity(0.94 if outside else 0.62)
            self.update()

    def follow(self, gpos, outside):
        self.move(gpos - self.off)
        self.set_outside(outside)

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.pix)
        col = T.ORANGE if self.outside else T.GREEN_MID
        p.setPen(QPen(T.qc(col), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        if self.outside:
            f = T.font(8, True)
            txt = "⇱ RELEASE TO POP OUT"
            w = QFontMetricsF(f).horizontalAdvance(txt) + T.px(12)
            box = QRectF(self.width() - w - 4, self.height() - T.px(20) - 4, w, T.px(20))
            p.fillRect(box, T.qc(T.ORANGE))
            p.setFont(f)
            p.setPen(T.qc(T.BG))
            p.drawText(box, AL.AlignCenter, txt)


# ----- grid -----

class TileGrid(QWidget):
    """masonry layout, reflows on resize"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.tiles = {}
        self.scroll_host = None
        self._drag = None
        self._target = None

    def add(self, tile):
        tile.setParent(self)
        tile.host = self
        tile.floating = False
        self.tiles[tile.key] = tile

    def take(self, tile):
        tile.hide()
        self.tiles.pop(tile.key, None)

    def visible_tiles(self):
        return [self.tiles[k] for k in self.app.store.get("tile_order")
                if k in self.tiles and self.app.tile_visible(k)]

    def compute(self, width):
        vis = self.visible_tiles()
        pad, gap, minw = T.px(12), T.px(10), T.px(275)
        inner = max(40.0, width - 2 * pad)
        if not vis:
            return [], 0
        cols = max(1, min(len(vis), int((inner + gap) // (minw + gap))))
        colw = (inner - gap * (cols - 1)) / cols
        heights = [0.0] * cols
        out = []
        for t in vis:
            c = heights.index(min(heights))
            h = t.content_height(colw)
            x = pad + c * (colw + gap)
            out.append((t, QRect(int(x), int(pad + heights[c]), int(colw), h)))
            heights[c] += h + gap
        return out, int(max(heights) - gap + 2 * pad)

    def relayout(self):
        out, _ = self.compute(self.width())
        shown = set()
        for t, rect in out:
            t.setGeometry(rect)
            t.show()
            shown.add(t)
        for t in self.tiles.values():
            if t not in shown:
                t.hide()
        self.update()

    def resizeEvent(self, e):
        self.relayout()

    def tile_resized(self, tile):
        if self.scroll_host:
            self.scroll_host.refit()

    def paintEvent(self, e):
        if not self.visible_tiles():
            p = QPainter(self)
            p.setFont(T.font(9))
            p.setPen(T.qc(T.MUTED))
            p.drawText(QRectF(self.rect()), AL.AlignCenter,
                       "all tiles are hidden or popped out\nright-click → restore all tiles")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.RightButton:
            self.app.window_menu(e.globalPosition().toPoint())

    # ----- drag to reorder / pop out -----
    def on_header_press(self, tile, gpos):
        self._drag = {"tile": tile, "start": QPointF(gpos), "active": False}
        return False

    def on_header_move(self, tile, gpos):
        d = self._drag
        if not d or d["tile"] is not tile or self.app.store.get("lock_layout"):
            return
        if not d["active"]:
            if (gpos - d["start"]).manhattanLength() < 8:
                return
            d["active"] = True
            start = d["start"].toPoint()
            d["ghost"] = DragGhost(tile, start - tile.mapToGlobal(QPoint(0, 0)))
            tile.dragging = True
            tile.setCursor(Qt.CursorShape.ClosedHandCursor)
            d["ghost"].follow(gpos.toPoint(), False)
            d["ghost"].show()
        outside = not self.window().frameGeometry().contains(gpos.toPoint())
        d["ghost"].follow(gpos.toPoint(), outside)
        local = self.mapFromGlobal(gpos.toPoint())
        target, hint = None, 0
        for t in ([] if outside else self.visible_tiles()):
            if t is not tile and t.geometry().contains(local):
                target = t
                hint = -1 if local.y() < t.geometry().center().y() else 1
                break
        for t in self.tiles.values():
            t.drop_hint = hint if t is target else 0
        self._target = (target, hint)
        sh = self.scroll_host
        if sh:
            vy = sh.viewport().mapFromGlobal(gpos.toPoint()).y()
            bar = sh.verticalScrollBar()
            if vy < 30:
                bar.setValue(bar.value() - 14)
            elif vy > sh.viewport().height() - 30:
                bar.setValue(bar.value() + 14)

    def on_header_release(self, tile, gpos):
        d, self._drag = self._drag, None
        if not d or not d["active"]:
            return
        ghost = d.get("ghost")
        tile.dragging = False
        tile.unsetCursor()
        for t in self.tiles.values():
            t.drop_hint = 0
        target, hint = self._target or (None, 0)
        self._target = None
        if target is not None:
            order = list(self.app.store.get("tile_order"))
            order.remove(tile.key)
            order.insert(order.index(target.key) + (1 if hint > 0 else 0), tile.key)
            self.app.set_order(order)
        elif not self.window().frameGeometry().contains(gpos.toPoint()):
            # land where the ghost was (4px margin)
            g = ghost.geometry() if ghost else QRect(gpos.toPoint(), tile.size())
            self.app.pop_out(tile, geometry=QRect(g.x() - 4, g.y() - 4, g.width() + 8, g.height() + 8))
        if ghost:
            ghost.hide()
            ghost.deleteLater()
        if self.scroll_host:
            self.scroll_host.refit()


class ScrollHost(QScrollArea):
    """scroll area that fits the grid"""

    def __init__(self, grid):
        super().__init__()
        self.grid = grid
        grid.scroll_host = self
        self.setWidget(grid)
        self.setWidgetResizable(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._busy = False

    def refit(self):
        if self._busy:
            return
        self._busy = True
        try:
            vw, vh = self.viewport().width(), self.viewport().height()
            _, h = self.grid.compute(vw)
            self.grid.resize(vw, max(h, vh))
            self.grid.relayout()
        finally:
            self._busy = False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.refit()
