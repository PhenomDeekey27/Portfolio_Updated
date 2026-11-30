"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { AdaptiveDpr } from "@react-three/drei";
import { useReducedMotion } from "framer-motion";
import * as THREE from "three";
import VillageEnvironment from "./VillageEnvironment";
import { CAMERA } from "./config";
import { useReveal } from "@/components/transitions/WorldRevealController";

export default function HiddenLeafWorld() {
  const { markSceneReady } = useReveal();
  const containerRef = useRef<HTMLDivElement>(null);
  const glRef = useRef<THREE.WebGLRenderer | null>(null);
  const [isVisible, setIsVisible] = useState(true);
  const [isHidden, setIsHidden] = useState(false);
  const prefersReducedMotion = useReducedMotion();

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const t = window.setTimeout(() => markSceneReady(), reduced ? 300 : 900);
    return () => clearTimeout(t);
  }, [markSceneReady]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          setIsVisible(entry.isIntersecting);
        }
      },
      { threshold: 0.05 }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const onVisibilityChange = () => setIsHidden(document.hidden);
    document.addEventListener("visibilitychange", onVisibilityChange);
    onVisibilityChange();
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, []);

  // The diorama only repaints when the camera pass moves it, so the (expensive)
  // shadow map is rebuilt on resize rather than re-rendered every animation
  // frame. One depth pass per resolution change, not sixty a second.
  useEffect(() => {
    const el = containerRef.current;
    const gl = glRef.current;
    if (!el || !gl) return;
    const observer = new ResizeObserver(() => {
      gl.shadowMap.needsUpdate = true;
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const reduced = prefersReducedMotion ?? false;
  const frameloop = !reduced && isVisible && !isHidden ? "always" : "never";

  return (
    <div ref={containerRef} className="h-full w-full" aria-hidden="true">
      <Canvas
        dpr={[1, 1.25]}
        shadows
        frameloop={frameloop}
        camera={{
          fov: CAMERA.fov,
          near: 0.5,
          far: 620,
          position: [0, 22, 56],
        }}
        gl={{
          antialias: true,
          alpha: true,
          stencil: false,
          powerPreference: "high-performance",
        }}
        onCreated={({ gl }) => {
          glRef.current = gl;
          gl.toneMapping = THREE.ACESFilmicToneMapping;
          gl.toneMappingExposure = 1.2;
          gl.shadowMap.enabled = true;
          gl.shadowMap.type = THREE.PCFShadowMap;
          gl.shadowMap.autoUpdate = false;
          gl.shadowMap.needsUpdate = true;
          gl.setClearColor("#0a1424", 1);
        }}
      >
        <AdaptiveDpr />
        <Suspense fallback={null}>
          <VillageEnvironment />
        </Suspense>
      </Canvas>
    </div>
  );
}
