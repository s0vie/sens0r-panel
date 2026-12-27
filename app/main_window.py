# ----- main_window: app shell, widget mode, tray -----

import base64
import ctypes
import math
import os
import platform
import sys
import time

from PySide6 import __version__ as PYSIDE_VERSION
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QPoint, QRect, QByteArray, QEvent, QUrl
from PySide6.QtGui import (QIcon, QPixmap, QPainter, QPen, QColor, QKeySequence, QShortcut, QDesktopServices,
                         QGuiApplication)
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QStackedWidget,
                             QButtonGroup, QApplication, QFrame, QMenu, QSystemTrayIcon)

from . import theme as T
from . import afterburner
from .charts import GraphsView
from .neocities import NeoWatcher
from .sensors import SensorHub
from .settings_view import SettingsView
from .storage import EXTRAS, TILE_LABELS, Store, set_run_at_login
from .tiles import TILE_CLASSES, TileGrid, ScrollHost, fmt_gb
from .widgets import (GlitchLabel, Marquee, ScanlineOverlay, BootOverlay, NeonDialog, WebBadge, EdgeGrips,
                      TipsDialog)

VERSION = "2.1"
APP_TITLE = "s0vie::sensor"
APP_SUB = f"copland hardware telemetry · v{VERSION}"
WEBSITE = "https://s0vie.online/"
AB_DOWNLOAD = "https://www.msi.com/Landing/afterburner/graphics-cards"
BADGE_GIF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "s0vie_88x31.gif")
HINTS = ["drag a tile's header to rearrange the panel",
         "drag a tile out of the window to pop it out on its own",
         "right-click any tile for its options",
         "hover a reading to see its min / avg / max for the last hour",
         "Ctrl + mouse wheel zooms  ·  Ctrl+M widget mode  ·  Ctrl+T pin on top",
         "double-click a tile header to collapse it"]


def make_icon(size=256):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 64
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(T.BG))
    p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 10 * s, 10 * s)
    arc = QRectF(12 * s, 12 * s, 40 * s, 40 * s)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(T.GREEN_DK), 6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
    p.drawArc(arc, 225 * 16, -270 * 16)
    p.setPen(QPen(QColor(T.GREEN), 6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
    p.drawArc(arc, 225 * 16, -190 * 16)
    ang = math.radians(225 - 190)
    p.setPen(QPen(QColor(T.ORANGE), 3.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(32 * s, 32 * s), QPointF(32 * s + math.cos(ang) * 15 * s, 32 * s - math.sin(ang) * 15 * s))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(T.ORANGE))
    p.drawEllipse(QPointF(32 * s, 32 * s), 3.2 * s, 3.2 * s)
    p.setBrush(QColor(T.GREEN_DIM))
    for i, h in enumerate((4, 7, 5, 9, 6)):
        p.drawRect(QRectF((20 + i * 5) * s, (57 - h) * s, 3.4 * s, h * s))
    p.end()
    return pm


def _b64(qba):
    return base64.b64encode(bytes(qba)).decode()


def _unb64(txt):
    try:
        return QByteArray(base64.b64decode(txt or ""))
    except (ValueError, TypeError):
        return QByteArray()


def set_topmost(widget, on):
    try:
        hwnd = int(widget.winId())
        ctypes.windll.user32.SetWindowPos(hwnd, -1 if on else -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception:
        pass


def on_screen(rect):
    return any(s.availableGeometry().intersects(rect) for s in QGuiApplication.screens())


# ----- floating tile window -----

class FloatWindow(QWidget):
    def __init__(self, main, tile):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.main, self.tile = main, tile
        self._mv = None
        self.setObjectName("floatwin")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(f"{APP_TITLE} · {tile.title}")
        self.setWindowIcon(main.windowIcon())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        tile.setParent(self)
        tile.host = self
        tile.floating = True
        lay.addWidget(tile)
        tile.show()
        self.grips = EdgeGrips(self, 5)
        self.setWindowOpacity(float(main.store.get("opacity", 1.0)))
        self._save = QTimer(self)
        self._save.setSingleShot(True)
        self._save.setInterval(500)
        self._save.timeout.connect(lambda: main.save_float(self))
        self.setMinimumWidth(T.ipx(160))

    def on_header_press(self, tile, gpos):
        h = self.windowHandle()
        if h is not None and h.startSystemMove():
            self._save.start()
            return True
        self._mv = gpos.toPoint() - self.pos()
        return False

    def on_header_move(self, tile, gpos):
        if self._mv is not None:
            self.move(gpos.toPoint() - self._mv)

    def on_header_release(self, tile, gpos):
        self._mv = None
        self._save.start()

    def tile_resized(self, tile):
        self.fit()

    def fit(self):
        need = self.tile.content_height(self.width() - 8) + 8
        if self.minimumHeight() != need or self.maximumHeight() != need:
            self.setFixedHeight(need)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()
        self._save.start()

    def moveEvent(self, e):
        super().moveEvent(e)
        self._save.start()

    def showEvent(self, e):
        super().showEvent(e)
        set_topmost(self, bool(self.main.store.get("always_on_top")))

    def contextMenuEvent(self, e):
        self.main.tile_menu(self.tile, e.globalPos())


# ----- main window -----

class MainWindow(QMainWindow):
    def __init__(self, store: Store, args):
        super().__init__()
        self.store = store
        self.args = args
        s = store.settings
        T.apply_palette(s["palette"])
        T.set_scale(s["ui_scale"])
        T.ANIM_MS = max(15, int(1000 / max(1, int(s["anim_fps"]))))
        QApplication.instance().setStyleSheet(T.stylesheet())

        if s.get("afterburner_autolaunch") and not afterburner.is_running():
            afterburner.launch(afterburner.find_exe(s.get("afterburner_path", "")))

        self.hub = SensorHub(s["poll_interval"])
        self.neo = NeoWatcher(s)
        self.neo_today = 0
        self.quitting = False
        self.floats = {}
        self.scanlines = None
        self._hub_ver = self._neo_ver = -1
        self._compact = None
        self._mv = None
        self._hint_i = 0
        self._banner_dismissed = False

        self.setWindowTitle(f"{APP_TITLE} v{VERSION}")
        self.setWindowIcon(QIcon(make_icon()))
        QApplication.instance().setWindowIcon(self.windowIcon())

        self.root = QWidget()
        self.root.setObjectName("root")
        self.setCentralWidget(self.root)
        lay = QVBoxLayout(self.root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # ----- widget-mode strip -----
        self.strip = QWidget()
        self.strip.setObjectName("strip")
        self.strip.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        sl = QHBoxLayout(self.strip)
        sl.setContentsMargins(8, 0, 2, 0)
        sl.setSpacing(0)
        self.strip_title = QLabel(f"▌{APP_TITLE}")
        self.strip_title.setObjectName("stripTitle")
        sl.addWidget(self.strip_title)
        sl.addStretch(1)
        self.strip_pin = self._mini("⊤", "always on top (Ctrl+T)", lambda: self.toggle("always_on_top"), True)
        sl.addWidget(self.strip_pin)
        sl.addWidget(self._mini("?", "tips (F1)", self.show_tips))
        sl.addWidget(self._mini("◧", "back to the full app (Ctrl+M)", lambda: self.toggle("compact")))
        sl.addWidget(self._mini("-", "minimize", self.showMinimized))
        sl.addWidget(self._mini("×", "close", self.close))
        self.strip.installEventFilter(self)
        self.strip.setToolTip("drag to move · double-click for the full app · right-click for options")
        lay.addWidget(self.strip)

        # ----- header -----
        self.header = QWidget()
        self.header.setObjectName("header")
        self.header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(16, 4, 16, 4)
        self.logo = GlitchLabel(APP_TITLE, APP_SUB)
        hl.addWidget(self.logo)
        hl.addStretch(1)
        self.ab_pill = QLabel()
        self.ab_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ab_pill.mousePressEvent = lambda e: self.open_settings("afterburner")
        hl.addWidget(self.ab_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        tips_btn = QPushButton("? TIPS")
        tips_btn.setObjectName("small")
        tips_btn.setToolTip("how to get the most out of the panel (F1)")
        tips_btn.clicked.connect(self.show_tips)
        hl.addWidget(tips_btn)
        self.pin_btn = QPushButton("⊤ PIN")
        self.pin_btn.setObjectName("small")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setToolTip("keep the window above everything else (Ctrl+T)")
        self.pin_btn.clicked.connect(lambda: self.toggle("always_on_top"))
        hl.addWidget(self.pin_btn)
        wb = QPushButton("◧ WIDGET")
        wb.setObjectName("small")
        wb.setToolTip("frameless widget mode -- just the tiles (Ctrl+M)")
        wb.clicked.connect(lambda: self.toggle("compact"))
        hl.addWidget(wb)
        lay.addWidget(self.header)

        # ----- marquee -----
        self.marquee = Marquee(self.marquee_items)
        self.marquee.speed = s.get("marquee_speed", 70)
        lay.addWidget(self.marquee)

        # ----- body -----
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.nav = QFrame()
        self.nav.setObjectName("nav")
        nl = QVBoxLayout(self.nav)
        nl.setContentsMargins(0, 14, 0, 12)
        nl.setSpacing(2)
        self.stack = QStackedWidget()

        # dashboard page
        self.dashboard = QWidget()
        dl = QVBoxLayout(self.dashboard)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(0)
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(10, 4, 4, 4)
        self.banner_text = QLabel()
        self.banner_text.setObjectName("bannerText")
        self.banner_text.setWordWrap(True)
        bl.addWidget(self.banner_text, 1)
        lb = QPushButton("▶ LAUNCH")
        lb.setObjectName("small")
        lb.clicked.connect(self.launch_ab)
        bl.addWidget(lb)
        bl.addWidget(self._mini("×", "hide until next launch", self._dismiss_banner))
        dl.addWidget(self.banner)
        self.grid = TileGrid(self)
        self.scroll = ScrollHost(self.grid)
        dl.addWidget(self.scroll, 1)

        self.tiles = {k: cls(self) for k, cls in TILE_CLASSES.items()}
        for k, t in self.tiles.items():
            t.collapsed = bool(store.tile(k).get("collapsed"))
            t.feed(self.hub.snapshot)
            if not store.tile(k).get("float"):
                self.grid.add(t)

        self.graphs = GraphsView(self)
        self.settings_view = SettingsView(self)
        self.settings_view.changed.connect(self.on_setting)
        self.settings_view.action.connect(self.on_action)

        self.nav_group = QButtonGroup(self)
        self.nav_buttons = {}
        self.pages = (("dash", "▣", "DASHBOARD", self.dashboard), ("graphs", "◬", "GRAPHS", self.graphs),
                      ("settings", "◈", "SETTINGS", self.settings_view))
        for key, icon, label, widget in self.pages:
            b = QPushButton(f"{icon}  {label}")
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setToolTip(label.lower())
            b.clicked.connect(lambda _=False, w=widget: self.show_page(w))
            self.nav_group.addButton(b)
            self.nav_buttons[key] = b
            nl.addWidget(b)
            self.stack.addWidget(widget)
        nl.addStretch(1)
        self.nav_extra = QWidget()
        el = QVBoxLayout(self.nav_extra)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(0)
        badge_row = QHBoxLayout()
        badge_row.addStretch(1)
        badge_row.addWidget(WebBadge(BADGE_GIF, WEBSITE, scale=2))
        badge_row.addStretch(1)
        el.addLayout(badge_row)
        cap = QLabel("▸ s0vie.online")
        cap.setObjectName("cap")
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        el.addWidget(cap)
        self.nav_info = QLabel()
        self.nav_info.setObjectName("navinfo")
        self.nav_info.setWordWrap(True)
        self.nav_info.setContentsMargins(14, 10, 10, 0)
        el.addWidget(self.nav_info)
        nl.addWidget(self.nav_extra)
        body.addWidget(self.nav)
        body.addWidget(self.stack, 1)
        lay.addLayout(body, 1)

        # ----- status bar -----
        self.statusbar = QWidget()
        self.statusbar.setObjectName("statusbar")
        self.statusbar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        sbl = QHBoxLayout(self.statusbar)
        sbl.setContentsMargins(12, 0, 12, 0)
        self.status = QLabel(HINTS[0])
        self.status.setObjectName("status")
        sbl.addWidget(self.status, 1)
        self.status_r = QLabel()
        self.status_r.setObjectName("statusR")
        sbl.addWidget(self.status_r)
        lay.addWidget(self.statusbar)

        self.grips = EdgeGrips(self, 6)
        self._apply_scanlines()

        # ----- tray -----
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            self.tray.setToolTip(APP_TITLE)
            self.tray.activated.connect(self._tray_activated)
            self.tray.setContextMenu(self._build_tray_menu())
            self.tray.show()

        # ----- shortcuts -----
        for seq, fn in (("Ctrl+M", lambda: self.toggle("compact")), ("Ctrl+T", lambda: self.toggle("always_on_top")),
                        ("Ctrl+=", lambda: self.zoom(0.1)), ("Ctrl++", lambda: self.zoom(0.1)),
                        ("Ctrl+-", lambda: self.zoom(-0.1)), ("Ctrl+0", lambda: self.zoom(None)),
                        ("Ctrl+1", lambda: self.show_page(self.dashboard)),
                        ("Ctrl+2", lambda: self.open_page(self.graphs)),
                        ("Ctrl+3", lambda: self.open_page(self.settings_view)),
                        ("Ctrl+,", lambda: self.open_page(self.settings_view)),
                        ("Ctrl+L", lambda: self.toggle("lock_layout")),
                        ("F5", self.neo.refresh_now), ("F1", self.show_tips), ("Ctrl+Q", self.quit_app)):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.ShortcutContext.ApplicationShortcut)
            sc.activated.connect(fn)
        QApplication.instance().installEventFilter(self)

        # ----- timers -----
        self.ui_timer = QTimer(self)
        self.ui_timer.timeout.connect(self._tick_data)
        self.ui_timer.start(250)
        self.slow_timer = QTimer(self)
        self.slow_timer.timeout.connect(self._tick_slow)
        self.slow_timer.start(1000)
        self.hint_timer = QTimer(self)
        self.hint_timer.timeout.connect(self._next_hint)
        self.hint_timer.start(7000)

        self.show_page(self.dashboard)
        self._apply_chrome()
        self.set_compact(bool(s.get("compact")) or bool(getattr(args, "compact", False)), initial=True)
        self._sync_toggles()
        self.hub.start()
        self._tick_data()
        self._tick_slow()

    # ----- startup -----
    def start(self):
        hidden = (self.store.get("start_minimized") and self.tray is not None)
        if not hidden:
            self.show()
        for k in list(self.tiles):
            g = self.store.tile(k).get("float")
            if g:
                self.pop_out(self.tiles[k], geometry=QRect(*g))
        self.apply_tiles()
        boot = self.store.get("boot_sequence") and not hidden and not self._compact
        if boot:
            self.boot = BootOverlay(self.root, APP_TITLE, f"{APP_SUB} · click to skip", self._boot_lines())
            self.boot.finished.connect(self._after_boot)
        else:
            QTimer.singleShot(400, self._after_boot)

    def _boot_lines(self):
        s = self.hub.snapshot
        ab = s.get("ab_ok")
        user = self.neo.username if self.store.get("neo_enabled") else ""
        return [
            ("OK", f"runtime online · python {sys.version.split()[0]} · PySide6 {PYSIDE_VERSION}"),
            ("OK" if ab else "WARN",
             f"MSI Afterburner: linked · MAHM v{s.get('ab_version')} · {s.get('ab_count')} sources" if ab else
             "MSI Afterburner: NOT DETECTED -- temps / power / fans offline"),
            ("OK" if self.hub.cpu_name else "INFO", f"cpu: {self.hub.cpu_name or 'unknown'}"),
            ("OK" if self.hub.gpu_name else "INFO", f"gpu: {self.hub.gpu_name or 'unknown'}"),
            ("OK", f"storage: {len(s.get('disks', []))} volume(s) mounted"),
            ("OK" if user else "INFO", f"neocities uplink: {user}" if user else "neocities uplink: off"),
            ("OK", f"poll interval {self.hub.interval:.1f}s · palette {T.PALETTE} · zoom {int(T.SCALE * 100)}%"),
            ("OK", "ready."),
        ]

    def _after_boot(self):
        if self.store.get("show_tips", True) and self.isVisible():
            self.show_tips()
        self._afterburner_nag()

    def show_tips(self):
        if getattr(self, "_tips_open", False):
            return
        self._tips_open = True
        try:
            d = TipsDialog(self, APP_TITLE, in_widget_mode=bool(self._compact),
                           dont_show=not self.store.get("show_tips", True))
            d.exec()
        finally:
            self._tips_open = False
        show_again = not d.dont_show.isChecked()
        if show_again != bool(self.store.get("show_tips", True)):
            self.store.set("show_tips", show_again)
            self.settings_view.set_box("show_tips", show_again)
        if d.choice == "widget":
            self.set_compact(True)
        elif d.choice == "neo":
            self.open_settings("neocities")

    def _afterburner_nag(self):
        s = self.hub.snapshot
        if s.get("ab_ok") or not self.store.get("afterburner_nag") or not self.isVisible():
            return
        found = afterburner.find_exe(self.store.get("afterburner_path", ""))
        body = ("This panel reads its temperatures, power draw and fan speeds from "
                "<b style='color:%s'>MSI Afterburner</b>'s hardware monitor, and it isn't running right now."
                "<br><br><span style='color:%s'>CPU / RAM load and storage still work without it.</span>"
                % (T.GREEN, T.MUTED))
        btns = ([("launch", "▶ LAUNCH AFTERBURNER", "danger")] if found else
                [("get", "GET AFTERBURNER", "danger")]) + [("limited", "CONTINUE", ""), ("never", "DON'T ASK AGAIN", "")]
        c = NeonDialog.ask(self, "MSI AFTERBURNER REQUIRED", body, btns, width=520)
        if c == "launch":
            self.launch_ab()
        elif c == "get":
            QDesktopServices.openUrl(QUrl(AB_DOWNLOAD))
        elif c == "never":
            self.store.set("afterburner_nag", False)
            self.settings_view.set_box("afterburner_nag", False)

    # ----- helpers used by tiles -----
    def stress(self):
        s = self.hub.snapshot
        return max(s.get("cpu") or 0, s.get("gpu") or 0)

    def temp_val(self, c):
        if c is None:
            return None
        return c * 9 / 5 + 32 if self.store.get("temp_unit") == "F" else c

    def fmt_temp(self, c):
        if c is None:
            return "N/A"
        return f"{self.temp_val(c):.0f}°{self.store.get('temp_unit', 'C')}"

    def temp_color(self, c, normal=None):
        if c is None:
            return T.MUTED if normal is None else normal
        if c >= self.store.get("temp_hot", 80):
            return T.RED
        if c >= self.store.get("temp_warn", 70):
            return T.ORANGE
        return normal or T.GREEN

    def stat_tip(self, key):
        st = self.hub.stat(key, 3600)
        if not st:
            return "no data yet"
        if key.endswith("_temp"):
            f = self.fmt_temp
        elif key.endswith("_power"):
            f = lambda v: f"{v:.1f} W"
        elif key == "gpu_fan":
            f = lambda v: f"{v:.0f} RPM"
        elif key == "vram":
            f = lambda v: f"{v / 1024:.2f} GB"
        else:
            f = lambda v: f"{v:.0f}%"
        lo, avg, hi = st
        return f"last hour\nmin {f(lo)}   avg {f(avg)}   max {f(hi)}"

    def tile_visible(self, key):
        t = self.tiles.get(key)
        if t is None or t.floating or not self.store.tile(key).get("visible", True):
            return False
        return key != "neocities" or bool(self.store.get("neo_enabled"))

    def on_tile_collapsed(self, tile):
        self.store.tile(tile.key)["collapsed"] = tile.collapsed
        self.store.save()

    def set_order(self, order):
        self.store.set("tile_order", order)
        self.scroll.refit()
        self.settings_view.reload_tiles()

    def open_site(self):
        dom = (self.neo.info or {}).get("domain")
        url = f"https://{dom}/" if dom else f"https://{self.neo.username}.neocities.org/"
        QDesktopServices.openUrl(QUrl(url))

    def open_settings(self, section=None):
        self.open_page(self.settings_view)
        if section:
            QTimer.singleShot(50, lambda: self.settings_view.show_section(section))

    def open_page(self, widget):
        if self._compact:
            self.set_compact(False)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.show_page(widget)

    # ----- floating tiles -----
    def pop_out(self, tile, gpos=None, geometry=None):
        if tile.floating:
            return
        self.grid.take(tile)
        fw = FloatWindow(self, tile)
        if geometry is not None and on_screen(geometry):
            fw.setGeometry(geometry)
        else:
            w = max(tile.width(), T.ipx(300))
            fw.resize(w, tile.content_height(w - 8) + 8)
            if gpos is not None:
                fw.move(gpos - QPoint(w // 2, T.ipx(14)))
            else:
                fw.move(self.frameGeometry().topRight() + QPoint(12, 40))
        self.floats[tile.key] = fw
        fw.fit()
        if self.tile_visible_floating(tile.key):
            fw.show()
        self.save_float(fw)
        self.scroll.refit()
        self.settings_view.reload_tiles()

    def tile_visible_floating(self, key):
        return self.store.tile(key).get("visible", True) and (key != "neocities" or self.store.get("neo_enabled"))

    def dock_tile(self, tile):
        fw = self.floats.pop(tile.key, None)
        if fw is None:
            return
        self.grid.add(tile)
        self.store.tile(tile.key)["float"] = None
        self.store.save()
        fw.hide()
        fw.deleteLater()
        self.scroll.refit()
        self.settings_view.reload_tiles()

    def save_float(self, fw):
        if self.floats.get(fw.tile.key) is fw:
            g = fw.geometry()
            self.store.tile(fw.tile.key)["float"] = [g.x(), g.y(), g.width(), g.height()]
            self.store.save()

    def dock_all(self):
        for k in list(self.floats):
            self.dock_tile(self.tiles[k])

    def hide_tile(self, key):
        self.store.tile(key)["visible"] = False
        self.store.save()
        self.apply_tiles()
        self.settings_view.reload_tiles()

    def restore_tiles(self):
        for k in self.tiles:
            self.store.tile(k)["visible"] = True
        self.store.save()
        self.apply_tiles()
        self.settings_view.reload_tiles()

    def apply_tiles(self):
        for k, fw in self.floats.items():
            fw.setVisible(bool(self.tile_visible_floating(k)))
        self.scroll.refit()

    # ----- menus -----
    def _act(self, menu, text, fn=None, checked=None, enabled=True):
        a = menu.addAction(text)
        a.setEnabled(enabled)
        if checked is not None:
            a.setCheckable(True)
            a.setChecked(bool(checked))
        if fn is not None:
            a.triggered.connect(lambda *_: fn())
        return a

    def tile_menu(self, tile, gpos):
        m = QMenu(self)
        st = self.store
        self._act(m, f"// {tile.title}", enabled=False)
        self._act(m, "▸ expand" if tile.collapsed else "▾ collapse", tile.toggle_collapse)
        if tile.floating:
            self._act(m, "⇲ dock back into the panel", lambda: self.dock_tile(tile))
        else:
            self._act(m, "⇱ pop out as its own window", lambda: self.pop_out(tile))
        self._act(m, "✕ hide tile", lambda: (self.dock_tile(tile) if tile.floating else None, self.hide_tile(tile.key)))
        m.addSeparator()
        for k, (owner, label) in EXTRAS.items():
            if owner == tile.key:
                self._act(m, label, lambda k=k: self._toggle_extra(k), checked=st.get("extras").get(k))
        if tile.key in ("cpu", "gpu"):
            self._act(m, "reset peaks", lambda: self.hub.reset_peaks(tile.key))
        if tile.key == "clock":
            for k, label in (("clock_24h", "24-hour time"), ("clock_seconds", "show seconds"),
                             ("clock_date", "show date"), ("clock_alert", f"flash at {st.get('clock_alert_time')}")):
                self._act(m, label, lambda k=k: self.toggle(k), checked=st.get(k))
        if tile.key == "neocities":
            self._act(m, "⟳ refresh now (F5)", self.neo.refresh_now, enabled=bool(self.neo.username))
            self._act(m, "open site", self.open_site, enabled=bool(self.neo.username))
            self._act(m, "change username…", lambda: self.open_settings("neocities"))
            self._act(m, "show total hits", lambda: self.toggle("neo_show_hits"), checked=st.get("neo_show_hits"))
        if tile.key == "storage":
            self._act(m, "live drive usage", lambda: self.toggle("drive_usage"), checked=st.get("drive_usage"))
            hidden = {h.upper() for h in st.get("drives_hidden", [])}
            sub = m.addMenu("drives")
            for d in self.hub.snapshot.get("disks", []):
                dev = d["dev"].rstrip("\\")
                self._act(sub, f"{dev}\\", lambda dev=dev: self._toggle_drive(dev), checked=dev.upper() not in hidden)
        m.addSeparator()
        self._window_actions(m)
        m.exec(gpos)

    def window_menu(self, gpos):
        m = QMenu(self)
        self._act(m, f"// {APP_TITLE}", enabled=False)
        self._window_actions(m)
        m.exec(gpos)

    def _window_actions(self, m):
        st = self.store
        self._act(m, "widget mode  (Ctrl+M)", lambda: self.toggle("compact"), checked=self._compact)
        self._act(m, "always on top  (Ctrl+T)", lambda: self.toggle("always_on_top"), checked=st.get("always_on_top"))
        self._act(m, "lock layout  (Ctrl+L)", lambda: self.toggle("lock_layout"), checked=st.get("lock_layout"))
        snap = m.addMenu("snap window to")
        for k, label in (("tl", "top-left"), ("tr", "top-right"), ("bl", "bottom-left"), ("br", "bottom-right"),
                         ("left", "left strip"), ("right", "right strip"), ("top", "top bar"),
                         ("bottom", "bottom bar"), ("center", "center")):
            self._act(snap, label, lambda k=k: self.snap(k))
        hidden = [k for k in self.tiles if not st.tile(k).get("visible", True)]
        tiles = m.addMenu("tiles")
        for k in st.get("tile_order"):
            self._act(tiles, TILE_LABELS[k], lambda k=k: self._toggle_tile(k), checked=st.tile(k).get("visible", True))
        self._act(m, "restore all tiles", self.restore_tiles, enabled=bool(hidden or self.floats))
        if self.floats:
            self._act(m, "dock all floating tiles", self.dock_all)
        m.addSeparator()
        self._act(m, "tips…  (F1)", self.show_tips)
        self._act(m, "graphs…", lambda: self.open_page(self.graphs))
        self._act(m, "settings…", lambda: self.open_page(self.settings_view))
        self._act(m, "quit", self.quit_app)

    def _build_tray_menu(self):
        m = QMenu()
        self._act(m, "show / hide", self._toggle_visible)
        self.tray_compact = self._act(m, "widget mode", lambda: self.toggle("compact"), checked=False)
        self.tray_top = self._act(m, "always on top", lambda: self.toggle("always_on_top"), checked=False)
        self._act(m, "settings…", lambda: self.open_page(self.settings_view))
        m.addSeparator()
        self._act(m, "quit", self.quit_app)
        return m

    def _toggle_extra(self, k):
        self.store.settings["extras"][k] = not self.store.get("extras").get(k)
        self.store.save()
        self.settings_view.reload_extras()
        self.on_setting("extras")

    def _toggle_drive(self, dev):
        hidden = [h for h in self.store.get("drives_hidden", []) if h.upper() != dev.upper()]
        if len(hidden) == len(self.store.get("drives_hidden", [])):
            hidden.append(dev)
        self.store.set("drives_hidden", hidden)
        self.settings_view.reload_drives()
        self.on_setting("drives_hidden")

    def _toggle_tile(self, k):
        t = self.store.tile(k)
        t["visible"] = not t.get("visible", True)
        self.store.save()
        self.apply_tiles()
        self.settings_view.reload_tiles()

    def toggle(self, key):
        self.store.set(key, not self.store.get(key))
        self.settings_view.set_box(key, self.store.get(key))
        self.on_setting(key)

    # ----- settings -> live -----
    def on_setting(self, key):
        s = self.store.settings
        if key in ("palette", "ui_scale"):
            self.apply_visuals()
        elif key == "anim_fps":
            T.ANIM_MS = max(15, int(1000 / max(1, int(s["anim_fps"]))))
            from .widgets import Animated
            for w in QApplication.instance().allWidgets():
                if isinstance(w, Animated):
                    w.sync_fps()
        elif key == "scanlines":
            self._apply_scanlines()
        elif key in ("marquee", "marquee_speed"):
            self.marquee.speed = s["marquee_speed"]
            self._apply_chrome()
        elif key == "poll_interval":
            self.hub.set_interval(s["poll_interval"])
        elif key in ("neo_enabled", "neo_user", "neo_interval"):
            self.neo.configure()
            self.apply_tiles()
            self.settings_view.reload_tiles()
        elif key == "compact":
            self.set_compact(bool(s["compact"]))
        elif key == "compact_taskbar":
            if self._compact:
                self._compact = None
                self.set_compact(True)
        elif key == "always_on_top":
            self._apply_topmost()
        elif key == "opacity":
            self.setWindowOpacity(float(s["opacity"]))
            for fw in self.floats.values():
                fw.setWindowOpacity(float(s["opacity"]))
        elif key == "run_at_login":
            try:
                set_run_at_login(bool(s["run_at_login"]))
            except OSError as exc:
                self.store.set("run_at_login", not s["run_at_login"])
                self.settings_view.set_box("run_at_login", s["run_at_login"])
                NeonDialog.ask(self, "REGISTRY ERROR", f"Couldn't update the Run key:<br>{exc}", [("ok", "OK", "")])
        elif key == "tiles":
            self.apply_tiles()
        for t in self.tiles.values():
            t.check_size()
            t.update()
        self._sync_toggles()

    def on_action(self, name):
        if name == "reset_layout":
            self.dock_all()
            self.store.reset_layout()
            for k, t in self.tiles.items():
                t.collapsed = False
                t.check_size()
            self.apply_tiles()
            self.settings_view.reload_tiles()
        elif name == "dock_all":
            self.dock_all()
        elif name == "launch_ab":
            self.launch_ab()
        elif name == "tips":
            self.show_tips()
        elif name.startswith("snap:"):
            self.snap(name[5:])
        elif name == "reset_all":
            c = NeonDialog.ask(self, "RESET EVERYTHING", "Restore every setting and the layout to defaults? "
                               "The panel restarts.", [("no", "CANCEL", ""), ("yes", "RESET", "danger")])
            if c == "yes":
                self.quitting = True
                self.hub.stop()
                self.neo.stop()
                Store.reset_all()
                self._restart()

    def _restart(self):
        from PySide6.QtCore import QProcess
        if getattr(sys, "frozen", False):
            QProcess.startDetached(sys.executable, [])
        else:
            QProcess.startDetached(sys.executable, [os.path.abspath(sys.argv[0])])
        QApplication.quit()

    def _sync_toggles(self):
        s = self.store.settings
        for b, on in ((self.pin_btn, s.get("always_on_top")), (self.strip_pin, s.get("always_on_top"))):
            b.blockSignals(True)
            b.setChecked(bool(on))
            b.blockSignals(False)
        if self.tray:
            self.tray_compact.setChecked(bool(self._compact))
            self.tray_top.setChecked(bool(s.get("always_on_top")))

    # ----- visuals -----
    def apply_visuals(self):
        s = self.store.settings
        T.apply_palette(s["palette"])
        T.set_scale(s["ui_scale"])
        QApplication.instance().setStyleSheet(T.stylesheet())
        self.logo.rescale()
        self.marquee.rescale()
        self.graphs.rescale()
        self._apply_chrome()
        icon = QIcon(make_icon())
        self.setWindowIcon(icon)
        if self.tray:
            self.tray.setIcon(icon)
        for t in self.tiles.values():
            t._sig = None
            t.check_size()
        for fw in self.floats.values():
            fw.setWindowIcon(icon)
            fw.fit()
        self.scroll.refit()
        self._apply_dwm()
        for w in QApplication.instance().allWidgets():
            w.update()

    def _apply_chrome(self):
        self.header.setFixedHeight(T.ipx(56))
        self.strip.setFixedHeight(T.ipx(22))
        self.statusbar.setFixedHeight(T.ipx(24))
        compact = bool(self._compact)
        self.marquee.setVisible(not compact and bool(self.store.get("marquee")))
        self._update_nav()

    def _update_nav(self):
        narrow = self.width() < T.px(820)
        self.nav.setFixedWidth(T.ipx(52) if narrow else T.ipx(190))
        self.nav_extra.setVisible(not narrow)
        for key, icon, label, _ in self.pages:
            self.nav_buttons[key].setText(icon if narrow else f"{icon}  {label}")

    def _apply_scanlines(self):
        on = bool(self.store.get("scanlines"))
        if on and self.scanlines is None:
            self.scanlines = ScanlineOverlay(self.root)
        elif not on and self.scanlines is not None:
            self.scanlines.deleteLater()
            self.scanlines = None

    def _apply_dwm(self):
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            for attr, val in ((20, 1), (35, T.colorref(T.BG)), (36, T.colorref(T.GREEN)),
                              (34, T.colorref(T.BORDER))):
                v = ctypes.c_int(val)
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)
        except Exception:
            pass

    def _apply_topmost(self):
        on = bool(self.store.get("always_on_top"))
        set_topmost(self, on)
        for fw in self.floats.values():
            set_topmost(fw, on)

    # ----- widget mode -----
    def set_compact(self, on, initial=False):
        on = bool(on)
        if on == self._compact:
            return
        if self._compact is not None:
            key = "compact_geometry" if self._compact else "geometry"
            self.store.settings[key] = _b64(self.saveGeometry())
        self._compact = on
        if self.store.get("compact") != on:
            self.store.set("compact", on, save=False)
            self.settings_view.set_box("compact", on)
        self.store.save()
        visible = self.isVisible()
        for w in (self.header, self.nav, self.statusbar):
            w.setVisible(not on)
        self.strip.setVisible(on)
        if on:
            self.show_page(self.dashboard)
        self._apply_chrome()
        flags = Qt.WindowType.Window
        if on:
            flags |= Qt.WindowType.FramelessWindowHint
            if not self.store.get("compact_taskbar", True):
                flags |= Qt.WindowType.Tool
        self.setWindowFlags(flags)
        self.root.setContentsMargins(*(1, 1, 1, 1) if on else (0, 0, 0, 0))
        self.root.setObjectName("rootCompact" if on else "root")
        T.repolish(self.root)
        self.setMinimumSize(T.ipx(180) if on else T.ipx(480), T.ipx(100) if on else T.ipx(360))
        self.grips.set_enabled(on)
        geo = _unb64(self.store.get("compact_geometry" if on else "geometry"))
        if geo.isEmpty() or not self.restoreGeometry(geo) or not on_screen(self.frameGeometry()):
            scr = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
            if on:
                self.resize(T.ipx(340), min(scr.height() - 80, T.ipx(820)))
                self.move(scr.right() - self.width() - 24, scr.top() + 40)
            else:
                self.resize(min(scr.width() - 80, T.ipx(1180)), min(scr.height() - 80, T.ipx(800)))
                self.move(scr.center() - self.rect().center())
        if visible:
            self.show()
        self._sync_toggles()

    def snap(self, where):
        scr = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        fg = self.frameGeometry()
        dw, dh = fg.width() - self.width(), fg.height() - self.height()
        w, h = self.width(), self.height()
        chrome = self.height() - self.scroll.viewport().height()
        if where in ("left", "right"):
            w = min(max(T.ipx(300), w), max(T.ipx(300), scr.width() // 4))
            h = scr.height() - dh
        elif where in ("top", "bottom"):
            w = scr.width() - dw
            _, content = self.grid.compute(w)
            h = min(content + chrome, scr.height() // 2)
        w, h = min(w, scr.width() - dw), min(h, scr.height() - dh)
        self.showNormal()
        self.resize(w, h)
        W, H = w + dw, h + dh
        x = {"tl": scr.left(), "bl": scr.left(), "left": scr.left(), "top": scr.left(), "bottom": scr.left(),
             "tr": scr.right() - W + 1, "br": scr.right() - W + 1, "right": scr.right() - W + 1}.get(
            where, scr.left() + (scr.width() - W) // 2)
        y = {"tl": scr.top(), "tr": scr.top(), "left": scr.top(), "right": scr.top(), "top": scr.top(),
             "bl": scr.bottom() - H + 1, "br": scr.bottom() - H + 1, "bottom": scr.bottom() - H + 1}.get(
            where, scr.top() + (scr.height() - H) // 2)
        self.move(x, y)

    def zoom(self, delta):
        v = 1.0 if delta is None else round(T.SCALE + delta, 2)
        v = max(0.6, min(2.0, v))
        if abs(v - T.SCALE) < 1e-6:
            return
        self.store.set("ui_scale", v)
        sl = self.settings_view.scale
        sl.blockSignals(True)
        sl.setValue(int(round(v * 100)))
        sl.blockSignals(False)
        self.settings_view.scale_lab.setText(f"{int(round(v * 100))}%")
        self.apply_visuals()
        self.status.setText(f"zoom {int(round(v * 100))}%")

    # ----- afterburner -----
    def launch_ab(self):
        path = afterburner.find_exe(self.store.get("afterburner_path", ""))
        if not path:
            c = NeonDialog.ask(self, "AFTERBURNER NOT FOUND",
                               "Couldn't find <b>MSIAfterburner.exe</b>. Install it from MSI, or point the panel at "
                               "it in SETTINGS → SENSORS.",
                               [("get", "DOWNLOAD", "danger"), ("set", "SETTINGS", ""), ("ok", "CLOSE", "")])
            if c == "get":
                QDesktopServices.openUrl(QUrl(AB_DOWNLOAD))
            elif c == "set":
                self.open_settings("afterburner")
            return
        ok = afterburner.launch(path)
        self.status.setText("launching MSI Afterburner… (approve the UAC prompt)" if ok else
                            "couldn't start MSI Afterburner")

    def _dismiss_banner(self):
        self._banner_dismissed = True
        self.banner.hide()

    # ----- timers -----
    def _tick_data(self):
        if self.hub.version != self._hub_ver:
            self._hub_ver = self.hub.version
            s = self.hub.snapshot
            for t in self.tiles.values():
                t.feed(s)
            ab = s.get("ab_ok")
            if ab and not s.get("ab_stale"):
                txt, name = " AB LINK ", "pillOk"
            elif ab:
                txt, name = " AB STALE ", "pillWarn"
            else:
                txt, name = " AB OFFLINE ", "pillWarn"
            if self.ab_pill.text() != txt:
                self.ab_pill.setText(txt)
                self.ab_pill.setObjectName(name)
                T.repolish(self.ab_pill)
            self.ab_pill.setToolTip(f"MSI Afterburner hardware monitor v{s.get('ab_version')} · "
                                    f"{s.get('ab_count')} sources" if ab else "MSI Afterburner isn't running")
            show_banner = not ab and not self._banner_dismissed
            if show_banner:
                self.banner_text.setText(
                    "⚠ MSI Afterburner is starting…" if s.get("ab_running") else
                    "⚠ MSI Afterburner isn't running -- temperatures, power and fan speeds are offline.")
            self.banner.setVisible(show_banner)
            self.status_r.setText(
                (f"AB v{s.get('ab_version')} · {s.get('ab_count')} sources" if ab else "AB offline") +
                f"  ·  poll {self.hub.interval:.1f}s  ·  v{VERSION}")
            if self.tray:
                tip = [APP_TITLE, f"CPU {s.get('cpu', 0):.0f}% · {self.fmt_temp(s.get('cpu_temp'))}",
                       f"GPU {s.get('gpu') or 0:.0f}% · {self.fmt_temp(s.get('gpu_temp'))}"]
                if self.store.get("neo_enabled") and self.neo.views is not None:
                    tip.append(f"{self.neo.username}: {self.neo.views:,} views")
                self.tray.setToolTip("\n".join(tip))
        if self.neo.version != self._neo_ver:
            self._neo_ver = self.neo.version
            self._neo_update()
            self.tiles["neocities"].check_size()

    def _neo_update(self):
        n, s = self.neo, self.store.settings
        if n.views is None or not n.username:
            return
        today = time.strftime("%Y-%m-%d")
        b = s.get("neo_baseline") or {}
        dirty = False
        if b.get("date") != today or b.get("user") != n.username:
            b = {"date": today, "user": n.username, "views": n.views}
            s["neo_baseline"] = b
            dirty = True
        self.neo_today = max(0, n.views - int(b.get("views", n.views)))
        cache = n.cache_entry()
        if cache != s.get("neo_cache"):
            s["neo_cache"] = cache
            dirty = True
        if dirty:
            self.store.save()

    def _tick_slow(self):
        self.graphs.tick()
        if self.settings_view.isVisible():
            self.settings_view.tick()
            self.settings_view.reload_drives()
        for t in self.tiles.values():
            t.check_size()
        self.nav_info.setText(f"HOST  {os.environ.get('COMPUTERNAME', '?')}\n"
                              f"USER  {os.environ.get('USERNAME', '?')}\n"
                              f"OS    {self._os_name()}\n"
                              f"UP    {self._fmt_dur(self.hub.snapshot.get('uptime', 0))}")

    def _next_hint(self):
        self._hint_i = (self._hint_i + 1) % len(HINTS)
        self.status.setText(HINTS[self._hint_i])

    @staticmethod
    def _os_name():
        try:
            build = sys.getwindowsversion().build
            return f"Windows {'11' if build >= 22000 else platform.release()} ({build})"
        except AttributeError:
            return platform.system()

    @staticmethod
    def _fmt_dur(sec):
        sec = int(sec)
        d, sec = divmod(sec, 86400)
        h, sec = divmod(sec, 3600)
        return (f"{d}d " if d else "") + f"{h:02d}h {sec // 60:02d}m"

    def marquee_items(self):
        s = self.hub.snapshot
        now = time.strftime("%a %b %d %Y · %H:%M:%S").upper()
        items = [(f"◷ {now}", T.GREEN),
                 (f"CPU {s.get('cpu', 0):.0f}% · {self.fmt_temp(s.get('cpu_temp'))}",
                  self.temp_color(s.get("cpu_temp"), T.GREEN)),
                 (f"GPU {s.get('gpu') or 0:.0f}% · {self.fmt_temp(s.get('gpu_temp'))}",
                  self.temp_color(s.get("gpu_temp"), T.GREEN)),
                 (f"RAM {s.get('ram', 0):.0f}% ({fmt_gb(s.get('ram_used', 0))} / {fmt_gb(s.get('ram_total', 0))})",
                  T.GREEN)]
        pw = [v for v in (s.get("cpu_power"), s.get("gpu_power")) if v is not None]
        if pw:
            items.append((f"DRAW {sum(pw):.0f} W", T.GREEN))
        if s.get("gpu_fan"):
            items.append((f"FAN {s['gpu_fan']} RPM", T.GREEN))
        if s.get("fps"):
            items.append((f"FPS {s['fps']:.0f}", T.CYAN))
        items.append((f"UPTIME {self._fmt_dur(s.get('uptime', 0))}", T.GREEN))
        if self.store.get("neo_enabled") and self.neo.views is not None:
            items.append((f"{self.neo.username.upper()} · {self.neo.views:,} VIEWS · +{self.neo_today:,} TODAY",
                          T.ORANGE))
        items.append(("AFTERBURNER LINKED" if s.get("ab_ok") else "AFTERBURNER OFFLINE",
                      T.GREEN if s.get("ab_ok") else T.RED))
        items.append((f"HOST {os.environ.get('COMPUTERNAME', '?')}", T.MUTED))
        return items

    # ----- window events -----
    def show_page(self, widget):
        self.stack.setCurrentWidget(widget)
        for key, _, _, w in self.pages:
            if w is widget:
                self.nav_buttons[key].setChecked(True)
        if widget is self.graphs:
            self.graphs.tick()
        elif widget is self.settings_view:
            self.settings_view.tick()

    def showEvent(self, e):
        super().showEvent(e)
        self._apply_dwm()
        QTimer.singleShot(0, self._apply_topmost)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_nav()

    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.strip:
            if t == QEvent.Type.MouseButtonPress:
                if ev.button() == Qt.MouseButton.LeftButton:
                    h = self.windowHandle()
                    if not (h is not None and h.startSystemMove()):
                        self._mv = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
                    return True
                if ev.button() == Qt.MouseButton.RightButton:
                    self.window_menu(ev.globalPosition().toPoint())
                    return True
            elif t == QEvent.Type.MouseMove and self._mv is not None:
                self.move(ev.globalPosition().toPoint() - self._mv)
                return True
            elif t == QEvent.Type.MouseButtonRelease:
                self._mv = None
            elif t == QEvent.Type.MouseButtonDblClick:
                self.toggle("compact")
                return True
        elif t == QEvent.Type.Wheel and ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if isinstance(obj, QWidget) and obj.window() in (self, *self.floats.values()):
                self.zoom(0.1 if ev.angleDelta().y() > 0 else -0.1)
                return True
        return False

    def changeEvent(self, e):
        super().changeEvent(e)
        if (e.type() == QEvent.Type.WindowStateChange and self.isMinimized()
                and self.store.get("minimize_to_tray") and self.tray):
            QTimer.singleShot(0, self.hide)

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._toggle_visible()

    def _toggle_visible(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _mini(self, text, tip, fn, checkable=False):
        b = QPushButton(text)
        b.setObjectName("mini")
        b.setToolTip(tip)
        b.setCheckable(checkable)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda *_: fn())
        return b

    def quit_app(self):
        self.quitting = True
        self.close()

    def closeEvent(self, e):
        if self.store.get("close_to_tray") and self.tray and not self.quitting:
            e.ignore()
            self.hide()
            return
        self.store.settings["compact_geometry" if self._compact else "geometry"] = _b64(self.saveGeometry())
        for fw in self.floats.values():
            self.save_float(fw)
        self.store.save()
        self.hub.stop()
        self.neo.stop()
        for fw in list(self.floats.values()):
            fw.hide()
        if self.tray:
            self.tray.hide()
        e.accept()
        QApplication.quit()
