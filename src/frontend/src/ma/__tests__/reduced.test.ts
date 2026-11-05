import { afterEach, describe, expect, it } from "vitest";
import { isReduced, isStill, setStill } from "../motion/reduced";

describe("reduced motion store", () => {
  afterEach(() => setStill(false));

  it("the in-page toggle reduces motion on its own", () => {
    expect(isReduced()).toBe(false);
    setStill(true);
    expect(isStill()).toBe(true);
    expect(isReduced()).toBe(true);
    setStill(false);
    expect(isReduced()).toBe(false);
  });
});
