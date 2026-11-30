"""Is the WebGL canvas still rendering when it is off screen?

Hooks requestAnimationFrame and the canvas' own draw path to count real work at
three scroll positions: hero (canvas visible), missions (canvas far off screen),
and back at the hero. Also prints the WebGL renderer string so the numbers can
be judged (SwiftShader vs real GPU).

Usage:
  python scripts/probe-canvas.py [url]
"""

import json
import sys
import time

from playwright.sync_api import sync_playwright

URL = "http://localhost:3111/"

HOOK = r"""
() => {
  window.__rafCount = 0;
  const orig = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = (cb) => {
    window.__rafCount++;
    return orig(cb);
  };
  window.__drawCalls = 0;
  const proto = WebGL2RenderingContext.prototype;
  for (const name of ['drawElements', 'drawArrays', 'drawElementsInstanced', 'drawArraysInstanced']) {
    const fn = proto[name];
    if (!fn) continue;
    proto[name] = function (...args) {
      window.__drawCalls++;
      return fn.apply(this, args);
    };
  }
  const canvas = document.querySelector('canvas');
  let renderer = null;
  if (canvas) {
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
    if (gl) {
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      renderer = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    }
  }
  return { renderer, canvas: !!canvas };
}
"""

MEASURE = r"""
async (ms) => {
  const raf = () => new Promise((r) => requestAnimationFrame(r));
  window.__rafCount = 0;
  window.__drawCalls = 0;
  const frames = [];
  let last = performance.now();
  const stop = performance.now() + ms;
  while (performance.now() < stop) {
    await raf();
    const now = performance.now();
    frames.push(now - last);
    last = now;
  }
  const sorted = frames.slice().sort((a, b) => a - b);
  return {
    frames: frames.length,
    p50: +sorted[Math.floor(sorted.length / 2)].toFixed(1),
    p95: +sorted[Math.floor(sorted.length * 0.95)].toFixed(1),
    rafCalls: window.__rafCount,
    drawCalls: window.__drawCalls,
  };
}
"""


def main():
    global URL
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page.goto(URL, wait_until="load", timeout=120000)
        page.wait_for_timeout(9000)
        info = page.evaluate(HOOK)
        print(json.dumps(info, indent=2))

        for label, y in (("hero", 0), ("missions", 6000), ("back-to-hero", 0)):
            page.evaluate("(y) => window.scrollTo(0, y)", y)
            page.wait_for_timeout(2000)
            data = page.evaluate(MEASURE, 3000)
            print(f"{label:14s} y={y:5d} {json.dumps(data)}")

        browser.close()


if __name__ == "__main__":
    main()
