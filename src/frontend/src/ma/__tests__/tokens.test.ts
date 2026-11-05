import { describe, expect, it } from "vitest";
import { dampingRatio, inertia, spring, tween } from "../motion/tokens";

describe("motion tokens", () => {
  it("physical springs never overshoot (damping ratio >= 1)", () => {
    for (const [name, s] of Object.entries(spring)) {
      if ("stiffness" in s) {
        expect(dampingRatio(s), name).toBeGreaterThanOrEqual(1);
      }
    }
  });

  it("duration springs have no bounce", () => {
    for (const [name, s] of Object.entries(spring)) {
      if ("bounce" in s) expect(s.bounce, name).toBeLessThanOrEqual(0);
    }
  });

  it("nothing visible is shorter than 300 ms except hover", () => {
    for (const [name, t] of Object.entries(tween)) {
      if (name === "hover") expect(t.duration).toBeLessThanOrEqual(0.3);
      else expect(t.duration, name).toBeGreaterThanOrEqual(0.3);
    }
    for (const [name, s] of Object.entries(spring)) {
      if ("visualDuration" in s) expect(s.visualDuration, name).toBeGreaterThanOrEqual(0.3);
    }
  });

  it("release inertia is overdamped at its bounce boundary", () => {
    const r = inertia.release;
    const ratio = dampingRatio({ stiffness: r.bounceStiffness, damping: r.bounceDamping, mass: 1 });
    expect(ratio).toBeGreaterThanOrEqual(1);
  });
});
