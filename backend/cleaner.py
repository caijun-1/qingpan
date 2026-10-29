"""清理逻辑：删除文件 / 清空回收站 / 大文件删除到回收站。"""
from __future__ import annotations

import ctypes
import os
import stat
from ctypes import wintypes

from backend import junk, system


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400
FOF_NOCONFIRMMKDIR = 0x0200

shell32 = ctypes.WinDLL("shell32", use_last_error=True)
shell32.SHFileOperationW.argtypes = [ctypes.POINTER(_SHFILEOPSTRUCTW)]


def _long_path(path: str) -> str:
    if os.name != "nt":
        return path
    if path.startswith("\\\\?\\"):
        return path
    path = os.path.abspath(path)
    if len(path) >= 240 and not path.startswith("\\\\"):
        return "\\\\?\\" + path
    return path


def _force_remove(path: str) -> bool:
    try:
        os.remove(_long_path(path))
        return True
    except PermissionError:
        try:
            os.chmod(_long_path(path), stat.S_IWRITE)
            os.remove(_long_path(path))
            return True
        except OSError:
            return False
    except OSError:
        return False


def _prune_empty_dirs(root: str):
    for current, _dirs, _files in os.walk(root, topdown=False):
        if current == root:
            continue
        try:
            with os.scandir(current) as it:
                if any(True for _ in it):
                    continue
        except OSError:
            continue
        try:
            os.rmdir(current)
        except OSError:
            pass


def clean_category(cat: dict) -> dict:
    """清理某个分类，返回释放的字节数与失败数量。"""
    if cat.get("kind") == "recycle":
        return empty_recycle_bin()

    freed = 0
    removed = 0
    failed = 0
    for path, size in junk._collect(cat):
        if _force_remove(path):
            freed += size
            removed += 1
        else:
            failed += 1
    if cat.get("kind") == "tree":
        for root in cat.get("roots", []):
            if os.path.isdir(root):
                _prune_empty_dirs(root)
    return {"id": cat["id"], "freed": freed, "removed": removed, "failed": failed}


def empty_recycle_bin() -> dict:
    before = system.recycle_bin_size()
    flags = 0x0001 | 0x0002 | 0x0004  # NOCONFIRMATION | NOPROGRESSUI | NOSOUND
    try:
        shell32.SHEmptyRecycleBinW(None, None, flags)
    except Exception:
        pass
    after = system.recycle_bin_size()
    return {
        "id": "recycle_bin",
        "freed": max(0, before - after),
        "removed": 0,
        "failed": 0,
        "freed_exact": before,
    }


def delete_to_recycle_bin(paths: list[str]) -> dict:
    """把文件移到回收站（可恢复）。"""
    if not paths:
        return {"freed": 0, "removed": 0, "failed": 0}
    total = 0
    valid: list[str] = []
    missing = 0
    for p in paths:
        try:
            if os.path.isfile(p):
                total += os.path.getsize(p)
                valid.append(os.path.abspath(p))
            else:
                missing += 1
        except OSError:
            missing += 1
    if not valid:
        return {"freed": 0, "removed": 0, "failed": missing}

    buf = "\0".join(valid) + "\0\0"
    op = _SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = buf
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI | FOF_NOCONFIRMMKDIR
    result = shell32.SHFileOperationW(ctypes.byref(op))
    if result != 0:
        return {"freed": 0, "removed": 0, "failed": len(valid) + missing}
    return {"freed": total, "removed": len(valid), "failed": missing}


def delete_permanent(paths: list[str]) -> dict:
    freed = 0
    removed = 0
    failed = 0
    for p in paths:
        try:
            size = os.path.getsize(p)
        except OSError:
            failed += 1
            continue
        if _force_remove(p):
            freed += size
            removed += 1
        else:
            failed += 1
    return {"freed": freed, "removed": removed, "failed": failed}