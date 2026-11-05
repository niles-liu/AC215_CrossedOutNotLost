import type { MotionValue } from "motion/react";
import type { ComponentType } from "react";
import type { Uniforms } from "../gl/quad";
import type { InputState } from "../input";

export interface SceneFrame {
  time: number;
  dt: number;
  scene: number;
  local: number;
  progress: number;
  role: 0 | 1;
  vitality: number;
  reduced: boolean;
  input: InputState;
  width: number;
  height: number;
}

export interface LayerProps {
  /** Continuous scene float q (0..7), smoothed; this scene is fully present at q === index. */
  q: MotionValue<number>;
  /** This scene's index. */
  index: number;
  /** True while this scene is the nearest one (|q - index| < 0.5), so it may take pointer events. */
  active: boolean;
  input: InputState;
  reduced: boolean;
}

export interface SceneDef {
  index: number;
  id: string;
  /** Japanese title, used as the section's accessible name. */
  title: string;
  /** Fragment shader body (no #version, no prelude; main() plus helpers). Omit for paper only. */
  frag?: string;
  /** Resolution scale for this scene's render target (1 = full). */
  scale?: number;
  /** Extra per-frame uniforms. */
  uniforms?: (f: SceneFrame) => Uniforms;
  /** CSS color for uAccent. */
  accent: string;
  /** Fixed DOM layer rendered above the canvas. */
  Layer?: ComponentType<LayerProps>;
  /** True when the scene draws its own canvas behind the engine's (scene 1, the fluid). */
  external?: boolean;
}
