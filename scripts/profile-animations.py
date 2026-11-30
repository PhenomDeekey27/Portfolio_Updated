"""Rough runtime budget probe for the portfolio animations.

Measures, per viewport:
  * document composition (DOM nodes, SVG nodes, huge animated surfaces)
  * live Web Animations (running vs total) at each section
  * compositor layer count + layer memory (CDP LayerTree)
  * scroll frame pacing with optional CPU throttling
  * long tasks during a scroll pass

Usage:
  python scripts/profile-animations.py [url] [--throttle N] [--label NAME]
"""

import json
import statistics
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:3111/"
THROTTLE = 4
LABEL = "run"
OUT_DIR = Path("screenshots/performance")

VIEWPORTS = [
    ("desktop", 1440, 900),
    ("mobile", 390, 844),
]

SECTIONS = ["home", "about", "skills", "missions", "experience", "contact"]


def composition(page):
    return page.evaluate(
        """() => {
        const all = Array.from(document.querySelectorAll('*'));
        const cs = (el, prop) => getComputedStyle(el).getPropertyValue(prop);
        const willChange = all.filter((el) => {
          const v = cs(el, 'will-change');
          return v && v !== 'auto' && v !== 'normal';
        });
        const blends = all.filter((el) => {
          const v = cs(el, 'mix-blend-mode');
          return v && v !== 'normal';
        });
        const backdrop = all.filter((el) => {
          const v = cs(el, 'backdrop-filter') || cs(el, '-webkit-backdrop-filter');
          return v && v !== 'none';
        });
        const filters = all.filter((el) => {
          const v = cs(el, 'filter');
          return v && v !== 'none';
        });
        const fixed = all.filter((el) => cs(el, 'position') === 'fixed');
        const sticky = all.filter((el) => cs(el, 'position') === 'sticky');
        const anims = document.getAnimations();
        const running = anims.filter((a) => a.playState === 'running');
        return {
          nodes: all.length,
          svgNodes: document.querySelectorAll('svg *').length,
          svgRoots: document.querySelectorAll('svg').length,
          willChange: willChange.length,
          willChangeSample: willChange.slice(0, 12).map((el) => el.className && String(el.className).slice(0, 60)),
          blend: blends.length,
          backdrop: backdrop.length,
          filters: filters.length,
          fixed: fixed.length,
          sticky: sticky.length,
          docHeight: document.documentElement.scrollHeight,
          animations: anims.length,
          animRunning: running.length,
          canvas: document.querySelectorAll('canvas').length,
        };
      }"""
    )


def layers(page):
    """Best-effort compositor layer inventory through CDP."""
    cdp = page.context.new_cdp_session(page)
    state = {"layers": [], "events": 0}

    def on_layers(event):
        state["events"] += 1
        state["layers"] = event.get("layers", [])

    cdp.on("LayerTree.layerTreeDidChange", on_layers)
    cdp.send("LayerTree.enable")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    time.sleep(0.6)
    result = {
        "events": state["events"],
        "layerCount": len(state["layers"]),
        "layerBytes": sum((l.get("width") or 0) * (l.get("height") or 0) * 4 for l in state["layers"]),
        "bigLayers": sorted(
            [{"w": l.get("width"), "h": l.get("height"), "draws": l.get("drawsContent")} for l in state["layers"]],
            key=lambda l: (l.get("w") or 0) * (l.get("h") or 0),
            reverse=True,
        )[:8],
    }
    cdp.send("LayerTree.disable")
    cdp.detach()
    return result


def scroll_pass(page, throttle):
    cdp = page.context.new_cdp_session(page)
    if throttle:
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": throttle})
    page.evaluate("() => window.scrollTo(0, 0)")
    time.sleep(0.8)
    samples = page.evaluate(
        """async () => {
        const wait = (ms) => new Promise((r) => setTimeout(r, ms));
        const raf = () => new Promise((r) => requestAnimationFrame(r));
        const frames = [];
        let last = performance.now();
        const long = [];
        const po = new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) long.push(entry.duration);
        });
        try { po.observe({ type: 'longtask', buffered: true }); } catch (e) {}
        const stop = performance.now() + 9000;
        let y = 0;
        while (performance.now() < stop && y < document.documentElement.scrollHeight) {
          await raf();
          const now = performance.now();
          frames.push(now - last);
          last = now;
          y += 26;
          window.scrollTo(0, y);
        }
        po.disconnect();
        return { frames, long, endY: y };
      }"""
    )
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
    cdp.detach()
    frames = [f for f in samples["frames"] if f > 0]
    frames_sorted = sorted(frames)
    p50 = statistics.median(frames_sorted) if frames_sorted else None
    p95 = frames_sorted[int(len(frames_sorted) * 0.95)] if frames_sorted else None
    return {
        "frames": len(frames),
        "p50": round(p50, 2) if p50 else None,
        "p95": round(p95, 2) if p95 else None,
        "worst": round(frames_sorted[-1], 2) if frames_sorted else None,
        "over20ms": sum(1 for f in frames if f > 20),
        "longTasks": len(samples["long"]),
        "longestTaskMs": round(max(samples["long"]), 1) if samples["long"] else 0,
        "endY": samples["endY"],
    }


def run():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report = {"url": URL, "throttle": THROTTLE, "viewport": {}}
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--enable-gpu-rasterization",
                "--ignore-gpu-blocklist",
                "--enable-zero-copy",
                "--disable-dev-shm-usage",
            ],
        )
        for name, width, height in VIEWPORTS:
            page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            page.goto(URL, wait_until="load", timeout=120000)
            page.wait_for_timeout(3500)
            data = {
                "composition": composition(page),
                "layers": layers(page),
                "sections": {},
                "scroll": scroll_pass(page, THROTTLE),
            }
            # Per-section animation census while parked in the section.
            for section in SECTIONS:
                page.evaluate(
                    "(id) => { const el = document.getElementById(id); if (el) window.scrollTo(0, el.offsetTop + 10); }",
                    section,
                )
                page.wait_for_timeout(700)
                data["sections"][section] = page.evaluate(
                    """() => {
                    const anims = document.getAnimations();
                    const running = anims.filter((a) => a.playState === 'running');
                    return {
                      animations: anims.length,
                      running: running.length,
                      infinite: running.filter((a) => {
                        const t = a.effect && a.effect.getTiming ? a.effect.getTiming() : {};
                        return t.iterations === Infinity;
                      }).length,
                    };
                  }"""
                )
            data["postLayers"] = layers(page)
            report["viewport"][name] = data
            page.close()
        browser.close()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{LABEL}.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"\nwrote {out}")
    return report


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]
        args = args[1:]
    if "--throttle" in args:
        THROTTLE = int(args[args.index("--throttle") + 1])
    if "--label" in args:
        LABEL = args[args.index("--label") + 1]
    run()
