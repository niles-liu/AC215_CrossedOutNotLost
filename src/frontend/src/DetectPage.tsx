import { type DragEvent, useEffect, useState } from "react";
import { detectFile } from "./api";
import type { DetectResult } from "./types";

const ACCEPTED = [".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"];
const PREVIEWABLE = [".png", ".jpg", ".jpeg"];

function extension(name: string) {
  const i = name.lastIndexOf(".");
  return i === -1 ? "" : name.slice(i).toLowerCase();
}

function formatSize(bytes: number) {
  return bytes < 1024 * 1024
    ? `${(bytes / 1024).toFixed(1)} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function StruckText({ text }: { text: string }) {
  const parts = text.split(/(~~[^~]+~~)/g);
  return (
    <pre className="textblock">
      {parts.map((p, i) =>
        p.startsWith("~~") && p.endsWith("~~") ? (
          // biome-ignore lint/suspicious/noArrayIndexKey: static split of a fixed string
          <del key={i}>{p.slice(2, -2)}</del>
        ) : (
          p
        ),
      )}
    </pre>
  );
}

function PageView({ result, previewUrl }: { result: DetectResult; previewUrl: string | null }) {
  return (
    <div className="page-view">
      {previewUrl ? (
        <img src={previewUrl} alt={result.filename} />
      ) : (
        <div className="page-placeholder">
          Page 1 preview
          <span>(PDF rendering arrives with the real API)</span>
        </div>
      )}
      {result.words
        .filter((w) => w.page === 1)
        .map((w) => {
          const [x0, y0, x1, y1] = w.bbox_frac;
          return (
            <div
              key={`${w.text}-${x0}-${y0}`}
              className={`strike-box ${w.partial ? "partial" : "full"}`}
              title={`${w.text} (${Math.round(w.confidence * 100)}%)`}
              style={{
                left: `${x0 * 100}%`,
                top: `${y0 * 100}%`,
                width: `${(x1 - x0) * 100}%`,
                height: `${(y1 - y0) * 100}%`,
              }}
            />
          );
        })}
    </div>
  );
}

export default function DetectPage() {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<DetectResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!file || !PREVIEWABLE.includes(extension(file.name))) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function choose(f: File | undefined) {
    setResult(null);
    setCopied(false);
    if (!f) return;
    if (!ACCEPTED.includes(extension(f.name))) {
      setFile(null);
      setError(`Unsupported file type. Upload one of: ${ACCEPTED.join(", ")}`);
      return;
    }
    setError(null);
    setFile(f);
  }

  function onDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    choose(e.dataTransfer.files[0]);
  }

  async function run() {
    if (!file) return;
    setLoading(true);
    setError(null);
    try {
      setResult(await detectFile(file));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  async function copyClean() {
    if (!result) return;
    await navigator.clipboard.writeText(result.clean_text);
    setCopied(true);
  }

  const fullCount = result?.words.filter((w) => !w.partial).length ?? 0;
  const partialCount = result?.words.filter((w) => w.partial).length ?? 0;

  return (
    <>
      <h1>Climate Data Rescue</h1>
      <p className="subtitle">Strikethrough Detection — upload a logbook page</p>

      <div className="card" style={{ marginBottom: 24 }}>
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
            accept={ACCEPTED.join(",")}
            onChange={(e) => choose(e.target.files?.[0])}
          />
          <strong>Drop a file here or click to browse</strong>
          <span>PDF, PNG, JPG or TIFF · first 5 pages are analyzed</span>
        </label>

        {file && (
          <div className="file-row">
            <span>
              <strong>{file.name}</strong> · {formatSize(file.size)}
            </span>
            <button type="button" onClick={run} disabled={loading}>
              {loading ? "Detecting…" : "Run detection"}
            </button>
          </div>
        )}
        {error && <p className="error">{error}</p>}
      </div>

      {loading && <p className="subtitle">Analyzing {file?.name}…</p>}

      {result && !loading && (
        <>
          <div className="grid">
            <div className="card">
              <h2>Detected strikes</h2>
              <PageView result={result} previewUrl={previewUrl} />
              <div className="legend">
                <span className="swatch full" /> Full strike
                <span className="swatch partial" /> Partial strike
              </div>
            </div>
            <div className="card">
              <h2>Summary</h2>
              <dl className="summary">
                <dt>Struck words</dt>
                <dd>
                  {result.words.length} ({fullCount} full, {partialCount} partial)
                </dd>
                <dt>Passages</dt>
                <dd>{result.passages.length}</dd>
                <dt>Pages processed</dt>
                <dd>
                  {result.page_count} ({result.page_sources.join(", ")})
                </dd>
              </dl>
              {result.warnings.map((w) => (
                <p key={w} className="warning">
                  {w}
                </p>
              ))}
            </div>
          </div>

          <div className="grid">
            <div className="card">
              <h2>Struck-aware text</h2>
              <StruckText text={result.markdown} />
            </div>
            <div className="card">
              <h2 className="card-header">
                Clean text
                <button type="button" className="secondary" onClick={copyClean}>
                  {copied ? "Copied" : "Copy"}
                </button>
              </h2>
              <pre className="textblock">{result.clean_text}</pre>
            </div>
          </div>

          <div className="card">
            <h2>Struck words</h2>
            <div style={{ overflowX: "auto" }}>
              <table>
                <thead>
                  <tr>
                    <th>Page</th>
                    <th>Text</th>
                    <th>Type</th>
                    <th>Confidence</th>
                  </tr>
                </thead>
                <tbody>
                  {result.words.map((w) => (
                    <tr key={`${w.page}-${w.text}-${w.bbox_frac[0]}`}>
                      <td className="num">{w.page}</td>
                      <td>{w.text}</td>
                      <td>{w.partial ? "Partial" : "Full"}</td>
                      <td className="num">{Math.round(w.confidence * 100)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </>
  );
}
