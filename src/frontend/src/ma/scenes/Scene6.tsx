import { useEffect } from "react";
import { audio } from "../audio";
import { DROP_LENGTH } from "../input";
import frag from "./scene6.frag?raw";
import type { LayerProps, SceneDef, SceneFrame } from "./types";

const TRICKLE = 16;
const SPAWN_EVERY = 0.09;
const FRESH = 0.3;
const DEAD = -1e4;

// Input drops are stamped in wall-clock seconds; the shader ages rings by uTime, which freezes
// when the page is still, so each drop is re-stamped in engine time when first seen.
const pool = {
  ripples: new Float32Array(DROP_LENGTH * 3),
  seen: new Float32Array(DROP_LENGTH),
  trickle: new Float32Array(TRICKLE * 3),
  trickleHead: 0,
  trickleCount: 0,
  lastSpawn: 0,
  lastX: -1,
  lastY: -1,
  swell: 0,
  wind: false,
};

function setWind(on: boolean) {
  if (pool.wind === on) return;
  pool.wind = on;
  audio.setWind(on ? 0.3 : 0);
}

function syncDrops(f: SceneFrame) {
  const { input } = f;
  const wall = performance.now() / 1000;
  for (let i = 0; i < input.dropCount; i++) {
    const z = input.drops[i * 3 + 2] ?? 0;
    if (z === pool.seen[i]) continue;
    pool.seen[i] = z;
    pool.ripples[i * 3] = input.drops[i * 3] ?? 0;
    pool.ripples[i * 3 + 1] = input.drops[i * 3 + 1] ?? 0;
    pool.ripples[i * 3 + 2] = wall - z < FRESH ? f.time : DEAD;
  }
}

function trickle(f: SceneFrame) {
  const { input } = f;
  const wall = performance.now() / 1000;
  const here = Math.abs(f.local) < 0.5;
  if (!f.reduced && here && input.down && f.vitality > 0.05) {
    const moved = Math.hypot(input.x - pool.lastX, input.y - pool.lastY);
    if (wall - pool.lastSpawn >= SPAWN_EVERY && moved > 0.004) {
      const i = pool.trickleHead * 3;
      pool.trickle[i] = input.x + (Math.random() - 0.5) * 0.012;
      pool.trickle[i + 1] = input.y + (Math.random() - 0.5) * 0.012;
      pool.trickle[i + 2] = f.time;
      pool.trickleHead = (pool.trickleHead + 1) % TRICKLE;
      pool.trickleCount = Math.min(TRICKLE, pool.trickleCount + 1);
      pool.lastSpawn = wall;
      pool.lastX = input.x;
      pool.lastY = input.y;
    }
  }
  const flowing = !f.reduced && here && input.down && wall - pool.lastSpawn < 0.25;
  setWind(flowing);
  const k = 1 - Math.exp(-f.dt / (flowing ? 0.5 : 1.4));
  pool.swell += ((flowing ? 1 : 0) - pool.swell) * k;
}

function uniforms(f: SceneFrame) {
  syncDrops(f);
  trickle(f);
  return {
    uRipples: pool.ripples,
    uRippleCount: f.input.dropCount,
    uTrickle: pool.trickle,
    uTrickleCount: pool.trickleCount,
    uSwell: pool.swell,
  };
}

function Layer({ active, input }: LayerProps) {
  useEffect(() => {
    if (!active) return;
    const onInput = (kind: "down" | "up" | "move" | "drop", x: number, y: number) => {
      if (kind === "drop") audio.drop(x, y);
      else if (kind === "up") setWind(false);
    };
    input.listeners.add(onInput);
    return () => {
      input.listeners.delete(onInput);
      setWind(false);
    };
  }, [active, input]);
  return null;
}

const scene: SceneDef = {
  index: 6,
  id: "suikinkutsu",
  title: "水琴窟",
  frag,
  uniforms,
  accent: "--ma-mizu",
  Layer,
};

export default scene;
