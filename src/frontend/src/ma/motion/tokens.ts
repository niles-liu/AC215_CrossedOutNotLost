import type { Transition } from "motion/react";

export const spring = {
  settle: { type: "spring", visualDuration: 0.6, bounce: 0 },
  breath: { type: "spring", visualDuration: 1.2, bounce: -0.2 },
  drift: { type: "spring", visualDuration: 2.4, bounce: -0.4 },
  hand: { type: "spring", stiffness: 60, damping: 20, mass: 1 },
  water: { type: "spring", stiffness: 30, damping: 14, mass: 1.2 },
} as const satisfies Record<string, Transition>;

export const tween = {
  enter: { duration: 1.0, ease: [0.22, 1, 0.36, 1] },
  exit: { duration: 0.8, ease: [0.64, 0, 0.78, 0] },
  hover: { duration: 0.24, ease: "easeOut" },
} as const satisfies Record<string, Transition>;

export const inertia = {
  release: {
    type: "inertia",
    power: 0.6,
    timeConstant: 500,
    bounceStiffness: 80,
    bounceDamping: 30,
  },
} as const satisfies Record<string, Transition>;

export const pause = { beat: 0.24, rest: 0.8, idleStill: 8 } as const;

export const scroll = {
  lerp: 0.07,
  wheelMultiplier: 0.8,
  settleFactor: 0.12,
  gravitate: 0.03,
  sceneUnit: 1.24,
  scenes: 8,
} as const;

export function dampingRatio(s: { stiffness: number; damping: number; mass: number }): number {
  return s.damping / (2 * Math.sqrt(s.stiffness * s.mass));
}
