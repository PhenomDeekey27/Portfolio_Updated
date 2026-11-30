"""Focused check: is the WebGL render loop active at a scrolled offset?

Counts WebGL draw calls over a fixed window at three scroll positions and
reports whether the canvas keeps rendering while off-screen.

Usage:
  python scripts/probe-frameloop.py [url]
"""

import json
import sys
import time

from playwright.sync_api import sync_playwright

URL = "http://localhost:3000/"

HOOK = r"""
() => {
  window.__drawCalls = 0;
  const proto = WebGL2RenderingContext.prototype;
  for (const name of ['drawElements', 'drawArrays']) {
    const fn = proto[name];
    if (!fn) continue;
    proto[name] = function (...args) { window.__drawCalls++; return fn.apply(this, args); };
  }
  return true;
}
"""

MEASURE = r"""
async (ms) => {
  window.__drawCalls = 0;
  const raf = () => new Promise((r) => requestAnimationFrame(r));
  const frames = [];
  let last = performance.now();
  const stop = performance.now() + ms;
  let n = 0;
  while (performance.now() < stop) {
    await raf();
    const now = performance.now();
    frames.push(now - last);
    last = now;
    n++;
  }
  return { frames: n, draws: window.__drawCalls };
}
"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page.goto(URL, wait_until="load", timeout=120000)
        page.wait_for_timeout(9000)
        page.evaluate(HOOK)
        for label, y in (("hero", 0), ("mid", 6000), ("hero2", 0)):
            page.evaluate("(y) => window.scrollTo(0, y)", y)
            page.wait_for_timeout(2500)
            data = page.evaluate(MEASURE, 3000)
            print(f"{label:8s} y={y:5d} frames={data['frames']} draws={data['draws']}")
        browser.close()


if __name__ == "__main__":
    main()
