/**
 * Ambient sound. Silent until `enable()` is called from a user gesture (browser autoplay policy:
 * the AudioContext starts suspended, and Tone.start() must run inside a click handler).
 * The implementation is loaded lazily so Tone.js never ships in the first paint.
 */
export interface MaAudio {
  readonly enabled: boolean;
  /** Call from a click handler. Resolves true when the context is running. */
  enable(): Promise<boolean>;
  disable(): void;
  /** A water drop at normalized x, y (y up). Pitch rises with y. */
  drop(x: number, y: number): void;
  /** A gust through the chimes, strength 0..1. */
  gust(strength: number): void;
  /** Continuous wind level 0..1, drives the bed and chime strike rate. */
  setWind(level: number): void;
  /** Lower everything (reduced motion, hidden tab). */
  duck(on: boolean): void;
  /** The shishi-odoshi knock. */
  knock(): void;
  /** Warm the lazy import on the first gesture so enable() stays inside the click's activation. */
  preload(): void;
}

let impl: MaAudio | null = null;
let loading: Promise<MaAudio> | null = null;
let enabled = false;

function load(): Promise<MaAudio> {
  loading ??= import("./engine").then(
    (mod) => {
      impl = mod.createAudio();
      return impl;
    },
    (err: unknown) => {
      loading = null;
      throw err;
    },
  );
  return loading;
}

export const audio: MaAudio = {
  get enabled() {
    return enabled;
  },
  async enable() {
    const a = await load();
    enabled = await a.enable();
    return enabled;
  },
  disable() {
    enabled = false;
    impl?.disable();
  },
  drop(x, y) {
    if (enabled) impl?.drop(x, y);
  },
  gust(s) {
    if (enabled) impl?.gust(s);
  },
  setWind(l) {
    if (enabled) impl?.setWind(l);
  },
  duck(on) {
    impl?.duck(on);
  },
  knock() {
    if (enabled) impl?.knock();
  },
  preload() {
    load().catch(() => {});
  },
};
