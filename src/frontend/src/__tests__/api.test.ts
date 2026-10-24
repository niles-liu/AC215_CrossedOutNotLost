import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { detectFile, fetchMetrics, uploadFiles } from "../api";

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

describe("uploadFiles", () => {
  it("sends FormData POST and returns parsed JSON", async () => {
    const payload = { id: "abc123", name: "test.png", status: "processing" };
    mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve(payload) });

    const file = new File(["data"], "test.png", { type: "image/png" });
    const result = await uploadFiles([file]);

    expect(result).toEqual(payload);
    expect(mockFetch).toHaveBeenCalledWith("/api/upload", {
      method: "POST",
      body: expect.any(FormData),
    });
  });

  it("throws on non-OK response", async () => {
    mockFetch.mockResolvedValue({ ok: false, status: 422 });

    const file = new File(["data"], "bad.png", { type: "image/png" });
    await expect(uploadFiles([file])).rejects.toThrow("Upload failed: 422");
  });

  it("puts the server's reason in the error", async () => {
    mockFetch.mockResolvedValue({
      ok: false,
      status: 415,
      json: () => Promise.resolve({ detail: "Unsupported file type: notes.exe" }),
    });

    const file = new File(["data"], "notes.exe");
    await expect(uploadFiles([file])).rejects.toThrow(
      "Upload failed: 415 — Unsupported file type: notes.exe",
    );
  });
});

describe("detectFile", () => {
  it("sends a single file POST and returns parsed JSON", async () => {
    const payload = { filename: "page.png", page_count: 1, words: [] };
    mockFetch.mockResolvedValue({ ok: true, json: () => Promise.resolve(payload) });

    const file = new File(["data"], "page.png", { type: "image/png" });
    const result = await detectFile(file);

    expect(result).toEqual(payload);
    expect(mockFetch).toHaveBeenCalledWith("/api/detect", {
      method: "POST",
      body: expect.any(FormData),
    });
  });

  it("throws on non-OK response", async () => {
    mockFetch.mockResolvedValue({ ok: false, status: 500 });

    const file = new File(["data"], "page.png", { type: "image/png" });
    await expect(detectFile(file)).rejects.toThrow("Detection failed: 500");
  });
});
