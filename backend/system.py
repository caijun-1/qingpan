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
        if not kernel32.GetDiskFreeSpaceExW(root, ctypes.byref(free), ctypes.byref(total), ctypes.byref(total_free)):
            continue
        if total.value == 0:
            continue

        label_buf = ctypes.create_unicode_buffer(261)
        fs_buf = ctypes.create_unicode_buffer(261)
        kernel32.GetVolumeInformationW(
            root, label_buf, 261, None, None, None, fs_buf, 261
        )
        result.append(
            {
                "letter": letter,
                "root": root,
                "label": label_buf.value or f"本地磁盘 ({letter}:)",
                "fs": fs_buf.value or "",
                "total": total.value,
                "free": free.value,
                "used": total.value - free.value,
                "percent": round((total.value - free.value) / total.value * 100, 1),
                "system": letter.upper() == (os.environ.get("SystemDrive", "C:")[0].upper()),
            }
        )
    return result


def recycle_bin_size() -> int:
    """粗略统计各分区回收站占用体积。"""
    total = 0
    mask = kernel32.GetLogicalDrives()
    for i, letter in enumerate(string.ascii_uppercase):
        if not (mask >> i) & 1:
            continue
        root = f"{letter}:\\$Recycle.Bin"
        if not os.path.isdir(root):
            continue
        try:
            with os.scandir(root) as it:
                for entry in it:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    for root_dir, _dirs, files in os.walk(entry.path, onerror=lambda e: None):
                        for name in files:
                            try:
                                total += os.stat(os.path.join(root_dir, name)).st_size
                            except OSError:
                                pass
        except OSError:
            continue
    return total


def open_path(path: str) -> bool:
    if not path or not os.path.exists(path):
        return False
    try:
        os.startfile(path)  # noqa: S606
        return True
    except Exception:
        return False


def reveal_path(path: str) -> bool:
    if not path or not os.path.exists(path):
        return False
    try:
        if os.path.isdir(path):
            subprocess.Popen(["explorer", os.path.normpath(path)])
        else:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        return True
    except Exception:
        return False


def relaunch_as_admin() -> bool:
    """以管理员身份重新启动当前程序（打包后为 exe，开发时为 python）。"""
    try:
        if getattr(sys, "frozen", False):
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
        else:
            script = os.path.abspath(sys.argv[0])
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, f'"{script}"', os.getcwd(), 1
            )
        return True
    except Exception:
        return False