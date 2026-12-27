# ----- widgets: animated parts -----

import os
import random
import time

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QPoint, QRect, QSize, QUrl, Signal, QEvent, QObject
from PySide6.QtGui import (QPainter, QColor, QPen, QBrush, QLinearGradient, QRadialGradient, QFontMetricsF,
                         QPixmap, QMovie, QDesktopServices)
from PySide6.QtWidgets import QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QCheckBox

from . import theme as T

AL = Qt.AlignmentFlag
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def spin_char(t, speed=12):
    return SPIN[int(t * speed) % len(SPIN)]


class Animated(QWidget):
    """widget with its own frame timer, runs while visible"""

    def __init__(self, parent=None, interval=None):
        super().__init__(parent)
        self._fixed_interval = interval
        self._timer = QTimer(self)
        self._timer.setInterval(interval or T.ANIM_MS)
        self._timer.timeout.connect(self._on_timer)
        self._clock = time.perf_counter()
        self.t = random.random() * 10

    def sync_fps(self):
        if self._fixed_interval is None:
            self._timer.setInterval(T.ANIM_MS)

    def showEvent(self, e):
        self._clock = time.perf_counter()
        self.sync_fps()
        self._timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _on_timer(self):
        now = time.perf_counter()
        dt = min(now - self._clock, 0.25)
        self._clock = now
        self.t += dt
        self.tick(dt)
        self.update()

    def tick(self, dt):
        pass


# ----- marquee -----

class Marquee(Animated):
    """ticker: provider() -> [(text, color)]"""

    def __init__(self, provider, parent=None):
        super().__init__(parent, 16)
        self.provider = provider
        self.speed = 70
        self.offset = 0.0
        self.paused = False
        self.laid, self.cycle = [], 1.0
        self._refresh = QTimer(self)
        self._refresh.timeout.connect(self.refresh)
        self._refresh.start(1000)
        self.setToolTip("hover to pause")
        self.rescale()

    def rescale(self):
        self.setFixedHeight(T.ipx(28))
        self.refresh()

    def refresh(self):
        f = T.font(10, bold=True)
        fm = QFontMetricsF(f)
        sep = "   ◆   "
        sw = fm.horizontalAdvance(sep)
        laid, x = [], 0.0
        for text, color in self.provider():
            w = fm.horizontalAdvance(text)
            laid.append((x, w, text, color))
            x += w
            laid.append((x, sw, sep, None))
            x += sw
        self.laid, self.cycle = laid, max(x, 1.0)
        self.offset %= self.cycle

    def enterEvent(self, e):
        self.paused = True

    def leaveEvent(self, e):
        self.paused = False

    def tick(self, dt):
        if not self.paused:
            self.offset = (self.offset + self.speed * T.SCALE * dt) % self.cycle

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), T.qc(T.PANEL))
        p.setPen(T.qc(T.BORDER))
        p.drawLine(0, 0, w, 0)
        p.drawLine(0, h - 1, w, h - 1)
        f = T.font(10, bold=True)
        p.setFont(f)
        base = h / 2 + QFontMetricsF(f).ascent() / 2 - 2
        tag = T.px(86)
        x0 = -self.offset + tag
        while x0 < w:
            for x, tw, text, color in self.laid:
                X = x0 + x
                if X > w:
                    break
                if X + tw < 0:
                    continue
                p.setPen(T.qc(color or T.ORANGE))
                p.drawText(QPointF(X, base), text)
            x0 += self.cycle
        fade = T.px(60)
        for x, flip in ((tag, False), (w - fade, True)):
            g = QLinearGradient(x, 0, x + fade, 0)
            a, b = T.qc(T.PANEL, 255), T.qc(T.PANEL, 0)
            g.setColorAt(0, b if flip else a)
            g.setColorAt(1, a if flip else b)
            p.fillRect(QRectF(x, 1, fade, h - 2), QBrush(g))
        p.fillRect(QRectF(0, 1, tag, h - 2), T.qc(T.PANEL))
        blink = (int(self.t * 2) % 2 == 0) and not self.paused
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.qc(T.RED if blink else T.ORANGE_DK))
        p.drawEllipse(QPointF(T.px(14), h / 2), T.px(4), T.px(4))
        p.setPen(T.qc(T.ORANGE))
        p.drawText(QPointF(T.px(24), base), "PAUSED" if self.paused else "LIVE")


# ----- glitchy logo -----

class GlitchLabel(Animated):
    def __init__(self, text, sub="", parent=None):
        super().__init__(parent, 40)
        self.text, self.sub = text, sub
        self.next_glitch = 2.0
        self.glitch_until = 0.0
        self.enabled_fx = True
        self.rescale()

    def rescale(self):
        fm = QFontMetricsF(T.font(17, bold=True))
        self.setFixedHeight(T.ipx(46))
        self.setMinimumWidth(int(max(fm.horizontalAdvance(self.text + "█"),
                                     QFontMetricsF(T.font(8)).horizontalAdvance(self.sub)) + T.px(20)))

    def mousePressEvent(self, e):
        self.glitch_until = self.t + 0.5

    def tick(self, dt):
        if self.t > self.next_glitch:
            if self.enabled_fx:
                self.glitch_until = self.t + random.uniform(0.12, 0.3)
            self.next_glitch = self.t + random.uniform(3, 7)

    def paintEvent(self, e):
        p = QPainter(self)
        f = T.font(17, bold=True)
        p.setFont(f)
        fm = QFontMetricsF(f)
        base = T.px(26)
        x = 4
        glitch = self.t < self.glitch_until
        if glitch:
            for col, dx in ((T.ORANGE, -2), (T.CYAN, 2)):
                p.setPen(T.qc(col, 170))
                p.drawText(QPointF(x + dx + random.uniform(-2, 2), base), self.text)
        p.setPen(T.qc(T.GREEN))
        p.drawText(QPointF(x, base), self.text)
        if glitch:
            for _ in range(3):
                y = random.uniform(4, base + 4)
                hgt = random.uniform(2, 6)
                p.save()
                p.setClipRect(QRectF(0, y, self.width(), hgt))
                p.fillRect(QRectF(0, y, self.width(), hgt), T.qc(T.BG))
                p.setPen(T.qc(T.GREEN))
                p.drawText(QPointF(x + random.uniform(-8, 8), base), self.text)
                p.restore()
        tw = fm.horizontalAdvance(self.text)
        if int(self.t * 2) % 2 == 0:
            p.fillRect(QRectF(x + tw + 4, base - fm.ascent() + 3, T.px(10), fm.ascent() - 2), T.qc(T.ORANGE))
        p.setFont(T.font(8))
        p.setPen(T.qc(T.MUTED))
        p.drawText(QPointF(x + 2, base + T.px(15)), self.sub)


# ----- dialogs -----

class NeonDialog(QDialog):
    """themed dialog: buttons = [(key, label, style)]"""

    def __init__(self, parent, title, body, buttons, extra=None, width=480):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.choice = None
        self._drag = None
        self.setObjectName("neon")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(10)
        head = QLabel(f"// {title}")
        head.setObjectName("h2")
        lay.addWidget(head)
        line = QFrame()
        line.setObjectName("sep")
        line.setFixedHeight(1)
        lay.addWidget(line)
        width = T.ipx(width)
        if body:
            lbl = QLabel(body)
            lbl.setWordWrap(True)
            lbl.setTextFormat(Qt.TextFormat.RichText)
            lbl.setMinimumWidth(width - 40)
            lay.addWidget(lbl)
        if extra is not None:
            lay.addWidget(extra, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        for i, (key, label, obj) in enumerate(buttons):
            b = QPushButton(label)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            row.addWidget(b)
            if i == 0:
                b.setDefault(True)
        lay.addLayout(row)
        self.setMinimumWidth(width)

    def _pick(self, key):
        self.choice = key
        self.accept()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    @classmethod
    def ask(cls, parent, title, body, buttons, extra=None, width=480):
        d = cls(parent, title, body, buttons, extra, width)
        d.exec()
        return d.choice


# ----- first-launch tips -----

class TipsDialog(QDialog):
    """tips window: .choice = ok / widget / neo"""

    def __init__(self, parent, title, in_widget_mode=False, dont_show=False):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setObjectName("neon")
        self.choice = "ok"
        self._drag = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(12)
        head = QLabel(f"// WELCOME TO {title}")
        head.setObjectName("h2")
        lay.addWidget(head)
        line = QFrame()
        line.setObjectName("sep")
        line.setFixedHeight(1)
        lay.addWidget(line)

        self.callout = QLabel(
            f"<div style='font-size:{15 * T.SCALE:.0f}pt;font-weight:bold;color:{T.GREEN}'>WIDGET MODE</div>"
            f"<div style='color:{T.TEXT};margin-top:6px'>just the tiles, for the empty space on your monitor<br>"
            f"press <b style='color:{T.ORANGE}'>Ctrl+M</b> to switch</div>")
        self.callout.setTextFormat(Qt.TextFormat.RichText)
        self.callout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.callout)

        rows = [("TILES", "drag to move, pull out to float, right-click for more"),
                ("DRIVES", f"<span style='color:{T.CYAN}'>this color</span> = how busy the drive is right now"),
                ("TEMPS", "keep MSI Afterburner open, they come from there"),
                ("NEOCITIES", "add your username to see your site's views")]
        tips = QLabel("<table cellspacing='0' cellpadding='4'>" + "".join(
            f"<tr><td style='color:{T.ORANGE}'><b>{k}</b>&nbsp;&nbsp;</td><td>{v}</td></tr>" for k, v in rows)
            + "</table>")
        tips.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(tips)

        self.dont_show = QCheckBox("don't show this again (F1 opens it)")
        self.dont_show.setChecked(dont_show)
        lay.addWidget(self.dont_show)
        row = QHBoxLayout()
        row.addStretch(1)
        neo = QPushButton("SET UP NEOCITIES")
        neo.clicked.connect(lambda: self._pick("neo"))
        row.addWidget(neo)
        if not in_widget_mode:
            wm = QPushButton("◧ TRY WIDGET MODE")
            wm.setObjectName("danger")
            wm.clicked.connect(lambda: self._pick("widget"))
            row.addWidget(wm)
        self.ok = QPushButton("ENTER  ▸")
        self.ok.setDefault(True)
        self.ok.clicked.connect(lambda: self._pick("ok"))
        row.addWidget(self.ok)
        lay.addLayout(row)

        self._pulse = False
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self._pulse_timer.start(550)
        self._tick_pulse()

    def _tick_pulse(self):
        self._pulse = not self._pulse
        col = T.GREEN if self._pulse else T.GREEN_DIM
        self.callout.setStyleSheet(f"background: {T.GREEN_DK}; border: 3px solid {col}; padding: 14px;")

    def _pick(self, choice):
        self.choice = choice
        self.accept()

    def showEvent(self, e):
        super().showEvent(e)
        # center on the panel's monitor
        par = self.parentWidget()
        scr = (par.screen() if par else self.screen()).availableGeometry()
        self.adjustSize()
        self.move(scr.center().x() - self.width() // 2, max(scr.top(), scr.center().y() - self.height() // 2))
        self.ok.setFocus()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


# ----- crt scanlines -----

class ScanlineOverlay(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.tile = QPixmap(4, 3)
        self.tile.fill(Qt.GlobalColor.transparent)
        tp = QPainter(self.tile)
        tp.fillRect(0, 2, 4, 1, QColor(0, 0, 0, 70))
        tp.end()
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.raise_()
        self.show()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
            self.raise_()
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawTiledPixmap(e.rect(), self.tile, e.rect().topLeft())
        w, h = self.width(), self.height()
        g = QRadialGradient(w / 2, h / 2, max(w, h) * 0.75)
        g.setColorAt(0.65, QColor(0, 0, 0, 0))
        g.setColorAt(1.0, QColor(0, 0, 0, 110))
        p.fillRect(e.rect(), QBrush(g))


# ----- web badge -----

class WebBadge(QWidget):
    """88x31 badge, opens a url"""

    def __init__(self, gif_path, url, scale=2, parent=None):
        super().__init__(parent)
        self.url = url
        self.hover = False
        self.scale_ = scale
        self.movie = QMovie(gif_path) if os.path.isfile(gif_path) else None
        self.base = QSize(88, 31)
        if self.movie and self.movie.isValid():
            self.movie.frameChanged.connect(lambda _: self.update())
            self.movie.jumpToFrame(0)
            self.base = self.movie.currentImage().size()
        else:
            self.movie = None
        self.setFixedSize(self.base.width() * scale + 6, self.base.height() * scale + 6)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(url)

    def showEvent(self, e):
        try:
            if self.movie:
                self.movie.start()
        except RuntimeError:        # already destroyed on shutdown
            self.movie = None

    def hideEvent(self, e):
        try:
            if self.movie:
                self.movie.setPaused(True)
        except RuntimeError:
            self.movie = None

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            QDesktopServices.openUrl(QUrl(self.url))

    def paintEvent(self, e):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        if self.hover:
            p.fillRect(self.rect(), T.qc(T.ORANGE, 60))
        if self.movie:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
            p.drawPixmap(r.toRect(), self.movie.currentPixmap())
        else:
            p.setPen(T.qc(T.GREEN))
            p.setFont(T.font(9, bold=True))
            p.drawText(r, AL.AlignCenter, "s0vie.online")
        p.setPen(QPen(T.qc(T.ORANGE if self.hover else T.GREEN_DK), 2 if self.hover else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(self.rect()).adjusted(1, 1, -1, -1))


# ----- boot sequence -----

class BootOverlay(Animated):
    """boot log, click to skip"""
    finished = Signal()

    def __init__(self, parent, title, sub, lines):
        super().__init__(parent, 16)
        self.title, self.sub = title, sub
        self.lines = lines          # [(tag, text)]
        self.chars = 0.0
        self.total = sum(len(t) + 8 for _, t in lines)
        self.state = "typing"
        self.done_at = 0.0
        self.fade = 1.0
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.raise_()
        self.show()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def mousePressEvent(self, e):
        if self.state == "typing":
            self.chars = self.total
            self.state = "linger"
            self.done_at = self.t

    def tick(self, dt):
        if self.state == "typing":
            self.chars += dt * 900
            if self.chars >= self.total:
                self.state = "linger"
                self.done_at = self.t
        elif self.state == "linger":
            if self.t - self.done_at > 0.45:
                self.state = "fade"
        elif self.state == "fade":
            self.fade -= dt * 3
            if self.fade <= 0:
                self._timer.stop()
                self.hide()
                self.finished.emit()
                self.deleteLater()

    def paintEvent(self, e):
        p = QPainter(self)
        a = max(0.0, min(1.0, self.fade))
        p.fillRect(self.rect(), T.qc(T.BG, int(255 * a)))
        p.setOpacity(a)
        f = T.font(10)
        fm = QFontMetricsF(f)
        x, y = T.px(40), T.px(60)
        left = int(self.chars)
        p.setFont(T.font(20, bold=True))
        p.setPen(T.qc(T.GREEN))
        p.drawText(QPointF(x, y), self.title)
        p.setPen(T.qc(T.ORANGE))
        p.setFont(T.font(9))
        p.drawText(QPointF(x, y + T.px(20)), self.sub)
        y += T.px(54)
        p.setFont(f)
        for tag, text in self.lines:
            if left <= 0:
                break
            shown = text[:max(0, left - 8)]
            if left >= 8:
                col = {"OK": T.GREEN, "WARN": T.ORANGE, "INFO": T.CYAN, "FAIL": T.RED}.get(tag, T.GREEN)
                p.setPen(T.qc(T.MUTED))
                p.drawText(QPointF(x, y), "[")
                p.setPen(T.qc(col))
                p.drawText(QPointF(x + fm.horizontalAdvance("["), y), f"{tag:^4}")
                p.setPen(T.qc(T.MUTED))
                p.drawText(QPointF(x + fm.horizontalAdvance("[    "), y), "]")
            p.setPen(T.qc(T.TEXT))
            p.drawText(QPointF(x + fm.horizontalAdvance("[    ]  "), y), shown)
            left -= len(text) + 8
            y += fm.height() + 3
        if int(self.t * 3) % 2 == 0:
            p.fillRect(QRectF(x, y - fm.ascent() + 2, T.px(9), fm.ascent()), T.qc(T.GREEN))


# ----- frameless window resizing -----

class _Grip(QWidget):
    CURSORS = {
        "l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor,
        "t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
        "tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
        "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
    }

    def __init__(self, win, edge):
        super().__init__(win)
        self.win, self.edge = win, edge
        self.setCursor(self.CURSORS[edge])
        self._start = None

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._start = (e.globalPosition().toPoint(), QRect(self.win.geometry()))

    def mouseMoveEvent(self, e):
        if not self._start:
            return
        d = e.globalPosition().toPoint() - self._start[0]
        g = QRect(self._start[1])
        mw, mh = self.win.minimumWidth(), self.win.minimumHeight()
        if "l" in self.edge:
            g.setLeft(min(g.left() + d.x(), g.right() - mw))
        if "r" in self.edge:
            g.setRight(max(g.right() + d.x(), g.left() + mw))
        if "t" in self.edge:
            g.setTop(min(g.top() + d.y(), g.bottom() - mh))
        if "b" in self.edge:
            g.setBottom(max(g.bottom() + d.y(), g.top() + mh))
        self.win.setGeometry(g)

    def mouseReleaseEvent(self, e):
        self._start = None


class EdgeGrips(QObject):
    """resize handles for frameless windows"""

    def __init__(self, win, margin=6):
        super().__init__(win)
        self.win, self.m = win, margin
        self.grips = {k: _Grip(win, k) for k in ("l", "r", "t", "b", "tl", "tr", "bl", "br")}
        win.installEventFilter(self)
        self.set_enabled(True)

    def set_enabled(self, on):
        self.enabled = on
        for g in self.grips.values():
            g.setVisible(on)
        if on:
            self.place()

    def place(self):
        w, h, m = self.win.width(), self.win.height(), self.m
        c = m * 2
        geo = {"l": (0, c, m, h - 2 * c), "r": (w - m, c, m, h - 2 * c),
               "t": (c, 0, w - 2 * c, m), "b": (c, h - m, w - 2 * c, m),
               "tl": (0, 0, c, c), "tr": (w - c, 0, c, c), "bl": (0, h - c, c, c), "br": (w - c, h - c, c, c)}
        for k, g in self.grips.items():
            g.setGeometry(*geo[k])
            g.raise_()

    def eventFilter(self, obj, ev):
        if self.enabled and ev.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.ChildAdded):
            self.place()
        return False
