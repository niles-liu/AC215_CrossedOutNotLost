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
      vi.fn((url: string) =>
        Promise.resolve(
          url === "/api/upload"
            ? {
                ok: false,
                status: 503,
                json: () => Promise.resolve({ detail: "Upload storage is unavailable" }),
              }
            : { ok: true, status: 200, json: () => Promise.resolve([]) },
        ),
      ),
    );
    window.location.hash = "#/batches";
    const { container } = render(<Root />);
    await screen.findByText(/No batches yet/);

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
