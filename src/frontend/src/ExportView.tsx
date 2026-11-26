import { useEffect, useState } from "react";
import { BatchPicker } from "./ReviewQueue";
import { type ExportFormat, getExportFile, getExportRows } from "./api";
import type { Batch, ExportRow } from "./types";

// Safari can fail a download whose blob URL is revoked straight after the click; FileSaver.js
// waits 40 s for the same reason.
const REVOKE_AFTER_MS = 40_000;

function save(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), REVOKE_AFTER_MS);
}

const FORMATS: { format: ExportFormat; label: string; ext: string }[] = [
  { format: "text", label: "Clean text", ext: "txt" },
  { format: "markdown", label: "Markdown (struck as ~~word~~)", ext: "md" },
  { format: "csv", label: "CSV", ext: "csv" },
  { format: "json", label: "Provenance JSON", ext: "json" },
];

interface Props {
  batch: Batch;
  batches: Batch[];
}

export default function ExportView({ batch, batches }: Props) {
  const [rows, setRows] = useState<ExportRow[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<ExportFormat | null>(null);
  const [changesOnly, setChangesOnly] = useState(false);

  async function load() {
    setLoadError(null);
    try {
      setRows(await getExportRows(batch.id));
    } catch (e: unknown) {
      setLoadError(e instanceof Error ? e.message : "Loading the export failed");
    }
  }

  // biome-ignore lint/correctness/useExhaustiveDependencies: load once per batch (the key resets it)
  useEffect(() => {
    void load();
  }, []);

  async function download(format: ExportFormat, ext: string) {
    setBusy(format);
    setDownloadError(null);
    try {
      save(`${batch.name}.${ext}`, await getExportFile(batch.id, format));
    } catch (e: unknown) {
      setDownloadError(e instanceof Error ? e.message : "Export failed");
    } finally {
      setBusy(null);
    }
  }

  const all = rows ?? [];
  const shown = changesOnly ? all.filter((r) => r.decidedBy !== "detector") : all;

  return (
    <>
      <div className="title-row">
        <h1>Export + provenance</h1>
        <BatchPicker batch={batch} batches={batches} view="export" />
      </div>
      <p className="subtitle">Every flagged word, its final call, and who decided it.</p>

      <div className="card">
        {loadError ? (
          <p className="error">
            {loadError} ·{" "}
            <button type="button" className="link" onClick={() => void load()}>
              retry
            </button>
          </p>
        ) : rows === null ? (
          <p className="subtitle">Loading {batch.name}…</p>
        ) : all.length === 0 ? (
          <p className="subtitle">
            No words were flagged in {batch.name}; the text exports as read.
          </p>
        ) : (
          <>
            <div className="export-bar">
              <label className="muted-small">
                <input
                  type="checkbox"
                  checked={changesOnly}
                  onChange={(e) => setChangesOnly(e.target.checked)}
                />{" "}
                Reviewer decisions only
              </label>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>File</th>
                    <th className="num">Page</th>
                    <th>Word</th>
                    <th>Final</th>
                    <th>By</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r, n) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: rows have no id; order is fixed
                    <tr key={n}>
                      <td>{r.file}</td>
                      <td className="num">{r.page}</td>
                      <td>
                        {r.final === "struck" ? (
                          <del className="struck">{r.text || r.value}</del>
                        ) : (
                          r.value || r.text
                        )}
                      </td>
                      <td>{r.final === "struck" ? "struck" : "kept"}</td>
                      <td className={r.decidedBy === "detector" ? "muted" : ""}>{r.decidedBy}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        <div className="export-buttons">
          {FORMATS.map((f) => (
            <button
              key={f.format}
              type="button"
              className="dark"
              disabled={busy !== null}
              onClick={() => void download(f.format, f.ext)}
            >
              {busy === f.format ? "Preparing…" : f.label}
            </button>
          ))}
        </div>
        {downloadError && <p className="error">{downloadError}</p>}
      </div>
    </>
  );
}
