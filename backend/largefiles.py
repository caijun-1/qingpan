"""大文件扫描：在指定分区中查找体积较大的文件。"""
from __future__ import annotations

import os
import threading
import time

SYSTEM_FILE_NAMES = {
    "pagefile.sys",
    "hiberfil.sys",
    "swapfile.sys",
    "dumpstack.log.tmp",
    "dumpstack.log",
}

SYSTEM_DIR_NAMES = {
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "$recycle.bin",
    "system volume information",
    "recovery",
    "perflogs",
    "windows.old",
    "$windows.~ws",
    "$windows.~bt",
    "config.msi",
}

DEFAULT_MIN_MB = 200
MAX_RESULTS = 300


def scan(
    drive_root: str,
    min_mb: int = DEFAULT_MIN_MB,
    cancel: threading.Event | None = None,
    on_progress=None,
) -> dict:
    """遍历分区，返回指定体积以上的文件。"""
    root = drive_root.rstrip("\\") + "\\"
    if not os.path.isdir(root):
        return {"files": [], "scanned": 0, "elapsed": 0, "cancelled": False, "error": "分区不存在"}

    min_bytes = max(1, int(min_mb)) * 1024 * 1024
    found: list[dict] = []
    scanned = 0
    started = time.time()
    last_tick = 0.0
    cancelled = False

    stack = [root]
    while stack:
        if cancel is not None and cancel.is_set():
            cancelled = True
            break
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            name = entry.name.lower()
                            if name in SYSTEM_DIR_NAMES:
                                continue
                            if entry.stat(follow_symlinks=False).st_file_attributes & 0x400:
                                continue
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            scanned += 1
                            name = entry.name.lower()
                            if name in SYSTEM_FILE_NAMES:
                                continue
                            st = entry.stat(follow_symlinks=False)
                            if st.st_size >= min_bytes:
                                found.append(
                                    {
                                        "path": entry.path,
                                        "name": entry.name,
                                        "dir": current,
                                        "size": st.st_size,
                                        "mtime": st.st_mtime,
                                    }
                                )
                    except OSError:
                        continue
        except OSError:
            continue

        now = time.time()
        if on_progress and now - last_tick > 0.35:
            last_tick = now
            on_progress({"scanned": scanned, "found": len(found), "current": current, "elapsed": now - started})

    found.sort(key=lambda f: f["size"], reverse=True)
    total = sum(f["size"] for f in found)
    return {
        "files": found[:MAX_RESULTS],
        "total_count": len(found),
        "total_size": total,
        "scanned": scanned,
        "elapsed": round(time.time() - started, 1),
        "cancelled": cancelled,
        "root": root,
    }