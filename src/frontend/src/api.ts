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
  const res = await postWithKey("/api/upload", form);
  if (!res.ok) {
    const detail = await errorDetail(res);
    throw new Error(`Upload failed: ${res.status}${detail ? ` — ${detail}` : ""}`);
  }
  return res.json() as Promise<Batch>;
}

export async function detectFile(file: File): Promise<DetectResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await postWithKey("/api/detect", form);
  if (!res.ok) {
    const detail = await errorDetail(res);
    throw new Error(`Detection failed: ${res.status}${detail ? ` — ${detail}` : ""}`);
  }
  return res.json() as Promise<DetectResult>;
}

const KEY_STORAGE = "apiKey";

function storedKey(): string | null {
  try {
    return sessionStorage.getItem(KEY_STORAGE);
  } catch {
    return null;
  }
}

function storeKey(key: string): void {
  try {
    sessionStorage.setItem(KEY_STORAGE, key);
  } catch {
    // private mode: the key lasts for this request only
  }
}

// The deployed API wants an X-API-Key on its POSTs; a key built into the bundle would be public,
// so the user is asked for it on the first 401.
async function postWithKey(url: string, body: FormData): Promise<Response> {
  const send = (key: string | null) =>
    fetch(url, { method: "POST", body, headers: key ? { "X-API-Key": key } : {} });
  const res = await send(storedKey());
  if (res.status !== 401) return res;
  const key = globalThis.prompt?.("This server needs an API key:")?.trim();
  if (!key) return res;
  storeKey(key);
  return send(key);
}

async function errorDetail(res: Response): Promise<string | undefined> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : undefined;
  } catch {
    return undefined;
  }
}
