import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import DetectPage from "../DetectPage";

vi.mock("../api", () => ({
  detectFile: vi.fn(),
}));

describe("DetectPage", () => {
  it("renders the upload dropzone", () => {
    render(<DetectPage />);

    expect(screen.getByText("Drop a file here or click to browse")).toBeInTheDocument();
    expect(screen.getByText(/PDF, PNG, JPG or TIFF/)).toBeInTheDocument();
  });

  it("shows error for unsupported file type", () => {
    render(<DetectPage />);

    const input = document.querySelector("input[type='file']") as HTMLInputElement;
    const bad = new File(["x"], "malware.exe", { type: "application/octet-stream" });

    fireEvent.change(input, { target: { files: [bad] } });

    expect(screen.getByText(/Unsupported file type/)).toBeInTheDocument();
  });
});
