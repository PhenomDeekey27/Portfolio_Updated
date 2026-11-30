"""Final runtime sanity probe: grain state, hero copy visibility, console errors."""

import sys

from playwright.sync_api import sync_playwright

URL = "http://localhost:3000/"


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        errors = []
        page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.goto(URL, wait_until="load", timeout=120000)
        page.wait_for_timeout(9000)
        state = page.evaluate(
            """() => {
              const grain = document.querySelector('.grain');
              const cs = grain ? getComputedStyle(grain) : null;
              const heroH1 = document.querySelector('h1');
              const h1cs = heroH1 ? getComputedStyle(heroH1.querySelector('span')) : null;
              const canvas = document.querySelector('canvas');
              const heroSection = document.getElementById('home');
              const rect = heroSection ? heroSection.getBoundingClientRect() : null;
              return {
                grainBlend: cs ? cs.mixBlendMode : null,
                grainPosition: cs ? cs.position : null,
                grainOpacity: cs ? cs.opacity : null,
                heroTextOpacity: h1cs ? h1cs.opacity : null,
                heroTextTransform: h1cs ? h1cs.transform : null,
                canvasPresent: !!canvas,
                heroSectionHeight: rect ? Math.round(rect.height) : null,
                docHeight: document.documentElement.scrollHeight,
              };
            }"""
        )
        print("STATE", state)
        print("CONSOLE/ERRORS", errors[:20])
        browser.close()


if __name__ == "__main__":
    main()
