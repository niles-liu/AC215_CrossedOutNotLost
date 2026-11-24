import { type DragEvent, useState } from "react";
import { PROJECT, batchData } from "./mockBatches";
import type { Decision } from "./mockTypes";
import type { Batch } from "./types";

const ACCEPTED = [".pdf", ".tif", ".tiff", ".jpg", ".jpeg", ".png"];

function accepted(files: FileList | null) {
  return Array.from(files ?? []).filter((f) =>
    ACCEPTED.some((ext) => f.name.toLowerCase().endsWith(ext)),
  );
}

export function remaining(batch: Batch, decisions: Record<string, Decision>) {
  return batchData(batch).items.filter((i) => !decisions[i.id]).length;
}

interface Props {
  batches: Batch[];
  decisions: Record<string, Decision>;
  onUpload: (files: File[]) => void;
}

export default function BatchDashboard({ batches, decisions, onUpload }: Props) {
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function take(files: FileList | null) {
    const ok = accepted(files);
    if (ok.length === 0) {
      setError(`No supported files. Upload ${ACCEPTED.join(", ")}`);
      return;
    }
    setError(null);
    onUpload(ok);
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    take(e.dataTransfer.files);
  }

  const autoAccepted = batches.reduce((n, b) => n + b.autoAccepted, 0);
  const queued = batches
    .filter((b) => b.status === "ready")
    .reduce((n, b) => n + remaining(b, decisions), 0);

  return (
    <>
      <h1>Batch dashboard</h1>
      <p className="subtitle">Upload scanned datasheets; only flagged words go to review.</p>

      <div className="card">
        <label
          className={`dropzone ${dragging ? "dragging" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
        >
          <input
            type="file"
            multiple
            accept={ACCEPTED.join(",")}
            onChange={(e) => {
              take(e.target.files);
              e.target.value = "";
            }}
          />
          <strong>Drop scanned datasheets</strong>
          <span>PDF / TIFF / JPG · project: {PROJECT}</span>
        </label>
        {error && <p className="error">{error}</p>}

        <div style={{ overflowX: "auto", marginTop: 20 }}>
          <table>
            <thead>
              <tr>
                <th>Batch</th>
                <th>Progress</th>
                <th className="num">To review</th>
              </tr>
            </thead>
            <tbody>
              {batches.map((b) => {
                const left = b.status === "ready" ? remaining(b, decisions) : null;
                return (
                  <tr key={b.id}>
                    <td>
                      {b.status === "ready" ? <a href={`#/review/${b.id}`}>{b.name}</a> : b.name}
                      {b.status === "failed" ? (
                        <div className="failed">{b.error ?? "Upload failed"}</div>
                      ) : (
                        <div className="muted-small">{b.pages} pages</div>
                      )}
                    </td>
                    <td style={{ width: "40%" }}>
                      <div
                        className="progress"
                        title={`${Math.round(b.processed * 100)}% processed`}
                      >
                        <div style={{ width: `${b.processed * 100}%` }} />
                      </div>
                    </td>
                    <td className="num">
                      {b.status === "failed" ? (
                        <span className="failed">failed</span>
                      ) : left === null ? (
                        <span className="muted-small">processing…</span>
                      ) : left > 0 ? (
                        <a className="to-review" href={`#/review/${b.id}`}>
                          {left}
                        </a>
                      ) : (
                        <a className="done" href={`#/export/${b.id}`}>
                          Done · export
                        </a>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <p className="footnote">
          Auto-accepted: {autoAccepted.toLocaleString()} words · queued: {queued}
        </p>
      </div>
    </>
  );
}
