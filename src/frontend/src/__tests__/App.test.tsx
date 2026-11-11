import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MetricsTable } from "../App";
import type { BenchmarkSet, ModelMetrics } from "../types";

const SETS: BenchmarkSet[] = [
  { id: "G2", name: "US Senate bills", description: "", pages: 51, struck: 2059 },
  { id: "G5", name: "Handwriting", description: "", pages: 143, struck: 828 },
];

function row(system: string, set: string, unmarked: number, f1: number): ModelMetrics {
  return {
    system,
    provider: "",
    kind: "frontier",
    setting: "R2 on C2",
    arm: `${system}:R2:C2`,
    set,
    unmarked,
    leakage: 0,
    over_marked: 0,
    over_absent: 0,
    f1,
    usd_per_1000_list: 1,
    s_per_page: 1,
  };
}

afterEach(cleanup);

describe("MetricsTable", () => {
  it("shows one row per system and set, grouped by set", () => {
    const models = [row("A", "G2", 0.1, 0.9), row("A", "G5", 0.3, 0.7), row("B", "G2", 0.2, 0.8)];
    render(<MetricsTable models={models} sets={SETS} />);

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell")[0]?.textContent)).toEqual([
      "US Senate bills",
      "US Senate bills",
      "Handwriting",
    ]);
  });

  it("marks the best value within each set, not across sets", () => {
    const models = [row("A", "G2", 0.1, 0.9), row("B", "G2", 0.2, 0.8), row("A", "G5", 0.5, 0.6)];
    render(<MetricsTable models={models} sets={SETS} />);

    const best = screen.getAllByText("10.0%").filter((c) => c.classList.contains("best"));
    expect(best).toHaveLength(1);
    const handwritingMisses = screen.getByText("50.0%", { selector: "td.best" });
    expect(handwritingMisses).toBeInTheDocument();
  });
});
