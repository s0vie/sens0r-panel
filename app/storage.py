# ----- storage: saved settings -----

import copy
import json
import os
import sys
import winreg

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "s0vie_sensor")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "s0vie_sensor"

TILE_KEYS = ("clock", "cpu", "ram", "gpu", "neocities", "storage")
TILE_LABELS = {"clock": "CLOCK", "cpu": "CPU", "ram": "RAM", "gpu": "GPU",
               "neocities": "NEOCITIES", "storage": "STORAGE"}

EXTRAS = {  # key: (tile, label)
    "cpu_clock": ("cpu", "CPU clock speed"),
    "cpu_cores": ("cpu", "per-core load bars"),
    "ram_commit": ("ram", "commit charge"),
    "gpu_clocks": ("gpu", "core / memory clocks"),
    "gpu_vram": ("gpu", "VRAM in use"),
    "gpu_fan_pct": ("gpu", "fan duty %"),
    "gpu_fps": ("gpu", "framerate (when a 3D app runs)"),
}

DEFAULTS = {
    # interface
    "palette": "MATRIX", "ui_scale": 1.0, "anim_fps": 30, "glitch": True, "waves": True,
    "scanlines": True, "marquee": True, "marquee_speed": 70, "boot_sequence": True, "show_tips": True,
    # sensors
    "poll_interval": 1.0, "temp_unit": "C", "temp_warn": 70, "temp_hot": 80, "fan_max_rpm": 2200,
    "afterburner_path": "", "afterburner_autolaunch": False, "afterburner_nag": True,
    # clock
    "clock_24h": True, "clock_seconds": False, "clock_date": True,
    "clock_alert": True, "clock_alert_time": "21:11",
    # neocities
    "neo_enabled": False, "neo_user": "", "neo_interval": 120, "neo_show_hits": True,
    "neo_cache": {}, "neo_baseline": {},
    # storage
    "drives_hidden": [], "drive_usage": True,
    # layout
    "tile_order": list(TILE_KEYS),
    "tiles": {k: {"visible": True, "collapsed": False, "float": None} for k in TILE_KEYS},
    "extras": {k: False for k in EXTRAS},
    "graph_window": 300,
    # window
    "always_on_top": False, "compact": False, "opacity": 1.0, "lock_layout": False,
    "close_to_tray": False, "minimize_to_tray": False, "start_minimized": False,
    "compact_taskbar": True, "run_at_login": False,
    "geometry": "", "compact_geometry": "",
}


def _load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _merge(defaults, loaded):
    out = copy.deepcopy(defaults)
    for k, v in loaded.items():
        if k not in out:
            continue
        if isinstance(out[k], dict) and isinstance(v, dict) and k not in ("neo_cache", "neo_baseline"):
            out[k] = _merge(out[k], v) if out[k] else v
        elif isinstance(out[k], dict) and not isinstance(v, dict):
            continue
        else:
            out[k] = v
    return out


class Store:
    def __init__(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        s = _merge(DEFAULTS, _load(SETTINGS_PATH))
        # keep tile order valid
        order = [k for k in s["tile_order"] if k in TILE_KEYS]
        s["tile_order"] = order + [k for k in TILE_KEYS if k not in order]
        for k in TILE_KEYS:
            t = s["tiles"].setdefault(k, {})
            for dk, dv in DEFAULTS["tiles"][k].items():
                t.setdefault(dk, dv)
        if not isinstance(s["drives_hidden"], list):
            s["drives_hidden"] = []
        self.settings = s

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value, save=True):
        self.settings[key] = value
        if save:
            self.save()

    def tile(self, key):
        return self.settings["tiles"][key]

    def save(self):
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            tmp = SETTINGS_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=1)
            os.replace(tmp, SETTINGS_PATH)
        except OSError:
            pass

    def reset_layout(self):
        s = self.settings
        s["tile_order"] = list(TILE_KEYS)
        s["tiles"] = copy.deepcopy(DEFAULTS["tiles"])
        self.save()

    @staticmethod
    def reset_all():
        try:
            os.remove(SETTINGS_PATH)
        except OSError:
            pass


def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --startup'
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    script = os.path.abspath(sys.argv[0])
    return f'"{w if os.path.isfile(w) else exe}" "{script}" --startup'


def set_run_at_login(enabled):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass
