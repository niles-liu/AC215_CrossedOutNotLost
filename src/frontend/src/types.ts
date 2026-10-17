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
