import { useEffect, useRef, useState } from "react";
import { REVIEWER, ROWS_PER_PAGE, ROW_H, TOP, batchData } from "./mockBatches";
import type { Decision, ReviewItem, Verdict } from "./mockTypes";
import type { Batch } from "./types";

const PAGE_ROWS = Array.from({ length: ROWS_PER_PAGE }, (_, r) => r);

const VERDICT_LABEL: Record<Verdict, string> = {
  struck: "Confirmed struck",
  not_struck: "Not struck",
  edited: "Edited",
};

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

function PageMock({
  items,
  current,
  decisions,
  onSelect,
}: {
  items: ReviewItem[];
  current: ReviewItem;
  decisions: Record<string, Decision>;
  onSelect: (item: ReviewItem) => void;
}) {
  return (
    <div className="page-mock">
      {PAGE_ROWS.map((r) => (
        <div
          key={r}
          className="page-row"
          style={{ top: `${(TOP + r * ROW_H) * 100}%`, height: `${ROW_H * 100}%` }}
        >
          <span style={{ width: `${18 + ((r * 7) % 14)}%` }} />
          <span style={{ width: `${14 + ((r * 5) % 18)}%` }} />
        </div>
      ))}
      {items.map((it) => {
        const [x0, y0, x1, y1] = it.bbox_frac;
        const classes = [
          "strike-box",
          it.partial ? "partial" : "full",
          decisions[it.id] ? "decided" : "",
          it.id === current.id ? "current" : "",
        ];
        return (
          <button
            type="button"
            key={it.id}
            className={classes.join(" ").trim()}
            title={`${it.field}: "${it.struck}"`}
            onClick={() => onSelect(it)}
            style={{
              left: `${x0 * 100}%`,
              top: `${y0 * 100}%`,
              width: `${(x1 - x0) * 100}%`,
              height: `${(y1 - y0) * 100}%`,
            }}
          />
        );
      })}
    </div>
  );
}

interface Props {
  batch: Batch;
  batches: Batch[];
  decisions: Record<string, Decision>;
  onDecide: (itemId: string, decision: Decision | null) => void;
}

export default function ReviewQueue({ batch, batches, decisions, onDecide }: Props) {
  const { items } = batchData(batch);
  const [index, setIndex] = useState(() =>
    Math.max(
      0,
      items.findIndex((i) => !decisions[i.id]),
    ),
  );
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const keyHandler = useRef<(e: KeyboardEvent) => void>(() => {});

  const item = items[index];
  const decided = items.filter((i) => decisions[i.id]).length;

  function go(i: number) {
    setEditing(false);
    setIndex(Math.min(items.length - 1, Math.max(0, i)));
  }

  function decide(verdict: Verdict, value: string) {
    if (!item) return;
    onDecide(item.id, { verdict, value, reviewer: REVIEWER, at: new Date().toISOString() });
    setEditing(false);
    const pending = (i: ReviewItem) => i.id !== item.id && !decisions[i.id];
    const after = items.findIndex((i, n) => n > index && pending(i));
    const next = after !== -1 ? after : items.findIndex(pending);
    if (next !== -1) setIndex(next);
  }

  function startEdit() {
    if (!item) return;
    setDraft(decisions[item.id]?.value ?? item.replacement);
    setEditing(true);
  }

  keyHandler.current = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement).tagName;
    if (!item || editing || tag === "INPUT" || tag === "SELECT") return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (e.repeat && k !== "arrowleft" && k !== "arrowright") return;
    if (k === "y") decide("struck", item.replacement);
    else if (k === "n") decide("not_struck", item.struck);
    else if (k === "e") {
      e.preventDefault();
      startEdit();
    } else if (k === "arrowright") go(index + 1);
    else if (k === "arrowleft") go(index - 1);
  };

  useEffect(() => {
    const h = (e: KeyboardEvent) => keyHandler.current(e);
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  if (!item) return <p className="subtitle">Nothing flagged in {batch.name}.</p>;

  const decision = decisions[item.id];
  const pageItems = items.filter((i) => i.page === item.page);

  return (
    <>
      <div className="title-row">
        <h1>Review queue</h1>
        <BatchPicker batch={batch} batches={batches} view="review" />
      </div>
      <p className="subtitle">
        {decided} of {items.length} reviewed
        {decided === items.length && (
          <>
            {" "}
            · all done — <a href={`#/export/${batch.id}`}>go to export</a>
          </>
        )}
      </p>
      <div className="progress thin" style={{ marginBottom: 20 }}>
        <div style={{ width: `${(decided / items.length) * 100}%` }} />
      </div>

      <div className="review">
        <div className="card">
          <h2>
            Page {item.page} of {batch.pages}
          </h2>
          <PageMock
            items={pageItems}
            current={item}
            decisions={decisions}
            onSelect={(it) => go(items.indexOf(it))}
          />
        </div>

        <div className="card review-panel">
          <div className="item-nav">
            <button type="button" className="secondary" onClick={() => go(index - 1)}>
              ←
            </button>
            <span>
              Item {index + 1} of {items.length}
            </span>
            <button type="button" className="secondary" onClick={() => go(index + 1)}>
              →
            </button>
          </div>
          <div className="muted-small">field: {item.field}</div>

          <div className="word-card">
            <del>{item.struck}</del>
            <span className="replacement">{decision?.value ?? item.replacement}</span>
          </div>

          <dl className="item-facts">
            <dt>struck</dt>
            <dd>
              “{item.struck}” <span className="muted-small">p={item.p.toFixed(2)}</span>
            </dd>
            <dt>replacement</dt>
            <dd>“{item.replacement}”</dd>
            <dt>why flagged</dt>
            <dd className="muted">{item.reason}</dd>
          </dl>

          {editing ? (
            <form
              className="edit-form"
              onSubmit={(e) => {
                e.preventDefault();
                if (draft.trim()) decide("edited", draft.trim());
              }}
            >
              <input
                // biome-ignore lint/a11y/noAutofocus: edit mode is entered deliberately
                autoFocus
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
                aria-label="Corrected value"
              />
              <button type="submit">Save</button>
              <button type="button" className="secondary" onClick={() => setEditing(false)}>
                Cancel
              </button>
            </form>
          ) : (
            <div className="actions">
              <button
                type="button"
                className="danger"
                onClick={() => decide("struck", item.replacement)}
              >
                Confirm struck
              </button>
              <button
                type="button"
                className="light"
                onClick={() => decide("not_struck", item.struck)}
              >
                Not struck
              </button>
              <button type="button" className="light" onClick={startEdit}>
                Edit value
              </button>
            </div>
          )}

          {decision && (
            <p className="decision">
              {VERDICT_LABEL[decision.verdict]} by rev:{decision.reviewer} ·{" "}
              <button type="button" className="link" onClick={() => onDecide(item.id, null)}>
                undo
              </button>
            </p>
          )}

          <p className="footnote">keys: Y / N / E · ← →</p>
        </div>
      </div>
    </>
  );
}
