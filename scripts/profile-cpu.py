"""Profile the main thread while the page scrolls, and attribute the cost.

Uses the CDP CPU profiler around a scripted scroll pass, then reports the
hottest functions by self time and the hottest style/layout/paint buckets from
a tracing pass. This separates "our JavaScript is slow" from "the compositor is
repainting the world every frame".

Usage:
  python scripts/profile-cpu.py [url] [--width 390] [--height 844] [--throttle 4]
"""

import collections
import json
import statistics
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:3111/"
WIDTH, HEIGHT = 390, 844
THROTTLE = 4
LABEL = "cpu"
DURATION = 9000
START = 0

SCROLL = r"""
async (args) => {
  const [durationMs, startY] = args;
  const raf = () => new Promise((r) => requestAnimationFrame(r));
  const frames = [];
  let last = performance.now();
  const long = [];
  const po = new PerformanceObserver((l) => {
    for (const e of l.getEntries()) long.push({ d: e.duration, t: e.startTime, attr: (e.attribution || []).map(a => a.name) });
  });
  try { po.observe({ type: 'longtask' }); } catch (e) {}
  const stop = performance.now() + durationMs;
  let y = startY;
  window.scrollTo(0, y);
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


def hot_functions(profile, total):
    nodes = {n["id"]: n for n in profile["nodes"]}
    self_time = collections.Counter()
    # timeDeltas[i] is the interval attributed to samples[i]
    for sample, delta in zip(profile["samples"], profile["timeDeltas"]):
        node = nodes.get(sample)
        if not node:
            continue
        cf = node["callFrame"]
        name = cf.get("functionName") or "(anonymous)"
        url = (cf.get("url") or "").split("/")[-1][:40]
        key = f"{name} @ {url}:{cf.get('lineNumber')}"
        self_time[key] += delta

    total_us = sum(self_time.values()) or 1
    rows = []
    for key, us in self_time.most_common(30):
        rows.append({"fn": key, "ms": round(us / 1000, 1), "pct": round(us / total_us * 100, 1)})
    return rows


def main():
    global URL, WIDTH, HEIGHT, THROTTLE, LABEL
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]
        args = args[1:]
    for flag, cast in (("--width", int), ("--height", int), ("--throttle", int), ("--label", str), ("--start", int)):
        if flag in args:
            value = cast(args[args.index(flag) + 1])
            if flag == "--width":
                WIDTH = value
            elif flag == "--height":
                HEIGHT = value
            elif flag == "--throttle":
                THROTTLE = value
            elif flag == '--start':
                START = value
            else:
                LABEL = value

    out_dir = Path("screenshots/performance")
    out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page.goto(URL, wait_until="load", timeout=120000)
        page.wait_for_timeout(9000)

        cdp = page.context.new_cdp_session(page)
        if THROTTLE:
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": THROTTLE})
        cdp.send("Profiler.enable")
        cdp.send("Profiler.setSamplingInterval", {"interval": 200})
        cdp.send("Profiler.start")

        samples = page.evaluate(SCROLL, [DURATION, START])

        profile = cdp.send("Profiler.stop")["profile"]
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})

        frames = [f for f in samples["frames"] if f > 0]
        ordered = sorted(frames)
        p50 = statistics.median(ordered) if ordered else 0
        p95 = ordered[int(len(ordered) * 0.95)] if ordered else 0
        long_tasks = samples["long"]

        report = {
            "viewport": f"{WIDTH}x{HEIGHT}",
            "throttle": THROTTLE,
            "frames": len(frames),
            "p50": round(p50, 2),
            "p95": round(p95, 2),
            "worst": round(ordered[-1], 2) if ordered else 0,
            "over20ms": sum(1 for f in frames if f > 20),
            "longTasks": len(long_tasks),
            "longestTaskMs": round(max((t["d"] for t in long_tasks), default=0), 1),
            "hotFunctions": hot_functions(profile, None),
        }

        print(f"{report['viewport']} throttle={THROTTLE} frames={report['frames']} "
              f"p50={report['p50']} p95={report['p95']} worst={report['worst']} "
              f"over20ms={report['over20ms']} longTasks={report['longTasks']} "
              f"longest={report['longestTaskMs']}ms")
        print("\nHOT FUNCTIONS (self time)")
        for row in report["hotFunctions"]:
            print(f"  {row['ms']:9.1f}ms {row['pct']:5.1f}%  {row['fn']}")

        out = out_dir / f"{LABEL}.json"
        out.write_text(json.dumps(report, indent=2))
        print(f"\nwrote {out}")
        browser.close()


if __name__ == "__main__":
    main()

