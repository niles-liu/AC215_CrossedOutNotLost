import type { AutoCell, ReviewItem } from "./mockTypes";
import type { Batch } from "./types";

export const MODEL_VERSION = "strikenet-cs v0.3";
export const DATA_VERSION = "dvc@a41f";
export const REVIEWER = "VL";
export const PROJECT = "Bee Survey 2026";

export const INITIAL_BATCHES: Batch[] = [
  {
    id: "site-04-jun",
    name: "Site 04, Jun",
    project: PROJECT,
    pages: 12,
    status: "ready",
    processed: 1,
    autoAccepted: 812,
    queued: 41,
  },
  {
    id: "site-07-jul",
    name: "Site 07, Jul",
    project: PROJECT,
    pages: 5,
    status: "ready",
    processed: 1,
    autoAccepted: 604,
    queued: 12,
  },
  {
    id: "site-11-aug",
    name: "Site 11, Aug",
    project: PROJECT,
    pages: 9,
    status: "processing",
    processed: 0.55,
    autoAccepted: 320,
    queued: 0,
  },
  {
    id: "site-02-aug",
    name: "Site 02, Aug",
    project: PROJECT,
    pages: 8,
    status: "processing",
    processed: 0.15,
    autoAccepted: 168,
    queued: 0,
  },
];

type Rng = () => number;

function mulberry32(seed: number): Rng {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash(s: string) {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return h >>> 0;
}

const int = (rng: Rng, lo: number, hi: number) => lo + Math.floor(rng() * (hi - lo + 1));
const pick = <T>(rng: Rng, xs: T[]) => xs[Math.floor(rng() * xs.length)] as T;

const FIELDS: { name: string; gen: (rng: Rng) => string }[] = [
  { name: "bee_count", gen: (r) => String(int(r, 5, 40)) },
  {
    name: "species",
    gen: (r) => pick(r, ["B. bor.", "B. imp.", "B. vag.", "B. terr.", "A. mell."]),
  },
  { name: "temp_C", gen: (r) => String(int(r, 12, 31)) },
  { name: "time", gen: (r) => `${String(int(r, 8, 16)).padStart(2, "0")}:${int(r, 0, 5)}0` },
  { name: "cloud_%", gen: (r) => String(int(r, 0, 10) * 10) },
  { name: "wind_kph", gen: (r) => String(int(r, 0, 25)) },
  { name: "humidity_%", gen: (r) => String(int(r, 8, 19) * 5) },
  { name: "flowers", gen: (r) => pick(r, ["clover", "lavender", "thistle", "heather", "borage"]) },
];

const REASONS = ["ruled line", "low confidence", "overwritten digit", "ink bleed"];

export const ROWS_PER_PAGE = 18;
export const ROW_H = 0.05;
export const TOP = 0.04;

export function fieldBox(fieldIndex: number): [number, number, number, number] {
  const row = 1 + fieldIndex * 2;
  return [0.4, TOP + row * ROW_H - 0.005, 0.72, TOP + (row + 1) * ROW_H + 0.005];
}

export interface BatchData {
  items: ReviewItem[];
  autos: AutoCell[];
}

const cache = new Map<string, BatchData>();

export function batchData(batch: Batch): BatchData {
  const key = `${batch.id}:${batch.status}`;
  const hit = cache.get(key);
  if (hit) return hit;

  const rng = mulberry32(hash(batch.id));
  const slots: { page: number; f: number }[] = [];
  for (let page = 1; page <= batch.pages; page++) {
    for (let f = 0; f < FIELDS.length; f++) slots.push({ page, f });
  }
  const shuffled = slots
    .map((s) => ({ s, k: rng() }))
    .sort((a, b) => a.k - b.k)
    .map(({ s }) => s);
  const flagged = new Set(
    shuffled.slice(0, batch.status === "ready" ? batch.queued : 0).map((s) => `${s.page}:${s.f}`),
  );

  const items: ReviewItem[] = [];
  const autos: AutoCell[] = [];
  for (let page = 1; page <= batch.pages; page++) {
    FIELDS.forEach(({ name, gen }, f) => {
      const value = gen(rng);
      if (!flagged.has(`${page}:${f}`)) {
        autos.push({ page, field: name, value });
        return;
      }
      let struck = gen(rng);
      while (struck === value) struck = gen(rng);
      const p = Math.round((0.35 + rng() * 0.6) * 100) / 100;
      const partial = p < 0.5;
      items.push({
        id: `${batch.id}-p${page}-${name}`,
        batchId: batch.id,
        page,
        field: name,
        struck,
        replacement: value,
        p,
        reason: partial ? "partial strike" : pick(rng, REASONS),
        partial,
        bbox_frac: fieldBox(f),
      });
    });
  }

  const data = { items, autos };
  cache.set(key, data);
  return data;
}
