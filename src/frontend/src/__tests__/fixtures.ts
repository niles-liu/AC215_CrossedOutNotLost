import type { Batch, ReviewItem } from "../types";

export const BATCH: Batch = {
  id: "01a1a499fbe273a3a1391803005715d6",
  name: "page1.png",
  project: "Climate Data Rescue",
  pages: 1,
  status: "ready",
  processed: 1,
  autoAccepted: 1,
  queued: 1,
};

export function item(over: Partial<ReviewItem> = {}): ReviewItem {
  return {
    id: "p1-w1",
    batchId: BATCH.id,
    file: "page1.png",
    page: 1,
    text: "Thermometer",
    chars: "Thermometer",
    partial: false,
    bbox_frac: [0.5, 0.2, 0.9, 0.3],
    confidence: 0.5,
    detector: "unsure",
    decisions: [],
    ...over,
  };
}

export const json = (body: unknown, status = 200) => ({
  ok: status < 400,
  status,
  json: () => Promise.resolve(body),
  blob: () => Promise.resolve(new Blob([JSON.stringify(body)])),
});
