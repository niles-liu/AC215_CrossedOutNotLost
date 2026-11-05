import "./scene4.css";
import {
  type PanInfo,
  animate,
  motion,
  useMotionValue,
  useMotionValueEvent,
  useSpring,
} from "motion/react";
import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { audio } from "../audio";
import { inertia, spring } from "../motion/tokens";
import frag from "./scene4.frag?raw";
import type { LayerProps, SceneDef } from "./types";

const OPEN_FRACTION = 0.7;
const KNOCK_AT = 0.6;
const REARM_BELOW = 0.3;
const FLICKER_GAP_MS = 1200;

const shared = {
  x: 0,
  open: 0,
  left: 0.62,
  top: 0.2,
  w: 0.15,
  h: 0.6,
  vw: 1,
  vh: 1,
  flickerAt: Number.NEGATIVE_INFINITY,
};

const panelRect = new Float32Array(4);
const lamp = new Float32Array(3);

const { stiffness, damping, mass } = spring.hand;
const { power, timeConstant, bounceStiffness, bounceDamping } = inertia.release;

function Layer({ active, input, reduced }: LayerProps) {
  const ref = useRef<HTMLDivElement>(null);
  const travelRef = useRef(0);
  const knocked = useRef(false);
  const [travel, setTravel] = useState(0);
  const [openPct, setOpenPct] = useState(0);
  const raw = useMotionValue(0);
  const smooth = useSpring(raw, { stiffness, damping, mass });
  const x = reduced ? raw : smooth;

  const sync = (v: number) => {
    shared.x = v;
    const t = travelRef.current;
    const open = t > 0 ? Math.min(1, Math.max(0, -v / t)) : 0;
    shared.open = open;
    if (open > KNOCK_AT && !knocked.current) {
      knocked.current = true;
      audio.knock();
    } else if (open < REARM_BELOW) {
      knocked.current = false;
    }
    const pct = Math.round(open * 10) * 10;
    setOpenPct((prev) => (prev === pct ? prev : pct));
  };
  useMotionValueEvent(smooth, "change", (v) => {
    if (!reduced) sync(v);
  });
  useMotionValueEvent(raw, "change", (v) => {
    if (reduced) sync(v);
  });

  useEffect(() => {
    const el = ref.current;
    const stage = el?.parentElement;
    if (!el || !stage) return;
    const measure = () => {
      const w = el.offsetWidth;
      const t = w * OPEN_FRACTION;
      shared.left = el.offsetLeft;
      shared.top = el.offsetTop;
      shared.w = w;
      shared.h = el.offsetHeight;
      shared.vw = stage.clientWidth || window.innerWidth;
      shared.vh = stage.clientHeight || window.innerHeight;
      const prev = travelRef.current;
      if (prev > 0 && t > 0 && t !== prev) {
        const scaled = (raw.get() / prev) * t;
        raw.jump(scaled);
        smooth.jump(scaled);
      }
      travelRef.current = t;
      setTravel(t);
      shared.x = x.get();
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    ro.observe(stage);
    return () => ro.disconnect();
  }, [raw, smooth, x]);

  useEffect(() => {
    if (!active) return;
    const onInput = (kind: "down" | "up" | "move" | "drop") => {
      if (kind !== "drop" || reduced) return;
      const now = performance.now();
      if (now - shared.flickerAt < FLICKER_GAP_MS) return;
      shared.flickerAt = now;
    };
    input.listeners.add(onInput);
    return () => {
      input.listeners.delete(onInput);
    };
  }, [active, input, reduced]);

  const snap = (v: number) => (v < -travel / 2 ? -travel : 0);

  const moveTo = (target: number) => {
    const t = Math.min(0, Math.max(-travel, target));
    if (reduced) raw.jump(t);
    else animate(raw, t, spring.settle);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowLeft") moveTo(raw.get() - travel * 0.1);
    else if (e.key === "ArrowRight") moveTo(raw.get() + travel * 0.1);
    else if (e.key === "Enter") moveTo(shared.open >= 0.5 ? 0 : -travel);
    else return;
    e.preventDefault();
  };

  const onDragEnd = (_: unknown, info: PanInfo) => {
    if (reduced) raw.jump(snap(raw.get() + info.velocity.x * 0.2));
  };

  return (
    <div className="ma-s4-stage">
      <div className="ma-s4-rail" aria-hidden="true" />
      <motion.div
        ref={ref}
        className="ma-s4-panel ma-draggable ma-focusable"
        role="slider"
        tabIndex={active ? 0 : -1}
        aria-label="shōji screen: drag sideways or use the arrow keys to slide it open"
        aria-orientation="horizontal"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={openPct}
        aria-valuetext={openPct === 0 ? "closed" : openPct === 100 ? "open" : `${openPct}% open`}
        style={{ x }}
        drag="x"
        _dragX={raw}
        dragConstraints={{ left: -travel, right: 0 }}
        dragElastic={0.05}
        dragDirectionLock
        dragMomentum={!reduced}
        dragTransition={{ power, timeConstant, bounceStiffness, bounceDamping, modifyTarget: snap }}
        onDragEnd={onDragEnd}
        onKeyDown={onKeyDown}
      >
        <div className="ma-s4-paper ma-translucent" />
        <div className="ma-s4-kumiko" />
      </motion.div>
    </div>
  );
}

const scene: SceneDef = {
  index: 4,
  id: "shoji",
  title: "障子",
  frag,
  accent: "--ma-kuchiba",
  Layer,
  uniforms: () => {
    const { x, left, top, w, h, vw, vh } = shared;
    panelRect[0] = (left + x) / vw;
    panelRect[1] = 1 - (top + h) / vh;
    panelRect[2] = (left + x + w) / vw;
    panelRect[3] = 1 - top / vh;
    lamp[0] = (left + w / 2) / vw;
    lamp[1] = 1 - (top + h * 0.72) / vh;
    lamp[2] = (w * 0.2) / vh;
    return {
      uOpen: shared.open,
      uPanel: panelRect,
      uLamp: lamp,
      uFlicker: Math.min(1e4, (performance.now() - shared.flickerAt) / 1000),
    };
  },
};

export default scene;
