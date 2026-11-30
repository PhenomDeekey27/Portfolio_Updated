"""Map every compositor layer to its DOM node and explain why it exists.

Prints, per viewport, the layers that matter: compositing reasons, the owning
element (tag/class), painted size, and estimated backing-store bytes. This is
how you find the element that is accidentally promoted to a document-tall
layer.

Usage:
  python scripts/profile-layers.py [url] [--width 1440] [--height 900] [--wait 6000]
"""

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://localhost:3111/"
WIDTH, HEIGHT = 1440, 900
WAIT = 7000
LABEL = "layers"


def collect(page):
    cdp = page.context.new_cdp_session(page)
    state = {"layers": [], "events": 0}

    def on_change(event):
        state["events"] += 1
        state["layers"] = event.get("layers", [])

    cdp.on("LayerTree.layerTreeDidChange", on_change)
    cdp.send("LayerTree.enable")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    time.sleep(1.0)

    rows = []
    for layer in state["layers"]:
        reasons = []
        try:
            res = cdp.send("LayerTree.compositingReasons", {"layerId": layer["layerId"]})
            reasons = res.get("compositingReasonIds", []) or res.get("compositingReasons", [])
        except Exception:
            pass

        info = {"reason": reasons}
        node_id = layer.get("backendNodeId")
        if node_id:
            try:
                dist = cdp.send("DOM.getDocument", {"depth": 0})
                desc = cdp.send(
                    "DOM.describeNode", {"backendNodeId": node_id, "depth": 0}
                )
                node = desc.get("node", {})
                attrs = node.get("attributes", [])
                attrs = dict(zip(attrs[0::2], attrs[1::2]))
                info["tag"] = node.get("nodeName")
                info["class"] = (attrs.get("class") or "")[:110]
                info["id"] = attrs.get("id") or ""
                info["data"] = {
                    k: v
                    for k, v in attrs.items()
                    if k.startswith("data-") and len(v) < 40
                }
            except Exception as exc:
                info["nodeError"] = str(exc)[:80]

        rows.append(
            {
                "layerId": layer.get("layerId"),
                "w": layer.get("width"),
                "h": layer.get("height"),
                "mb": round((layer.get("width") or 0) * (layer.get("height") or 0) * 4 / 1e6, 1),
                "draws": layer.get("drawsContent"),
                "paintCount": layer.get("paintCount"),
                **info,
            }
        )

    cdp.send("LayerTree.disable")
    cdp.detach()
    rows.sort(key=lambda r: r["mb"], reverse=True)
    return rows


def main():
    global URL, WIDTH, HEIGHT, WAIT, LABEL
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        URL = args[0]
        args = args[1:]
    if "--width" in args:
        WIDTH = int(args[args.index("--width") + 1])
    if "--height" in args:
        HEIGHT = int(args[args.index("--height") + 1])
    if "--wait" in args:
        WAIT = int(args[args.index("--wait") + 1])
    if "--label" in args:
        LABEL = args[args.index("--label") + 1]

    out_dir = Path("screenshots/performance")
    out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--enable-gpu-rasterization",
                "--ignore-gpu-blocklist",
                "--enable-zero-copy",
            ],
        )
        page = browser.new_page(
            viewport={"width": WIDTH, "height": HEIGHT}, device_scale_factor=1
        )
        page.goto(URL, wait_until="load", timeout=120000)
        page.wait_for_timeout(WAIT)

        # Park in the middle of the page too: layers that only exist in a
        # section are the interesting ones.
        snapshots = {}
        snapshots["top"] = collect(page)
        page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight * 0.5)")
        page.wait_for_timeout(2500)
        snapshots["middle"] = collect(page)

        total = sum(r["mb"] for r in snapshots["middle"])
        print(f"viewport {WIDTH}x{HEIGHT}  layers={len(snapshots['middle'])}  backing-store≈{total:.0f} MB")
        for row in snapshots["middle"][:18]:
            print(
                f"  {row['mb']:7.1f}MB {row['w']}x{row['h']} draws={row['draws']} "
                f"paint={row['paintCount']} {row.get('tag')}#{row.get('id')} .{row.get('class')}\n"
                f"           reasons={row.get('reason')} data={row.get('data')}"
            )

        out = out_dir / f"{LABEL}.json"
        out.write_text(json.dumps(snapshots, indent=2))
        print(f"\nwrote {out}")
        browser.close()


if __name__ == "__main__":
    main()
