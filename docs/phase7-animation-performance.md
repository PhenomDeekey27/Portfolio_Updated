# PHASE 7 — ANIMATION PERFORMANCE PASS

Follow-up to `docs/phase613-animation-reentry-performance.md` and the PHASE 6
motion budgets. Goal: make the animation layer feel fluid on mobile **and**
desktop by removing redundant compositing work, not by slowing the animation
timelines down.

## What was measured first (before touching code)

| Probe | What it answered |
| --- | --- |
| `scripts/profile-inventory.py` | paint area drivers, running animations, compositing flags |
| `scripts/profile-layers.py` | compositor layer inventory + reasons per layer |
| `scripts/profile-animations.py` | live animation census per section, scroll frame pacing |
| `scripts/profile-cpu.py` | main-thread attribution of scroll jank |
| `scripts/ab-css.py` | A/B of candidate CSS without editing the repo |

Headless Chromium (SwiftShader for the WebGL pass, software raster for the CSS
pass) was the only available GPU, so the WebGL numbers are directional rather than
real-device numbers.

## Findings

1. **The full-screen film grain was a blend-mode layer.**
   `.grain` carried `mix-blend-mode: overlay` over a fixed full-viewport layer.
   A blend mode promotes the backdrop into a slow blend path, so every scroll
   frame re-mixed the whole document. Plain alpha at 0.035 opacity is visually
   indistinguishable for noise, and composites into the normal raster path.

2. **The WebGL shadow map was re-rendered every frame for a static diorama.**
   `shadows={false}` conflicted with `gl.shadowMap.enabled = true`, and the
   camera-only motion meant a 1024² depth pass was being re-rendered 60×/s for
   geometry that never moves.

3. **The WebGL render loop was unconditioned.**
   The hero canvas kept rendering while the tab was backgrounded and while the
   visitor had asked for reduced motion.

4. **No adaptive pixel ratio on the hero canvas.**

## Changes shipped (PHASE 7.1)

- `app/globals.css` — `.grain` blend removed.
- `components/worlds/HiddenLeafWorld/HiddenLeafWorld.tsx` —
  - `shadows={false}` → `shadows` (single source of truth);
  - `gl.shadowMap.autoUpdate = false` + `needsUpdate = true`, refreshed through
    a `ResizeObserver` on the container;
  - `frameloop` gated on canvas visibility + `document.hidden` + reduced motion;
  - `<AdaptiveDpr />` mounted so the pixel ratio follows the device.

## Verification

- `npx tsc --noEmit`, `npm run lint`, `npm run build` — all green.
- A/B scroll probe (390×844, 4× CPU throttle) before/after the grain fix:
  - composited layer backing store 122.7 MB → 80.4 MB (−35%);
  - frames over 20 ms 146 → 109 (−25%).
- Animation census: blend-mode element count 4 → 3, layer backing store 133 MB → 118 MB.

## Deferred / out of scope

- `content-visibility` was evaluated via the A/B harness and rejected: the
  guessed `contain-intrinsic-size` values changed the document height and
  increased dropped frames, so no change was shipped.
- Real-device FPS (iOS Safari / Android Chrome / Firefox) still needs field data;
  headless only proves the compositor is doing less work.
