"""Exercise the real UI with a real Service locked to generated fixtures, in Chromium."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend import system  # noqa: E402
from backend.rules import Locations  # noqa: E402
from backend.service import Service  # noqa: E402

OUT = ROOT / "build" / "ui"
SCREEN = {"width": 1180, "height": 782}
GIB = 1024**3
MIB = 1024**2


def fixtures(root):
    def add(name, size, age=40):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as stream:
            stream.truncate(size)
        stamp = time.time() - age * 86400
        os.utime(path, (stamp, stamp))
        return path

    for part, size, count in (
        ("Roaming/Codex/web/Codex/Default/Cache", 174, 12),
        ("Roaming/Claude/Code Cache", 28, 4),
        ("Roaming/Cursor/CachedData", 87, 5),
        ("Roaming/Trae/Cache", 36, 3),
        ("Roaming/Antigravity/GPUCache", 63, 4),
        ("Roaming/Windsurf/Cache", 17, 6),
        ("Local/Codex/Logs", 21, 8),
        ("Home/.claude/debug", 13, 2),
        ("Home/.codex/sessions", 46, 3),
        ("Home/.gemini/tmp/project_hash/chats", 26, 3),
        ("Home/.claude/projects", 37, 2),
        ("Home/.codex/generated_images", 79, 4),
        ("Local/npm-cache/_cacache", 62, 5),
        ("Local/pip/Cache/wheels", 15, 2),
        ("Local/Google/Chrome/User Data/Default/Cache", 115, 4),
    ):
        for i in range(count):
            add(f"{part}/data_{i}.log", (size * MIB) // count)
    add("Temp/fresh.tmp", 2000, 0)
    add("Work/Repo/__pycache__/example.pyc", 2000)
    add("Work/Repo/web/.next/cache/build.data", 4600)
    add("Work/Repo/src/data.py", 1500)
    add("Work/duplicate.bin", 6 * MIB, 2)
    add("Work/duplicate (2).bin", 6 * MIB, 6)
    add("Work/测试 & file.dat", 51 * MIB)
    add("Work/export.iso", 52 * MIB)
    return Locations(
        *(
            str(root / p)
            for p in (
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


def sample_drives():
    return [
        {
            "root": letter + ":\\",
            "letter": letter,
            "fs": "NTFS",
            "system": letter == "C",
            "label": label,
            "free": round(free * GIB),
            "total": round(total * GIB),
            "percent": round(100 - 100 * free / total, 1),
        }
        for letter, label, total, free in [("C", "系统盘", 256, 89.7), ("D", "数据盘", 697, 296.5)]
    ]


def verify(page, root):
    def click(selector):
        page.locator(selector).first.click(timeout=5000)

    def action(name):
        click(f'button[data-do="{name}"]')

    def nav(name):
        click(f'#rail button[data-page="{name}"]')

    def wait(selector):
        page.locator(selector).first.wait_for(state="visible", timeout=7000)

    def snap(name, compact=False):
        page.wait_for_timeout(210)
        geometry = page.evaluate("""() => {
          const elems = [...document.querySelectorAll('#main, .scroll, dialog[open], .panel, footer, .heading, .summary, .tools, .path-toolbar, #rail')]
          const over = elems.filter(a=>a.clientWidth && a.scrollWidth>a.clientWidth+2)
          return {
            over:over.map(a=>[a.className,a.id,a.scrollWidth-a.clientWidth]),
            bottom:Math.max(...[...document.querySelectorAll('footer,.heading,dialog[open]')].map(a=>a.getBoundingClientRect().bottom)),
            height:innerHeight,
          }
        }""")
        if geometry["over"] or geometry["bottom"] > geometry["height"] + 1:
            print("layout warning", name, geometry)
        page.screenshot(path=OUT / (name + ".png"))
        return geometry

    page.goto((ROOT / "ui" / "index.html").as_uri())
    wait(".drive")
    assert page.locator(".drive").count() == 2
    snap("overview")
    page.set_viewport_size({"width": 820, "height": 560})
    snap("compact")
    page.set_viewport_size(SCREEN)
    action("theme")
    page.wait_for_selector('html[data-theme="dark"]')
    snap("dark")
    action("theme")
    page.wait_for_selector('html[data-theme="light"]')
    action("bin")
    wait(".bin-amount")
    action("empty-bin")
    wait(".ack")
    assert page.locator('[data-do="execute"]').is_disabled()
    page.keyboard.press("Escape")
    nav("ai")
    snap("ai-rules")
    page.select_option('[data-select="tool"]', "codex")
    action("scan")
    wait(".bucket-row.live")
    assert page.locator('[data-do="details"][data-id="cursor"]').count() == 0
    assert page.locator('[data-do="details"][data-id="codex_cache"]').count() == 1
    page.select_option('[data-select="tool"]', "")
    action("scan")
    wait(".bucket-row.live")
    assert page.locator('[data-do="pick"]:checked').count() == 6
    assert page.locator("#selection").inner_text().startswith("已选 34")
    snap("ai-results")
    click('[data-do="filter"][data-value="protected"]')
    assert page.locator('[data-do="pick"]').count() == 0
    click('[data-do="details"][data-id="codex_history"]')
    wait(".root-row")
    assert page.locator('[data-do="file"]').count() == 0
    page.keyboard.press("Escape")
    click('[data-do="filter"][data-value="review"]')
    assert page.locator('[data-do="pick"]:checked').count() == 0
    click('[data-do="filter"][data-value="suggested"]')
    click('[data-do="details"][data-id="codex_cache"]')
    wait("dialog .file-row")
    snap("detail")
    click('dialog input[data-do="file"]')
    assert page.locator("#modal-count").inner_text().startswith("本项已选 11")
    page.locator('dialog input[type="search"]').fill("data_10.log")
    page.wait_for_function("document.querySelectorAll('dialog .file-row').length===1")
    click('dialog .dialog-footer [data-do="dismiss"]')
    assert page.locator("#selection").inner_text().startswith("已选 33")
    action("prepare")
    wait(".confirm-total")
    click(".review-list summary")
    wait("#review-files>div")
    assert page.locator("#review-files>div").count() == 33
    snap("confirm")
    page.keyboard.press("Escape")
    action("clear")
    assert page.locator('[data-do="prepare"]').is_disabled()
    nav("dev")
    click('.dev-tabs [data-page="project"]')
    action("choose")
    page.wait_for_selector('[data-do="scan"]:enabled')
    action("scan")
    wait(".bucket-row.live")
    assert page.locator(".bucket-row.live").count() == 2
    snap("project")
    nav("large")
    action("choose")
    page.wait_for_selector('[data-do="reset-folder"]')
    page.select_option('[data-select="min_mb"]', "50")
    page.wait_for_function("state.settings.min_mb===50")
    action("scan")
    wait("#large-rows .file-row")
    assert page.locator("#large-rows .file-row").count() == 2
    page.locator('input[type="search"]').fill("测试 &")
    page.wait_for_function("document.querySelectorAll('#large-rows .file-row').length===1")
    action("pick-page")
    assert page.locator("#selection").inner_text().startswith("已选 1")
    snap("large")
    nav("duplicates")
    action("choose")
    page.wait_for_selector('[data-do="reset-folder"]')
    action("scan")
    wait(".dup-row")
    assert page.locator(".dup-row").count() == 1
    action("newest")
    action("details")
    wait(".file-row")
    assert page.locator('dialog input[data-do="file"]:disabled').count() == 1
    snap("duplicates")
    page.keyboard.press("Escape")
    nav("settings")
    snap("settings")
    click('button[data-value="permanent"]')
    action("allow-permanent")
    page.wait_for_selector('[data-value="permanent"][aria-pressed="true"]')
    nav("duplicates")
    assert page.locator('[data-do="prepare"]').is_disabled()
    action("newest")
    action("prepare")
    wait(".ack")
    wait("#review-files>div")
    assert "duplicate (2).bin" in page.locator("#review-files").inner_text()
    assert page.locator('[data-do="execute"]').is_disabled()
    click('[data-do="ack"]')
    action("execute")
    wait("dialog .dialog-footer .primary")
    assert (root / "Work/duplicate.bin").is_file()
    assert not (root / "Work/duplicate (2).bin").exists()
    assert (root / "Work/Repo/src/data.py").exists()
    snap("receipt")
    page.keyboard.press("Escape")
    nav("history")
    wait(".history-row")
    snap("history")
    nav("home")
    action("full")
    wait(".bucket-row.live")
    assert page.locator('[data-do="pick"]:checked').count() == 0
    action("recommend")
    assert page.locator('[data-do="pick"]:checked').count() == 7
    page.set_viewport_size({"width": 820, "height": 560})
    snap("compact-results")
    action("prepare")
    wait(".ack")
    snap("compact-confirm")
    page.keyboard.press("Escape")
    nav("settings")
    snap("compact-settings")
    nav("duplicates")
    snap("compact-duplicates")
    nav("home")
    page.set_viewport_size({"width": 1024, "height": 690})
    snap("laptop")
    page.set_viewport_size({"width": 1440, "height": 900})
    snap("wide")


def run():
    OUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=OUT) as folder, ExitStack() as stack:
        root = Path(folder)
        stack.enter_context(patch.object(Locations, "system", return_value=fixtures(root)))
        stack.enter_context(patch.object(system, "get_drives", side_effect=sample_drives))
        stack.enter_context(
            patch.object(
                system, "recycle_info", return_value={"size": 2458000000, "count": 32, "available": True}
            )
        )
        stack.enter_context(patch.object(system, "is_admin", return_value=False))
        service = Service(root)

        def bridge(name, args):
            if name == "choose_folder":
                return service._remember(str(root / "Work"), args[0])
            if name == "start_scan" and args[0] in ("large", "duplicates", "project"):
                assert Path(args[1]) == root / "Work"
            if name == "execute":
                assert args[1] == "permanent"
                assert service._plan["kind"] == "duplicates"
                assert all(
                    Path(f.path).is_relative_to(root) for v in service._plan["selected"].values() for f in v
                )
            assert name in {
                "boot",
                "refresh",
                "settings",
                "start_scan",
                "cancel",
                "status",
                "details",
                "prepare",
                "review",
                "execute",
            }
            return getattr(service, name)(*args)

        with sync_playwright() as play:
            browser = play.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL", "chrome"))
            page = browser.new_page(viewport=SCREEN, reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.expose_function("bridge", bridge)
            page.add_init_script(
                """window.pywebview={api:new Proxy({},{get:(_,name)=>(...args)=>window.bridge(name,args)})}"""
            )
            try:
                verify(page, root)
                assert not errors, errors
                print("UI checks passed.")
            except Exception:
                print("Errors:", errors)
                page.screenshot(path=OUT / "failure.png")
                raise
            finally:
                browser.close()


if __name__ == "__main__":
    run()
