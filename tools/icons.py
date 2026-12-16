"""Compile the native SVG mark to Windows PNG/ICO resources with Chromium."""

import os
import struct
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"


def compile_icons():
    sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("BROWSER_CHANNEL", "chrome"))
        page = browser.new_page()
        page.set_content(
            "<style>*{margin:0}svg{display:block;width:100%;height:100%}</style>"
            + (ASSETS / "icon.svg").read_text(encoding="utf-8")
        )
        pngs = {}
        for n in sizes:
            page.set_viewport_size({"width": n, "height": n})
            pngs[n] = page.screenshot(omit_background=True)
        browser.close()
    (ASSETS / "icon.png").write_bytes(pngs.pop(512))
    # Vista and newer support PNG-compressed entries, including alpha at every size.
    data = bytearray(struct.pack("<HHH", 0, 1, len(pngs)))
    offset = 6 + len(pngs) * 16
    for n, blob in pngs.items():
        data.extend(struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(blob), offset))
        offset += len(blob)
    (ASSETS / "app.ico").write_bytes(data + b"".join(pngs.values()))


if __name__ == "__main__":
    compile_icons()
