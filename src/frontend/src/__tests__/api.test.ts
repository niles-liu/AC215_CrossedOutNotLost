import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { detectFile, fetchMetrics } from "../api";

const mockFetch = vi.fn();

beforeEach(() => {
  vi.stubGlobal("fetch", mockFetch);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("fetchMetrics", () => {
  it("returns parsed JSON on success", async () => {
    const payload = { benchmark: "v1", models: [] };
    mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve(payload) });

    const result = await fetchMetrics();
    expect(result).toEqual(payload);
    expect(mockFetch).toHaveBeenCalledWith("/api/metrics");
  });

  it("throws on non-OK response", async () => {
    mockFetch.mockResolvedValue({ ok: false, status: 500 });

    await expect(fetchMetrics()).rejects.toThrow("Failed to fetch metrics: 500");
  });
});

describe("detectFile", () => {
  it("sends FormData POST and returns parsed JSON", async () => {
    const payload = { filename: "test.png", words: [] };
    mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve(payload) });

    const file = new File(["data"], "test.png", { type: "image/png" });
    const result = await detectFile(file);

    expect(result).toEqual(payload);
    expect(mockFetch).toHaveBeenCalledWith("/api/detect", {
      method: "POST",
      body: expect.any(FormData),
    });
  });

  it("throws on non-OK response", async () => {
    mockFetch.mockResolvedValue({ ok: false, status: 422 });

    const file = new File(["data"], "bad.png", { type: "image/png" });
    await expect(detectFile(file)).rejects.toThrow("Detection failed: 422");
  });
});
