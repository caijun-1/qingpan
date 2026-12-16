"""留白 Liubai · Windows 磁盘清理工具。"""

from __future__ import annotations

import ctypes
import os
import sys
import threading
from pathlib import Path

import webview

from backend import system, window_style
from backend.service import Service

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP_NAME = "留白 · Liubai"


class Api(Service):
    _maximized = False

    def minimize(self):
        self._window.minimize()

    def toggle_maximize(self):
        maximize = not self._maximized
        if maximize:
            self._window.maximize()
        else:
            self._window.restore()
        self._maximized = maximize
        return maximize

    def close(self):
        if self._busy() and self._job.get("action") == "clean":
            return False
        self._stop.set()
        self._window.destroy()
        return True

    def elevate(self):
        if self._busy():
            return False
        if system.is_admin():
            return True
        ok = system.relaunch_as_admin()
        if ok:
            threading.Timer(0.4, self.close).start()
        return ok


def create_window(api: Api, *, hidden=False):
    work_w, work_h = system.work_area()
    width = min(1180, max(720, work_w - 48))
    height = min(782, max(500, work_h - 42))
    page = (ROOT / "ui" / "index.html").as_uri()
    window = webview.create_window(
        APP_NAME,
        url=page,
        js_api=api,
        width=width,
        height=height,
        min_size=(min(width, 820), min(height, 560)),
        hidden=hidden,
        frameless=True,
        easy_drag=False,
        shadow=True,
        background_color="#F6F8FC",
        text_select=False,
        zoomable=False,
    )
    api._window = window

    def native_setup():
        # before_show runs on the owning WinForms thread (required for SetWindowSubclass).
        form = window.native
        window_style.polish_window(form.Handle.ToInt64(), round(6 * system.dpi_scale()))
        form.webview.AllowExternalDrop = False

        def restrict_navigation(sender, args):
            if str(args.Uri) != page:
                args.Cancel = True

        form.webview.NavigationStarting += restrict_navigation

    def closing():
        if api._busy() and api._job.get("action") == "clean":
            return False
        api._stop.set()
        return True

    window.events.before_show += native_setup
    window.events.maximized += lambda: setattr(api, "_maximized", True)
    window.events.restored += lambda: setattr(api, "_maximized", False)
    window.events.closing += closing
    return window


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Liubai.DiskCleaner")
    except (AttributeError, OSError):
        pass
    create_window(Api())
    debug = not getattr(sys, "frozen", False) and bool(os.environ.get("LIUBAI_DEBUG"))
    webview.start(gui="edgechromium", debug=debug, icon=str(ROOT / "assets" / "app.ico"))


if __name__ == "__main__":
    main()
