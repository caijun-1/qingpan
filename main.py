"""清盘 · CleanDisk —— 极简 Windows 磁盘清理工具。

单文件绿色版入口：pywebview 负责窗口与 WebView2 渲染，Python 负责扫描与清理。
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time

import webview

from backend import cleaner, junk, largefiles, system, window_style

APP_NAME = "清盘"
APP_VERSION = "1.0.0"

DEFAULT_SETTINGS = {
    "theme": "light",
    "delete_mode": "recycle",
    "min_mb": 200,
    "total_freed": 0,
    "last_clean_at": None,
}


def resource_path(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def settings_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "QingPan")
    os.makedirs(path, exist_ok=True)
    return path


class Api:
    def __init__(self):
        self._window: webview.Window | None = None
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._maximized = False
        self.settings = self._load_settings()

    # ------------------------------------------------------------------ 基础
    def _load_settings(self) -> dict:
        data = dict(DEFAULT_SETTINGS)
        try:
            with open(os.path.join(settings_dir(), "settings.json"), "r", encoding="utf-8") as f:
                data.update(json.load(f))
        except Exception:
            pass
        return data

    def _save_settings(self):
        try:
            with open(os.path.join(settings_dir(), "settings.json"), "w", encoding="utf-8") as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _emit(self, kind: str, data: dict | None = None):
        if not self._window:
            return
        payload = json.dumps({"type": kind, "data": data or {}}, ensure_ascii=True)
        try:
            self._window.evaluate_js(f"window.__qp && window.__qp({payload});")
        except Exception:
            pass

    def boot(self) -> dict:
        return {
            "version": APP_VERSION,
            "drives": system.get_drives(),
            "is_admin": system.is_admin(),
            "settings": self.settings,
            "categories": junk.public_categories(),
        }

    def refresh_drives(self) -> dict:
        return {"drives": system.get_drives(), "is_admin": system.is_admin()}

    # ------------------------------------------------------------- 窗口控制
    def minimize(self):
        if self._window:
            self._window.minimize()

    def toggle_maximize(self) -> bool:
        if not self._window:
            return False
        try:
            if self._maximized:
                self._window.restore()
            else:
                self._window.maximize()
        except Exception:
            pass
        self._maximized = not self._maximized
        return self._maximized

    def close(self):
        if self._window:
            self._window.destroy()

    # ----------------------------------------------------------------- 扫描
    def scan_junk(self) -> dict:
        if not self._lock.acquire(blocking=False):
            return {"started": False, "reason": "busy"}
        self._cancel.clear()
        threading.Thread(target=self._scan_worker, daemon=True).start()
        return {"started": True}

    def _scan_worker(self):
        try:
            cats = junk.CATEGORIES
            self._emit("junk_start", {"total": len(cats)})
            results = {}
            for index, cat in enumerate(cats):
                if self._cancel.is_set():
                    break
                self._emit("junk_item_start", {"id": cat["id"], "index": index})
                info = junk.scan_category(cat)
                results[cat["id"]] = info
                self._emit("junk_item", {"index": index, "total": len(cats), **info})
            total = sum(r.get("size", 0) for r in results.values())
            self._emit("junk_done", {"categories": results, "total_size": total, "cancelled": self._cancel.is_set()})
        finally:
            self._cancel.clear()
            self._lock.release()

    def cancel(self) -> dict:
        self._cancel.set()
        return {"ok": True}

    def clean(self, ids: list[str]) -> dict:
        if not ids:
            return {"started": False, "reason": "empty"}
        if not self._lock.acquire(blocking=False):
            return {"started": False, "reason": "busy"}
        self._cancel.clear()
        threading.Thread(target=self._clean_worker, args=(list(ids),), daemon=True).start()
        return {"started": True}

    def _clean_worker(self, ids: list[str]):
        try:
            self._emit("clean_start", {"total": len(ids)})
            freed_total = 0
            removed = 0
            failed = 0
            per_category = {}
            for index, cid in enumerate(ids):
                cat = junk.CATEGORY_MAP.get(cid)
                if not cat:
                    continue
                self._emit("clean_item_start", {"id": cid, "index": index})
                try:
                    result = cleaner.clean_category(cat)
                except Exception as exc:  # pragma: no cover
                    result = {"id": cid, "freed": 0, "removed": 0, "failed": 0, "error": str(exc)}
                freed_total += result.get("freed", 0)
                removed += result.get("removed", 0)
                failed += result.get("failed", 0)
                per_category[cid] = result
                self._emit("clean_item", result)
            if freed_total:
                self.settings["total_freed"] = int(self.settings.get("total_freed", 0)) + int(freed_total)
                self.settings["last_clean_at"] = time.strftime("%Y-%m-%d %H:%M")
                self._save_settings()
            self._emit(
                "clean_done",
                {
                    "freed": freed_total,
                    "removed": removed,
                    "failed": failed,
                    "per_category": per_category,
                    "total_freed": self.settings["total_freed"],
                    "drives": system.get_drives(),
                },
            )
        finally:
            self._lock.release()

    # --------------------------------------------------------------- 大文件
    def scan_large(self, drive: str = "C:\\", min_mb: int = 200) -> dict:
        if not self._lock.acquire(blocking=False):
            return {"started": False, "reason": "busy"}
        self._cancel.clear()
        drive = drive or "C:\\"
        if not drive.endswith("\\"):
            drive += "\\"
        threading.Thread(target=self._large_worker, args=(drive, int(min_mb)), daemon=True).start()
        return {"started": True}

    def _large_worker(self, drive: str, min_mb: int):
        try:
            self._emit("large_start", {"drive": drive, "min_mb": min_mb})

            def progress(p):
                self._emit("large_progress", p)

            result = largefiles.scan(drive, min_mb, self._cancel, progress)
            self._emit("large_done", result)
        finally:
            self._cancel.clear()
            self._lock.release()

    def delete_files(self, paths: list[str], mode: str = "") -> dict:
        mode = mode or self.settings.get("delete_mode", "recycle")
        if mode == "permanent":
            result = cleaner.delete_permanent(paths)
        else:
            result = cleaner.delete_to_recycle_bin(paths)
        if result.get("freed"):
            self.settings["total_freed"] = int(self.settings.get("total_freed", 0)) + int(result["freed"])
            self.settings["last_clean_at"] = time.strftime("%Y-%m-%d %H:%M")
            self._save_settings()
        result["total_freed"] = self.settings["total_freed"]
        result["drives"] = system.get_drives()
        return result

    # ----------------------------------------------------------------- 其他
    def open_path(self, path: str) -> bool:
        return system.open_path(path)

    def reveal_path(self, path: str) -> bool:
        return system.reveal_path(path)

    def elevate(self) -> bool:
        ok = system.relaunch_as_admin()
        if ok:
            threading.Timer(0.6, self.close).start()
        return ok

    def save_settings(self, patch: dict) -> dict:
        for key in DEFAULT_SETTINGS:
            if key in patch:
                self.settings[key] = patch[key]
        self._save_settings()
        return self.settings


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    work_w, work_h = system.work_area()
    win_w = max(880, min(1240, work_w - 48))
    win_h = max(600, min(800, work_h - 48))

    api = Api()
    window = webview.create_window(
        f"{APP_NAME} · 磁盘清理",
        url=resource_path("ui", "index.html"),
        js_api=api,
        width=win_w,
        height=win_h,
        min_size=(min(880, win_w), min(600, win_h)),
        frameless=True,
        easy_drag=False,
        shadow=True,
        background_color="#F4F6F9",
        text_select=False,
        zoomable=False,
    )
    api._window = window

    def apply_style(*_args):
        for _ in range(40):
            try:
                handle = window.native.Handle
                hwnd = handle.ToInt64() if hasattr(handle, "ToInt64") else int(handle)
            except Exception:
                hwnd = 0
            if hwnd:
                try:
                    window_style.polish_window(hwnd)
                except Exception:
                    pass
                return
            time.sleep(0.05)

    window.events.shown += lambda *a: threading.Thread(target=apply_style, daemon=True).start()

    webview.start(gui="edgechromium", debug=bool(os.environ.get("QP_DEBUG")))


if __name__ == "__main__":
    main()