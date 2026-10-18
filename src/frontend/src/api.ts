import type { Batch, BenchmarkResponse } from "./types";

export async function fetchMetrics(): Promise<BenchmarkResponse> {
  const res = await fetch("/api/metrics");
  if (!res.ok) throw new Error(`Failed to fetch metrics: ${res.status}`);
  return res.json() as Promise<BenchmarkResponse>;
}

export async function uploadFiles(files: File[]): Promise<Batch> {
  const form = new FormData();
  for (const f of files) {
    form.append("files", f);
  }
  const res = await fetch("/api/upload", { method: "POST", body: form });
  if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
  return res.json() as Promise<Batch>;
}
