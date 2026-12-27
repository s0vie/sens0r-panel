# ----- settings_view: every option, saved live -----

import os

from PySide6.QtCore import Qt, Signal, QTime, QEvent
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QCheckBox, QSpinBox,
                             QDoubleSpinBox, QLineEdit, QPushButton, QComboBox, QSlider, QScrollArea, QFrame,
                             QFileDialog, QTimeEdit, QAbstractSlider, QAbstractSpinBox, QScrollBar, QApplication)

WHEEL_GUARDED = (QAbstractSlider, QAbstractSpinBox, QComboBox)

from . import theme as T
from . import afterburner
from .neocities import clean_username, valid_username
from .storage import TILE_KEYS, TILE_LABELS, EXTRAS, DATA_DIR

ANCHORS = {"clock": "CLOCK", "neocities": "NEOCITIES", "afterburner": "SENSORS", "tiles": "TILES"}


def section(title):
    f = QFrame()
    f.setObjectName("panel")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 10, 14, 14)
    lay.setSpacing(8)
    h = QLabel(f"// {title}")
    h.setObjectName("h2")
    lay.addWidget(h)
    return f, lay


def hint(text):
    lab = QLabel(text)
    lab.setObjectName("hint")
    lab.setWordWrap(True)
    return lab


def hrow(*widgets, stretch=True):
    row = QHBoxLayout()
    for w in widgets:
        if isinstance(w, str):
            w = QLabel(w)
        row.addWidget(w)
    if stretch:
        row.addStretch(1)
    return row


class SettingsView(QWidget):
    changed = Signal(str)          # setting key
    action = Signal(str)           # one-off commands

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        s = self.store.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        holder = QWidget()
        self.cols = QHBoxLayout(holder)
        self.cols.setSpacing(12)
        self.colA, self.colB = QVBoxLayout(), QVBoxLayout()
        self.colA.setSpacing(12)
        self.colB.setSpacing(12)
        self.cols.addLayout(self.colA, 1)
        self.cols.addLayout(self.colB, 1)
        self.scroll.setWidget(holder)
        self.sections = {}
        self._ncols = 0
        self._boxes = {}

        # ----- tiles -----
        f, lay = section("TILES")
        lay.addWidget(hint("Tick to show. Arrows set the order -- or just drag a tile's header on the dashboard. "
                           "Drag a tile out of the window (or right-click → pop out) to float it on its own."))
        self.tile_list = QVBoxLayout()
        self.tile_list.setSpacing(2)
        lay.addLayout(self.tile_list)
        g = QLabel("DETAIL ROWS")
        g.setObjectName("group")
        lay.addWidget(g)
        grid = QGridLayout()
        grid.setVerticalSpacing(3)
        self.extra_boxes = {}
        for i, (k, (tile, label)) in enumerate(EXTRAS.items()):
            cb = QCheckBox(f"{TILE_LABELS[tile]} · {label}")
            cb.setChecked(bool(s["extras"].get(k)))
            cb.toggled.connect(lambda v, k=k: self._extra(k, v))
            self.extra_boxes[k] = cb
            grid.addWidget(cb, i // 2, i % 2)
        lay.addLayout(grid)
        b1 = QPushButton("RESET LAYOUT")
        b1.clicked.connect(lambda: self.action.emit("reset_layout"))
        b2 = QPushButton("DOCK ALL TILES")
        b2.clicked.connect(lambda: self.action.emit("dock_all"))
        lay.addLayout(hrow(b1, b2))
        self.sections["TILES"] = f

        # ----- window -----
        f, lay = section("WINDOW")
        self._check(lay, "compact", "widget mode -- frameless, tiles only (Ctrl+M)")
        self._check(lay, "always_on_top", "always on top (Ctrl+T)")
        self._check(lay, "lock_layout", "lock layout (no drag-to-reorder)")
        self._check(lay, "compact_taskbar", "show a taskbar button in widget mode")
        self._check(lay, "close_to_tray", "close button hides to the system tray")
        self._check(lay, "minimize_to_tray", "minimize to the system tray")
        self._check(lay, "start_minimized", "start hidden in the tray")
        self.login = self._check(lay, "run_at_login", "launch when I sign in to Windows", handler=self._login)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(25, 100)
        self.opacity.setValue(int(round(float(s["opacity"]) * 100)))
        self.op_lab = QLabel(f"{self.opacity.value()}%")
        self.opacity.valueChanged.connect(self._opacity)
        lay.addLayout(hrow("opacity", self.opacity, self.op_lab, stretch=False))
        g = QLabel("SNAP WINDOW TO")
        g.setObjectName("group")
        lay.addWidget(g)
        dock = QGridLayout()
        dock.setSpacing(4)
        for i, (k, label) in enumerate((("tl", "◰ TOP-LEFT"), ("tr", "◳ TOP-RIGHT"), ("left", "▌ LEFT STRIP"),
                                        ("bl", "◱ BOTTOM-LEFT"), ("br", "◲ BOTTOM-RIGHT"), ("right", "▐ RIGHT STRIP"),
                                        ("top", "▀ TOP BAR"), ("center", "▣ CENTER"), ("bottom", "▄ BOTTOM BAR"))):
            b = QPushButton(label)
            b.setObjectName("small")
            b.clicked.connect(lambda _=False, k=k: self.action.emit("snap:" + k))
            dock.addWidget(b, i // 3, i % 3)
        lay.addLayout(dock)
        lay.addWidget(hint("Snapping uses the monitor the window is on. In widget mode drag the thin top strip "
                           "to move it and any edge to resize; Ctrl + mouse wheel zooms."))
        self.sections["WINDOW"] = f

        # ----- interface -----
        f, lay = section("INTERFACE")
        self.palette = QComboBox()
        for name in T.PALETTES:
            self.palette.addItem(name, name)
        self.palette.setCurrentIndex(max(0, self.palette.findData(s["palette"])))
        self.palette.currentIndexChanged.connect(lambda _: self._set("palette", self.palette.currentData()))
        lay.addLayout(hrow("palette", self.palette))
        self.scale = QSlider(Qt.Orientation.Horizontal)
        self.scale.setRange(60, 200)
        self.scale.setSingleStep(5)
        self.scale.setValue(int(round(float(s["ui_scale"]) * 100)))
        self.scale_lab = QLabel(f"{self.scale.value()}%")
        self.scale.valueChanged.connect(lambda v: self.scale_lab.setText(f"{v}%"))
        self.scale.sliderReleased.connect(lambda: self._set("ui_scale", self.scale.value() / 100))
        lay.addLayout(hrow("ui scale", self.scale, self.scale_lab, stretch=False))
        self.fps = QComboBox()
        for v, label in ((60, "60 fps -- buttery"), (30, "30 fps -- default"), (15, "15 fps -- light"),
                         (5, "5 fps -- minimal CPU")):
            self.fps.addItem(label, v)
        self.fps.setCurrentIndex(max(0, self.fps.findData(int(s["anim_fps"]))))
        self.fps.currentIndexChanged.connect(lambda _: self._set("anim_fps", self.fps.currentData()))
        lay.addLayout(hrow("animation", self.fps))
        self._check(lay, "glitch", "cyrillic glitch on tile titles under load")
        self._check(lay, "waves", "animated wave dividers")
        self._check(lay, "scanlines", "CRT scanlines")
        self._check(lay, "boot_sequence", "boot sequence on launch")
        self._check(lay, "show_tips", "show the tips window on launch")
        tb = QPushButton("? SHOW TIPS")
        tb.setObjectName("small")
        tb.clicked.connect(lambda: self.action.emit("tips"))
        lay.addLayout(hrow(tb))
        self._check(lay, "marquee", "scrolling marquee")
        self.mspeed = QSlider(Qt.Orientation.Horizontal)
        self.mspeed.setRange(15, 220)
        self.mspeed.setValue(int(s["marquee_speed"]))
        self.mspeed.valueChanged.connect(lambda v: self._set("marquee_speed", v))
        lay.addLayout(hrow("marquee speed", self.mspeed, stretch=False))
        self.sections["INTERFACE"] = f

        # ----- sensors / afterburner -----
        f, lay = section("SENSORS")
        self.ab_status = QLabel()
        self.ab_status.setWordWrap(True)
        lay.addWidget(self.ab_status)
        self.ab_path = QLineEdit(s["afterburner_path"])
        self.ab_path.setPlaceholderText(afterburner.find_exe() or "path to MSIAfterburner.exe")
        self.ab_path.editingFinished.connect(lambda: self._set("afterburner_path", self.ab_path.text().strip()))
        br = QPushButton("BROWSE")
        br.setObjectName("small")
        br.clicked.connect(self._browse_ab)
        la = QPushButton("▶ LAUNCH")
        la.setObjectName("small")
        la.clicked.connect(lambda: self.action.emit("launch_ab"))
        row = QHBoxLayout()
        row.addWidget(self.ab_path, 1)
        row.addWidget(br)
        row.addWidget(la)
        lay.addLayout(row)
        self._check(lay, "afterburner_autolaunch", "start Afterburner automatically if it isn't running")
        self._check(lay, "afterburner_nag", "warn me on launch when Afterburner isn't running")
        lay.addWidget(hint("CPU temperature/power come from Afterburner's hardware monitor -- enable the CPU "
                           "graphs in Afterburner → Settings → Monitoring if they read N/A."))
        self.poll = QDoubleSpinBox()
        self.poll.setRange(0.5, 10.0)
        self.poll.setSingleStep(0.5)
        self.poll.setSuffix(" s")
        self.poll.setValue(float(s["poll_interval"]))
        self.poll.valueChanged.connect(lambda v: self._set("poll_interval", v))
        lay.addLayout(hrow("poll every", self.poll))
        self.unit = QComboBox()
        self.unit.addItem("°C", "C")
        self.unit.addItem("°F", "F")
        self.unit.setCurrentIndex(max(0, self.unit.findData(s["temp_unit"])))
        self.unit.currentIndexChanged.connect(lambda _: self._set("temp_unit", self.unit.currentData()))
        lay.addLayout(hrow("temperature", self.unit))
        self.warn = self._spin(30, 110, s["temp_warn"], "°C", "temp_warn")
        self.hot = self._spin(30, 120, s["temp_hot"], "°C", "temp_hot")
        lay.addLayout(hrow("warm at", self.warn, "hot at", self.hot))
        self.fanmax = self._spin(500, 6000, s["fan_max_rpm"], " rpm", "fan_max_rpm", step=100)
        lay.addLayout(hrow("fan pulse full-scale", self.fanmax))
        self.sections["SENSORS"] = f

        # ----- clock -----
        f, lay = section("CLOCK")
        self._check(lay, "clock_24h", "24-hour time")
        self._check(lay, "clock_seconds", "show seconds")
        self._check(lay, "clock_date", "show the date")
        self._check(lay, "clock_alert", "flash red at a set time every day")
        self.alert_time = QTimeEdit()
        self.alert_time.setDisplayFormat("HH:mm")
        self.alert_time.setTime(QTime.fromString(s["clock_alert_time"], "HH:mm"))
        self.alert_time.timeChanged.connect(lambda t: self._set("clock_alert_time", t.toString("HH:mm")))
        lay.addLayout(hrow("alert time", self.alert_time))
        self.sections["CLOCK"] = f

        # ----- neocities -----
        f, lay = section("NEOCITIES")
        self.neo_on = self._check(lay, "neo_enabled", "track my Neocities site's views")
        self.neo_user = QLineEdit(s["neo_user"])
        self.neo_user.setPlaceholderText("your Neocities username")
        self.neo_user.returnPressed.connect(self._neo_apply)
        ap = QPushButton("APPLY")
        ap.setObjectName("small")
        ap.clicked.connect(self._neo_apply)
        row = QHBoxLayout()
        row.addWidget(QLabel("username"))
        row.addWidget(self.neo_user, 1)
        row.addWidget(ap)
        lay.addLayout(row)
        self.neo_status = QLabel()
        self.neo_status.setWordWrap(True)
        lay.addWidget(self.neo_status)
        self.neo_int = QSpinBox()
        self.neo_int.setRange(60, 3600)
        self.neo_int.setSingleStep(30)
        self.neo_int.setSuffix(" s")
        self.neo_int.setValue(int(s["neo_interval"]))
        self.neo_int.valueChanged.connect(lambda v: self._set("neo_interval", v))
        lay.addLayout(hrow("refresh every", self.neo_int))
        self._check(lay, "neo_show_hits", "also show total hits")
        lay.addWidget(hint("Your username is the part before .neocities.org (e.g. 'mysite' for "
                           "mysite.neocities.org). Views come from the public Neocities API -- no key needed. "
                           "Neocities only updates its count every few minutes, so 60 s+ is plenty."))
        self.sections["NEOCITIES"] = f

        # ----- storage -----
        f, lay = section("STORAGE")
        self._check(lay, "drive_usage", "live drive usage in the bars (flashes when maxed out)")
        lay.addWidget(hint("Untick a drive to hide it from the STORAGE tile."))
        self.drive_box = QGridLayout()
        self.drive_box.setVerticalSpacing(3)
        lay.addLayout(self.drive_box)
        self.drive_checks = {}
        self.sections["STORAGE"] = f

        # ----- data -----
        f, lay = section("DATA")
        b = QPushButton("OPEN SETTINGS FOLDER")
        b.clicked.connect(lambda: (os.makedirs(DATA_DIR, exist_ok=True), os.startfile(DATA_DIR)))
        r = QPushButton("RESET EVERYTHING")
        r.setObjectName("danger")
        r.clicked.connect(lambda: self.action.emit("reset_all"))
        lay.addLayout(hrow(b, r))
        lay.addWidget(hint(f"Settings live in {DATA_DIR}"))
        self.sections["DATA"] = f

        self._order_a = ["TILES", "WINDOW", "NEOCITIES", "DATA"]
        self._order_b = ["SENSORS", "INTERFACE", "CLOCK", "STORAGE"]
        self._arrange(2)
        self.reload_tiles()
        self.reload_drives()
        self._guard_wheel()
        self.tick()

    # ----- mouse wheel only scrolls the page -----
    def _guard_wheel(self):
        for w in self.findChildren(QWidget):
            if isinstance(w, WHEEL_GUARDED) and not isinstance(w, QScrollBar):
                w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                w.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.Wheel and isinstance(obj, WHEEL_GUARDED) and not isinstance(obj, QScrollBar):
            QApplication.sendEvent(self.scroll.verticalScrollBar(), ev)
            return True
        return super().eventFilter(obj, ev)

    # ----- layout -----
    def _arrange(self, n):
        if n == self._ncols:
            return
        self._ncols = n
        for lay in (self.colA, self.colB):
            while lay.count():
                lay.takeAt(0)
        if n == 1:
            for k in self._order_a[:2] + self._order_b[:1] + self._order_a[2:] + self._order_b[1:]:
                self.colA.addWidget(self.sections[k])
        else:
            for k in self._order_a:
                self.colA.addWidget(self.sections[k])
            for k in self._order_b:
                self.colB.addWidget(self.sections[k])
        self.colA.addStretch(1)
        self.colB.addStretch(1)
        self.cols.setStretch(1, 0 if n == 1 else 1)

    def resizeEvent(self, e):
        self._arrange(1 if self.width() < T.px(1180) else 2)
        super().resizeEvent(e)

    def show_section(self, name):
        key = ANCHORS.get(name, name.upper())
        w = self.sections.get(key)
        if w:
            self.scroll.ensureWidgetVisible(w, 0, 10)
            if key == "NEOCITIES":
                self.neo_user.setFocus()

    # ----- helpers -----
    def _check(self, lay, key, label, handler=None):
        cb = QCheckBox(label)
        cb.setChecked(bool(self.store.get(key)))
        cb.toggled.connect(handler or (lambda v, k=key: self._set(k, v)))
        lay.addWidget(cb)
        self._boxes[key] = cb
        return cb

    def _spin(self, lo, hi, val, suffix, key, step=1):
        sp = QSpinBox()
        sp.setRange(lo, hi)
        sp.setSingleStep(step)
        sp.setSuffix(suffix)
        sp.setValue(int(val))
        sp.valueChanged.connect(lambda v: self._set(key, v))
        return sp

    def _set(self, key, value):
        self.store.set(key, value)
        self.changed.emit(key)

    def _extra(self, key, v):
        self.store.settings["extras"][key] = v
        self.store.save()
        self.changed.emit("extras")

    def _opacity(self, v):
        self.op_lab.setText(f"{v}%")
        self._set("opacity", v / 100)

    def _login(self, v):
        self._set("run_at_login", v)

    def _browse_ab(self):
        start = os.path.dirname(self.ab_path.text() or afterburner.find_exe() or "C:\\")
        path, _ = QFileDialog.getOpenFileName(self, "Locate MSIAfterburner.exe", start, "MSIAfterburner.exe (*.exe)")
        if path:
            self.ab_path.setText(os.path.normpath(path))
            self._set("afterburner_path", self.ab_path.text())

    def _neo_apply(self):
        user = clean_username(self.neo_user.text())
        self.neo_user.setText(user)
        self.store.set("neo_user", user)
        if user and not self.store.get("neo_enabled"):
            self.neo_on.setChecked(True)      # emits neo_enabled
        self.changed.emit("neo_user")
        self.tick()

    # ----- live state -----
    def set_box(self, key, value):
        cb = self._boxes.get(key)
        if cb is not None and cb.isChecked() != bool(value):
            cb.blockSignals(True)
            cb.setChecked(bool(value))
            cb.blockSignals(False)

    def reload_tiles(self):
        while self.tile_list.count():
            item = self.tile_list.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        order = self.store.get("tile_order")
        for i, k in enumerate(order):
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            cb = QCheckBox(TILE_LABELS[k] + ("  (needs a username)" if k == "neocities" else ""))
            cb.setChecked(bool(self.store.tile(k)["visible"]))
            cb.toggled.connect(lambda v, k=k: self._tile_vis(k, v))
            rl.addWidget(cb, 1)
            fl = self.store.tile(k).get("float")
            if fl:
                st = QLabel("floating")
                st.setObjectName("hint")
                rl.addWidget(st)
            for txt, d in (("▲", -1), ("▼", 1)):
                b = QPushButton(txt)
                b.setObjectName("mini")
                b.setEnabled(0 <= i + d < len(order))
                b.clicked.connect(lambda _=False, k=k, d=d: self._move(k, d))
                rl.addWidget(b)
            self.tile_list.addWidget(row)

    def _tile_vis(self, key, v):
        self.store.tile(key)["visible"] = v
        self.store.save()
        self.changed.emit("tiles")

    def _move(self, key, d):
        order = list(self.store.get("tile_order"))
        i = order.index(key)
        j = i + d
        if 0 <= j < len(order):
            order[i], order[j] = order[j], order[i]
            self.app.set_order(order)

    def reload_extras(self):
        for k, cb in self.extra_boxes.items():
            cb.blockSignals(True)
            cb.setChecked(bool(self.store.get("extras").get(k)))
            cb.blockSignals(False)

    def reload_drives(self):
        disks = self.app.hub.snapshot.get("disks", [])
        devs = [d["dev"].rstrip("\\") for d in disks]
        if sorted(devs) == sorted(self.drive_checks):
            return
        for cb in self.drive_checks.values():
            cb.deleteLater()
        self.drive_checks = {}
        hidden = {h.upper().rstrip("\\") for h in self.store.get("drives_hidden", [])}
        for i, d in enumerate(disks):
            dev = d["dev"].rstrip("\\")
            cb = QCheckBox(f"{dev}\\  {d['total'] // 1024 ** 3}GB {d['fs']}")
            cb.setChecked(dev.upper() not in hidden)
            cb.toggled.connect(lambda v, dev=dev: self._drive(dev, v))
            self.drive_box.addWidget(cb, i // 2, i % 2)
            self.drive_checks[dev] = cb

    def _drive(self, dev, shown):
        hidden = [h for h in self.store.get("drives_hidden", []) if h.upper().rstrip("\\") != dev.upper()]
        if not shown:
            hidden.append(dev)
        self._set("drives_hidden", hidden)

    def tick(self):
        s = self.app.hub.snapshot
        if s.get("ab_ok"):
            txt = (f"● LINKED -- MSI Afterburner hardware monitor v{s.get('ab_version')} · "
                   f"{s.get('ab_count')} sources" + ("  (data looks stale)" if s.get("ab_stale") else ""))
            name = "liveWarn" if s.get("ab_stale") else "live"
        elif s.get("ab_running"):
            txt, name = "◌ Afterburner is running but not publishing data yet…", "liveWarn"
        else:
            txt, name = "○ OFFLINE -- MSI Afterburner isn't running. Temps, power and fans need it.", "liveBad"
        self._status(self.ab_status, txt, name)
        n = self.app.neo
        user = clean_username(self.store.get("neo_user"))
        if not self.store.get("neo_enabled"):
            txt, name = "tracker off", "liveWarn"
        elif not user:
            txt, name = "enter a username and press APPLY", "liveWarn"
        elif not valid_username(user):
            txt, name = "✗ usernames are letters, numbers, - and _ only", "liveBad"
        elif n.state == "error":
            txt, name = f"✗ {n.error}", "liveBad"
        elif n.views is not None:
            txt, name = f"● {n.username} -- {n.views:,} views · {n.hits or 0:,} hits", "live"
        else:
            txt, name = f"◌ fetching {user}…", "liveWarn"
        self._status(self.neo_status, txt, name)

    @staticmethod
    def _status(lab, txt, name):
        if lab.text() != txt:
            lab.setText(txt)
        if lab.objectName() != name:
            lab.setObjectName(name)
            T.repolish(lab)
