import { useEffect, useRef, useState } from "react";
import PageViewer from "./PageViewer";
import { deleteDecision, getItems, getPageImage, putDecision } from "./api";
import type { Batch, Decision, ReviewItem, Verdict } from "./types";

const REVIEWER_RE = /^[a-z0-9_-]{1,64}$/;

const CALL_LABEL: Record<ReviewItem["detector"], string> = {
  struck: "struck",
  not_struck: "not struck",
  unsure: "unsure",
};

const VERDICT_LABEL: Record<Verdict, string> = {
  struck: "Confirmed struck",
  not_struck: "Not struck",
};

export const latest = (item: ReviewItem): Decision | undefined =>
  item.decisions[item.decisions.length - 1];
export const isHandwritten = (item: ReviewItem) => item.text === "" && item.detector === "unsure";
const pending = (item: ReviewItem) => item.detector === "unsure" && item.decisions.length === 0;

export function BatchPicker({
  batch,
  batches,
  view,
}: { batch: Batch; batches: Batch[]; view: string }) {
  return (
    <select
      className="batch-picker"
      value={batch.id}
      onChange={(e) => {
        window.location.hash = `#/${view}/${e.target.value}`;
      }}
    >
      {batches.map((b) => (
        <option key={b.id} value={b.id}>
          {b.name}
        </option>
      ))}
    </select>
  );
}

function usePageImage(batchId: string, page: number) {
  const cache = useRef(new Map<number, string>());
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const urls = cache.current;
    return () => {
      for (const u of urls.values()) URL.revokeObjectURL(u);
    };
  }, []);

  useEffect(() => {
    const hit = cache.current.get(page);
    setError(null);
    if (hit) {
      setUrl(hit);
      return;
    }
    setUrl(null);
    let live = true;
    getPageImage(batchId, page)
      .then((blob) => {
        const u = URL.createObjectURL(blob);
        cache.current.set(page, u);
        if (live) setUrl(u);
      })
      .catch((e: unknown) => {
        if (live) setError(e instanceof Error ? e.message : "Loading the page failed");
      });
    return () => {
      live = false;
    };
  }, [batchId, page]);

  return { url, error };
}

function PageView({
  batchId,
  items,
  current,
  onSelect,
}: {
  batchId: string;
  items: ReviewItem[];
  current: ReviewItem;
  onSelect: (item: ReviewItem) => void;
}) {
  const { url, error } = usePageImage(batchId, current.page);
  if (error) return <p className="error">{error}</p>;
  if (!url) return <p className="subtitle">Loading page {current.page}…</p>;
  const boxes = items
    .filter((it) => !isHandwritten(it))
    .map((it) => ({
      id: it.id,
      bbox_frac: it.bbox_frac,
      title: `“${it.text}”: ${CALL_LABEL[it.detector]}`,
      className: [
        "strike-box",
        it.partial ? "partial" : "full",
        it.decisions.length > 0 ? "decided" : "",
        it.id === current.id ? "current" : "",
      ]
        .join(" ")
        .trim(),
    }));
  return (
    <PageViewer
      url={url}
      alt={`Page ${current.page}`}
      boxes={boxes}
      focus={isHandwritten(current) ? null : current.bbox_frac}
      onSelect={(id) => {
        const it = items.find((i) => i.id === id);
        if (it) onSelect(it);
      }}
    />
  );
}

interface Props {
  batch: Batch;
  batches: Batch[];
  reviewer: string;
  onReviewerChange: (r: string) => void;
}

export default function ReviewQueue({ batch, batches, reviewer, onReviewerChange }: Props) {
  const [items, setItems] = useState<ReviewItem[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const keyHandler = useRef<(e: KeyboardEvent) => void>(() => {});

  async function load() {
    setLoadError(null);
    try {
      const got = await getItems(batch.id);
      setItems(got);
      setIndex(Math.max(0, got.findIndex(pending)));
    } catch (e: unknown) {
      setLoadError(e instanceof Error ? e.message : "Loading items failed");
    }
  }

  // biome-ignore lint/correctness/useExhaustiveDependencies: load once per batch (the key resets it)
  useEffect(() => {
    void load();
  }, []);

  const list = items ?? [];
  const item = list[index];
  const reviewerOk = REVIEWER_RE.test(reviewer);
  const flagged = list.filter((i) => i.detector === "unsure");
  const decided = flagged.filter((i) => i.decisions.length > 0).length;

  function go(i: number) {
    setEditing(false);
    setSaveError(null);
    setIndex(Math.min(list.length - 1, Math.max(0, i)));
  }

  function replace(updated: ReviewItem) {
    setItems((its) => (its ?? []).map((i) => (i.id === updated.id ? updated : i)));
  }

  async function decide(verdict: Verdict, value: string) {
    if (!item || !reviewerOk || saving) return;
    setSaving(true);
    setSaveError(null);
    try {
      const d = await putDecision(batch.id, item.id, { verdict, value, reviewer });
      const others = item.decisions.filter((x) => x.reviewer !== reviewer);
      const updated = { ...item, decisions: [...others, d] };
      replace(updated);
      setEditing(false);
      const next = (i: ReviewItem) => i.id !== item.id && pending(i);
      const after = list.findIndex((i, n) => n > index && next(i));
      const target = after !== -1 ? after : list.findIndex(next);
      if (target !== -1) setIndex(target);
    } catch (e: unknown) {
      setSaveError(e instanceof Error ? e.message : "Saving the decision failed");
    } finally {
      setSaving(false);
    }
  }

  async function undo() {
    if (!item || saving) return;
    setSaving(true);
    setSaveError(null);
    try {
      await deleteDecision(batch.id, item.id, reviewer);
      replace({ ...item, decisions: item.decisions.filter((x) => x.reviewer !== reviewer) });
    } catch (e: unknown) {
      setSaveError(e instanceof Error ? e.message : "Undo failed");
    } finally {
      setSaving(false);
    }
  }

  function startEdit() {
    if (!item) return;
    setDraft(latest(item)?.value ?? item.text);
    setEditing(true);
  }

  keyHandler.current = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement).tagName;
    if (!item || editing || tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (e.repeat && k !== "arrowleft" && k !== "arrowright") return;
    if (k === "arrowright") go(index + 1);
    else if (k === "arrowleft") go(index - 1);
    else if (k === "e") {
      e.preventDefault();
      startEdit();
    } else if (isHandwritten(item)) return;
    else if (k === "y") void decide("struck", item.text);
    else if (k === "n") void decide("not_struck", item.text);
  };

  useEffect(() => {
    const h = (e: KeyboardEvent) => keyHandler.current(e);
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  const header = (
    <div className="title-row">
      <h1>Review queue</h1>
      <BatchPicker batch={batch} batches={batches} view="review" />
    </div>
  );

  if (loadError) {
    return (
      <>
        {header}
        <p className="error">
          {loadError} ·{" "}
          <button type="button" className="link" onClick={() => void load()}>
            retry
          </button>
        </p>
      </>
    );
  }
  if (items === null) {
    return (
      <>
        {header}
        <p className="subtitle">Loading {batch.name}…</p>
      </>
    );
  }
  if (!item) {
    return (
      <>
        {header}
        <p className="subtitle">
          Nothing flagged in {batch.name}. <a href={`#/export/${batch.id}`}>Go to export</a>
        </p>
      </>
    );
  }

  const decision = latest(item);
  const mine = item.decisions.some((d) => d.reviewer === reviewer);
  const handwritten = isHandwritten(item);
  const pageItems = list.filter((i) => i.page === item.page);

  return (
    <>
      {header}
      <p className="subtitle">
        {decided} of {flagged.length} flagged words reviewed
        {flagged.length > 0 && decided === flagged.length && (
          <>
            {" "}
            · all done — <a href={`#/export/${batch.id}`}>go to export</a>
          </>
        )}
      </p>
      <div className="progress thin" style={{ marginBottom: 20 }}>
        <div style={{ width: `${flagged.length ? (decided / flagged.length) * 100 : 100}%` }} />
      </div>

      <div className="review">
        <div className="card">
          <h2>
            Page {item.page} of {batch.pages} · {item.file}
          </h2>
          <PageView
            batchId={batch.id}
            items={pageItems}
            current={item}
            onSelect={(it) => go(list.indexOf(it))}
          />
        </div>

        <div className="card review-panel">
          <label className="muted-small">
            Reviewer{" "}
            <input
              value={reviewer}
              onChange={(e) => onReviewerChange(e.target.value.toLowerCase().trim())}
              placeholder="e.g. vl"
              aria-label="Reviewer"
              size={10}
            />
          </label>
          {!reviewerOk && (
            <p className="warning-inline">
              Enter your initials (a–z, 0–9, _ or -) before deciding.
            </p>
          )}

          <div className="item-nav">
            <button type="button" className="secondary" onClick={() => go(index - 1)}>
              ←
            </button>
            <span>
              Item {index + 1} of {list.length}
            </span>
            <button type="button" className="secondary" onClick={() => go(index + 1)}>
              →
            </button>
          </div>

          {handwritten ? (
            <div className="word-card">
              <span className="replacement">{decision?.value || "Not transcribed yet"}</span>
            </div>
          ) : (
            <div className="word-card">
              {(decision?.verdict ?? item.detector) === "struck" ? (
                <del>{item.text}</del>
              ) : (
                <span>{item.text}</span>
              )}
              {decision && decision.value !== item.text && (
                <span className="replacement">{decision.value}</span>
              )}
            </div>
          )}

          <dl className="item-facts">
            <dt>detector</dt>
            <dd>
              {handwritten ? "handwritten: transcribe the page" : CALL_LABEL[item.detector]}
              {item.confidence !== null && (
                <span className="muted-small"> p={item.confidence.toFixed(2)}</span>
              )}
            </dd>
            {item.partial && (
              <>
                <dt>strike</dt>
                <dd className="muted">partial: only some letters are struck</dd>
              </>
            )}
          </dl>

          {editing ? (
            <form
              className="edit-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (draft.trim()) void decide(decision?.verdict ?? "not_struck", draft.trim());
              }}
            >
              {handwritten ? (
                <textarea
                  // biome-ignore lint/a11y/noAutofocus: edit mode is entered deliberately
                  autoFocus
                  rows={8}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
                  aria-label="Transcription"
                />
              ) : (
                <input
                  // biome-ignore lint/a11y/noAutofocus: edit mode is entered deliberately
                  autoFocus
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
                  aria-label="Corrected value"
                />
              )}
              <button type="submit" disabled={!reviewerOk || saving}>
                Save
              </button>
              <button type="button" className="secondary" onClick={() => setEditing(false)}>
                Cancel
              </button>
            </form>
          ) : handwritten ? (
            <div className="actions">
              <button type="button" disabled={!reviewerOk || saving} onClick={startEdit}>
                {decision ? "Edit transcription" : "Transcribe"}
              </button>
            </div>
          ) : (
            <div className="actions">
              <button
                type="button"
                className="danger"
                disabled={!reviewerOk || saving}
                onClick={() => void decide("struck", item.text)}
              >
                Confirm struck
              </button>
              <button
                type="button"
                className="light"
                disabled={!reviewerOk || saving}
                onClick={() => void decide("not_struck", item.text)}
              >
                Not struck
              </button>
              <button
                type="button"
                className="light"
                disabled={!reviewerOk || saving}
                onClick={startEdit}
              >
                Edit value
              </button>
            </div>
          )}

          {saving && <p className="muted-small">Saving…</p>}
          {saveError && <p className="error">{saveError}</p>}

          {decision && (
            <p className="decision">
              {handwritten ? "Transcribed" : VERDICT_LABEL[decision.verdict]} by {decision.reviewer}
              {mine && (
                <>
                  {" "}
                  ·{" "}
                  <button type="button" className="link" onClick={() => void undo()}>
                    undo
                  </button>
                </>
              )}
            </p>
          )}

          <p className="footnote">keys: {handwritten ? "E" : "Y / N / E"} · ← → · − + 0 zoom</p>
        </div>
      </div>
    </>
  );
}
