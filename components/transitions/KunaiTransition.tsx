"use client";

import { useReducedMotion } from "framer-motion";
import type { CSSProperties } from "react";
import type { TeleportTransition } from "@/lib/transitions/teleportation";
import { FlyingRaijinSeal, RaijinKunai } from "./RaijinArtwork";
import WorldUnveil from "./WorldUnveil";

interface Props {
  transition: TeleportTransition;
}

/**
 * A few warm chakra embers drifting toward the weapon. Deliberately small,
 * gradient-filled and shadow-free: ten glowing dots with blurred box-shadows
 * used to force a repaint per particle, so this is one third of the nodes and
 * no paint work at all — only transform/opacity move.
 */
const EMBERS = [
  { x: -62, y: 78, size: 4, delay: 40, opacity: 0.6 },
  { x: 54, y: 96, size: 3, delay: 0, opacity: 0.46 },
  { x: -30, y: 126, size: 3, delay: 150, opacity: 0.42 },
  { x: 66, y: 138, size: 4, delay: 90, opacity: 0.54 },
  { x: 12, y: 166, size: 3, delay: 210, opacity: 0.38 },
];

/**
 * FLYING RAIJIN — KUNAI TELEPORTATION (defensive fallback identity)
 *
 * The Yellow Flash, played quietly. A warm veil lifts over the outgoing world,
 * a thread of gold chakra draws down, the tri-pronged kunai drifts into place
 * on it and settles with a soft breath of motion, the Flying Raijin seal blooms
 * behind it and a handful of embers gather — then everything dissolves into the
 * world unveil. No lightning cage, no electrical streaks and no white flash:
 * the moment should feel like a held breath, not an explosion.
 *
 * Every movement is one CSS keyframe timeline driven by the phase attribute.
 * React renders a handful of times per sequence, never per frame, and only
 * transform/opacity are animated so the whole overlay stays on the compositor.
 */
export default function KunaiTransition({ transition }: Props) {
  const reducedMotion = useReducedMotion() ?? false;
  const { state } = transition;

  if (state === "IDLE" || state === "COMPLETE") return null;

  // Reduced motion: a quick black/gold cut, no kunai sequence.
  if (reducedMotion) {
    return (
      <div
        data-teleport-state={state}
        data-teleport-direction={transition.direction}
        data-testid="flying-raijin-transition"
        role="presentation"
        aria-hidden="true"
        className="fr-overlay fixed inset-0 z-[200] overflow-hidden"
      >
        <WorldUnveil
          state={state}
          direction={transition.direction}
          veilClass="world-veil-raijin"
        />
        <div className="fr-flash absolute inset-0" />
      </div>
    );
  }

  return (
    <div
      data-teleport-state={state}
      data-teleport-direction={transition.direction}
      data-testid="flying-raijin-transition"
      role="presentation"
      aria-hidden="true"
      className="fr-overlay fixed inset-0 z-[200] overflow-hidden"
    >
      {/* Warm veil (never pure black) plus the shared diagonal world unveil. */}
      <WorldUnveil
        state={state}
        direction={transition.direction}
        veilClass="world-veil-raijin"
      >
        <div className="fr-stage absolute inset-0">
          {/* Soft chakra bloom behind the weapon */}
          <div className="fr-aura" aria-hidden="true" />

          {/* The chakra thread the kunai travels down */}
          <div className="fr-thread" aria-hidden="true" />

          {/* One restrained ring of chakra spreading from the impact point */}
          <div className="fr-ring" aria-hidden="true" />

          {/* Flying Raijin seal, barely there behind the blade */}
          <div className="fr-seal-wrap" aria-hidden="true">
            <FlyingRaijinSeal className="fr-seal" />
          </div>

          {/* The kunai itself — one layer for the descent, one for the sway */}
          <div className="fr-kunai-wrap" aria-hidden="true">
            <div className="fr-kunai-descend">
              <div className="fr-kunai-sway">
                <RaijinKunai className="fr-kunai" accent="gold" idPrefix="frk" />
              </div>
            </div>
          </div>

          {/* A few glowing chakra embers gathering toward the weapon */}
          <div className="fr-embers" aria-hidden="true">
            {EMBERS.map((ember, index) => (
              <span
                key={index}
                className="fr-ember"
                style={
                  {
                    "--fr-x": `${ember.x}px`,
                    "--fr-y": `${ember.y}px`,
                    "--fr-delay": `${ember.delay}ms`,
                    "--fr-o": ember.opacity,
                    width: `${ember.size}px`,
                    height: `${ember.size}px`,
                  } as CSSProperties
                }
              />
            ))}
          </div>
        </div>
      </WorldUnveil>

      {/* Restrained warm bloom at the moment of teleportation. */}
      <div className="fr-flash absolute inset-0" />
    </div>
  );
}
