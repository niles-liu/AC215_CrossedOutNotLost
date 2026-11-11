import { useEffect, useState } from "react";
import { fetchMetrics } from "./api";
import type { BenchmarkResponse, BenchmarkSet, ModelMetrics } from "./types";

type Column = {
  key: keyof ModelMetrics;
  header: string;
  lowerIsBetter: boolean;
  format: (v: number) => string;
};

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;
const usd = (v: number) => (v < 0.01 ? "<$0.01" : `$${v.toFixed(2)}`);
const secs = (v: number) => (v < 1 ? v.toFixed(2) : v.toFixed(1));

const COLUMNS: Column[] = [
  { key: "unmarked", header: "Misses", lowerIsBetter: true, format: pct },
  { key: "leakage", header: "Leakage", lowerIsBetter: true, format: pct },
  { key: "over_marked", header: "Live marked", lowerIsBetter: true, format: pct },
  { key: "over_absent", header: "Live dropped", lowerIsBetter: true, format: pct },
  { key: "f1", header: "F1", lowerIsBetter: false, format: pct },
  { key: "usd_per_1000_list", header: "$ / 1,000 pages", lowerIsBetter: true, format: usd },
  { key: "s_per_page", header: "s / page", lowerIsBetter: true, format: secs },
];

const rowKey = (m: ModelMetrics) => `${m.arm}|${m.set}`;

function bestPerSet(models: ModelMetrics[], col: Column): Map<string, number> {
  const best = new Map<string, number>();
  for (const m of models) {
    const v = m[col.key] as number;
    const seen = best.get(m.set);
    if (seen === undefined || (col.lowerIsBetter ? v < seen : v > seen)) best.set(m.set, v);
  }
  return best;
}

export function MetricsTable({ models, sets }: { models: ModelMetrics[]; sets: BenchmarkSet[] }) {
  const bests = new Map(COLUMNS.map((c) => [c.key, bestPerSet(models, c)]));
  const setName = new Map(sets.map((s) => [s.id, s.name]));
  const ordered = sets.flatMap((s) => models.filter((m) => m.set === s.id));

  return (
    <div style={{ overflowX: "auto" }}>
      <table>
        <thead>
          <tr>
            <th>Set</th>
            <th>System</th>
            <th>Setting</th>
            {COLUMNS.map((c) => (
              <th key={c.key}>{c.header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ordered.map((m) => (
            <tr key={rowKey(m)}>
              <td>{setName.get(m.set) ?? m.set}</td>
              <td>{m.system}</td>
              <td>{m.setting}</td>
              {COLUMNS.map((c) => {
                const v = m[c.key] as number;
                const isBest = v === bests.get(c.key)?.get(m.set);
                return (
                  <td key={c.key} className={isBest ? "num best" : "num"}>
                    {c.format(v)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

type Metric = "unmarked" | "leakage" | "f1";

const METRICS: { key: Metric; label: string; lowerIsBetter: boolean }[] = [
  { key: "unmarked", label: "Misses", lowerIsBetter: true },
  { key: "leakage", label: "Leakage", lowerIsBetter: true },
  { key: "f1", label: "F1", lowerIsBetter: false },
];

function Seg<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { id: T; name: string }[];
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <fieldset className="seg" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          aria-pressed={o.id === value}
          onClick={() => onChange(o.id)}
        >
          {o.name}
        </button>
      ))}
    </fieldset>
  );
}

function BarTable({ rows, metric }: { rows: ModelMetrics[]; metric: Metric }) {
  const max = metric === "f1" ? 1 : Math.max(0.05, ...rows.map((m) => m[metric]));
  return (
    <div className="bt">
      <div className="hd">System</div>
      <div className="hd tcol">{METRICS.find((m) => m.key === metric)?.label}</div>
      <div className="hd num">$ / 1k pages</div>
      <div className="hd num">s / page</div>
      {rows.map((m) => {
        const v = m[metric];
        return (
          <div className="row" key={rowKey(m)}>
            <div className="nm">
              {m.system}
              <small>
                {m.provider} · {m.setting}
              </small>
            </div>
            <div className="tr tcol">
              <div className="track">
                <div
                  className={`bar ${m.kind === "package" ? "free" : "model"}`}
                  style={{ width: `${(v / max) * 100}%` }}
                />
                <span className="tipv" style={{ left: `${(v / max) * 100}%` }}>
                  {pct(v)}
                </span>
              </div>
            </div>
            <div className="cost">{usd(m.usd_per_1000_list)}</div>
            <div className="sec">{secs(m.s_per_page)}</div>
          </div>
        );
      })}
    </div>
  );
}

export default function App() {
  const [data, setData] = useState<BenchmarkResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [set, setSet] = useState("");
  const [metric, setMetric] = useState<Metric>("unmarked");

  useEffect(() => {
    fetchMetrics()
      .then((d) => {
        setData(d);
        setSet(d.sets[0]?.id ?? "");
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Unknown error"));
  }, []);

  if (error) return <p className="error">Error: {error}</p>;
  if (!data) return <p className="note">Loading metrics…</p>;

  const { models, sets } = data;
  const current = sets.find((s) => s.id === set) ?? sets[0];
  const dir = METRICS.find((m) => m.key === metric)?.lowerIsBetter ? 1 : -1;
  const rows = models
    .filter((m) => m.set === current?.id)
    .sort((a, b) => dir * (a[metric] - b[metric]));

  return (
    <div className="report">
      <header>
        <p className="eyebrow">
          {data.benchmark} · {data.date}
        </p>
        <h1>
          <span className="struck">Crossed out</span>, not lost
        </h1>
        <p className="lede">
          Strikethrough detection: the package the app runs, against four frontier models, on
          printed bills and handwriting.
        </p>
        <div className="facts">
          {sets.map((s) => (
            <span className="fact" key={s.id}>
              <b>{s.pages}</b> {s.name.toLowerCase()} pages · <b>{s.struck.toLocaleString()}</b>{" "}
              struck
            </span>
          ))}
        </div>
      </header>

      <section aria-labelledby="h-kinds">
        <h2 id="h-kinds">Every system, by kind of page</h2>
        <p className="sub">{current ? `${current.id}: ${current.description}.` : ""}</p>
        <div className="controls">
          <Seg
            label="Set"
            options={sets.map((s) => ({ id: s.id, name: s.name }))}
            value={current?.id ?? ""}
            onChange={setSet}
          />
          <Seg
            label="Metric"
            options={METRICS.map((m) => ({ id: m.key, name: m.label }))}
            value={metric}
            onChange={setMetric}
          />
        </div>
        <div className="legend">
          <span>
            <i className="sw" style={{ background: "var(--model)" }} />
            Paid model
          </span>
          <span>
            <i className="sw" style={{ background: "var(--free)" }} />
            Free: the package
          </span>
        </div>
        <div className="panel">
          <BarTable rows={rows} metric={metric} />
        </div>
        <details>
          <summary>Table view: every metric</summary>
          <div className="panel">
            <MetricsTable models={models} sets={sets} />
          </div>
        </details>
      </section>

      <section aria-labelledby="h-notes">
        <h2 id="h-notes">Notes</h2>
        <div className="panel">
          <ul className="notes">
            {data.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </div>
      </section>

      <footer>Source: {data.source}.</footer>
    </div>
  );
}
