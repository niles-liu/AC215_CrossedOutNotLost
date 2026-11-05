import { type MotionValue, animate, motion, useMotionValue } from "motion/react";
import { type KeyboardEvent, type PointerEvent, useEffect, useRef } from "react";
import { inertia, spring } from "../motion/tokens";
import "./scene2.css";
import frag from "./scene2.frag?raw";
import type { LayerProps, SceneDef, SceneFrame } from "./types";

const SUN_PERIOD = 300;
const SUN_BASE = Math.atan2(0.66, -0.75);

const STONES = 3;
const STROKES = 5;
const POINTS = 32;
const LAG = 0.12;
const GRID = 12;
const SPACING = 0.012;
const AGE_STRENGTH = [1, 0.85, 0.6];

const START: readonly (readonly [number, number])[] = [
  [0.3, 0.6],
  [0.62, 0.4],
  [0.48, 0.72],
];
const NAMES = ["the large stone", "the middle stone", "the small stone"];

interface Stroke {
  xs: number[];
  ys: number[];
  ts: number[];
  spacing: number;
  strength: number;
}

interface StoneRef {
  x: MotionValue<number>;
  y: MotionValue<number>;
  el: HTMLElement;
  held: boolean;
}

const shared = {
  w: 1,
  h: 1,
  grabbing: false,
  stones: [] as (StoneRef | undefined)[],
  strokes: [] as Stroke[],
  current: null as Stroke | null,
  pending: null as { x: number; y: number; t: number } | null,
  last: 0,
  primed: false,
  shadeHead: 0,
  rake: new Float32Array(STROKES * (POINTS / 2) * 4),
  info: new Float32Array(STROKES * 4),
  box: new Float32Array(STROKES * 4),
  smooth: new Float32Array(STONES * 4),
  now: new Float32Array(STONES * 3),
  shade: new Float32Array(4 * 3).fill(-100),
};

const clock = () => performance.now() / 1000;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const aspectDist = (ax: number, ay: number, bx: number, by: number) =>
  Math.hypot(((ax - bx) * shared.w) / shared.h, ay - by);

function push(s: Stroke, x: number, y: number, t: number) {
  s.xs.push(x);
  s.ys.push(y);
  s.ts.push(t);
  if (s.xs.length > POINTS) {
    const keep = (_: number, i: number) => i % 2 === 0;
    s.xs = s.xs.filter(keep);
    s.ys = s.ys.filter(keep);
    s.ts = s.ts.filter(keep);
    s.spacing *= 2;
  }
}

function onInput(kind: "down" | "up" | "move" | "drop", x: number, y: number, down: boolean) {
  const t = clock();
  if (kind === "drop") {
    if (shared.grabbing) return;
    const i = shared.shadeHead * 3;
    shared.shade.set([x, y, t], i);
    shared.shadeHead = (shared.shadeHead + 1) % 4;
    return;
  }
  if (kind === "down") {
    shared.current = null;
    shared.pending = shared.grabbing ? null : { x, y, t };
    return;
  }
  if (kind === "up") {
    const s = shared.current;
    if (s) {
      const lx = s.xs[s.xs.length - 1] ?? x;
      const ly = s.ys[s.ys.length - 1] ?? y;
      if (aspectDist(x, y, lx, ly) > 0.002) push(s, x, y, t);
    }
    shared.current = null;
    shared.pending = null;
    return;
  }
  if (!down || shared.grabbing) return;
  const s = shared.current;
  if (!s) {
    const p = shared.pending;
    if (!p || aspectDist(x, y, p.x, p.y) < SPACING) return;
    const stroke: Stroke = { xs: [], ys: [], ts: [], spacing: SPACING, strength: 1 };
    push(stroke, p.x, p.y, p.t);
    push(stroke, x, y, t);
    shared.strokes.push(stroke);
    if (shared.strokes.length > STROKES) shared.strokes.shift();
    shared.current = stroke;
    return;
  }
  const lx = s.xs[s.xs.length - 1] ?? x;
  const ly = s.ys[s.ys.length - 1] ?? y;
  if (aspectDist(x, y, lx, ly) >= s.spacing) push(s, x, y, t);
}

function writeStroke(slot: number, s: Stroke | undefined, t: number) {
  const base = slot * (POINTS / 2) * 4;
  shared.info[slot * 4] = 0;
  shared.info[slot * 4 + 1] = 0;
  if (!s) return;
  const cutoff = t - LAG;
  let n = 0;
  let lox = 1;
  let loy = 1;
  let hix = 0;
  let hiy = 0;
  const put = (x: number, y: number) => {
    shared.rake[base + n * 2] = x;
    shared.rake[base + n * 2 + 1] = y;
    lox = Math.min(lox, x);
    loy = Math.min(loy, y);
    hix = Math.max(hix, x);
    hiy = Math.max(hiy, y);
    n++;
  };
  for (let i = 0; i < s.xs.length; i++) {
    const x = s.xs[i] ?? 0;
    const y = s.ys[i] ?? 0;
    const ti = s.ts[i] ?? 0;
    if (ti <= cutoff) {
      put(x, y);
      continue;
    }
    const px = s.xs[i - 1];
    const py = s.ys[i - 1];
    const pt = s.ts[i - 1];
    if (i > 0 && px !== undefined && py !== undefined && pt !== undefined && ti > pt) {
      const k = clamp((cutoff - pt) / (ti - pt), 0, 1);
      put(px + (x - px) * k, py + (y - py) * k);
    }
    break;
  }
  shared.info[slot * 4] = n;
  shared.info[slot * 4 + 1] = s.strength;
  shared.box.set([lox, loy, hix, hiy], slot * 4);
}

function uniforms(f: SceneFrame) {
  const t = clock();
  const dt = shared.last ? Math.min(0.1, t - shared.last) : 0;
  shared.last = t;

  const strokes = shared.strokes;
  for (let i = 0; i < strokes.length; i++) {
    const s = strokes[i];
    if (!s) continue;
    const target = AGE_STRENGTH[strokes.length - 1 - i] ?? 0;
    s.strength = f.reduced ? target : s.strength + (target - s.strength) * Math.min(1, dt / 0.5);
  }
  while (strokes.length > 3 && (strokes[0]?.strength ?? 0) < 0.005) strokes.shift();
  for (let slot = 0; slot < STROKES; slot++) writeStroke(slot, strokes[slot], t);

  const { w, h } = shared;
  for (let i = 0; i < STONES; i++) {
    const st = shared.stones[i];
    if (!st) {
      shared.smooth[i * 4 + 2] = 0;
      shared.now[i * 3 + 2] = 0;
      continue;
    }
    const u = st.x.get() / w;
    const v = 1 - st.y.get() / h;
    const r = ((st.el.offsetWidth + st.el.offsetHeight) / 4) * (1.04 / h);
    shared.now.set([u, v, r], i * 3);
    const moving = st.held || Math.abs(st.x.getVelocity()) + Math.abs(st.y.getVelocity()) > 8;
    const j = i * 4;
    if (!shared.primed || f.reduced) {
      shared.smooth.set([u, v, r, moving && !f.reduced ? 0 : 1], j);
      continue;
    }
    const k = Math.min(1, dt / 0.4);
    const sx = shared.smooth[j] ?? u;
    const sy = shared.smooth[j + 1] ?? v;
    const settled = shared.smooth[j + 3] ?? 1;
    const rate = moving ? dt / 0.15 : dt / 0.45;
    shared.smooth.set(
      [
        sx + (u - sx) * k,
        sy + (v - sy) * k,
        r,
        settled + ((moving ? 0 : 1) - settled) * Math.min(1, rate),
      ],
      j,
    );
  }
  shared.primed = shared.stones.some(Boolean);

  return {
    uRake: shared.rake,
    uRakeInfo: shared.info,
    uRakeBox: shared.box,
    uStones: shared.smooth,
    uStoneNow: shared.now,
    uShade: shared.shade,
    uClock: t,
    uSun: SUN_BASE + ((Date.now() / 1000) % SUN_PERIOD) * ((2 * Math.PI) / SUN_PERIOD),
  };
}

function bounds(el: HTMLElement) {
  const hw = el.offsetWidth / 2;
  const hh = el.offsetHeight / 2;
  return { minX: hw, maxX: shared.w - hw, minY: hh, maxY: shared.h - hh };
}

function snap(v: number, size: number, lo: number, hi: number) {
  const step = size / GRID;
  return clamp(Math.round(v / step) * step, lo, hi);
}

function Stone({ i, active, reduced }: { i: number; active: boolean; reduced: boolean }) {
  const ref = useRef<HTMLButtonElement>(null);
  const start = START[i] ?? [0.5, 0.5];
  const x = useMotionValue(start[0] * window.innerWidth);
  const y = useMotionValue(start[1] * window.innerHeight);
  const grab = useRef<{ id: number; ox: number; oy: number } | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    shared.stones[i] = { x, y, el, held: false };
    return () => {
      shared.stones[i] = undefined;
    };
  }, [i, x, y]);

  const follow = (mv: MotionValue<number>, v: number) => {
    if (reduced) mv.set(v);
    else animate(mv, v, spring.hand);
  };

  const onPointerDown = (e: PointerEvent<HTMLButtonElement>) => {
    if (!active || (e.pointerType === "mouse" && e.button !== 0)) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    grab.current = { id: e.pointerId, ox: e.clientX - x.get(), oy: e.clientY - y.get() };
    shared.grabbing = true;
    const st = shared.stones[i];
    if (st) st.held = true;
  };

  const onPointerMove = (e: PointerEvent<HTMLButtonElement>) => {
    const g = grab.current;
    const el = ref.current;
    if (!g || !el || e.pointerId !== g.id) return;
    const b = bounds(el);
    follow(x, clamp(e.clientX - g.ox, b.minX, b.maxX));
    follow(y, clamp(e.clientY - g.oy, b.minY, b.maxY));
  };

  const release = () => {
    const el = ref.current;
    if (!grab.current || !el) return;
    grab.current = null;
    const b = bounds(el);
    const settle = (mv: MotionValue<number>, size: number, lo: number, hi: number) => {
      const to = (v: number) => snap(v, size, lo, hi);
      if (reduced) {
        mv.set(to(mv.get()));
        return;
      }
      animate(mv, mv.get(), {
        ...inertia.release,
        velocity: mv.getVelocity(),
        min: lo,
        max: hi,
        modifyTarget: to,
      });
    };
    settle(x, shared.w, b.minX, b.maxX);
    settle(y, shared.h, b.minY, b.maxY);
  };

  const onLostPointerCapture = () => {
    release();
    shared.grabbing = false;
    const st = shared.stones[i];
    if (st) st.held = false;
  };

  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    const el = ref.current;
    if (!el) return;
    const dir: Record<string, [number, number]> = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    };
    const d = dir[e.key];
    if (!d) return;
    e.preventDefault();
    const b = bounds(el);
    const step = (mv: MotionValue<number>, size: number, sign: number, lo: number, hi: number) => {
      if (sign === 0) return;
      const unit = size / GRID;
      const v = mv.get() / unit;
      const k = sign > 0 ? Math.floor(v + 0.001) + 1 : Math.ceil(v - 0.001) - 1;
      const to = clamp(k * unit, lo, hi);
      if (reduced) mv.set(to);
      else animate(mv, to, spring.settle);
    };
    step(x, shared.w, d[0], b.minX, b.maxX);
    step(y, shared.h, d[1], b.minY, b.maxY);
  };

  return (
    <motion.button
      ref={ref}
      type="button"
      className={`ma-s2-stone ma-s2-stone-${i} ma-draggable ma-focusable`}
      aria-label={`${NAMES[i] ?? "a stone"}, move with the arrow keys`}
      tabIndex={active ? 0 : -1}
      style={{ x, y, pointerEvents: active ? "auto" : "none" }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={release}
      onPointerCancel={release}
      onLostPointerCapture={onLostPointerCapture}
      onKeyDown={onKeyDown}
    />
  );
}

function Layer({ active, input, reduced }: LayerProps) {
  const field = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const measure = () => {
      const el = field.current;
      const w = el?.clientWidth || window.innerWidth;
      const h = el?.clientHeight || window.innerHeight;
      const sx = w / shared.w;
      const sy = h / shared.h;
      const first = shared.w === 1 && shared.h === 1;
      shared.w = w;
      shared.h = h;
      if (first) return;
      for (const st of shared.stones) {
        if (!st) continue;
        const b = bounds(st.el);
        st.x.set(clamp(st.x.get() * sx, b.minX, b.maxX));
        st.y.set(clamp(st.y.get() * sy, b.minY, b.maxY));
      }
    };
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, []);

  useEffect(() => {
    if (!active) return;
    const listener = (kind: "down" | "up" | "move" | "drop", x: number, y: number) =>
      onInput(kind, x, y, input.down);
    input.listeners.add(listener);
    return () => {
      input.listeners.delete(listener);
      shared.current = null;
      shared.pending = null;
      shared.grabbing = false;
    };
  }, [active, input]);

  return (
    <div ref={field} className="ma-s2-field">
      {START.map((_, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: the three stones are fixed
        <Stone key={i} i={i} active={active} reduced={reduced} />
      ))}
    </div>
  );
}

const scene: SceneDef = {
  index: 2,
  id: "karesansui",
  title: "枯山水",
  frag,
  accent: "--ma-byakuroku",
  scale: 1,
  uniforms,
  Layer,
};

export default scene;
