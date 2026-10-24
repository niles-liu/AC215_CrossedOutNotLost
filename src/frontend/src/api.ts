import type { Batch, BenchmarkResponse, DetectResult } from "./types";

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
  if (!res.ok) {
    const detail = await errorDetail(res);
    throw new Error(`Upload failed: ${res.status}${detail ? ` — ${detail}` : ""}`);
  }
  return res.json() as Promise<Batch>;
}

export async function detectFile(file: File): Promise<DetectResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch("/api/detect", { method: "POST", body: form });
  if (!res.ok) {
    const detail = await errorDetail(res);
    throw new Error(`Detection failed: ${res.status}${detail ? ` — ${detail}` : ""}`);
  }
  return res.json() as Promise<DetectResult>;
}

async function errorDetail(res: Response): Promise<string | undefined> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : undefined;
  } catch {
    return undefined;
  }
}
