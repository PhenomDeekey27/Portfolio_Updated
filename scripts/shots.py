"""Capture visual sanity screenshots of key scroll positions.

Usage:
  python scripts/shots.py [url] [--width 1440] [--height 900] [--out NAME]
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:3000/"
WIDTH, HEIGHT = 1440, 900
OUT = "hero"


def main():
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]
        args = args[1:]
    out = OUT
    if "--out" in args:
        out = args[args.index("--out") + 1]
    if "--width" in args:
        WIDTH = int(args[args.index("--width") + 1])
    if "--height" in args:
        HEIGHT = int(args[args.index("--height") + 1])

    shots = {
        "hero": 0,
        "about": 1200,
        "missions": 7000,
        "contact": 23000,
    }
    out_dir = Path("screenshots/performance")
    out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for name, y in shots.items():
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            page.goto(URL, wait_until="load", timeout=120000)
            page.wait_for_timeout(8000)
            page.evaluate("(y) => window.scrollTo(0, y)", y)
            page.wait_for_timeout(2500)
            page.screenshot(path=str(out_dir / f"{out}-{name}.png"))
            print(f"shot {name} y={y}")
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
