import "./fonts/fonts.css";
import "./ma.css";
import {
  MotionConfig,
  cancelFrame,
  frame,
  motion,
  useMotionValue,
  useMotionValueEvent,
  useTransform,
} from "motion/react";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Engine } from "./Engine";
import { audio } from "./audio";
import { attachInput, createInput } from "./input";
import { osReducedMotion, setStill, useReduced, useStill } from "./motion/reduced";
import { nearestScene, progressFromScroll, sceneUnitPx, settle } from "./motion/sceneScroll";
import { pause, scroll as tokens } from "./motion/tokens";
import { useLenis } from "./motion/useLenis";
import { scenes } from "./scenes";
import type { LayerProps, SceneDef } from "./scenes/types";

function Layer({
  scene,
  q,
  active,
  input,
  reduced,
}: { scene: SceneDef; active: boolean } & Omit<LayerProps, "index">) {
  const i = scene.index;
  const opacity = useTransform(q, [i - 1, i - 0.35, i, i + 0.35, i + 1], [0, 0, 1, 0, 0]);
  const Inner = scene.Layer;
  return (
    <motion.section
      className="ma-layer"
      data-scene={scene.id}
      data-active={active ? "true" : "false"}
      aria-label={scene.title}
      lang="ja"
      style={{ opacity, pointerEvents: active ? "auto" : "none" }}
    >
      {Inner ? <Inner q={q} index={i} active={active} input={input} reduced={reduced} /> : null}
    </motion.section>
  );
}

export default function MaPage() {
  const lenis = useLenis();
  const input = useMemo(createInput, []);
  const q = useMotionValue(0);
  const vitality = useMotionValue(1);
  const reduced = useReduced();
  const still = useStill();
  const [active, setActive] = useState(0);
  const [sound, setSound] = useState(false);
  const gravitating = useRef(false);

  useLayoutEffect(() => {
    document.documentElement.dataset.page = "ma";
    return () => {
      delete document.documentElement.dataset.page;
    };
  }, []);

  useEffect(() => attachInput(input, () => performance.now()), [input]);

  useEffect(() => {
    const warm = () => audio.preload();
    window.addEventListener("pointerdown", warm, { once: true, passive: true });
    window.addEventListener("keydown", warm, { once: true });
    return () => {
      window.removeEventListener("pointerdown", warm);
      window.removeEventListener("keydown", warm);
    };
  }, []);

  useMotionValueEvent(q, "change", (v) => {
    const n = nearestScene(v);
    if (n !== active) setActive(n);
  });

  useEffect(() => {
    const update = (data: { timestamp: number; delta: number }) => {
      const vh = document.documentElement.clientHeight || window.innerHeight;
      const p = progressFromScroll(window.scrollY, vh);
      const dtFrames = Math.min(4, Math.max(0.25, (data.delta || 16.7) / 16.7));
      const current = q.get();
      const next = settle(current, p, tokens.settleFactor, dtFrames);
      if (next !== current) q.set(next);

      const target = nearestScene(p);
      const off = Math.abs(p - target);
      const restingFor = performance.now() - input.lastActive;
      if (off < 0.002) gravitating.current = false;
      else if (!gravitating.current && restingFor > 600 && !input.down && lenis.current) {
        gravitating.current = true;
        lenis.current.scrollTo(target * sceneUnitPx(vh), {
          duration: 1.2,
          easing: (t: number) => 1 - (1 - t) ** 5,
          lock: false,
        });
      }
    };
    frame.update(update, true);
    return () => cancelFrame(update);
  }, [q, input, lenis]);

  useEffect(() => {
    audio.duck(reduced);
  }, [reduced]);

  useEffect(() => {
    const onVisibility = () => audio.duck(document.hidden || reduced);
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [reduced]);

  useEffect(() => {
    try {
      if (localStorage.getItem("ma:sound") === "1") setSound(false);
    } catch {}
  }, []);

  async function toggleSound() {
    if (sound) {
      audio.disable();
      setSound(false);
      try {
        localStorage.removeItem("ma:sound");
      } catch {}
      return;
    }
    const ok = await audio.enable();
    setSound(ok);
    try {
      if (ok) localStorage.setItem("ma:sound", "1");
    } catch {}
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="ma-root" data-reduced={reduced ? "true" : "false"}>
        <Engine q={q} input={input} scenes={scenes} vitality={vitality} />
        <div className="ma-layers">
          {scenes.map((s) => (
            <Layer
              key={s.id}
              scene={s}
              q={q}
              active={s.index === active}
              input={input}
              reduced={reduced}
            />
          ))}
        </div>
        <div className="ma-track" aria-hidden="true" />
        <div className="ma-controls">
          <button
            type="button"
            className="ma-control"
            aria-pressed={sound}
            aria-label={sound ? "sound on" : "sound off"}
            title={sound ? "sound on" : "sound off"}
            onClick={toggleSound}
          >
            <span lang="ja">音</span>
          </button>
          <button
            type="button"
            className="ma-control"
            aria-pressed={still}
            aria-label={still ? "motion stilled" : "motion on"}
            title={
              osReducedMotion() ? "motion reduced by your system" : still ? "stilled" : "still"
            }
            disabled={osReducedMotion()}
            onClick={() => setStill(!still)}
          >
            <span lang="ja">静</span>
          </button>
        </div>
        <span className="ma-timing-hint" hidden>
          {pause.beat}
        </span>
      </div>
    </MotionConfig>
  );
}
