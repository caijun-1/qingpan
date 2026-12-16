"""系统信息相关：磁盘容量、管理员权限、打开路径、提权重启。"""

from __future__ import annotations

import ctypes
import os
import string
import subprocess
import sys
from ctypes import wintypes

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

kernel32.GetLogicalDrives.restype = wintypes.UINT
kernel32.GetDiskFreeSpaceExW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(ctypes.c_ulonglong),
    ctypes.POINTER(ctypes.c_ulonglong),
    ctypes.POINTER(ctypes.c_ulonglong),
]
kernel32.GetVolumeInformationW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.LPWSTR,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPWSTR,
    wintypes.DWORD,
]
kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
kernel32.GetDriveTypeW.restype = wintypes.UINT

DRIVE_FIXED = 3
DRIVE_REMOVABLE = 2
DRIVE_RAMDISK = 6


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


def dpi_scale() -> float:
    """当前系统 DPI 缩放比例（150% → 1.5）。"""
    try:
        dpi = int(ctypes.windll.user32.GetDpiForSystem())
        if dpi > 0:
            return dpi / 96.0
    except Exception:
        pass
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = int(ctypes.windll.gdi32.GetDeviceCaps(hdc, 88))
        ctypes.windll.user32.ReleaseDC(0, hdc)
        if dpi > 0:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def work_area() -> tuple[int, int]:
    """屏幕可用工作区（去除任务栏），单位换算为 WebView 的逻辑像素。"""
    rect = _RECT()
    try:
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            scale = dpi_scale()
            width = int((rect.right - rect.left) / scale)
            height = int((rect.bottom - rect.top) / scale)
            if width > 0 and height > 0:
                return width, height
    except Exception:
        pass
    return 1280, 720


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def get_drives(include_removable: bool = False) -> list[dict]:
    """返回本机磁盘列表，包含容量与卷标。"""
    mask = kernel32.GetLogicalDrives()
    result = []
    for i, letter in enumerate(string.ascii_uppercase):
        if not (mask >> i) & 1:
            continue
        root = f"{letter}:\\"
        dtype = kernel32.GetDriveTypeW(root)
        if dtype != DRIVE_FIXED and not (include_removable and dtype in (DRIVE_REMOVABLE, DRIVE_RAMDISK)):
            continue

        free = ctypes.c_ulonglong(0)
        total = ctypes.c_ulonglong(0)
        total_free = ctypes.c_ulonglong(0)
        if not kernel32.GetDiskFreeSpaceExW(
            root, ctypes.byref(free), ctypes.byref(total), ctypes.byref(total_free)
        ):
            continue
        if total.value == 0:
            continue

        label_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        kernel32.GetVolumeInformationW(root, label_buf, 261, None, None, None, fs_buf, 261)
        result.append(
            {
                "letter": letter,
                "root": root,
                "label": label_buf.value or "本地磁盘",
                "fs": fs_buf.value or "",
                "total": total.value,
                "free": free.value,
                "used": total.value - free.value,
                "percent": round((total.value - free.value) / total.value * 100, 1),
                "system": letter == (os.environ.get("SYSTEMDRIVE") or "C:")[0].upper(),
            }
        )
    return result


def recycle_info() -> dict:
    """Ask the Shell for the current user's totals; do not enumerate other SIDs."""
    from win32com.shell import shell

    try:
        size, count = shell.SHQueryRecycleBin(None)
        return {"size": size, "count": count, "available": True}
    except Exception:  # COM failures on disconnected volumes
        return {"size": 0, "count": 0, "available": False}


def explorer(path: str = "", *, recycle: bool = False) -> bool:
    """Reveal an existing snapshot item or the Windows recycle bin. Never execute it."""
    from backend.paths import safe_chain

    try:
        if recycle:
            args = ["shell:RecycleBinFolder"]
        elif safe_chain(path):
            args = [path]
        elif safe_chain(os.path.dirname(path)) and os.path.isfile(path):
            args = ["/select,", path]
        else:
            return False
        exe = os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "explorer.exe")
        subprocess.Popen([exe, *args])
        return True
    except (ValueError, OSError):
        return False


def relaunch_as_admin() -> bool:
    """Honour a rejected UAC dialog and keep the existing window in that case."""
    try:
        params = (
            "" if getattr(sys, "frozen", False) else subprocess.list2cmdline([os.path.abspath(sys.argv[0])])
        )
        execute = shell32.ShellExecuteW
        execute.argtypes = [
            wintypes.HWND,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            ctypes.c_int,
        ]
        execute.restype = ctypes.c_void_p
        return (execute(None, "runas", sys.executable, params, None, 1) or 0) > 32
    except OSError:
        return False
