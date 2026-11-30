"""A/B a candidate CSS optimisation without touching the repository.

Loads the page twice, once clean and once with an injected stylesheet, and
compares scroll frame pacing plus compositor layer bytes. Useful for deciding
whether a change is worth implementing for real.

Usage:
  python scripts/ab-css.py [url] [--width 390] [--height 844] [--throttle 4]
"""

import json
import statistics
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:3111/"
WIDTH, HEIGHT = 390, 844
THROTTLE = 4

# Candidate variants. Keys are labels, values are CSS text.
VARIANTS = {
    "baseline": "",
    "no-grain-blend": ".grain{mix-blend-mode:normal!important}",
    "content-visibility": (
        "section{content-visibility:auto;contain-intrinsic-size:auto 900px}"
    ),
    "cv+no-blend": (
        "section{content-visibility:auto;contain-intrinsic-size:auto 900px}"
        ".grain{mix-blend-mode:normal!important}"
    ),
}

SCROLL = r"""
async (durationMs) => {
  const raf = () => new Promise((r) => requestAnimationFrame(r));
  const frames = [];
  let last = performance.now();
  const long = [];
  const po = new PerformanceObserver((l) => {
    for (const e of l.getEntries()) long.push(e.duration);
  });
  try { po.observe({ type: 'longtask' }); } catch (e) {}
  const stop = performance.now() + durationMs;
  let y = 0;
  window.scrollTo(0, 0);
  await raf();
  last = performance.now();
  while (performance.now() < stop && y < document.documentElement.scrollHeight) {
    await raf();
    const now = performance.now();
    frames.push(now - last);
    last = now;
    y += 24;
    window.scrollTo(0, y);
  }
  po.disconnect();
  return { frames, long, endY: y };
}
"""


def layer_bytes(page):
    cdp = page.context.new_cdp_session(page)
    state = {"layers": []}
    cdp.on("LayerTree.layerTreeDidChange", lambda e: state.update(layers=e.get("layers", [])))
    cdp.send("LayerTree.enable")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    time.sleep(0.8)
    total = sum((l.get("width") or 0) * (l.get("height") or 0) * 4 for l in state["layers"])
    count = len(state["layers"])
    cdp.send("LayerTree.disable")
    cdp.detach()
    return {"layers": count, "mb": round(total / 1e6, 1)}


def main():
    global URL, WIDTH, HEIGHT, THROTTLE
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]
        args = args[1:]
    if "--width" in args:
        WIDTH = int(args[args.index("--width") + 1])
    if "--height" in args:
        HEIGHT = int(args[args.index("--height") + 1])
    if "--throttle" in args:
        THROTTLE = int(args[args.index("--throttle") + 1])

    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for label, css in VARIANTS.items():
            page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
            page.goto(URL, wait_until="load", timeout=120000)
            if css:
                page.add_style_tag(content=css)
            page.wait_for_timeout(9000)
            cdp = page.context.new_cdp_session(page)
            if THROTTLE:
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": THROTTLE})
            samples = page.evaluate(SCROLL, 9000)
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
            cdp.detach()
            frames = sorted(f for f in samples["frames"] if f > 0)
            row = {
                "frames": len(frames),
                "p50": round(statistics.median(frames), 1) if frames else 0,
                "p95": round(frames[int(len(frames) * 0.95)], 1) if frames else 0,
                "worst": round(frames[-1], 1) if frames else 0,
                "over20": sum(1 for f in frames if f > 20),
                "longTasks": len(samples["long"]),
                "layers": layer_bytes(page),
                "docHeight": page.evaluate("() => document.documentElement.scrollHeight"),
            }
            results[label] = row
            print(f"{label:22s} {json.dumps(row)}")
            page.close()
        browser.close()

    out = Path("screenshots/performance")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"ab-{WIDTH}x{HEIGHT}.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
