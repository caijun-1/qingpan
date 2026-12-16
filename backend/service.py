"""Single-worker local API for the WebView. All long operations are cancellable."""

from __future__ import annotations

import os
import secrets
import sys
import threading
import time
from pathlib import Path

import pythoncom

from backend import cleaner, junk, largefiles, system
from backend.paths import (
    Cancelled,
    Context,
    allowed_source,
    inside,
    key,
    local_path,
    safe_chain,
)
from backend.preferences import CHOICES, Preferences
from backend.results import PAGE, Scan
from backend.rules import AI_TOOLS, Locations, rules_for

VERSION = "2.0.0"
KINDS = ("all", "ai", "dev", "project", "large", "duplicates")


class Service:
    def __init__(self, base: Path | None = None):
        self._prefs = Preferences(base)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._job = {}
        self._scans: dict[str, Scan] = {}
        self._folders = set()
        self._plan = None
        self._drives = system.get_drives()
        self._window = None

    def boot(self):
        rules = rules_for("all")
        return {
            "version": VERSION,
            "settings": self._prefs.values,
            "drives": self._drives,
            "admin": system.is_admin(),
            "bin": system.recycle_info(),
            "tools": AI_TOOLS,
            "rules": [
                {
                    "id": r.id,
                    "name": r.name,
                    "group": r.group,
                    "desc": r.desc,
                    "risk": r.risk,
                    "age": r.age,
                    "admin": r.admin,
                    "tool": r.tool,
                }
                for r in rules
            ],
        }

    def refresh(self):
        with self._lock:
            self._drives = system.get_drives()
            return {"drives": self._drives, "bin": system.recycle_info()}

    def _ignored(self):
        paths = [*self._prefs.values["excluded"], str(self._prefs.path.parent)]
        if getattr(sys, "frozen", False):
            paths.append(sys._MEIPASS)
        return tuple(paths)

    def _busy(self):
        return self._job.get("running", False)

    def _invalidate(self):
        self._plan = None
        self._scans.clear()

    def _remember(self, folder, exclude):
        folder = os.path.normpath(folder)
        if not local_path(folder) or key(os.path.splitdrive(folder)[0] + os.sep) not in {
            key(d["root"]) for d in self._drives
        }:
            return {"error": "请选择本机固定磁盘上的文件夹"}
        if not safe_chain(folder):
            return {"error": "该路径含有链接、挂载点或不可访问的目录"}
        if exclude:
            paths = self._prefs.values["excluded"]
            if not any(inside(key(folder), key(root)) for root in paths):
                self._prefs.exclusions([*paths, folder])
                self._invalidate()
            return {"settings": self._prefs.values}
        if not allowed_source(folder):
            return {"error": "此目录属于系统或应用保护区，请选择个人文件或项目目录"}
        if any(inside(key(folder), key(root)) for root in self._ignored()):
            return {"error": "该文件夹已加入排除列表"}
        self._folders.add(key(folder))
        return {"folder": folder}

    def choose_folder(self, exclude=False):
        import webview

        with self._lock:
            if self._busy() or not self._window:
                return {"error": "请等待当前任务结束"}
        folders = self._window.create_file_dialog(webview.FileDialog.FOLDER, allow_multiple=False)
        if not folders:
            return {"cancelled": True}
        with self._lock:
            if self._busy():
                return {"error": "请等待当前任务结束"}
            try:
                return self._remember(folders[0], exclude is True)
            except OSError:
                return {"error": "无法保存排除列表，请检查设置目录权限"}

    def settings(self, action, value=None):
        with self._lock:
            if self._busy() and not (
                action == "update" and isinstance(value, dict) and set(value) == {"theme"}
            ):
                return {"error": "请等待当前任务结束"}
            try:
                if action == "update":
                    self._prefs.update(value)
                    if "age" in value:
                        self._invalidate()
                    if "delete_mode" in value:
                        self._plan = None
                elif action == "remove_exclusion" and value in self._prefs.values["excluded"]:
                    self._prefs.exclusions([x for x in self._prefs.values["excluded"] if x != value])
                    self._invalidate()
                elif action == "clear_history":
                    self._prefs.clear_history()
                else:
                    return {"error": "无效的设置"}
                return {"settings": self._prefs.values}
            except (ValueError, TypeError, OSError):
                return {"error": "设置无效或无法保存，请检查目录权限"}

    def _start(self, action, kind, task):
        self._stop.clear()
        self._plan = None
        job = {
            "id": secrets.token_hex(12),
            "action": action,
            "kind": kind,
            "running": True,
            "progress": {"stage": "正在准备"},
        }
        self._job = job
        ignored = self._ignored()
        if kind in ("large", "duplicates", "project"):
            locations = Locations.system()
            ignored += (locations.codex, locations.claude)

        def progress(data):
            with self._lock:
                job["progress"] = data

        def worker():
            initialized = False
            start = time.monotonic()
            try:
                pythoncom.CoInitialize()
                initialized = True
                result = task(Context(self._stop, ignored, progress))
                out = {"result": result}
            except Cancelled:
                out = {"cancelled": True}
            except ValueError as err:
                out = {"error": str(err)}
            except Exception:
                if os.environ.get("LIUBAI_DEBUG"):
                    import traceback

                    traceback.print_exc()
                out = {"error": "任务中断，请刷新磁盘并重新扫描"}
                if action == "clean":
                    with self._lock:
                        self._invalidate()
            finally:
                if initialized:
                    pythoncom.CoUninitialize()
            with self._lock:
                job.update(out, running=False, elapsed=round(time.monotonic() - start, 1))

        threading.Thread(target=worker, name=f"liubai-{action}", daemon=True).start()
        return {"id": job["id"]}

    def status(self, job_id):
        with self._lock:
            if job_id != self._job.get("id"):
                return {"error": "任务已结束，请重新扫描"}
            return self._job.copy()

    def cancel(self, job_id):
        with self._lock:
            if job_id == self._job.get("id") and self._busy() and self._job.get("kind") != "bin":
                self._stop.set()
                return True
            return False

    def start_scan(self, kind, folder="", minimum=0, tool=""):
        with self._lock:
            if self._busy():
                return {"error": "已有任务正在运行"}
            if kind not in KINDS:
                return {"error": "未知扫描类型"}
            if not isinstance(tool, str) or (tool and (kind != "ai" or tool not in AI_TOOLS)):
                return {"error": "无效的工具范围"}
            if kind in ("large", "duplicates", "project"):
                if not isinstance(folder, str) or not local_path(folder):
                    return {"error": "请选择扫描位置"}
                roots = {key(d["root"]) for d in self._drives}
                if key(folder) not in self._folders | roots or not allowed_source(folder):
                    return {"error": "目录不存在或已受保护，请重新选择"}
                if kind == "project" and key(folder) in roots:
                    return {"error": "请指定一个项目文件夹"}
                if any(inside(key(folder), key(x)) for x in self._ignored()):
                    return {"error": "该目录已排除"}
                if kind != "project":
                    limit = "min_mb" if kind == "large" else "duplicate_mb"
                    if type(minimum) is not int or minimum not in CHOICES[limit]:
                        return {"error": "无效的大小阈值"}
            else:
                folder = ""
            age = self._prefs.values["age"]

            def run(ctx):
                if kind == "large":
                    scan = largefiles.scan(folder, minimum, ctx)
                elif kind == "duplicates":
                    scan = largefiles.duplicates(folder, minimum, ctx)
                else:
                    scan = junk.scan(kind, ctx, age, folder, None, tool)
                ctx.check()
                with self._lock:
                    self._scans[kind] = scan
                return scan.public()

            return self._start("scan", kind, run)

    def _snapshot(self, token) -> Scan:
        for scan in self._scans.values():
            if scan.token == token:
                return scan
        raise ValueError("扫描结果已过期，请重新扫描")

    def details(self, token, ident, offset=0, query="", order="size"):
        with self._lock:
            try:
                return self._snapshot(token).bucket(ident).page(offset, query, order)
            except (ValueError, TypeError):
                return {"error": "无法读取结果，请重新扫描"}

    def reveal(self, token, ident, index, root=False):
        with self._lock:
            if type(index) is not int or index < 0:
                return False
            try:
                bucket = self._snapshot(token).bucket(ident)
                path = bucket.roots[index] if root else bucket.items[index].path
                return system.explorer(path)
            except (IndexError, ValueError, OSError):
                return False

    def show_bin(self):
        return system.explorer(recycle=True)

    def prepare(self, token, choices):
        """Issue a short-lived, one-use confirmation bound to this exact selection."""
        with self._lock:
            if self._busy():
                return {"error": "请等待当前任务结束"}
            self._plan = None
            if token == "bin":
                expected = system.recycle_info()
                if not expected["available"] or not expected["count"]:
                    return {"error": "回收站为空或不可访问"}
                plan = {"kind": "bin", "mode": "bin", "expected": expected}
                summary = {"count": expected["count"], "size": expected["size"], "groups": []}
            else:
                try:
                    scan = self._snapshot(token)
                    selected = scan.selection(choices)
                except (TypeError, ValueError) as err:
                    return {"error": str(err)}
                plan = {
                    "kind": scan.kind,
                    "mode": self._prefs.values["delete_mode"],
                    "scan": scan,
                    "selected": selected,
                }
                groups = [
                    {
                        "name": scan.bucket(k).name,
                        "risk": scan.bucket(k).risk,
                        "count": len(rows),
                        "size": sum(f.size for f in rows),
                    }
                    for k, rows in selected.items()
                ]
                summary = {
                    "count": sum(g["count"] for g in groups),
                    "size": sum(g["size"] for g in groups),
                    "groups": groups,
                }
            plan.update(id=secrets.token_hex(16), expires=time.monotonic() + 180)
            self._plan = plan
            return {"id": plan["id"], "mode": plan["mode"], "kind": plan["kind"], **summary}

    def review(self, plan_id, offset=0):
        """Only show the exact files in the current confirmation, with bounded payloads."""
        with self._lock:
            plan = self._plan
            if (
                not plan
                or plan["id"] != plan_id
                or plan["mode"] == "bin"
                or time.monotonic() > plan["expires"]
                or type(offset) is not int
                or offset < 0
            ):
                return {"error": "确认已失效，请返回重新核对"}
            results = []
            start = 0
            for group in plan["selected"].values():
                left = max(0, offset - start)
                if left < len(group) and len(results) < PAGE:
                    results.extend(
                        {"path": f.path, "size": f.size} for f in group[left : left + PAGE - len(results)]
                    )
                start += len(group)
            return {"offset": offset, "total": start, "items": results}

    def execute(self, plan_id, confirmed_mode):
        with self._lock:
            plan = self._plan
            if (
                self._busy()
                or not plan
                or plan_id != plan["id"]
                or confirmed_mode != plan["mode"]
                or time.monotonic() > plan["expires"]
            ):
                return {"error": "确认已失效，请重新核对"}
            self._plan = None

            def run(ctx):
                if plan["mode"] == "bin":
                    ctx.stage = "清空回收站"
                    ctx.tick(force=True)
                    result = cleaner.empty_bin(plan["expected"])
                else:
                    scan = plan["scan"]
                    result = cleaner.clean(scan, plan["selected"], plan["mode"], ctx)
                    # Different tools can reference the same file. Invalidate their indices.
                    with self._lock:
                        self._scans = {scan.kind: scan}
                    result["scan"] = scan.public()
                with self._lock:
                    try:
                        self._prefs.record(result)
                    except OSError:
                        result["warning"] = "未能写入清理记录，请检查设置目录权限"
                    result["settings"] = self._prefs.values
                    result.update(self.refresh())
                return result

            return self._start("clean", plan["kind"], run)
