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

export type PageSource = "native" | "scanned";

export interface StruckWord {
  page: number;
  text: string;
  bbox_frac: [number, number, number, number];
  partial: boolean;
  final: boolean;
  confidence: number;
}

export interface DetectResult {
  filename: string;
  page_count: number;
  page_sources: PageSource[];
  words: StruckWord[];
  passages: string[];
  markdown: string;
  clean_text: string;
  warnings: string[];
}
