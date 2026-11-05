import { describe, expect, it } from "vitest";
import { DROP_LENGTH, addDrop, clearPath, createInput } from "../input";

describe("input state", () => {
  it("keeps the last eight drops in a ring and counts every drop", () => {
    const input = createInput();
    for (let i = 0; i < DROP_LENGTH + 3; i++) addDrop(input, i / 20, 0.5, i);
    expect(input.dropCount).toBe(DROP_LENGTH);
    expect(input.dropTotal).toBe(DROP_LENGTH + 3);
    expect(input.dropHead).toBe(3);
    expect(input.drops[0]).toBeCloseTo(8 / 20);
  });

  it("notifies listeners of drops", () => {
    const input = createInput();
    const seen: string[] = [];
    input.listeners.add((kind) => seen.push(kind));
    addDrop(input, 0.1, 0.2, 1);
    expect(seen).toEqual(["drop"]);
    clearPath(input);
    expect(input.pathCount).toBe(0);
  });
});
