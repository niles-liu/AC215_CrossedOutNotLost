import "./scene3.css";
import { type MotionValue, animate, motion, useMotionValue, useTransform } from "motion/react";
import { useCallback, useEffect, useRef } from "react";
import { audio } from "../audio";
import { spring } from "../motion/tokens";
import frag from "./scene3.frag?raw";
import type { LayerProps, SceneDef, SceneFrame } from "./types";

// Matsuo Bashō, 1686. Public domain.
const LINES = ["古池や", "蛙飛びこむ", "水の音"] as const;
const STAGGER = 0.02;
const REST = 0.86;
const LAG = 0.4;

const mist = {
  hand: new Float32Array([0.5, 0.5]),
  drift: new Float32Array(2),
};

interface Slot {
  el: HTMLSpanElement | null;
  focus: MotionValue<number>;
}

function Char({
  ch,
  k,
  q,
  index,
  reduced,
  slots,
}: {
  ch: string;
  k: number;
  q: MotionValue<number>;
  index: number;
  reduced: boolean;
  slots: { current: Slot[] };
}) {
  const s = k * STAGGER;
  const focus = useMotionValue(0);
  const still = useMotionValue(reduced ? 1 : 0);
  const presence = useTransform(
    q,
    [index - 0.5 + s, index - 0.2 + s, index + s, index + 0.3 + s],
    [0, 1, 1, 0],
  );
  const drift = useTransform(q, [index - 0.5 + s, index - 0.2 + s], [-8, 0]);
  const opacity = useTransform(
    [presence, focus, still],
    ([p = 0, f = 0, r = 0]: number[]) => Math.max(p, r) * (REST + (1 - REST) * f),
  );
  const scale = useTransform(focus, [0, 1], [1, 1.04]);

  useEffect(() => {
    still.set(reduced ? 1 : 0);
  }, [reduced, still]);

  const ref = useCallback(
    (el: HTMLSpanElement | null) => {
      slots.current[k] = { el, focus };
    },
    [slots, k, focus],
  );

  return (
    <motion.span
      ref={ref}
      className="ma-s3-char"
      style={{ opacity, scale, y: reduced ? 0 : drift }}
    >
      {ch}
    </motion.span>
  );
}

function sharpen(f: MotionValue<number>, reduced: boolean): () => void {
  if (reduced) {
    f.set(1);
    const t = window.setTimeout(() => f.set(0), 1200);
    return () => {
      window.clearTimeout(t);
      f.set(0);
    };
  }
  let back: { stop: () => void } | null = null;
  const up = animate(f, 1, {
    ...spring.breath,
    onComplete: () => {
      back = animate(f, 0, spring.breath);
    },
  });
  return () => {
    up.stop();
    back?.stop();
  };
}

function nearest(slots: Slot[], px: number, py: number): Slot | null {
  let best: Slot | null = null;
  let bestD = Number.POSITIVE_INFINITY;
  for (const slot of slots) {
    if (!slot?.el) continue;
    const r = slot.el.getBoundingClientRect();
    const d = Math.hypot(r.left + r.width / 2 - px, r.top + r.height / 2 - py);
    if (d < bestD) {
      bestD = d;
      best = slot;
    }
  }
  return best;
}

function Layer({ q, index, active, input, reduced }: LayerProps) {
  const slots = useRef<Slot[]>([]);

  useEffect(() => {
    if (!active) return;
    const stops: (() => void)[] = [];
    const onInput = (kind: "down" | "up" | "move" | "drop", x: number, y: number) => {
      if (kind !== "drop") return;
      audio.drop(x, y);
      const slot = nearest(slots.current, x * window.innerWidth, (1 - y) * window.innerHeight);
      if (slot) stops.push(sharpen(slot.focus, reduced));
    };
    input.listeners.add(onInput);
    return () => {
      input.listeners.delete(onInput);
      for (const stop of stops) stop();
    };
  }, [active, input, reduced]);

  let k = 0;
  return (
    <div className="ma-layer-inner ma-lean-right">
      <div className="ma-s3-poem">
        {LINES.map((line) => (
          <p key={line} lang="ja" className="ma-vertical ma-s3-line">
            {[...line].map((ch) => {
              const i = k++;
              return (
                <Char key={i} ch={ch} k={i} q={q} index={index} reduced={reduced} slots={slots} />
              );
            })}
          </p>
        ))}
      </div>
      <p className="ma-caption ma-s3-credit">
        <span lang="ja">松尾芭蕉</span>
        <span lang="ja-Latn" className="ma-caption-latin">
          Matsuo Bashō
        </span>
      </p>
    </div>
  );
}

function uniforms(f: SceneFrame) {
  const a = 1 - Math.exp(-f.dt / LAG);
  const { input } = f;
  const hand = mist.hand;
  const drift = mist.drift;
  hand[0] = (hand[0] ?? 0.5) + (input.x - (hand[0] ?? 0.5)) * a;
  hand[1] = (hand[1] ?? 0.5) + (input.y - (hand[1] ?? 0.5)) * a;
  drift[0] = (drift[0] ?? 0) + (input.vx - (drift[0] ?? 0)) * a;
  drift[1] = (drift[1] ?? 0) + (input.vy - (drift[1] ?? 0)) * a;
  return { uHand: hand, uDrift: drift, uClock: performance.now() / 1000 };
}

const scene: SceneDef = {
  index: 3,
  id: "tategaki",
  title: "縦書き",
  frag,
  scale: 0.5,
  uniforms,
  accent: "--ma-rikyu-nezumi",
  Layer,
};

export default scene;
