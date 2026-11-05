import { cancelFrame, frame, motion, useTransform } from "motion/react";
import { useEffect, useRef } from "react";
import WebGLFluidEnhanced from "webgl-fluid-enhanced";
import { audio } from "../audio";
import { hexToRgb } from "../gl/quad";
import { pause } from "../motion/tokens";
import "./scene1.css";
import frag from "./scene1.frag?raw";
import type { LayerProps, SceneDef } from "./types";

const FORCE = 900;
const DROP_LIFE = 6;
const MAX_DROPS = 3;
const VELOCITY_DISSIPATION = 0.05;
const DENSITY_DISSIPATION = 0.15;

interface Fluid {
  sim: WebGLFluidEnhanced;
  canvas: HTMLCanvasElement;
  running: boolean;
  lastInk: number;
}

function small(): boolean {
  return /Mobi|Android/i.test(navigator.userAgent) || window.innerWidth < 720;
}

function toHex(rgb: [number, number, number]): string {
  return `#${rgb
    .map((c) =>
      Math.round(c * 255)
        .toString(16)
        .padStart(2, "0"),
    )
    .join("")}`;
}

// The library's alpha is max(r, g, b), so dark dye would be transparent. On light paper we
// splat the inverse of sumi and let the canvas's CSS invert turn it back into ink.
function inkConfig(): { colorPalette: string[]; inverted: boolean } {
  const style = getComputedStyle(document.documentElement);
  const sumi = hexToRgb(style.getPropertyValue("--ma-sumi").trim() || "#27221f");
  const night = hexToRgb(style.getPropertyValue("--ma-night").trim() || "#000000")[0] > 0.5;
  const dye: [number, number, number] = night ? sumi : [1 - sumi[0], 1 - sumi[1], 1 - sumi[2]];
  return { colorPalette: [toHex(dye)], inverted: !night };
}

function setRunning(f: Fluid, on: boolean) {
  if (on === f.running) return;
  if (on) f.sim.start();
  else f.sim.stop();
  f.running = on;
}

function splat(f: Fluid, x: number, y: number, fx: number, fy: number, r: number, b: number) {
  f.sim.setConfig({ splatRadius: r, brightness: b });
  f.sim.splatAtLocation(x * f.canvas.width, (1 - y) * f.canvas.clientHeight, fx, fy);
  if (b > 0) f.lastInk = performance.now();
}

function seed(f: Fluid) {
  if (performance.now() - f.lastInk < 8000) return;
  splat(f, 0.42, 0.56, 0, 0, 0.22, 0.28);
  splat(f, 0.45, 0.54, 6, -4, 0.08, 0.2);
}

function Layer({ q, index, active, input, reduced }: LayerProps) {
  const host = useRef<HTMLDivElement>(null);
  const fluid = useRef<Fluid | null>(null);
  const y = useTransform(q, [index - 1, index, index + 1], ["24%", "0%", "-24%"]);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let sim: WebGLFluidEnhanced;
    try {
      sim = new WebGLFluidEnhanced(el);
    } catch (e) {
      console.error("suminagashi fluid unavailable", e);
      return;
    }
    const canvas = el.querySelector("canvas");
    if (!canvas) return;
    canvas.setAttribute("aria-hidden", "true");
    const lite = small();
    sim.setConfig({
      simResolution: lite ? 64 : 96,
      dyeResolution: lite ? 256 : 512,
      densityDissipation: DENSITY_DISSIPATION,
      velocityDissipation: VELOCITY_DISSIPATION,
      pressure: 0.8,
      pressureIterations: 16,
      curl: 4,
      splatRadius: 0.12,
      splatForce: FORCE,
      shading: false,
      colorful: false,
      hover: false,
      transparent: true,
      bloom: false,
      sunrays: false,
      brightness: 0.2,
      ...inkConfig(),
    });
    const f: Fluid = { sim, canvas, running: false, lastInk: 0 };
    fluid.current = f;

    const retheme = () => sim.setConfig(inkConfig());
    const scheme = window.matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", retheme);
    const observer = new MutationObserver(retheme);
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });

    return () => {
      scheme.removeEventListener("change", retheme);
      observer.disconnect();
      setRunning(f, false);
      const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
      gl?.getExtension("WEBGL_lose_context")?.loseContext();
      canvas.remove();
      fluid.current = null;
    };
  }, []);

  useEffect(() => {
    const f = fluid.current;
    if (!f || !active) return;

    if (reduced) {
      let raf = 0;
      const freeze = () => {
        cancelAnimationFrame(raf);
        raf = requestAnimationFrame(() => {
          raf = requestAnimationFrame(() => setRunning(f, false));
        });
      };
      setRunning(f, true);
      f.sim.setConfig({ densityDissipation: DENSITY_DISSIPATION });
      seed(f);
      freeze();
      const onInput = (kind: string, x: number, y: number) => {
        if (kind !== "drop" || document.hidden) return;
        setRunning(f, true);
        splat(f, x, y, 0, 0, 0.16, 0.9);
        audio.drop(x, y);
        freeze();
      };
      input.listeners.add(onInput);
      return () => {
        input.listeners.delete(onInput);
        cancelAnimationFrame(raf);
        setRunning(f, false);
      };
    }

    const drops: { x: number; y: number; t: number }[] = [];
    let lastX = input.x;
    let lastY = input.y;
    let wasInside = input.inside;
    let lastQ = q.get();
    let scrollV = 0;
    let seeded = false;

    const onInput = (kind: string, x: number, y: number) => {
      if (kind !== "drop") return;
      drops.push({ x, y, t: performance.now() / 1000 });
      if (drops.length > MAX_DROPS) drops.shift();
      setRunning(f, !document.hidden);
      if (f.running) splat(f, x, y, 0, 0, 0.09, 1.0);
      audio.drop(x, y);
    };
    input.listeners.add(onInput);

    const tick = (data: { timestamp: number; delta: number }) => {
      const now = performance.now();
      const dt = Math.min(0.05, Math.max(0.001, (data.delta || 16.7) / 1000));
      const qv = q.get();
      scrollV += ((qv - lastQ) / dt - scrollV) * Math.min(1, dt * 6);
      lastQ = qv;
      const scrolling = Math.min(1, Math.abs(scrollV) / 0.6);
      const t = now / 1000;
      while (drops.length && t - (drops[0]?.t ?? 0) > DROP_LIFE) drops.shift();

      const idle = now - input.lastActive > pause.idleStill * 1000;
      setRunning(f, !document.hidden && (!idle || drops.length > 0 || scrolling > 0.02));
      const dx = input.x - lastX;
      const dy = input.y - lastY;
      lastX = input.x;
      lastY = input.y;
      const entered = input.inside && !wasInside;
      wasInside = input.inside;
      if (!f.running) return;

      if (!seeded) {
        seed(f);
        seeded = true;
      }

      const leaving = Math.max(0, qv - index);
      f.sim.setConfig({
        velocityDissipation: VELOCITY_DISSIPATION * (1 - 0.85 * scrolling),
        densityDissipation: DENSITY_DISSIPATION + leaving * 4,
      });

      if (scrolling > 0.02) {
        const push = -Math.sign(scrollV) * scrolling * 14;
        for (const sx of [0.1, 0.3, 0.5, 0.7, 0.9]) splat(f, sx, 0.5, 0, push, 1.2, 0);
      }

      const aspect = f.canvas.clientWidth / Math.max(1, f.canvas.clientHeight);
      if (entered) {
        splat(f, input.x, input.y, 0, 0, 0.1, 0.12);
      } else if (input.inside && (dx !== 0 || dy !== 0)) {
        const dist = Math.hypot(dx * aspect, dy);
        const speed = dist / dt;
        if (input.down) {
          const radius = Math.min(0.4, Math.max(0.018, 0.045 / Math.max(speed, 0.12)));
          const density = Math.min(0.3, 0.07 + 0.08 * speed);
          const gain = FORCE * 1.6;
          const reach = Math.sqrt(radius / 100) * 1.2;
          const steps = Math.min(8, Math.max(1, Math.ceil(dist / reach)));
          for (let i = 1; i <= steps; i++) {
            const k = i / steps;
            splat(
              f,
              input.x - dx * (1 - k),
              input.y - dy * (1 - k),
              (dx * gain) / steps,
              (dy * gain) / steps,
              radius,
              density / Math.sqrt(steps),
            );
          }
        } else {
          splat(f, input.x, input.y, dx * FORCE * 0.6, dy * FORCE * 0.6, 0.1, 0.02);
        }
      }

      for (const d of drops) {
        const age = Math.max(0, t - d.t) / DROP_LIFE;
        const fade = (1 - age) * (1 - age);
        splat(f, d.x, d.y, 0, 0, 0.03 + 0.45 * age ** 0.7, 0.025 * fade);
        const ring = 0.015 + 0.09 * age;
        for (let i = 0; i < 6; i++) {
          const a = (i / 6) * Math.PI * 2 + age * 0.6;
          const cx = Math.cos(a);
          const cy = Math.sin(a);
          splat(
            f,
            d.x + (cx * ring) / aspect,
            d.y + cy * ring,
            cx * 3 * fade,
            cy * 3 * fade,
            0.04,
            0,
          );
        }
      }
    };
    frame.update(tick, true);

    return () => {
      cancelFrame(tick);
      input.listeners.delete(onInput);
      setRunning(f, false);
    };
  }, [active, reduced, input, q, index]);

  return (
    <motion.div className="ma-s1-water" style={{ y }} aria-hidden="true">
      <div ref={host} className="ma-s1-fluid" />
    </motion.div>
  );
}

const scene: SceneDef = {
  index: 1,
  id: "suminagashi",
  title: "墨流し",
  frag,
  accent: "--ma-mizu",
  Layer,
  external: true,
};

export default scene;
