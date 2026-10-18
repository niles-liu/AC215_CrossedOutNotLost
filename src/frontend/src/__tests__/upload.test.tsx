import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Root from "../Root";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("upload", () => {
  it("keeps a failed upload on the dashboard with the server's reason", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: () => Promise.resolve({ detail: "Upload storage is unavailable" }),
      }),
    );
    window.location.hash = "#/batches";
    const { container } = render(<Root />);

    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["scan"], "logbook-p1.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [file] } });

    expect(
      await screen.findByText("Upload failed: 503 — Upload storage is unavailable"),
    ).toBeInTheDocument();
    expect(screen.getByText("logbook-p1.png")).toBeInTheDocument();
    expect(screen.getByText("failed")).toBeInTheDocument();
  });
});
