# ----- afterburner: reads msi afterburner's shared memory -----

import ctypes
import os
import time
import winreg
from ctypes import wintypes

import psutil

# old name first, newer builds use Ex
MAPPING_NAMES = ("MAHMSharedMemory", "MAHMSharedMemoryEx")
EXE_NAME = "MSIAfterburner.exe"
_MAX_PATH = 260
_FILE_MAP_READ = 0x0004


class _Header(ctypes.Structure):
    _fields_ = [
        ("dwSignature", ctypes.c_uint32),
        ("dwVersion", ctypes.c_uint32),
        ("dwHeaderSize", ctypes.c_uint32),
        ("dwNumEntries", ctypes.c_uint32),
        ("dwEntrySize", ctypes.c_uint32),
        ("dwTime", ctypes.c_uint32),
        ("dwListOffset", ctypes.c_int32),
        ("dwGpuEntrySize", ctypes.c_uint32),
    ]


class _Entry(ctypes.Structure):
    _fields_ = [
        ("szSrcName", ctypes.c_char * _MAX_PATH),
        ("szSrcUnits", ctypes.c_char * _MAX_PATH),
        ("szLocalizedSrcName", ctypes.c_char * _MAX_PATH),
        ("szLocalizedSrcUnits", ctypes.c_char * _MAX_PATH),
        ("szRecommendedFormat", ctypes.c_char * _MAX_PATH),
        ("data", ctypes.c_float),
        ("minLimit", ctypes.c_float),
        ("maxLimit", ctypes.c_float),
        ("dwFlags", ctypes.c_uint32),
        ("gpu", ctypes.c_int32),
    ]


_k32 = ctypes.windll.kernel32
_k32.OpenFileMappingW.restype = wintypes.HANDLE
_k32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_k32.MapViewOfFile.restype = wintypes.LPVOID
_k32.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
_k32.UnmapViewOfFile.restype = wintypes.BOOL
_k32.UnmapViewOfFile.argtypes = [wintypes.LPCVOID]
_k32.CloseHandle.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = [wintypes.HANDLE]


class Reading:
    __slots__ = ("entries", "version", "age", "count")

    def __init__(self, entries, version, age, count):
        self.entries = entries      # {source name: value}
        self.version = version      # "2.0"
        self.age = age              # seconds since the last write
        self.count = count


def read():
    """Reading, or None if afterburner is off"""
    handle = None
    for name in MAPPING_NAMES:
        handle = _k32.OpenFileMappingW(_FILE_MAP_READ, False, name)
        if handle:
            break
    if not handle:
        return None
    view = _k32.MapViewOfFile(handle, _FILE_MAP_READ, 0, 0, 0)
    if not view:
        _k32.CloseHandle(handle)
        return None
    try:
        hdr = _Header.from_address(view)
        if hdr.dwSignature.to_bytes(4, "little") != b"MHAM":     # 'DEAD' while shutting down
            return None
        size = hdr.dwEntrySize or ctypes.sizeof(_Entry)
        if size < ctypes.sizeof(_Entry) or hdr.dwNumEntries > 4096:
            return None
        entries = {}
        base = view + hdr.dwHeaderSize
        for i in range(hdr.dwNumEntries):
            e = _Entry.from_address(base + i * size)
            name = e.szSrcName.decode("utf-8", errors="replace")
            if name and name not in entries:      # first one = main gpu
                entries[name] = float(e.data)
        v = hdr.dwVersion
        age = max(0.0, time.time() - hdr.dwTime) if hdr.dwTime else 0.0
        return Reading(entries, f"{v >> 16}.{v & 0xFFFF}", age, hdr.dwNumEntries)
    except (OSError, ValueError):
        return None
    finally:
        _k32.UnmapViewOfFile(view)
        _k32.CloseHandle(handle)


def is_running():
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() == EXE_NAME.lower():
            return True
    return False


def find_exe(override=""):
    """path to MSIAfterburner.exe"""
    cands = []
    if override:
        cands.append(override)
    try:
        for p in psutil.process_iter(["name", "exe"]):
            if (p.info.get("name") or "").lower() == EXE_NAME.lower() and p.info.get("exe"):
                cands.append(p.info["exe"])
    except psutil.Error:
        pass
    for root in (r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Afterburner",
                 r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Afterburner"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root) as k:
                for val in ("InstallLocation", "DisplayIcon", "UninstallString"):
                    try:
                        raw = str(winreg.QueryValueEx(k, val)[0]).strip().strip('"')
                    except OSError:
                        continue
                    if raw:
                        d = raw if val == "InstallLocation" else os.path.dirname(raw)
                        cands.append(os.path.join(d, EXE_NAME))
        except OSError:
            pass
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env)
        if base:
            cands.append(os.path.join(base, "MSI Afterburner", EXE_NAME))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.normpath(c)
    return ""


def launch(path):
    """start afterburner (uac prompt)"""
    if not path or not os.path.isfile(path):
        return False
    try:
        os.startfile(path)
        return True
    except OSError:
        return False
