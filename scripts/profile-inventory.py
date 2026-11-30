"""Inventory the page's real cost centres, not just its CSS rules.

Reports:
  * section heights and the tallest elements (paint area drivers)
  * every running CSS animation with its owning selector and iteration count
  * elements that force compositing (will-change / blend / backdrop-filter /
    filter / fixed) with their painted area, so the expensive ones are obvious

Usage:
  python scripts/profile-inventory.py [url] [--width 1440] [--height 900]
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:3111/"
WIDTH, HEIGHT = 1440, 900
LABEL = "inventory"

SCRIPT = r"""
() => {
  const label = (el) => {
    if (!el || el.nodeType !== 1) return String(el);
    const cls = typeof el.className === 'string' ? el.className : (el.className && el.className.baseVal) || '';
    const id = el.id ? '#' + el.id : '';
    return el.tagName.toLowerCase() + id + (cls ? '.' + cls.trim().split(/\s+/).slice(0, 4).join('.') : '');
  };
  const area = (el) => {
    const r = el.getBoundingClientRect();
    return Math.round(r.width) * Math.round(r.height);
  };
  const all = Array.from(document.querySelectorAll('*'));

  const sections = Array.from(document.querySelectorAll('section, [data-section]')).map((el) => ({
    label: label(el),
    height: Math.round(el.getBoundingClientRect().height),
    top: Math.round(el.getBoundingClientRect().top + window.scrollY),
  }));

  const tallest = all
    .map((el) => ({ el, h: Math.round(el.getBoundingClientRect().height), a: area(el) }))
    .filter((x) => x.h > 800)
    .sort((a, b) => b.a - a.a)
    .slice(0, 25)
    .map((x) => ({ label: label(x.el), h: x.h, w: Math.round(x.el.getBoundingClientRect().width), mb: +(x.a * 4 / 1e6).toFixed(1) }));

  const anims = document.getAnimations().map((a) => {
    const t = a.effect && a.effect.getTiming ? a.effect.getTiming() : {};
    const target = a.effect && a.effect.target ? a.effect.target : null;
    const kf = a.animationName || (a.effect && a.effect.getKeyframes && 'js') || '';
    return {
      state: a.playState,
      name: a.animationName || null,
      iterations: t.iterations === Infinity ? 'inf' : (t.iterations ?? null),
      duration: t.duration ?? null,
      target: label(target),
      areaMb: target ? +(area(target) * 4 / 1e6).toFixed(2) : 0,
    };
  });

  const compositing = all
    .map((el) => {
      const cs = getComputedStyle(el);
      const flags = [];
      if (cs.willChange && cs.willChange !== 'auto') flags.push('will-change:' + cs.willChange);
      if (cs.mixBlendMode && cs.mixBlendMode !== 'normal') flags.push('blend:' + cs.mixBlendMode);
      const bd = cs.backdropFilter || cs.webkitBackdropFilter;
      if (bd && bd !== 'none') flags.push('backdrop:' + bd);
      if (cs.filter && cs.filter !== 'none') flags.push('filter:' + cs.filter.slice(0, 30));
      if (cs.position === 'fixed') flags.push('fixed');
      if (cs.transform && cs.transform !== 'none') flags.push('transform');
      if (cs.clipPath && cs.clipPath !== 'none') flags.push('clip-path');
      if (!flags.length) return null;
      const r = el.getBoundingClientRect();
      return { label: label(el), flags, w: Math.round(r.width), h: Math.round(r.height), mb: +(area(el) * 4 / 1e6).toFixed(2) };
    })
    .filter(Boolean)
    .sort((a, b) => b.mb - a.mb)
    .slice(0, 45);

  return { sections, tallest, anims, compositing, docHeight: document.documentElement.scrollHeight };
}
"""


def main():
    global URL, WIDTH, HEIGHT, LABEL
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]
        args = args[1:]
    if "--width" in args:
        WIDTH = int(args[args.index("--width") + 1])
    if "--height" in args:
        HEIGHT = int(args[args.index("--height") + 1])
    if "--label" in args:
        LABEL = args[args.index("--label") + 1]

    out_dir = Path("screenshots/performance")
    out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1)
        page.goto(URL, wait_until="load", timeout=120000)
        page.wait_for_timeout(9000)

        data = page.evaluate(SCRIPT)

        print(f"docHeight={data['docHeight']}")
        print("\nSECTIONS")
        for s in data["sections"]:
            print(f"  {s['height']:6d}px top={s['top']:6d}  {s['label']}")
        print("\nTALLEST (paint area)")
        for t in data["tallest"]:
            print(f"  {t['mb']:7.1f}MB {t['w']}x{t['h']}  {t['label']}")
        print("\nRUNNING ANIMATIONS")
        for a in sorted(data["anims"], key=lambda a: -a["areaMb"]):
            print(f"  {a['state']:9s} {str(a['iterations']):5s} {str(a['duration']):8s} {a['areaMb']:6.2f}MB {a['name']}  <- {a['target']}")
        print("\nCOMPOSITING / EFFECTS")
        for c in data["compositing"]:
            print(f"  {c['mb']:7.2f}MB {c['w']}x{c['h']} {','.join(c['flags'])}  {c['label']}")

        out = out_dir / f"{LABEL}.json"
        out.write_text(json.dumps(data, indent=2))
        print(f"\nwrote {out}")
        browser.close()


if __name__ == "__main__":
    main()
