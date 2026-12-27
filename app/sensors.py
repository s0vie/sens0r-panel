# ----- sensors: background polling -----

import math
import subprocess
import threading
import time
import winreg
from collections import deque

import psutil

from . import afterburner
from .diskuse import DiskUse

SERIES = ("cpu", "cpu_temp", "cpu_power", "ram", "gpu", "gpu_temp", "gpu_power", "gpu_fan", "vram")
HISTORY_SECONDS = 3600
CREATE_NO_WINDOW = 0x08000000


def cpu_name():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            return " ".join(str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).split())
    except OSError:
        return ""


def gpu_name():
    cls = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    found = []
    for i in range(8):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{cls}\\{i:04d}") as k:
                desc = str(winreg.QueryValueEx(k, "DriverDesc")[0])
        except OSError:
            continue
        if desc and "basic" not in desc.lower() and "virtual" not in desc.lower():
            found.append(desc)
    # discrete card first
    for d in found:
        if any(x in d.upper() for x in ("NVIDIA", "RADEON", "ARC")):
            return d
    return found[0] if found else ""


def _nvidia_smi_usage():
    out = subprocess.run(
        ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
        capture_output=True, timeout=3, creationflags=CREATE_NO_WINDOW, text=True)
    return float(out.stdout.strip().splitlines()[0])


class SensorHub:
    def __init__(self, interval=1.0):
        self.interval = max(0.5, float(interval))
        self.lock = threading.Lock()
        self.version = 0
        self.history = {k: deque(maxlen=int(HISTORY_SECONDS / 0.5)) for k in SERIES}
        self.peaks = {}
        self.cpu_name = cpu_name()
        self.gpu_name = gpu_name()
        self._disks, self._disk_at = [], 0.0
        self._disk_use, self.disk_use = DiskUse(), {}
        self._running_at, self._running = 0.0, False
        self._smi_retry = 0.0
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = None
        psutil.cpu_percent(None)
        psutil.cpu_percent(None, percpu=True)
        self.snapshot = {}
        self.poll()            # first read

    # ----- control -----
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="sensor-hub", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def set_interval(self, v):
        self.interval = max(0.5, min(10.0, float(v)))
        self._wake.set()

    def reset_peaks(self, prefix=None):
        with self.lock:
            for k in list(self.peaks):
                if prefix is None or k.startswith(prefix):
                    del self.peaks[k]

    def _loop(self):
        while not self._stop.is_set():
            t0 = time.perf_counter()
            try:
                self.poll()
            except Exception:       # skip bad reads
                pass
            end = t0 + self.interval
            while not self._wake.wait(max(0.05, min(0.25, end - time.perf_counter()))):
                self.read_use()
                if time.perf_counter() >= end:
                    break
            self._wake.clear()

    def read_use(self):
        """drive usage, 4x a second"""
        self.disk_use = self._disk_use.read([d["dev"] for d in self._disks])

    # ----- reads for the ui -----
    def series(self, key, seconds):
        cutoff = time.time() - seconds
        with self.lock:
            return [(t, v) for t, v in self.history[key] if t >= cutoff]

    def recent(self, key, n):
        with self.lock:
            h = self.history[key]
            return [v for _, v in list(h)[-n:]]

    def stat(self, key, seconds=HISTORY_SECONDS):
        vals = [v for _, v in self.series(key, seconds)]
        if not vals:
            return None
        return min(vals), sum(vals) / len(vals), max(vals)

    def peak(self, key):
        return self.peaks.get(key)

    # ----- poll -----
    def poll(self):
        now = time.time()
        rd = afterburner.read()
        e = rd.entries if rd else {}

        def g(name):
            v = e.get(name)
            if v is None or not math.isfinite(v) or abs(v) > 1e7:   # 3.4e38 = "no data"
                return None
            return v

        s = {"t": now, "ab_ok": rd is not None, "ab_version": rd.version if rd else "",
             "ab_count": rd.count if rd else 0, "ab_stale": bool(rd and rd.age > 15)}
        if rd is None:
            if now - self._running_at > 5:
                self._running_at = now
                self._running = afterburner.is_running()
            s["ab_running"] = self._running
        else:
            s["ab_running"] = True

        s["cpu"] = psutil.cpu_percent(None)
        s["cores"] = psutil.cpu_percent(None, percpu=True)
        vm = psutil.virtual_memory()
        s["ram"], s["ram_used"], s["ram_total"] = vm.percent, vm.used, vm.total
        s["commit"] = g("Commit charge")
        s["cpu_temp"] = g("CPU temperature")
        s["cpu_power"] = g("CPU power")
        s["cpu_clock"] = g("CPU clock")

        gpu = g("GPU usage")
        if gpu is None and now >= self._smi_retry:
            try:
                gpu = _nvidia_smi_usage()
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                self._smi_retry = now + 30
        s["gpu"] = gpu
        s["gpu_temp"] = g("GPU temperature")
        s["gpu_power"] = g("Power")
        fans = [v for v in (g("Fan tachometer"), g("Fan tachometer 2")) if v and v > 0]
        s["gpu_fan"] = int(sum(fans) / len(fans)) if fans else None
        s["gpu_fan_pct"] = g("Fan speed")
        s["gpu_core_clock"] = g("Core clock")
        s["gpu_mem_clock"] = g("Memory clock")
        s["vram"] = g("Memory usage")
        fps = g("Framerate")
        s["fps"] = fps if fps and fps > 0 else None

        if now - self._disk_at > 5 or not self._disks:
            self._disk_at = now
            self._disks = self._read_disks()
        s["disks"] = self._disks
        s["uptime"] = now - psutil.boot_time()

        with self.lock:
            for k in SERIES:
                v = s.get(k)
                if v is not None:
                    self.history[k].append((now, float(v)))
            for k in ("cpu_temp", "gpu_temp", "cpu_power", "gpu_power"):
                v = s.get(k)
                if v is not None and v > self.peaks.get(k, -1e9):
                    self.peaks[k] = v
            self.snapshot = s
            self.version += 1

    @staticmethod
    def _read_disks():
        out = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or part.fstype == "":
                continue
            try:
                u = psutil.disk_usage(part.mountpoint)
            except (PermissionError, OSError):
                continue
            out.append({"dev": part.device, "mount": part.mountpoint, "fs": part.fstype,
                        "pct": u.percent, "free": u.free, "total": u.total, "used": u.used})
        return out
