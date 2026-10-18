import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ReviewQueue from "../ReviewQueue";
import { INITIAL_BATCHES } from "../mockBatches";
import type { Batch } from "../types";

const batch = INITIAL_BATCHES.find((b) => b.status === "ready") as Batch;

function renderQueue() {
  const onDecide = vi.fn();
  render(<ReviewQueue batch={batch} batches={[batch]} decisions={{}} onDecide={onDecide} />);
  return onDecide;
}

afterEach(cleanup);

describe("ReviewQueue shortcuts", () => {
  it("records a verdict for a plain key press", () => {
    const onDecide = renderQueue();
    fireEvent.keyDown(window, { key: "y" });
    expect(onDecide).toHaveBeenCalledTimes(1);
    expect(onDecide.mock.calls[0]?.[1]).toMatchObject({ verdict: "struck" });
  });

  it("ignores a held key's auto-repeat", () => {
    const onDecide = renderQueue();
    fireEvent.keyDown(window, { key: "y" });
    for (let i = 0; i < 10; i++) fireEvent.keyDown(window, { key: "y", repeat: true });
    expect(onDecide).toHaveBeenCalledTimes(1);
  });

  it("ignores keys pressed with a modifier", () => {
    const onDecide = renderQueue();
    fireEvent.keyDown(window, { key: "n", ctrlKey: true });
    fireEvent.keyDown(window, { key: "n", metaKey: true });
    fireEvent.keyDown(window, { key: "e", altKey: true });
    expect(onDecide).not.toHaveBeenCalled();
  });
});
