import type {
  Batch,
  BenchmarkResponse,
  Decision,
  DecisionIn,
  DetectResult,
  ExportRow,
  ReviewItem,
} from "./types";

export async function fetchMetrics(): Promise<BenchmarkResponse> {
  const res = await fetch("/api/metrics");
  if (!res.ok) throw new Error(`Failed to fetch metrics: ${res.status}`);
  return res.json() as Promise<BenchmarkResponse>;
}

export async function uploadFiles(files: File[], handwritten = false): Promise<Batch> {
  const form = new FormData();
  for (const f of files) {
    form.append("files", f);
  }
  if (handwritten) form.append("handwritten", "true");
  const res = await withKey("/api/upload", "POST", form);
  await ensureOk(res, "Upload failed");
  return res.json() as Promise<Batch>;
}

export async function detectFile(file: File): Promise<DetectResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await withKey("/api/detect", "POST", form);
  await ensureOk(res, "Detection failed");
  return res.json() as Promise<DetectResult>;
}

export async function listBatches(): Promise<Batch[]> {
  const res = await withKey("/api/batches", "GET");
  await ensureOk(res, "Loading batches failed");
  return res.json() as Promise<Batch[]>;
}

export async function getItems(batchId: string): Promise<ReviewItem[]> {
  const res = await withKey(`/api/batches/${batchId}/items`, "GET");
  await ensureOk(res, "Loading items failed");
  return res.json() as Promise<ReviewItem[]>;
}

// A page image needs the key header when the server has API_KEYS, so it is fetched, not <img src>.
export async function getPageImage(batchId: string, page: number): Promise<Blob> {
  const res = await withKey(`/api/batches/${batchId}/pages/${page}`, "GET");
  await ensureOk(res, "Loading the page failed");
  return res.blob();
}

export async function putDecision(
  batchId: string,
  itemId: string,
  decision: DecisionIn,
): Promise<Decision> {
  const res = await withKey(
    `/api/batches/${batchId}/decisions/${itemId}`,
    "PUT",
    JSON.stringify(decision),
    { "Content-Type": "application/json" },
  );
  await ensureOk(res, "Saving the decision failed");
  return res.json() as Promise<Decision>;
}

export async function deleteDecision(
  batchId: string,
  itemId: string,
  reviewer: string,
): Promise<void> {
  const res = await withKey(
    `/api/batches/${batchId}/decisions/${itemId}?reviewer=${encodeURIComponent(reviewer)}`,
    "DELETE",
  );
  await ensureOk(res, "Undo failed");
}

export async function getExportRows(batchId: string): Promise<ExportRow[]> {
  const res = await withKey(`/api/batches/${batchId}/export?format=json`, "GET");
  await ensureOk(res, "Loading the export failed");
  return res.json() as Promise<ExportRow[]>;
}

export type ExportFormat = "json" | "csv" | "markdown" | "text";

export async function getExportFile(batchId: string, format: ExportFormat): Promise<Blob> {
  const res = await withKey(`/api/batches/${batchId}/export?format=${format}`, "GET");
  await ensureOk(res, "Export failed");
  return res.blob();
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
    // private mode: the key lasts for this page load only
  }
}

let memoryKey: string | null = null;
let asking: Promise<string | null> | null = null;

// Screens load several things at once; the first 401 asks, and the others wait for its answer.
function askForKey(): Promise<string | null> {
  asking ??= Promise.resolve(globalThis.prompt?.("This server needs an API key:")?.trim() || null)
    .then((key) => {
      if (key) {
        memoryKey = key;
        storeKey(key);
      }
      return key;
    })
    .finally(() => {
      asking = null;
    });
  return asking;
}

// The deployed API wants an X-API-Key; a key built into the bundle would be public, so the user
// is asked for it on the first 401.
async function withKey(
  url: string,
  method: string,
  body?: BodyInit,
  extra: Record<string, string> = {},
): Promise<Response> {
  const send = (key: string | null) =>
    fetch(url, {
      method,
      ...(body === undefined ? {} : { body }),
      headers: key ? { ...extra, "X-API-Key": key } : extra,
    });
  const res = await send(storedKey() ?? memoryKey);
  if (res.status !== 401) return res;
  const key = await askForKey();
  if (!key) return res;
  return send(key);
}

async function ensureOk(res: Response, what: string): Promise<void> {
  if (res.ok) return;
  const detail = await errorDetail(res);
  throw new Error(`${what}: ${res.status}${detail ? ` — ${detail}` : ""}`);
}

async function errorDetail(res: Response): Promise<string | undefined> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : undefined;
  } catch {
    return undefined;
  }
}
