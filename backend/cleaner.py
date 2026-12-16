"""Only operate on previously confirmed snapshots. Never change file permissions."""

from __future__ import annotations

import ctypes
import msvcrt
import os
from collections import Counter
from ctypes import wintypes

from win32com.shell import shell, shellcon

from backend import largefiles, system
from backend.paths import Cancelled, Context, File
from backend.recycle import recycle
from backend.results import Scan

_DELETE = 0x00010000
_FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
_FILE_DISPOSITION_INFO = 4
_INVALID_HANDLE = ctypes.c_void_p(-1).value
_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_kernel.CreateFileW.restype = wintypes.HANDLE
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_kernel.SetFileInformationByHandle.restype = wintypes.BOOL
BATCH = 64


def _exclusive(record: File, *, remove: bool = False) -> bool:
    """Acquire an exclusive file handle. Permanent deletion applies to that handle."""
    handle = _kernel.CreateFileW(
        record.path, 0x80000000 | _DELETE, 0, None, 3, _FILE_FLAG_OPEN_REPARSE_POINT, None
    )
    if handle in (None, _INVALID_HANDLE):
        return False
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        _kernel.CloseHandle(handle)
        return False
    try:
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink) != (
            record.dev,
            record.ino,
            record.size,
            record.mtime_ns,
            1,
        ):
            return False
        if remove:
            delete = ctypes.c_ubyte(1)
            return bool(
                _kernel.SetFileInformationByHandle(
                    handle, _FILE_DISPOSITION_INFO, ctypes.byref(delete), ctypes.sizeof(delete)
                )
            )
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def clean(scan: Scan, selected: dict[str, list[File]], mode: str, ctx: Context) -> dict:
    if mode not in {"recycle", "permanent"}:
        raise ValueError("请选择处理方式")
    ctx.total = sum(len(group) for group in selected.values())
    removed: set[File] = set()
    reasons = Counter()
    details = []
    for ident, records in selected.items():
        if ctx.cancel.is_set():
            break
        b = scan.bucket(ident)
        if b.risk == "protected":
            raise ValueError("受保护的数据不允许清理")
        ctx.stage = "核对重复文件" if b.digest else b.name
        keep = None
        if b.digest:
            chosen = set(records)
            keep = next((item for item in b.items if item not in chosen and item.current(ctx.ignored)), None)
            if keep is None:
                reasons["keeper"] += len(records)
                ctx.index += len(records)
                continue
        count = 0
        size = 0
        # For duplicates, recheck a surviving copy immediately before every operation.
        step = 1 if b.digest else BATCH
        for start in range(0, len(records), step):
            if ctx.cancel.is_set():
                break
            block = records[start : start + step]
            ready = []
            success = set()
            for record in block:
                if ctx.cancel.is_set():
                    break
                try:
                    ctx.tick(record.path)
                    if not record.current(ctx.ignored):
                        reasons["changed"] += 1
                    elif keep and not largefiles.identical(keep, record, ctx):
                        reasons["keeper"] += 1
                    elif mode == "permanent":
                        if _exclusive(record, remove=True):
                            success.add(record)
                        else:
                            reasons["locked"] += 1
                    elif _exclusive(record):
                        ready.append(record)
                    else:
                        reasons["locked"] += 1
                except Cancelled:
                    break
                except OSError:
                    reasons["locked"] += 1
                ctx.index += 1
            if ready and not ctx.cancel.is_set():
                recycled = recycle(ready, ctx)
                success.update(recycled)
                if not ctx.cancel.is_set():
                    reasons["recycle"] += len(ready) - len(recycled)
            removed.update(success)
            ctx.found = len(removed)
            count += len(success)
            size += sum(f.size for f in success)
        if count:
            # History does not retain file names, paths or duplicate-group names.
            details.append(
                {
                    "name": b.group if scan.kind in {"large", "duplicates"} else b.name,
                    "count": count,
                    "size": size,
                }
            )
    if scan.kind == "duplicates" and details:
        details = [{"name": "重复文件", "count": len(removed), "size": sum(f.size for f in removed)}]
    scan.after_cleanup(removed)
    return {
        "mode": mode,
        "kind": scan.kind,
        "removed": len(removed),
        "size": sum(f.size for f in removed),
        "failed": sum(reasons.values()),
        "reasons": dict(reasons),
        "cancelled": ctx.cancel.is_set(),
        "details": details,
        "requested": ctx.total,
    }


def empty_bin(expected: dict) -> dict:
    """This is a separately confirmed, current-user-only action, never part of clean()."""
    if not expected["available"] or not expected["count"] or system.recycle_info() != expected:
        raise ValueError("回收站内容有变化，请刷新后重新确认")
    flags = shellcon.SHERB_NOCONFIRMATION | shellcon.SHERB_NOPROGRESSUI | shellcon.SHERB_NOSOUND
    try:
        shell.SHEmptyRecycleBin(0, None, flags)
    except Exception:
        raise ValueError("未能清空回收站，请在资源管理器中检查") from None
    after = system.recycle_info()
    if not after["available"]:
        raise ValueError("无法核对回收站，请在资源管理器中检查")
    return {
        "mode": "bin",
        "kind": "bin",
        "removed": max(0, expected["count"] - after["count"]),
        "size": max(0, expected["size"] - after["size"]),
        "failed": after["count"],
        "cancelled": False,
        "details": [],
        "requested": expected["count"],
        "reasons": {},
    }
