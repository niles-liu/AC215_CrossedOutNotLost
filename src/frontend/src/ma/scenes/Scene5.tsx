import { useEffect } from "react";
import { audio } from "../audio";
import type { InputState } from "../input";
import frag from "./scene5.frag?raw";
import type { LayerProps, SceneDef, SceneFrame } from "./types";

const WIND_TAU = 1.5;
const WIND_MAX = 0.6;
const DROP_LIFE = 2.4;

const state = {
  windX: 0,
  windY: 0,
  driftX: 0,
  driftY: 0,
  spin: 0,
  scrollVel: 0,
  prevLocal: 0,
  prevWall: -1e9,
  px: 0.5,
  py: 0.5,
  level: 0,
};

const out = {
  uDrift: new Float32Array(2),
  uSpin: 0,
  uPx: 0,
  uImp: new Float32Array(24),
  uImpCount: 0,
};

function smooth(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

function updateWind(input: InputState, aspect: number, wall: number, fresh: boolean) {
  const moved = !fresh && (input.x !== state.px || input.y !== state.py);
  state.px = input.x;
  state.py = input.y;
  const k = input.down ? 0.22 : input.inside ? 0.025 : 0;
  if (moved && k > 0) {
    state.windX += input.vx * aspect * k * wall;
    state.windY += input.vy * k * wall;
  }
  const decay = Math.exp(-wall / WIND_TAU);
  state.windX *= decay;
  state.windY *= decay;
  const m = Math.hypot(state.windX, state.windY);
  if (m > WIND_MAX) {
    state.windX *= WIND_MAX / m;
    state.windY *= WIND_MAX / m;
  }
}

function packDrops(input: InputState, aspect: number, nowS: number): number {
  let count = 0;
  for (let i = 0; i < input.dropCount; i++) {
    const x = input.drops[i * 3] ?? 0;
    const y = input.drops[i * 3 + 1] ?? 0;
    const age = nowS - (input.drops[i * 3 + 2] ?? 0);
    if (age < 0 || age > DROP_LIFE) continue;
    out.uImp[count * 3] = x * aspect;
    out.uImp[count * 3 + 1] = y;
    out.uImp[count * 3 + 2] = smooth(0, 0.4, age) * (1 - smooth(0.4, 2.2, age));
    count++;
  }
  return count;
}

function uniforms(f: SceneFrame) {
  const now = performance.now();
  const fresh = now - state.prevWall > 200;
  const wall = fresh ? 0 : Math.min(0.05, (now - state.prevWall) / 1000);
  state.prevWall = now;
  const aspect = f.width / Math.max(1, f.height);
  const { input } = f;

  const rawScroll = fresh || wall <= 0 ? 0 : (f.local - state.prevLocal) / wall;
  state.prevLocal = f.local;

  if (f.reduced) {
    state.windX = 0;
    state.windY = 0;
    state.scrollVel = 0;
    state.level = 0;
    out.uImpCount = 0;
  } else {
    updateWind(input, aspect, wall, fresh);
    state.scrollVel += (rawScroll - state.scrollVel) * Math.min(1, wall / 0.35);
    out.uImpCount = packDrops(input, aspect, now / 1000);
    state.level = Math.min(1, 0.1 + Math.hypot(state.windX, state.windY) / 0.35);
  }

  const t = f.time;
  const sv = Math.max(-3, Math.min(3, state.scrollVel));
  const tilt = Math.max(-0.7, Math.min(0.7, sv * 0.6));
  const fall = 0.065 * (1 + Math.min(2, Math.abs(sv)) * 0.25);
  const breezeX = 0.02 + 0.015 * Math.sin(t * 0.11) + 0.008 * Math.sin(t * 0.37 + 1.3);
  const breezeY = 0.006 * Math.sin(t * 0.23 + 0.4);
  state.driftX += (Math.sin(tilt) * fall + breezeX + state.windX) * f.dt;
  state.driftY += (-Math.cos(tilt) * fall + breezeY + state.windY) * f.dt;
  state.spin += (0.5 + Math.hypot(state.windX, state.windY) * 3) * f.dt;

  out.uDrift[0] = state.driftX;
  out.uDrift[1] = state.driftY;
  out.uSpin = state.spin;
  out.uPx = 1 / Math.max(1, window.innerHeight);
  return out;
}

function Layer({ active, input, reduced }: LayerProps) {
  useEffect(() => {
    if (!active || reduced) return;
    const timer = window.setInterval(() => audio.setWind(state.level), 100);
    let lastGust = 0;
    const onInput = (kind: "down" | "up" | "move" | "drop") => {
      if (kind !== "move" || !input.down) return;
      const speed = Math.hypot(input.vx, input.vy);
      const t = performance.now();
      if (speed > 1.6 && t - lastGust > 600) {
        lastGust = t;
        audio.gust(Math.min(1, (speed - 1) / 3));
      }
    };
    input.listeners.add(onInput);
    return () => {
      window.clearInterval(timer);
      input.listeners.delete(onInput);
      audio.setWind(0);
    };
  }, [active, reduced, input]);
  return null;
}

const scene: SceneDef = {
  index: 5,
  id: "sakura",
  title: "桜",
  frag,
  accent: "--ma-sakura",
  scale: 0.75,
  uniforms,
  Layer,
};

export default scene;
