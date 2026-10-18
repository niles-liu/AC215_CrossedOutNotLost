import { mockDetectResult } from "./mockDetect";
import type { BenchmarkResponse, DetectResult } from "./types";

export async function fetchMetrics(): Promise<BenchmarkResponse> {
  const res = await fetch("/api/metrics");
  if (!res.ok) throw new Error(`Failed to fetch metrics: ${res.status}`);
  return res.json() as Promise<BenchmarkResponse>;
}

export async function detectFile(file: File): Promise<DetectResult> {
  await new Promise((r) => setTimeout(r, 1000));
  return mockDetectResult(file);
}
