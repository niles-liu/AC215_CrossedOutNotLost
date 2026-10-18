import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Root from "../Root";

vi.mock("../App", () => ({
  default: () => <div data-testid="benchmark-page">Benchmark</div>,
}));

vi.mock("../BatchDashboard", () => ({
  default: () => <div data-testid="batches-page">Batches</div>,
}));

vi.mock("../ReviewQueue", () => ({
  default: () => <div data-testid="review-page">Review</div>,
}));

vi.mock("../ExportView", () => ({
  default: () => <div data-testid="export-page">Export</div>,
}));

afterEach(() => {
  cleanup();
  window.location.hash = "";
});

describe("Root", () => {
  it("renders the benchmark page by default", () => {
    window.location.hash = "";
    render(<Root />);

    expect(screen.getByTestId("benchmark-page")).toBeInTheDocument();
  });

  it("renders the batches page when hash is #/batches", () => {
    window.location.hash = "#/batches";
    render(<Root />);

    expect(screen.getByTestId("batches-page")).toBeInTheDocument();
  });
});
