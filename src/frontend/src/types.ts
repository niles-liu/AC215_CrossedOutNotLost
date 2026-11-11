export interface BenchmarkSet {
  id: string;
  name: string;
  description: string;
  pages: number;
  struck: number;
}

export interface ModelMetrics {
  system: string;
  provider: string;
  kind: "package" | "frontier";
  setting: string;
  arm: string;
  set: string;
  unmarked: number;
  leakage: number;
  over_marked: number;
  over_absent: number;
  f1: number;
  usd_per_1000_list: number;
  s_per_page: number;
}

export interface BenchmarkResponse {
  benchmark: string;
  source: string;
  date: string;
  sets: BenchmarkSet[];
  notes: string[];
  models: ModelMetrics[];
}

export interface Batch {
  id: string;
  name: string;
  project: string;
  pages: number;
  status: "processing" | "ready" | "failed";
  processed: number;
  autoAccepted: number;
  queued: number;
  error?: string | null;
}

// The review contract in model/review.py replaces ReviewItem, AutoCell and Verdict.
export interface ReviewItem {
  id: string;
  batchId: string;
  page: number;
  field: string;
  struck: string;
  replacement: string;
  p: number;
  reason: string;
  partial: boolean;
  bbox_frac: [number, number, number, number];
}

export interface AutoCell {
  page: number;
  field: string;
  value: string;
}

export type Verdict = "struck" | "not_struck" | "edited";

export interface Decision {
  verdict: Verdict;
  value: string;
  reviewer: string;
  at: string;
}

export interface StruckWord {
  page: number;
  text: string;
  chars: string;
  bbox_frac: [number, number, number, number];
  partial: boolean;
  final: boolean;
  confidence: number | null;
}

export interface Passage {
  page: number;
  text: string;
  bbox_frac: [number, number, number, number];
}

export interface DetectResult {
  filename: string;
  page_count: number;
  page_sources: ("native" | "scanned" | "blank")[];
  words: StruckWord[];
  passages: Passage[];
  markdown: string;
  clean_text: string;
  warnings: string[];
}
