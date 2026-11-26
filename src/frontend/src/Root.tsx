import { useCallback, useEffect, useState } from "react";
import App from "./App";
import BatchDashboard from "./BatchDashboard";
import ExportView from "./ExportView";
import ReviewQueue from "./ReviewQueue";
import { listBatches, uploadFiles } from "./api";
import type { Batch } from "./types";

const POLL_MS = 2000;
const REVIEWER_STORAGE = "reviewer";

type Route =
  | { name: "batches" }
  | { name: "review"; batchId?: string }
  | { name: "export"; batchId?: string }
  | { name: "benchmark" };

function parseRoute(): Route {
  const [, name, batchId] = window.location.hash.split("/");
  if (name === "batches") return { name: "batches" };
  if (name === "review") return { name: "review", batchId };
  if (name === "export") return { name: "export", batchId };
  return { name: "benchmark" };
}

function storedReviewer(): string {
  try {
    return localStorage.getItem(REVIEWER_STORAGE) ?? "";
  } catch {
    return "";
  }
}

export default function Root() {
  const [route, setRoute] = useState(parseRoute);
  const [batches, setBatches] = useState<Batch[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  // An upload the server refused never becomes a batch, so it is kept here to show its reason.
  const [failedUploads, setFailedUploads] = useState<Batch[]>([]);
  const [reviewer, setReviewerState] = useState(storedReviewer);

  function setReviewer(r: string) {
    setReviewerState(r);
    try {
      localStorage.setItem(REVIEWER_STORAGE, r);
    } catch {
      // storage blocked: the name lasts for this page load
    }
  }

  const refresh = useCallback(async () => {
    try {
      setBatches(await listBatches());
      setLoadError(null);
    } catch (e: unknown) {
      setLoadError(e instanceof Error ? e.message : "Loading batches failed");
    }
  }, []);

  useEffect(() => {
    const onChange = () => setRoute(parseRoute());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const needsBatches = route.name !== "benchmark";
  useEffect(() => {
    if (needsBatches) void refresh();
  }, [needsBatches, refresh]);

  const processing = batches?.some((b) => b.status === "processing") ?? false;
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [processing, refresh]);

  async function upload(files: File[], handwritten: boolean) {
    try {
      const batch = await uploadFiles(files, handwritten);
      setBatches((bs) => [batch, ...(bs ?? []).filter((b) => b.id !== batch.id)]);
    } catch (e: unknown) {
      const error = e instanceof Error ? e.message : "Upload failed";
      const name = files.length === 1 ? (files[0]?.name ?? "upload") : `${files.length} files`;
      setFailedUploads((fs) => [
        {
          id: `failed-${Date.now()}`,
          name,
          project: "",
          pages: 0,
          status: "failed",
          processed: 0,
          autoAccepted: 0,
          queued: 0,
          error,
        },
        ...fs,
      ]);
    }
  }

  const readyBatches = (batches ?? []).filter((b) => b.status === "ready");
  const routeBatchId = "batchId" in route ? route.batchId : undefined;
  const batch = readyBatches.find((b) => b.id === routeBatchId) ?? readyBatches[0];

  const tabs: { label: string; href: string; active: boolean }[] = [
    { label: "A. Batches", href: "#/batches", active: route.name === "batches" },
    { label: "B. Review", href: `#/review/${batch?.id ?? ""}`, active: route.name === "review" },
    { label: "C. Export", href: `#/export/${batch?.id ?? ""}`, active: route.name === "export" },
    { label: "Benchmark", href: "#/", active: route.name === "benchmark" },
  ];

  function batchScreen(empty: string, screen: (b: Batch) => JSX.Element) {
    if (batches === null) {
      return loadError ? (
        <p className="error">{loadError}</p>
      ) : (
        <p className="subtitle">Loading batches…</p>
      );
    }
    return batch ? screen(batch) : <p className="subtitle">{empty}</p>;
  }

  return (
    <>
      <nav className="nav">
        {tabs.map((t) => (
          <a
            key={t.label}
            href={t.href}
            className={t.active ? "active" : ""}
            onClick={(e) => {
              e.preventDefault();
              if (window.location.hash !== t.href) {
                window.location.hash = t.href;
              }
            }}
          >
            {t.label}
          </a>
        ))}
      </nav>
      {route.name === "benchmark" && <App />}
      {route.name === "batches" && (
        <BatchDashboard
          batches={batches === null ? null : [...failedUploads, ...batches]}
          loadError={loadError}
          onUpload={upload}
          onRetry={refresh}
        />
      )}
      {route.name === "review" &&
        batchScreen("No batches are ready for review yet.", (b) => (
          <ReviewQueue
            key={b.id}
            batch={b}
            batches={readyBatches}
            reviewer={reviewer}
            onReviewerChange={setReviewer}
          />
        ))}
      {route.name === "export" &&
        batchScreen("No batches are ready to export yet.", (b) => (
          <ExportView key={b.id} batch={b} batches={readyBatches} />
        ))}
    </>
  );
}
