"""无边框窗口的细节增强：Win11 圆角、原生拖拽缩放边框。"""

from __future__ import annotations

import ctypes
from contextlib import suppress
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

WM_NCHITTEST = 0x0084
HTCLIENT = 1
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = 10, 11, 12, 13, 14
HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 15, 16, 17
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2

SUBCLASSPROC = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    ctypes.c_size_t,
    ctypes.c_size_t,
)

try:
    comctl32 = ctypes.WinDLL("comctl32")
    comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t]
    comctl32.SetWindowSubclass.restype = wintypes.BOOL
    comctl32.DefSubclassProc.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    comctl32.DefSubclassProc.restype = ctypes.c_ssize_t
except Exception:  # pragma: no cover
    comctl32 = None

_procs: list = []  # 保持回调引用，避免被回收


def _make_proc(grip: int):
    def proc(hwnd, msg, wparam, lparam, _id, _ref):
        if msg == WM_NCHITTEST:
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            rect = wintypes.RECT()
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                left = abs(x - rect.left) <= grip
                right = abs(x - rect.right) <= grip
                top = abs(y - rect.top) <= grip
                bottom = abs(y - rect.bottom) <= grip
                if top and left:
                    return HTTOPLEFT
                if top and right:
                    return HTTOPRIGHT
                if bottom and left:
                    return HTBOTTOMLEFT
                if bottom and right:
                    return HTBOTTOMRIGHT
                if left:
                    return HTLEFT
                if right:
                    return HTRIGHT
                if top:
                    return HTTOP
                if bottom:
                    return HTBOTTOM
        return comctl32.DefSubclassProc(hwnd, msg, wparam, lparam)

    return SUBCLASSPROC(proc)


def polish_window(hwnd: int, grip: int = 6) -> bool:
    """为无边框窗口添加圆角与四边可拖拽缩放的命中区域。"""
    try:
        with suppress(OSError, AttributeError):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(ctypes.c_int(DWMWCP_ROUND)),
                ctypes.sizeof(ctypes.c_int),
            )
        if comctl32 is None:
            return False
        proc = _make_proc(grip)
        if not comctl32.SetWindowSubclass(wintypes.HWND(hwnd), proc, 0x51, 0):
            return False
        _procs.append(proc)
        return True
    except Exception:
        return False
