import type { MotionValue } from "motion/react";
import { cancelFrame, frame } from "motion/react";
import { useEffect, useRef } from "react";
import {
  type Program,
  type Quad,
  type Target,
  type Uniforms,
  createQuad,
  hexToRgb,
} from "./gl/quad";
import composite from "./gl/shaders/composite.frag?raw";
import { DROP_LENGTH, type InputState } from "./input";
import { isReduced } from "./motion/reduced";
import { split } from "./motion/sceneScroll";
import { pause } from "./motion/tokens";
import paperFrag from "./scenes/paper.frag?raw";
import type { SceneDef, SceneFrame } from "./scenes/types";

const MAX_DPR = 1.5;

interface SceneSlot {
  program: Program;
  a: Target;
  b: Target;
  flip: boolean;
}

interface Props {
  q: MotionValue<number>;
  input: InputState;
  scenes: readonly SceneDef[];
  /** Written each frame: 1 live, 0 still. */
  vitality: MotionValue<number>;
}

function readColor(name: string, fallback: string): [number, number, number] {
  const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return hexToRgb(v || fallback);
}

export function Engine({ q, input, scenes, vitality }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let quad: Quad | null = null;
    try {
      quad = createQuad(canvas);
    } catch (e) {
      console.error("ma: renderer failed, falling back to paper", e);
      quad = null;
    }
    if (!quad) {
      if (!canvas.dataset.fallback) console.error("ma: WebGL2 context unavailable");
      canvas.dataset.fallback = "paper";
      return;
    }
    const gl = quad;
    const compositeProgram = gl.createProgram(composite);
    const paperProgram = gl.createProgram(paperFrag);
    const slots = new Map<number, SceneSlot>();
    const programCache = new Map<number, Program>();

    const colors = {
      paper: readColor("--ma-paper", "#F3EEE4"),
      paperDeep: readColor("--ma-paper-deep", "#E9E2D4"),
      ink: readColor("--ma-sumi", "#27221F"),
      night: 0,
    };
    const accents = new Map<number, [number, number, number]>();
    const refreshColors = () => {
      colors.paper = readColor("--ma-paper", "#F3EEE4");
      colors.paperDeep = readColor("--ma-paper-deep", "#E9E2D4");
      colors.ink = readColor("--ma-sumi", "#27221F");
      colors.night = readColor("--ma-night", "#000000")[0] > 0.5 ? 1 : 0;
      accents.clear();
    };
    refreshColors();
    const scheme = window.matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", refreshColors);

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      gl.resize(
        canvas.clientWidth || window.innerWidth,
        canvas.clientHeight || window.innerHeight,
        dpr,
      );
    };
    resize();
    window.addEventListener("resize", resize);

    const programFor = (s: SceneDef): Program => {
      const cached = programCache.get(s.index);
      if (cached) return cached;
      let p: Program;
      try {
        p = s.frag ? gl.createProgram(s.frag) : paperProgram;
      } catch (e) {
        console.error(`scene ${s.id} shader failed, using paper`, e);
        p = paperProgram;
      }
      programCache.set(s.index, p);
      return p;
    };

    const slotFor = (s: SceneDef): SceneSlot => {
      let slot = slots.get(s.index);
      if (!slot) {
        const scale = s.scale ?? 1;
        slot = {
          program: programFor(s),
          a: gl.createTarget(scale),
          b: gl.createTarget(scale),
          flip: false,
        };
        slots.set(s.index, slot);
      }
      return slot;
    };

    const releaseFar = (center: number) => {
      for (const [index, slot] of slots) {
        if (Math.abs(index - center) > 1.5) {
          gl.gl.deleteFramebuffer(slot.a.fb);
          gl.gl.deleteTexture(slot.a.tex);
          gl.gl.deleteFramebuffer(slot.b.fb);
          gl.gl.deleteTexture(slot.b.tex);
          slots.delete(index);
        }
      }
    };

    const base: Uniforms = {
      uRes: new Float32Array(2),
      uTime: 0,
      uDt: 0,
      uScene: 0,
      uLocal: 0,
      uProgress: 0,
      uRole: 0,
      uPointer: new Float32Array(2),
      uPointerVel: new Float32Array(2),
      uDown: 0,
      uInside: 0,
      uVitality: 1,
      uReduced: 0,
      uPaper: new Float32Array(3),
      uPaperDeep: new Float32Array(3),
      uInk: new Float32Array(3),
      uAccent: new Float32Array(3),
      uNight: 0,
      uPath: input.path,
      uPathCount: 0,
      uPathHead: 0,
      uDrops: new Float32Array(DROP_LENGTH * 3),
      uDropCount: 0,
    };

    let time = 0;
    let last = performance.now();
    let life = 1;
    let dropsSeen = 0;

    // Drops are stamped in wall-clock seconds; shaders age them in uTime, which slows when
    // the page is still, so each new drop is re-stamped with the shader clock when first seen.
    const syncDrops = () => {
      const drops = base.uDrops as Float32Array;
      while (dropsSeen < input.dropTotal) {
        const behind = input.dropTotal - dropsSeen;
        if (behind <= DROP_LENGTH) {
          const slot = (((input.dropHead - behind) % DROP_LENGTH) + DROP_LENGTH) % DROP_LENGTH;
          drops[slot * 3] = input.drops[slot * 3] ?? 0;
          drops[slot * 3 + 1] = input.drops[slot * 3 + 1] ?? 0;
          drops[slot * 3 + 2] = time;
        }
        dropsSeen++;
      }
    };

    const frameInfo: SceneFrame = {
      time: 0,
      dt: 0,
      scene: 0,
      local: 0,
      progress: 0,
      role: 0,
      vitality: 1,
      reduced: false,
      input,
      width: 1,
      height: 1,
    };

    const renderScene = (s: SceneDef, local: number, progress: number, role: 0 | 1): Target => {
      const slot = slotFor(s);
      const prev = slot.flip ? slot.b : slot.a;
      const next = slot.flip ? slot.a : slot.b;
      slot.flip = !slot.flip;
      base.uLocal = local;
      base.uProgress = progress;
      base.uRole = role;
      const accent = accents.get(s.index) ?? readColor(s.accent, "#27221F");
      accents.set(s.index, accent);
      (base.uAccent as Float32Array).set(accent);
      frameInfo.local = local;
      frameInfo.progress = progress;
      frameInfo.role = role;
      const extra = s.uniforms ? s.uniforms(frameInfo) : null;
      gl.draw(
        slot.program,
        extra ? { ...base, ...extra, uPrev: prev.tex } : { ...base, uPrev: prev.tex },
        next,
      );
      return next;
    };

    const loop = (data: { timestamp: number; delta: number }) => {
      if (document.hidden) return;
      const now = data.timestamp || performance.now();
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
      last = now;
      const reduced = isReduced();
      const idle = now - input.lastActive > pause.idleStill * 1000;
      const target = reduced || idle ? 0 : 1;
      life += (target - life) * Math.min(1, dt / (target ? 0.6 : 2.0));
      vitality.set(life);
      time += dt * life;

      const qv = q.get();
      const { scene, fraction, next } = split(qv);
      releaseFar(qv);

      (base.uRes as Float32Array)[0] = gl.width;
      (base.uRes as Float32Array)[1] = gl.height;
      base.uTime = time;
      base.uDt = dt * life;
      base.uScene = qv;
      (base.uPointer as Float32Array)[0] = input.x;
      (base.uPointer as Float32Array)[1] = input.y;
      (base.uPointerVel as Float32Array)[0] = input.vx;
      (base.uPointerVel as Float32Array)[1] = input.vy;
      base.uDown = input.down ? 1 : 0;
      base.uInside = input.inside ? 1 : 0;
      base.uVitality = life;
      base.uReduced = reduced ? 1 : 0;
      (base.uPaper as Float32Array).set(colors.paper);
      (base.uPaperDeep as Float32Array).set(colors.paperDeep);
      (base.uInk as Float32Array).set(colors.ink);
      base.uNight = colors.night;
      base.uPathCount = input.pathCount;
      base.uPathHead = input.pathHead;
      syncDrops();
      base.uDropCount = input.dropCount;

      frameInfo.time = time;
      frameInfo.dt = dt * life;
      frameInfo.scene = scene;
      frameInfo.vitality = life;
      frameInfo.reduced = reduced;
      frameInfo.width = gl.width;
      frameInfo.height = gl.height;

      const current = scenes[scene];
      if (!current) return;
      const a = renderScene(current, qv - scene, fraction, 0);
      let b = a;
      if (fraction > 0.0005 && next !== scene) {
        const incoming = scenes[next];
        if (incoming) b = renderScene(incoming, qv - next, fraction, 1);
      }
      gl.draw(compositeProgram, { uA: a.tex, uB: b.tex, uFold: fraction }, null);
    };

    frame.render(loop, true);
    return () => {
      cancelFrame(loop);
      window.removeEventListener("resize", resize);
      scheme.removeEventListener("change", refreshColors);
      gl.dispose();
    };
  }, [q, input, scenes, vitality]);

  return <canvas ref={canvasRef} className="ma-canvas" />;
}
