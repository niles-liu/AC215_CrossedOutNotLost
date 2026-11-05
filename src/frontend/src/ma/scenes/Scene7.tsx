import "./scene7.css";
import { motion, useMotionValueEvent } from "motion/react";
import { useEffect, useState } from "react";
import { audio } from "../audio";
import { pause, spring } from "../motion/tokens";
import frag from "./scene7.frag?raw";
import type { LayerProps, SceneDef, SceneFrame } from "./types";

const SET_START = pause.idleStill;
const SET_SPAN = 60;
const RISE = 1.3;
const SHOW_AT = 0.1;
const HIDE_AT = 0.5;

const moon = { set: 0, last: 0 };

function smoothstep(a: number, b: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

// frame.dt is scaled by vitality and stops when the page is idle, which is exactly when the
// moon must keep setting, so this one smoothing runs on wall-clock time.
function uniforms(f: SceneFrame) {
  const now = performance.now();
  const idle = (now - f.input.lastActive) / 1000;
  const target = smoothstep(SET_START, SET_START + SET_SPAN, idle);
  const dt = (now - moon.last) / 1000;
  moon.last = now;
  if (dt > 0.5) moon.set = target;
  else moon.set += (target - moon.set) * (1 - Math.exp(-dt / RISE));
  return { uSet: moon.set, uClock: now / 1000 };
}

function Layer({ q, index, active, input }: LayerProps) {
  const [shown, setShown] = useState(() => q.get() > index - SHOW_AT);

  useMotionValueEvent(q, "change", (v) => {
    if (v > index - SHOW_AT) setShown(true);
    else if (v < index - HIDE_AT) setShown(false);
  });

  useEffect(() => {
    if (!active) return;
    const onInput = (kind: "down" | "up" | "move" | "drop", x: number, y: number) => {
      if (kind === "drop") audio.drop(x, y);
    };
    input.listeners.add(onInput);
    return () => {
      input.listeners.delete(onInput);
    };
  }, [active, input]);

  return (
    <div className="ma-s7-layer" aria-hidden="true">
      <motion.div
        className="ma-seal"
        initial={false}
        animate={{ opacity: shown ? 0.9 : 0, scale: shown ? 1 : 0.6 }}
        transition={spring.breath}
      />
      <motion.p
        className="ma-vertical ma-s7-signature"
        lang="ja"
        initial={false}
        animate={{ opacity: shown ? 0.4 : 0 }}
        transition={spring.breath}
      >
        間
      </motion.p>
    </div>
  );
}

const scene: SceneDef = {
  index: 7,
  id: "tsuki",
  title: "月",
  frag,
  scale: 0.75,
  uniforms,
  accent: "--ma-fuji",
  Layer,
};

export default scene;
