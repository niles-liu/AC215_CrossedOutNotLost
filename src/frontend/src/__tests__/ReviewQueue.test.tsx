import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ReviewQueue from "../ReviewQueue";
import type { ReviewItem } from "../types";
import { BATCH, item, json } from "./fixtures";

const fetchMock = vi.fn();

function serve(items: ReviewItem[]) {
  fetchMock.mockImplementation((url: string, init?: RequestInit) => {
    if (url.endsWith("/items")) return Promise.resolve(json(items));
    if (url.includes("/pages/")) return Promise.resolve(json({}));
    if (init?.method === "PUT") {
      const body = JSON.parse(init.body as string);
      return Promise.resolve(json({ ...body, at: "2026-11-25T00:00:00Z" }));
    }
    if (init?.method === "DELETE") return Promise.resolve({ ok: true, status: 204 });
    return Promise.resolve(json({ detail: "unexpected" }, 500));
  });
}

async function renderQueue(items: ReviewItem[], reviewer = "vl") {
  serve(items);
  render(
    <ReviewQueue batch={BATCH} batches={[BATCH]} reviewer={reviewer} onReviewerChange={vi.fn()} />,
  );
  await screen.findByText(/flagged words reviewed/);
}

const puts = () => fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT");

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal(
    "URL",
    Object.assign(URL, { createObjectURL: () => "data:image/png;base64,", revokeObjectURL() {} }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ReviewQueue", () => {
  it("saves a verdict to the API for a plain key press", async () => {
    await renderQueue([item()]);
    fireEvent.keyDown(window, { key: "y" });
    await waitFor(() => expect(puts()).toHaveLength(1));
    const [url, init] = puts()[0] ?? [];
    expect(url).toBe(`/api/batches/${BATCH.id}/decisions/p1-w1`);
    expect(JSON.parse(init.body)).toEqual({
      verdict: "struck",
      value: "Thermometer",
      reviewer: "vl",
    });
    expect(await screen.findByText(/Confirmed struck by vl/)).toBeInTheDocument();
  });

  it("ignores a held key's auto-repeat and keys with a modifier", async () => {
    await renderQueue([item()]);
    fireEvent.keyDown(window, { key: "n", ctrlKey: true });
    fireEvent.keyDown(window, { key: "y", repeat: true });
    fireEvent.keyDown(window, { key: "y", metaKey: true });
    await new Promise((r) => setTimeout(r, 0));
    expect(puts()).toHaveLength(0);
  });

  it("will not decide without a valid reviewer", async () => {
    await renderQueue([item()], "");
    fireEvent.keyDown(window, { key: "y" });
    await new Promise((r) => setTimeout(r, 0));
    expect(puts()).toHaveLength(0);
    expect(screen.getByText(/Enter your initials/)).toBeInTheDocument();
  });

  it("undoes the reviewer's own decision with a DELETE", async () => {
    const decided = item({
      decisions: [{ verdict: "struck", value: "Thermometer", reviewer: "vl", at: "x" }],
    });
    await renderQueue([decided]);
    fireEvent.click(screen.getByText("undo"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        `/api/batches/${BATCH.id}/decisions/p1-w1?reviewer=vl`,
        expect.objectContaining({ method: "DELETE" }),
      ),
    );
    await waitFor(() => expect(screen.queryByText("undo")).not.toBeInTheDocument());
  });

  it("saves a handwritten page's transcription as the decision's value", async () => {
    await renderQueue([item({ text: "", chars: "", bbox_frac: [0, 0, 1, 1], confidence: null })]);
    fireEvent.click(screen.getByText("Transcribe"));
    fireEvent.change(screen.getByLabelText("Transcription"), {
      target: { value: "Rain 14 in." },
    });
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(JSON.parse(puts()[0]?.[1].body)).toMatchObject({
      verdict: "not_struck",
      value: "Rain 14 in.",
    });
  });

  it("zooms the page with the buttons, the keys and the wheel", async () => {
    await renderQueue([item()]);
    await screen.findByAltText("Page 1");
    const level = () => screen.getByTestId("zoom-level").textContent;
    expect(level()).toBe("100%");
    expect(screen.getByLabelText("Zoom out")).toBeDisabled();
    fireEvent.click(screen.getByLabelText("Zoom in"));
    expect(level()).toBe("150%");
    fireEvent.keyDown(window, { key: "+" });
    expect(level()).toBe("225%");
    fireEvent.keyDown(window, { key: "-" });
    expect(level()).toBe("150%");
    fireEvent.click(screen.getByText("Fit"));
    expect(level()).toBe("100%");
    const viewport = screen.getByAltText("Page 1").closest(".page-viewport") as HTMLElement;
    fireEvent.wheel(viewport, { deltaY: -500 });
    expect(Number.parseInt(level() ?? "0")).toBeGreaterThan(100);
    for (let i = 0; i < 40; i++) fireEvent.wheel(viewport, { deltaY: -500 });
    expect(level()).toBe("1000%");
  });

  it("still selects a box on a plain click", async () => {
    await renderQueue([item(), item({ id: "p1-w2", text: "north" })]);
    await screen.findByAltText("Page 1");
    expect(screen.getByText("Item 1 of 2")).toBeInTheDocument();
    fireEvent.click(screen.getByTitle("“north”: unsure"));
    expect(screen.getByText("Item 2 of 2")).toBeInTheDocument();
  });

  it("shows the server's reason when items fail to load", async () => {
    fetchMock.mockResolvedValue(json({ detail: "Batch is still processing" }, 409));
    render(
      <ReviewQueue batch={BATCH} batches={[BATCH]} reviewer="vl" onReviewerChange={vi.fn()} />,
    );
    expect(
      await screen.findByText(/Loading items failed: 409 — Batch is still processing/),
    ).toBeInTheDocument();
  });
});
