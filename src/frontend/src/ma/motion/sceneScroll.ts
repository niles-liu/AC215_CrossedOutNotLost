import { scroll as tokens } from "./tokens";

export function sceneUnitPx(viewportHeight: number): number {
  return viewportHeight * tokens.sceneUnit;
}

export function trackHeightPx(viewportHeight: number): number {
  return sceneUnitPx(viewportHeight) * (tokens.scenes - 1) + viewportHeight;
}

export function progressFromScroll(scrollY: number, viewportHeight: number): number {
  const p = scrollY / sceneUnitPx(viewportHeight);
  return Math.min(tokens.scenes - 1, Math.max(0, p));
}

export function settle(current: number, target: number, factor: number, dtFrames: number): number {
  const k = 1 - (1 - factor) ** dtFrames;
  const next = current + (target - current) * k;
  return Math.abs(target - next) < 0.0005 ? target : next;
}

export function nearestScene(p: number): number {
  return Math.round(p);
}

export function split(q: number): { scene: number; fraction: number; next: number } {
  const scene = Math.floor(q);
  const fraction = q - scene;
  return { scene, fraction, next: Math.min(tokens.scenes - 1, scene + 1) };
}
