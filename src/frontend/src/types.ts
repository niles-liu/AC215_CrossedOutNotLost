export interface ModelMetrics {
  name: string;
  provider: string;
  type: string;
  accuracy: number;
  f1_score: number;
  precision: number;
  recall: number;
  latency_ms: number;
  cost_per_1k_pages: number;
}

export interface BenchmarkResponse {
  benchmark: string;
  date: string;
  dataset: string;
  num_pages: number;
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
