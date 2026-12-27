# ----- diskuse: live drive usage % -----

import ctypes
import struct
from ctypes import wintypes as W

# ----- win32 -----
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = W.HANDLE
_k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, W.LPVOID, W.DWORD, W.DWORD, W.HANDLE]
_k32.DeviceIoControl.argtypes = [W.HANDLE, W.DWORD, W.LPVOID, W.DWORD, W.LPVOID, W.DWORD,
                                 ctypes.POINTER(W.DWORD), W.LPVOID]
_k32.CloseHandle.argtypes = [W.HANDLE]
_BAD = W.HANDLE(-1).value
_DISK_PERFORMANCE = 0x70020
_VOLUME_EXTENTS = 0x560000


def _ask(path, code, size):
    h = _k32.CreateFileW(path, 0, 3, None, 3, 0, None)      # 0 = no admin needed
    if h == _BAD:
        return b""
    try:
        buf, got = ctypes.create_string_buffer(size), W.DWORD(0)
        ok = _k32.DeviceIoControl(h, code, None, 0, buf, size, ctypes.byref(got), None)
        return buf.raw[:got.value] if ok else b""
    finally:
        _k32.CloseHandle(h)


def _disks_of(dev):
    """drive letter -> disk numbers"""
    b = _ask("\\\\.\\" + dev.rstrip("\\"), _VOLUME_EXTENTS, 1024)
    if len(b) < 8:
        return []
    n = min(struct.unpack_from("<I", b)[0], (len(b) - 8) // 24)
    return [struct.unpack_from("<I", b, 8 + 24 * i)[0] for i in range(n)]


def _counters(disk):
    """(time, idle, read, written)"""
    b = _ask(f"\\\\.\\PhysicalDrive{disk}", _DISK_PERFORMANCE, 256)
    if len(b) < 64:
        return None
    rd, wr, _, _, idle = struct.unpack_from("<5q", b)
    return struct.unpack_from("<q", b, 56)[0], idle, rd, wr


# ----- usage -----
class DiskUse:
    def __init__(self):
        self._prev, self._last = {}, {}

    def _disk(self, n):
        new, old = _counters(n), self._prev.get(n)
        if new is None:
            self._prev.pop(n, None)
            return None
        if old and new[0] - old[0] < 2_000_000:     # under 0.2 s
            return self._last.get(n)
        self._prev[n] = new
        if not old:
            return None
        dt = new[0] - old[0]
        busy = max(0.0, min(100.0, 100 * (1 - (new[1] - old[1]) / dt)))
        self._last[n] = (busy, max(0, new[2] - old[2]) * 1e7 / dt, max(0, new[3] - old[3]) * 1e7 / dt)
        return self._last[n]

    def read(self, devs):
        """{dev: (busy %, read B/s, write B/s)}"""
        out, seen = {}, {}
        for dev in devs:
            vals = []
            for n in _disks_of(dev):
                if n not in seen:
                    seen[n] = self._disk(n)
                if seen[n]:
                    vals.append(seen[n])
            if vals:        # busiest disk counts
                out[dev] = (max(v[0] for v in vals), sum(v[1] for v in vals), sum(v[2] for v in vals))
        return out
