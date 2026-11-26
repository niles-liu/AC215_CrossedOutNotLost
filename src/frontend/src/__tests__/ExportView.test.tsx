import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ExportView from "../ExportView";
import type { ExportRow } from "../types";
import { BATCH, json } from "./fixtures";

const ROWS: ExportRow[] = [
  {
    file: "page1.png",
    page: 1,
    text: "north",
    chars: "north",
    final: "struck",
    value: "north",
    decidedBy: "vl",
    at: "2026-11-25T00:00:00Z",
  },
];

const fetchMock = vi.fn();
const revokeObjectURL = vi.fn();

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  fetchMock.mockReset();
  revokeObjectURL.mockReset();
  fetchMock.mockResolvedValue(json(ROWS));
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:test/1");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(revokeObjectURL);
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("ExportView", () => {
  it("previews the server's export rows", async () => {
    render(<ExportView batch={BATCH} batches={[BATCH]} />);
    expect(await screen.findByText("north")).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      `/api/batches/${BATCH.id}/export?format=json`,
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("downloads a format from the API and revokes its blob URL later", async () => {
    render(<ExportView batch={BATCH} batches={[BATCH]} />);
    await screen.findByText("north");
    fireEvent.click(screen.getByText("Clean text"));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        `/api/batches/${BATCH.id}/export?format=text`,
        expect.objectContaining({ method: "GET" }),
      ),
    );
    await waitFor(() => expect(URL.createObjectURL).toHaveBeenCalled());
    expect(revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(40_000);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test/1");
  });
});
