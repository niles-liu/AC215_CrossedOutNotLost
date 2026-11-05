import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
let still = false;
const query =
  typeof window !== "undefined" && "matchMedia" in window
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : null;

function emit() {
  for (const l of listeners) l();
}

query?.addEventListener?.("change", emit);

export function osReducedMotion(): boolean {
  return query?.matches ?? false;
}

export function isReduced(): boolean {
  return still || osReducedMotion();
}

export function isStill(): boolean {
  return still;
}

export function setStill(value: boolean) {
  if (still === value) return;
  still = value;
  emit();
}

function subscribe(l: () => void) {
  listeners.add(l);
  return () => {
    listeners.delete(l);
  };
}

export function useReduced(): boolean {
  return useSyncExternalStore(subscribe, isReduced, () => false);
}

export function useStill(): boolean {
  return useSyncExternalStore(subscribe, isStill, () => false);
}
