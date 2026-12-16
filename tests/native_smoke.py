"""Hidden WebView2 integration test using a disposable cache and isolated settings."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import webview

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.rules import Locations  # noqa: E402
from main import Api, create_window  # noqa: E402


def verify_native(window, api, root, errors):
    def wait_for(script, timeout=15):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            if window.evaluate_js(script):
                return
            time.sleep(0.07)
        raise AssertionError(f"WebView2 timed out: {script}")

    def click(selector):
        wait_for(f"!!document.querySelector('{selector}')")
        window.evaluate_js(f"document.querySelector('{selector}').click()")

    try:
        assert window.events.loaded.wait(16)
        wait_for("document.querySelectorAll('.shortcut').length===4")
        assert window.evaluate_js("document.title") == "留白 · Liubai"
        click('#rail button[data-page="ai"]')
        window.evaluate_js("""let picker=document.querySelector('select[data-select="tool"]');
            picker.value='codex'; picker.dispatchEvent(new Event('change',{bubbles:true}));""")
        click('button[data-do="scan"]')
        wait_for("!!document.querySelector('.bucket-row.live')")
        assert window.evaluate_js("document.querySelectorAll('.bucket-row.live').length") == 2
        click('button[data-id="codex_cache"]')
        wait_for("document.querySelectorAll('dialog .file-row').length===2")
        click('dialog input[data-do="file"]')
        click('dialog .dialog-footer button[data-do="dismiss"]')
        click('button[data-do="prepare"]:enabled')
        click("dialog .review-list summary")
        wait_for("document.querySelectorAll('#review-files>div').length===1")
        # Gate the write on the native plan, even if UI selection behaviour changes.
        plan = api._plan
        selected = [f for group in plan["selected"].values() for f in group]
        assert plan["kind"] == "ai" and plan["mode"] == "permanent"
        assert len(selected) == 1 and Path(selected[0].path).is_relative_to(root)
        assert Path(selected[0].path).name == "only-me.tmp"
        click('input[data-do="ack"]')
        click('button[data-do="execute"]:enabled')
        wait_for("document.querySelector('#dialog-title')?.textContent==='处理完成'")
        assert not (root / "Roaming/Codex/Cache/only-me.tmp").exists()
        assert (root / "Roaming/Codex/Cache/leave-me.tmp").exists()
        assert (root / "Home/.codex/sessions/history.jsonl").exists()
        assert (root / "Roaming/Cursor/Cache/leave-me.tmp").exists()
        click('dialog .dialog-footer button[data-do="dismiss"]')
        click('#rail button[data-page="history"]')
        wait_for("document.querySelectorAll('.history-row').length===1")
        click('button[data-do="theme"]')
        wait_for("document.documentElement.dataset.theme==='dark'")
        print("WebView2 UI, selected scan, file-level plan, execution, history and theme passed.")
    except Exception as exc:
        errors.append(exc)
    finally:
        window.destroy()


def run():
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
        base = Path(folder)
        for rel in (
            "Roaming/Codex/Cache/only-me.tmp",
            "Roaming/Codex/Cache/leave-me.tmp",
            "Home/.codex/sessions/history.jsonl",
            "Roaming/Cursor/Cache/leave-me.tmp",
        ):
            item = base / rel
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_bytes(b"a" * 300 if item.name == "only-me.tmp" else b"protected")
            old = time.time() - 86400 * 30
            os.utime(item, (old, old))
        location = Locations(
            *(
                str(base / x)
                for x in (
                    "Home",
                    "Local",
                    "Roaming",
                    "Temp",
                    "Windows",
                    "ProgramData",
                    "Home/.codex",
                    "Home/.claude",
                )
            )
        )
        with patch.object(Locations, "system", return_value=location):
            api = Api(base)
            api.settings("update", {"delete_mode": "permanent"})
            window = create_window(api, hidden=True)
            errors = []
            webview.start(
                verify_native,
                (window, api, base, errors),
                gui="edgechromium",
                icon=str(ROOT / "assets" / "app.ico"),
            )
            if errors:
                raise errors[0]


if __name__ == "__main__":
    run()
