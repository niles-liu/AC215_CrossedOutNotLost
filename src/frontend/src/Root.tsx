import { Suspense, lazy, useEffect, useState } from "react";
import App from "./App";
import BatchDashboard from "./BatchDashboard";
import ExportView from "./ExportView";
import ReviewQueue from "./ReviewQueue";
import { uploadFiles } from "./api";
import { INITIAL_BATCHES, PROJECT } from "./mockBatches";
import type { Batch, Decision } from "./types";

const MaPage = lazy(() => import("./ma/MaPage"));

type Route =
  | { name: "batches" }
  | { name: "review"; batchId?: string }
  | { name: "export"; batchId?: string }
  | { name: "benchmark" }
  | { name: "ma" };

function parseRoute(): Route {
  const [, name, batchId] = window.location.hash.split("/");
  if (name === "batches") return { name: "batches" };
  if (name === "review") return { name: "review", batchId };
  if (name === "export") return { name: "export", batchId };
  if (name === "ma") return { name: "ma" };
  return { name: "benchmark" };
}

export default function Root() {
  const [route, setRoute] = useState(parseRoute);
  const [batches, setBatches] = useState<Batch[]>(INITIAL_BATCHES);
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});

  useEffect(() => {
    const onChange = () => setRoute(parseRoute());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  const readyBatches = batches.filter((b) => b.status === "ready");
  const routeBatchId = "batchId" in route ? route.batchId : undefined;
  const batch = readyBatches.find((b) => b.id === routeBatchId) ?? readyBatches[0];

  async function upload(files: File[]) {
    const placeholderId = `upload-${Date.now()}`;
    const pages = Math.max(2, files.length * 3);
    setBatches((bs) => [
      {
        id: placeholderId,
        name: files.length === 1 ? (files[0]?.name ?? "upload") : `${files.length} files`,
        project: PROJECT,
        pages,
        status: "processing",
        processed: 0,
        autoAccepted: 0,
        queued: 0,
      },
      ...bs,
    ]);

    try {
      const batch = await uploadFiles(files);
      setBatches((bs) =>
        bs.map((b) => (b.id === placeholderId ? { ...batch, status: "processing" } : b)),
      );
      const timer = setInterval(() => {
        setBatches((bs) =>
          bs.map((b) => {
            if (b.id !== batch.id) return b;
            const processed = Math.min(1, b.processed + 0.2);
            if (processed < 1) return { ...b, processed };
            clearInterval(timer);
            return {
              ...b,
              processed,
              status: "ready",
              autoAccepted: b.pages * 70,
              queued: Math.ceil(b.pages * 1.5),
            };
          }),
        );
      }, 600);
    } catch (e: unknown) {
      const error = e instanceof Error ? e.message : "Upload failed";
      setBatches((bs) =>
        bs.map((b) => (b.id === placeholderId ? { ...b, status: "failed", error } : b)),
      );
    }
  }

  function decide(itemId: string, decision: Decision | null) {
    setDecisions((ds) => {
      const next = { ...ds };
      if (decision) next[itemId] = decision;
      else delete next[itemId];
      return next;
    });
  }

  const tabs: { label: string; href: string; active: boolean }[] = [
    { label: "A. Batches", href: "#/batches", active: route.name === "batches" },
    {
      label: "B. Review",
      href: `#/review/${batch?.id ?? ""}`,
      active: route.name === "review",
    },
    {
      label: "C. Export",
      href: `#/export/${batch?.id ?? ""}`,
      active: route.name === "export",
    },
    { label: "Benchmark", href: "#/", active: route.name === "benchmark" },
  ];

  if (route.name === "ma") {
    return (
      <Suspense fallback={null}>
        <MaPage />
      </Suspense>
    );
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
        <BatchDashboard batches={batches} decisions={decisions} onUpload={upload} />
      )}
      {route.name === "review" &&
        (batch ? (
          <ReviewQueue
            key={batch.id}
            batch={batch}
            batches={readyBatches}
            decisions={decisions}
            onDecide={decide}
          />
        ) : (
          <p className="subtitle">No batches are ready for review yet.</p>
        ))}
      {route.name === "export" &&
        (batch ? (
          <ExportView batch={batch} batches={readyBatches} decisions={decisions} />
        ) : (
          <p className="subtitle">No batches are ready to export yet.</p>
        ))}
    </>
  );
}
