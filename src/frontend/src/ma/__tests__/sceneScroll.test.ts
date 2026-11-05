import { describe, expect, it } from "vitest";
import {
  nearestScene,
  progressFromScroll,
  sceneUnitPx,
  settle,
  split,
  trackHeightPx,
} from "../motion/sceneScroll";
import { scroll } from "../motion/tokens";

describe("scene scroll", () => {
  it("maps the full track exactly onto the last scene", () => {
    const vh = 900;
    const max = trackHeightPx(vh) - vh;
    expect(progressFromScroll(max, vh)).toBeCloseTo(scroll.scenes - 1, 6);
    expect(progressFromScroll(0, vh)).toBe(0);
  });

  it("clamps outside the track", () => {
    expect(progressFromScroll(-100, 800)).toBe(0);
    expect(progressFromScroll(1e9, 800)).toBe(scroll.scenes - 1);
  });

  it("one scene unit is 1.24 viewports", () => {
    expect(sceneUnitPx(1000)).toBe(1240);
    expect(progressFromScroll(1240, 1000)).toBe(1);
  });

  it("settles toward the target without overshooting and snaps when close", () => {
    let q = 0;
    let prev = q;
    for (let i = 0; i < 200; i++) {
      q = settle(q, 3, scroll.settleFactor, 1);
      expect(q).toBeGreaterThanOrEqual(prev);
      expect(q).toBeLessThanOrEqual(3);
      prev = q;
    }
    expect(q).toBe(3);
  });

  it("settle is frame-rate independent", () => {
    const a = settle(settle(0, 1, 0.12, 1), 1, 0.12, 1);
    const b = settle(0, 1, 0.12, 2);
    expect(a).toBeCloseTo(b, 6);
  });

  it("splits q into scene and fraction", () => {
    expect(split(2.25)).toEqual({ scene: 2, fraction: 0.25, next: 3 });
    expect(split(7)).toEqual({ scene: 7, fraction: 0, next: 7 });
    expect(nearestScene(2.49)).toBe(2);
    expect(nearestScene(2.5)).toBe(3);
  });
});
