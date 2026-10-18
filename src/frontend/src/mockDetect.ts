import type { DetectResult, StruckWord } from "./types";

const WORDS: StruckWord[] = [
  {
    page: 1,
    text: "NNE",
    bbox_frac: [0.18, 0.22, 0.27, 0.27],
    partial: false,
    final: true,
    confidence: 0.97,
  },
  {
    page: 1,
    text: "1012",
    bbox_frac: [0.52, 0.22, 0.63, 0.27],
    partial: false,
    final: true,
    confidence: 0.94,
  },
  {
    page: 1,
    text: "Fresh breeze",
    bbox_frac: [0.3, 0.41, 0.55, 0.46],
    partial: true,
    final: true,
    confidence: 0.71,
  },
  {
    page: 1,
    text: "48°",
    bbox_frac: [0.66, 0.58, 0.74, 0.63],
    partial: false,
    final: true,
    confidence: 0.9,
  },
  {
    page: 1,
    text: "rain",
    bbox_frac: [0.22, 0.74, 0.32, 0.79],
    partial: true,
    final: true,
    confidence: 0.64,
  },
];

const MARKDOWN = `| Hour | Wind | Barometer | Weather | Air temp |
|---|---|---|---|---|
| 4 | ~~NNE~~ N | ~~1012~~ 1014 | Overcast | 51° |
| 8 | N | 1015 | ~~Fresh breeze~~ Moderate breeze | 52° |
| 12 | NW | 1016 | Clear | ~~48°~~ 54° |
| 16 | NW | 1016 | Passing ~~rain~~ showers | 53° |`;

export function mockDetectResult(file: File): DetectResult {
  const isPdf = file.name.toLowerCase().endsWith(".pdf");
  return {
    filename: file.name,
    page_count: 1,
    page_sources: [isPdf ? "native" : "scanned"],
    words: WORDS,
    passages: ["NNE … 1012", "Fresh breeze", "48°", "rain"],
    markdown: MARKDOWN,
    clean_text: MARKDOWN.replace(/~~[^~]+~~ /g, ""),
    warnings: ["Mock result: the detection API is not connected yet."],
  };
}
