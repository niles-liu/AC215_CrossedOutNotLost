import { useState } from "react";
import { BatchPicker } from "./ReviewQueue";
import { DATA_VERSION, MODEL_VERSION, batchData } from "./mockBatches";
import type { Decision } from "./mockTypes";
import type { Batch } from "./types";

interface Row {
  page: number;
  field: string;
  final: string;
  struck: string | null;
  by: string;
  itemId?: string;
  p?: number;
  bbox_frac?: [number, number, number, number];
  decision?: Decision;
}

function buildRows(batch: Batch, decisions: Record<string, Decision>): Row[] {
  const { items, autos } = batchData(batch);
  const rows: Row[] = autos.map((a) => ({ ...a, final: a.value, struck: null, by: "auto" }));
  for (const it of items) {
    const d = decisions[it.id];
    rows.push({
      page: it.page,
      field: it.field,
      final: d ? d.value : it.replacement,
      struck: d?.verdict === "not_struck" ? null : it.struck,
      by: d ? `rev:${d.reviewer}` : "pending",
      itemId: it.id,
      p: it.p,
      bbox_frac: it.bbox_frac,
      decision: d,
    });
  }
  return rows.sort((a, b) => a.page - b.page);
}

// Safari can fail a download whose blob URL is revoked straight after the click; FileSaver.js
// waits 40 s for the same reason.
const REVOKE_AFTER_MS = 40_000;

function download(name: string, type: string, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), REVOKE_AFTER_MS);
}

const csvCell = (v: string | number) => {
  const s = String(v);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
};

interface Props {
  batch: Batch;
  batches: Batch[];
  decisions: Record<string, Decision>;
}

export default function ExportView({ batch, batches, decisions }: Props) {
  const [changesOnly, setChangesOnly] = useState(false);
  const rows = buildRows(batch, decisions);
  const pending = rows.filter((r) => r.by === "pending").length;
  const shown = changesOnly ? rows.filter((r) => r.itemId) : rows;

  function exportCsv() {
    const lines = [["page", "field", "value"], ...rows.map((r) => [r.page, r.field, r.final])].map(
      (l) => l.map(csvCell).join(","),
    );
    download(`${batch.id}-clean.csv`, "text/csv", `${lines.join("\n")}\n`);
  }

  function exportJson() {
    const out = {
      batch: batch.id,
      model: MODEL_VERSION,
      data: DATA_VERSION,
      exported_at: new Date().toISOString(),
      changes: rows
        .filter((r) => r.itemId)
        .map((r) => ({
          page: r.page,
          field: r.field,
          bbox_frac: r.bbox_frac,
          struck: r.struck,
          final: r.final,
          p: r.p,
          verdict: r.decision?.verdict ?? "pending",
          reviewer: r.decision?.reviewer ?? null,
          decided_at: r.decision?.at ?? null,
        })),
    };
    download(`${batch.id}-provenance.json`, "application/json", JSON.stringify(out, null, 2));
  }

  return (
    <>
      <div className="title-row">
        <h1>Export + provenance</h1>
        <BatchPicker batch={batch} batches={batches} view="export" />
      </div>
      <p className="subtitle">Every change traceable to page, box, reviewer and model version.</p>

      <div className="card">
        <div className="export-bar">
          <label className="muted-small">
            <input
              type="checkbox"
              checked={changesOnly}
              onChange={(e) => setChangesOnly(e.target.checked)}
            />{" "}
            Changes only
          </label>
          {pending > 0 && (
            <span className="warning-inline">
              {pending} flagged {pending === 1 ? "word is" : "words are"} still pending —{" "}
              <a href={`#/review/${batch.id}`}>review</a>
            </span>
          )}
        </div>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th className="num">Page</th>
                <th>Field</th>
                <th>Final</th>
                <th>Struck</th>
                <th>By</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={`${r.page}-${r.field}`}>
                  <td className="num">{r.page}</td>
                  <td>{r.field}</td>
                  <td>{r.final}</td>
                  <td>{r.struck && <del className="struck">{r.struck}</del>}</td>
                  <td className={r.by === "pending" ? "pending" : r.by === "auto" ? "muted" : ""}>
                    {r.by}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="footnote">
          model: {MODEL_VERSION} · data: {DATA_VERSION}
        </p>
        <div className="export-buttons">
          <button type="button" className="dark" onClick={exportCsv}>
            Clean CSV
          </button>
          <button type="button" className="dark" onClick={exportJson}>
            Provenance JSON
          </button>
        </div>
      </div>
    </>
  );
}
