import { useEffect, useState } from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
} from "chart.js";
import { Bar } from "react-chartjs-2";
import { fetchMetrics } from "./api";
import type { BenchmarkResponse, ModelMetrics } from "./types";

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const COLORS = ["#4dabf7", "#f06595", "#51cf66", "#fcc419", "#845ef7"];

function MetricsTable({ models }: { models: ModelMetrics[] }) {
  const cols: (keyof ModelMetrics)[] = [
    "name",
    "accuracy",
    "f1_score",
    "precision",
    "recall",
    "latency_ms",
    "cost_per_1k_pages",
  ];
  const headers = ["Model", "Accuracy", "F1", "Precision", "Recall", "Latency (ms)", "Cost/1k ($)"];

  const bests: Record<string, number> = {};
  for (const c of cols.slice(1)) {
    const vals = models.map((m) => m[c] as number);
    bests[c] =
      c === "latency_ms" || c === "cost_per_1k_pages" ? Math.min(...vals) : Math.max(...vals);
  }

  return (
    <div style={{ overflowX: "auto" }}>
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr key={m.name}>
              {cols.map((c, i) => {
                const v = m[c];
                const isNum = i > 0;
                const isBest = isNum && v === bests[c];
                return (
                  <td
                    key={c}
                    className={[isNum ? "num" : "", isBest ? "best" : ""].join(" ").trim()}
                  >
                    {isNum && typeof v === "number" ? v.toLocaleString() : String(v)}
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

export default function App() {
  const [data, setData] = useState<BenchmarkResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchMetrics()
      .then(setData)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Unknown error"));
  }, []);

  if (error) return <p style={{ color: "red", padding: 16 }}>Error: {error}</p>;
  if (!data) return <p style={{ padding: 16 }}>Loading metrics...</p>;

  const { models } = data;
  const names = models.map((m) => m.name);

  const chartOpts = {
    responsive: true,
    plugins: { legend: { position: "bottom" as const } },
  };

  return (
    <>
      <h1>Climate Data Rescue</h1>
      <p className="subtitle">Strikethrough Detection — LLM Performance Benchmark</p>

      <div className="grid">
        <div className="card">
          <h2>Accuracy & F1 Score</h2>
          <Bar
            data={{
              labels: names,
              datasets: [
                {
                  label: "Accuracy",
                  data: models.map((m) => m.accuracy),
                  backgroundColor: COLORS[0],
                },
                {
                  label: "F1 Score",
                  data: models.map((m) => m.f1_score),
                  backgroundColor: COLORS[1],
                },
              ],
            }}
            options={{ ...chartOpts, scales: { y: { min: 0, max: 1 } } }}
          />
        </div>
        <div className="card">
          <h2>Precision & Recall</h2>
          <Bar
            data={{
              labels: names,
              datasets: [
                {
                  label: "Precision",
                  data: models.map((m) => m.precision),
                  backgroundColor: COLORS[2],
                },
                {
                  label: "Recall",
                  data: models.map((m) => m.recall),
                  backgroundColor: COLORS[3],
                },
              ],
            }}
            options={{ ...chartOpts, scales: { y: { min: 0, max: 1 } } }}
          />
        </div>
      </div>

      <div className="card" style={{ marginBottom: 24 }}>
        <h2>Latency & Cost</h2>
        <Bar
          data={{
            labels: names,
            datasets: [
              {
                label: "Latency (ms)",
                data: models.map((m) => m.latency_ms),
                backgroundColor: COLORS[4],
                yAxisID: "y",
              },
              {
                label: "Cost / 1k pages ($)",
                data: models.map((m) => m.cost_per_1k_pages),
                backgroundColor: COLORS[0],
                yAxisID: "y1",
              },
            ],
          }}
          options={{
            ...chartOpts,
            scales: {
              y: { position: "left", title: { display: true, text: "Latency (ms)" } },
              y1: {
                position: "right",
                title: { display: true, text: "Cost ($)" },
                grid: { drawOnChartArea: false },
              },
            },
          }}
        />
      </div>

      <div className="card">
        <h2>All Metrics</h2>
        <MetricsTable models={models} />
      </div>
    </>
  );
}
