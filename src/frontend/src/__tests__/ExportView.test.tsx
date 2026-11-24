import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ExportView from "../ExportView";
import { INITIAL_BATCHES, batchData } from "../mockBatches";
import type { Decision } from "../mockTypes";
import type { Batch } from "../types";

const batch = INITIAL_BATCHES.find((b) => b.status === "ready") as Batch;
const blobs: Blob[] = [];
const createObjectURL = vi.fn((obj: Blob | MediaSource) => {
  blobs.push(obj as Blob);
  return `blob:test/${blobs.length}`;
});
const revokeObjectURL = vi.fn();

beforeEach(() => {
  vi.useFakeTimers();
  blobs.length = 0;
  createObjectURL.mockClear();
  revokeObjectURL.mockClear();
  vi.spyOn(URL, "createObjectURL").mockImplementation(createObjectURL);
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(revokeObjectURL);
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

function renderExport(decisions: Record<string, Decision> = {}) {
  render(<ExportView batch={batch} batches={[batch]} decisions={decisions} />);
}

describe("ExportView downloads", () => {
  it("quotes a value holding a carriage return, so it stays one CSV cell", async () => {
    const item = batchData(batch).items[0];
    if (!item) throw new Error("the mock batch has no flagged items");
    renderExport({
      [item.id]: { verdict: "edited", value: "21\r22", reviewer: "VL", at: "2026-10-18T00:00Z" },
    });

    fireEvent.click(screen.getByText("Clean CSV"));

    const csv = await blobs[0]?.text();
    expect(csv).toContain(`${item.page},${item.field},"21\r22"\n`);
  });

  it("keeps the blob URL alive after the click, revoking it later", () => {
    renderExport();

    fireEvent.click(screen.getByText("Provenance JSON"));

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).not.toHaveBeenCalled();
    vi.runAllTimers();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test/1");
  });
});
