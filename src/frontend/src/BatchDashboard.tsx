import { type DragEvent, useState } from "react";
import type { Batch } from "./types";

const ACCEPTED = [".pdf", ".tif", ".tiff", ".jpg", ".jpeg", ".png"];

function accepted(files: FileList | null) {
  return Array.from(files ?? []).filter((f) =>
    ACCEPTED.some((ext) => f.name.toLowerCase().endsWith(ext)),
  );
}

interface Props {
  batches: Batch[] | null;
  loadError: string | null;
  onUpload: (files: File[], handwritten: boolean) => Promise<void>;
  onRetry: () => void;
}

export default function BatchDashboard({ batches, loadError, onUpload, onRetry }: Props) {
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [handwritten, setHandwritten] = useState(false);
  const [uploading, setUploading] = useState(false);

  async function take(files: FileList | null) {
    const ok = accepted(files);
    if (ok.length === 0) {
      setError(`No supported files. Upload ${ACCEPTED.join(", ")}`);
      return;
    }
    setError(null);
    setUploading(true);
    try {
      await onUpload(ok, handwritten);
    } finally {
      setUploading(false);
    }
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    void take(e.dataTransfer.files);
  }

  const list = batches ?? [];
  const autoAccepted = list.reduce((n, b) => n + b.autoAccepted, 0);
  const queued = list.reduce((n, b) => n + b.queued, 0);

  return (
    <>
      <h1>Batch dashboard</h1>
      <p className="subtitle">
        Upload scans or photos; only the words the detector is unsure of go to review.
      </p>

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
            disabled={uploading}
            onChange={(e) => {
              void take(e.target.files);
              e.target.value = "";
            }}
          />
          <strong>{uploading ? "Uploading…" : "Drop scans or photos"}</strong>
          <span>PDF / TIFF / JPG / PNG · up to 50 files, 100 MB</span>
        </label>
        <label className="muted-small">
          <input
            type="checkbox"
            checked={handwritten}
            onChange={(e) => setHandwritten(e.target.checked)}
          />{" "}
          Handwritten: skip detection and transcribe each page by hand
        </label>
        {error && <p className="error">{error}</p>}

        {batches === null ? (
          loadError ? (
            <p className="error">
              {loadError} ·{" "}
              <button type="button" className="link" onClick={onRetry}>
                retry
              </button>
            </p>
          ) : (
            <p className="subtitle">Loading batches…</p>
          )
        ) : list.length === 0 ? (
          <p className="subtitle">No batches yet. Upload a scan above to start.</p>
        ) : (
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
                {list.map((b) => (
                  <tr key={b.id}>
                    <td>
                      {b.status === "ready" ? <a href={`#/review/${b.id}`}>{b.name}</a> : b.name}
                      {b.status === "failed" ? (
                        <div className="failed">{b.error ?? "Upload failed"}</div>
                      ) : (
                        <div className="muted-small">
                          {b.pages} {b.pages === 1 ? "page" : "pages"}
                        </div>
                      )}
                      {b.warnings?.map((w) => (
                        <div key={w} className="warning-inline">
                          {w}
                        </div>
                      ))}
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
                      ) : b.status === "processing" ? (
                        <span className="muted-small">processing…</span>
                      ) : b.queued > 0 ? (
                        <a className="to-review" href={`#/review/${b.id}`}>
                          {b.queued}
                        </a>
                      ) : (
                        <a className="done" href={`#/export/${b.id}`}>
                          Nothing flagged · export
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <p className="footnote">
          Auto-accepted: {autoAccepted.toLocaleString()} words · flagged for review: {queued}
        </p>
      </div>
    </>
  );
}
