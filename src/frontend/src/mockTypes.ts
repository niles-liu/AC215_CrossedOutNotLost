// The mock review screens' shapes, until they move onto the API's (types.ts).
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
