# ----- charts: the graphs page -----

import time

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QPen, QBrush, QPainterPath, QLinearGradient, QFontMetricsF
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
                             QScrollArea, QButtonGroup, QFrame)

from . import theme as T

AL = Qt.AlignmentFlag

CHARTS = [  # key, label, unit, lo, hi
    ("cpu", "CPU LOAD", "%", 0, 100),
    ("gpu", "GPU LOAD", "%", 0, 100),
    ("cpu_temp", "CPU TEMP", "temp", None, None),
    ("gpu_temp", "GPU TEMP", "temp", None, None),
    ("cpu_power", "CPU POWER", "W", 0, None),
    ("gpu_power", "GPU POWER", "W", 0, None),
    ("ram", "RAM", "%", 0, 100),
    ("gpu_fan", "GPU FAN", "RPM", 0, None),
    ("vram", "VRAM", "MB", 0, None),
]
WINDOWS = [(60, "1M"), (300, "5M"), (900, "15M"), (3600, "60M")]


class LineChart(QWidget):
    def __init__(self, app, key, label, unit, lo, hi):
        super().__init__()
        self.app, self.key, self.label, self.unit, self.lo, self.hi = app, key, label, unit, lo, hi
        self.window = 300
        self.data = []
        self.hover = None
        self.setMouseTracking(True)
        self.rescale()

    def rescale(self):
        self.setMinimumHeight(T.ipx(150))

    def conv(self, v):
        return self.app.temp_val(v) if self.unit == "temp" else v

    def fmt(self, v):
        if v is None:
            return "--"
        if self.unit == "temp":
            return f"{v:.0f}°{self.app.store.get('temp_unit', 'C')}"
        if self.unit == "%":
            return f"{v:.0f}%"
        if self.unit == "W":
            return f"{v:.1f} W"
        if self.unit == "MB":
            return f"{v / 1024:.2f} GB"
        return f"{v:.0f} {self.unit}"

    def refresh(self):
        self.data = [(t, self.conv(v)) for t, v in self.app.hub.series(self.key, self.window)]
        self.update()

    def mouseMoveEvent(self, e):
        self.hover = e.position()
        self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.fillRect(r, T.qc(T.PANEL))
        p.setPen(T.qc(T.BORDER_HI if self.hover else T.BORDER))
        p.drawRect(r)
        vals = [v for _, v in self.data]
        hf = T.font(8.5, True)
        p.setFont(hf)
        p.setPen(T.qc(T.ORANGE))
        p.drawText(QRectF(r.left() + T.px(10), r.top() + T.px(6), r.width(), T.px(16)), AL.AlignLeft | AL.AlignVCenter,
                   f"// {self.label}")
        p.setFont(T.font(10, True))
        p.setPen(T.qc(T.GREEN))
        p.drawText(QRectF(r.left(), r.top() + T.px(4), r.width() - T.px(10), T.px(20)), AL.AlignRight | AL.AlignVCenter,
                   self.fmt(vals[-1] if vals else None))
        if vals:
            p.setFont(T.font(7.5))
            p.setPen(T.qc(T.MUTED))
            p.drawText(QRectF(r.left() + T.px(10), r.top() + T.px(21), r.width() - T.px(20), T.px(12)),
                       AL.AlignLeft | AL.AlignVCenter,
                       f"min {self.fmt(min(vals))}  ·  avg {self.fmt(sum(vals) / len(vals))}  ·  max {self.fmt(max(vals))}")

        plot = r.adjusted(T.px(48), T.px(40), -T.px(10), -T.px(20))
        if plot.width() < 20 or plot.height() < 20:
            return
        lo = self.lo if self.lo is not None else (min(vals) if vals else 0)
        hi = self.hi if self.hi is not None else (max(vals) if vals else 1)
        if self.lo is None or self.hi is None:
            min_span = {"temp": 8.0, "W": 10.0, "RPM": 400.0, "MB": 1024.0}.get(self.unit, 4.0)
            pad = max((hi - lo) * 0.15, (min_span - (hi - lo)) / 2, 0)
            if self.hi is None:
                hi = hi + pad
            if self.lo is None:
                lo = lo - pad
            if self.lo is not None and hi - lo < min_span:
                hi = lo + min_span
        if hi - lo < 1e-6:
            hi = lo + 1
        lf = T.font(7)
        p.setFont(lf)
        for k in range(5):
            y = plot.top() + plot.height() * k / 4
            p.setPen(QPen(T.qc(T.GREEN_DK, 140), 1, Qt.PenStyle.DotLine if k not in (0, 4) else Qt.PenStyle.SolidLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(T.qc(T.MUTED))
            p.drawText(QRectF(r.left(), y - T.px(7), plot.left() - r.left() - T.px(5), T.px(14)),
                       AL.AlignRight | AL.AlignVCenter, self.fmt(hi - (hi - lo) * k / 4).replace(" W", "W"))
        now = time.time()
        t0 = now - self.window
        for k, txt in ((0, f"-{self.window / 60:g}m"), (0.5, f"-{self.window / 120:g}m"), (1, "now")):
            x = plot.left() + plot.width() * k
            al = AL.AlignLeft if k == 0 else AL.AlignRight if k == 1 else AL.AlignHCenter
            rx = x if k == 0 else x - T.px(60) if k == 1 else x - T.px(30)
            p.drawText(QRectF(rx, plot.bottom() + T.px(3), T.px(60), T.px(14)), al | AL.AlignVCenter, txt)

        def pt(t, v):
            return QPointF(plot.left() + (t - t0) / self.window * plot.width(),
                           plot.bottom() - (min(max(v, lo), hi) - lo) / (hi - lo) * plot.height())

        if len(self.data) >= 2:
            gap_s = max(3.0, self.app.hub.interval * 3.5)
            path = QPainterPath()
            segs, cur, prev = [], [], None
            for t, v in self.data:
                if prev is not None and t - prev > gap_s and cur:
                    segs.append(cur)
                    cur = []
                cur.append(pt(t, v))
                prev = t
            if cur:
                segs.append(cur)
            col = T.GREEN
            for seg in segs:
                if len(seg) < 2:
                    continue
                sp = QPainterPath(seg[0])
                for q in seg[1:]:
                    sp.lineTo(q)
                fill = QPainterPath(sp)
                fill.lineTo(seg[-1].x(), plot.bottom())
                fill.lineTo(seg[0].x(), plot.bottom())
                g = QLinearGradient(0, plot.top(), 0, plot.bottom())
                g.setColorAt(0, T.qc(col, 80))
                g.setColorAt(1, T.qc(col, 0))
                p.fillPath(fill, QBrush(g))
                path.addPath(sp)
            p.setPen(QPen(T.qc(col), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        elif not self.data:
            p.setFont(T.font(8))
            p.setPen(T.qc(T.MUTED))
            p.drawText(plot, AL.AlignCenter, "no data -- needs MSI Afterburner" if self.key not in ("cpu", "ram")
                       else "collecting…")

        if self.hover is not None and self.data and plot.contains(self.hover):
            th = t0 + (self.hover.x() - plot.left()) / plot.width() * self.window
            t, v = min(self.data, key=lambda tv: abs(tv[0] - th))
            q = pt(t, v)
            p.setPen(QPen(T.qc(T.ORANGE, 160), 1))
            p.drawLine(QPointF(q.x(), plot.top()), QPointF(q.x(), plot.bottom()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T.qc(T.ORANGE))
            p.drawEllipse(q, T.px(3), T.px(3))
            txt = f"{time.strftime('%H:%M:%S', time.localtime(t))}  {self.fmt(v)}"
            bf = T.font(8, True)
            fm = QFontMetricsF(bf)
            bw, bh = fm.horizontalAdvance(txt) + T.px(12), T.px(18)
            bx = min(max(plot.left(), q.x() - bw / 2), plot.right() - bw)
            by = max(plot.top(), q.y() - bh - T.px(8))
            box = QRectF(bx, by, bw, bh)
            p.setBrush(T.qc(T.PANEL2))
            p.setPen(QPen(T.qc(T.ORANGE), 1))
            p.drawRect(box)
            p.setFont(bf)
            p.setPen(T.qc(T.GREEN))
            p.drawText(box, AL.AlignCenter, txt)


class GraphsView(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)
        head = QHBoxLayout()
        h = QLabel("// HISTORY")
        h.setObjectName("h2")
        head.addWidget(h)
        hint = QLabel("hover a chart to inspect")
        hint.setObjectName("hint")
        head.addWidget(hint)
        head.addStretch(1)
        self.group = QButtonGroup(self)
        cur = int(app.store.get("graph_window", 300))
        for secs, label in WINDOWS:
            b = QPushButton(label)
            b.setObjectName("small")
            b.setCheckable(True)
            b.setChecked(secs == cur)
            b.clicked.connect(lambda _=False, s=secs: self.set_window(s))
            self.group.addButton(b)
            head.addWidget(b)
        rp = QPushButton("RESET PEAKS")
        rp.setObjectName("small")
        rp.clicked.connect(lambda: app.hub.reset_peaks())
        head.addWidget(rp)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.grid = QGridLayout(holder)
        self.grid.setContentsMargins(0, 0, 4, 0)
        self.grid.setSpacing(10)
        scroll.setWidget(holder)
        lay.addWidget(scroll, 1)
        self.charts = [LineChart(app, *c) for c in CHARTS]
        for c in self.charts:
            c.window = cur
        self._cols = 0
        self._arrange(2)

    def _arrange(self, cols):
        if cols == self._cols:
            return
        self._cols = cols
        for c in self.charts:
            self.grid.removeWidget(c)
        for i, c in enumerate(self.charts):
            self.grid.addWidget(c, i // cols, i % cols)

    def resizeEvent(self, e):
        w = self.width() / max(T.SCALE, 0.1)
        self._arrange(1 if w < 640 else 2 if w < 1250 else 3)
        super().resizeEvent(e)

    def set_window(self, secs):
        self.app.store.set("graph_window", secs)
        for c in self.charts:
            c.window = secs
        self.tick()

    def tick(self):
        if self.isVisible():
            for c in self.charts:
                c.refresh()

    def rescale(self):
        for c in self.charts:
            c.rescale()
