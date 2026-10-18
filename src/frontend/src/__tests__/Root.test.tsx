import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Root from "../Root";

vi.mock("../App", () => ({
  default: () => <div data-testid="benchmark-page">Benchmark</div>,
}));

vi.mock("../DetectPage", () => ({
  default: () => <div data-testid="detect-page">Detect</div>,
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

  it("renders the detect page when hash is #/detect", () => {
    window.location.hash = "#/detect";
    render(<Root />);

    expect(screen.getByTestId("detect-page")).toBeInTheDocument();
  });
});
