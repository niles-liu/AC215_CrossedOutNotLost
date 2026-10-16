# The package zero-shot on printed dev pages

`pdf-strikethrough-detect` 0.12.1, as released and untuned on these pages, against two free
baselines, on the frontier benchmark's 34 pilot pages: printed documents from its dev split, not
logbook cells. Nothing here calls a model or touches a test page; it is the harness scoring the
free arms offline, the same way it will score every model.

## What ran

- **Pages:** the pilot list in `config/dev_pages.json` (seed 20261013): 15 synthetic redline
  pages (G0-dev, 2 strike-free), 15 pages of two public redline documents (G1-dev, 2
  strike-free) and 4 pages of three US Senate bills (G2-dev, 1 strike-free).
- **Arms:** B-naive (PyMuPDF's plain text), B-pm4llm (`pymupdf4llm` markdown), P-native
  (`detect_pdf(path, method="vector")` on the PDF) and P-scan (the package's scanned path with
  RapidOCR, on a 200 dpi render of the page). The exact calls are in `PREREG.md`, Arms and inputs.
- **Scoring:** the benchmark's scorer, per struck or live sub-token (`PREREG.md`, Scoring).
  Leakage is struck text output as live; over-deletion is live text output marked, or left out.
- **Cost:** CPU-seconds per page, one onnxruntime thread, at GCP's n2-standard-2 on-demand price
  per vCPU-hour ($0.048559, `config/prices.toml`).

`results.csv` holds every metric per arm and set, `strata.csv` G0's per stratum. To reproduce, from
`benchmarks/frontier/`:

```bash
python -m bench plans draw
python -m bench arms run --stage pilot
python -m bench harness score pilot --partial   # the free arms only: no model has answered yet
python -m bench report tables pilot
```

## Results

| Arm | Set | Pages | Struck sub-tokens | Leakage | Over-deletion, marked | Over-deletion, absent | F1 | $ per 1,000 pages |
|---|---|---|---|---|---|---|---|---|
| B-naive | G0 | 15 | 1,021 | 100% | 0.0% | 0.0% | 0 | under $0.001 |
| B-naive | G1 | 15 | 262 | 100% | 0.0% | 0.0% | 0 | under $0.001 |
| B-naive | G2 | 4 | 279 | 100% | 0.0% | 0.0% | 0 | under $0.001 |
| B-pm4llm | G0 | 15 | 1,021 | 33.4% | 0.3% | 0.2% | 0.781 | $0.003 |
| B-pm4llm | G1, by construction | 15 | 262 | 0.0% | 0.0% | 2.2% | 0.983 | $0.003 |
| B-pm4llm | G2 | 4 | 279 | 0.0% | 0.0% | 0.0% | 1.000 | $0.004 |
| P-native | G0 | 15 | 1,021 | 16.7% | 0.8% | 0.0% | 0.893 | under $0.001 |
| P-native | G1, by construction | 15 | 262 | 0.0% | 0.0% | 0.0% | 1.000 | under $0.001 |
| P-native | G2 | 4 | 279 | 0.0% | 0.0% | 0.0% | 1.000 | under $0.001 |
| P-scan | G0 | 15 | 1,021 | 27.1% | 0.6% | 9.4% | 0.759 | $0.143 |
| P-scan | G1 | 15 | 262 | 11.1% | 1.8% | 3.3% | 0.751 | $0.137 |
| P-scan | G2 | 4 | 279 | 13.3% | 0.0% | 0.0% | 0.893 | $0.155 |

How to read it:
- **B-naive** shows the problem: plain text extraction passes every struck word through as live.
- **P-native's G0 leakage** sits in the two strike encodings the package declares it can't read
  (a line slanted over 2°, and U+0336 combining strokes, E5 and E6 in `strata.csv`); outside them
  it leaks 0.7%, 6 of 857 struck sub-tokens, 5 of them struck numbers beside their correction
  (S7).
- **G1's ground truth is the package's own detectors,** so P-native and B-pm4llm agree with it by
  construction there (`by_construction` in `results.csv`); those rows are not results.
- **P-scan** reads a render, not the PDF, and its OCR leaves some words out (G0's 9.4% absent),
  which is what the scanned path costs on clean print.
- **G2-dev** is 4 pages: a smoke test of the bill pipeline, too small to read a rate from.

## Data and code

Scored with the code in the commit that adds this folder, on the files below (sha256):

```
76cb70842053bb371cac585c9b48ea4a4ad4ed366a86c787d7a111690f1305ab  corpus_manifest.json
f9f97ff17ac537ae27f8e180d50dadf2a34b8d5b9b19f560e97ad552874dd9eb  requirements.txt
5a223140050bb3a305a41a3c1427e653786372ee68655f4ffd07189f5e2e8b00  config/dev_pages.json
949bd6719d4ee5d4cfdaa83570d1a590e4222aedadc4fbbb9833c9da88c83586  data/inputs/manifest.jsonl
f04e89c71d328b54fa2d2b07d0501513b3324e2f7783113539366c28c5849b02  data/gt/G0.jsonl
c7b2fe607b6313ab1c38ee45938211b7abb39f5e7402177e655f72f203f369fd  data/gt/G1.jsonl
ef353a078b82a0b2cbc2be139152dc57f52f0b1b2bfc9f811902e56d69881b17  data/gt/G2.jsonl
```

The package's fingerprint, recorded with every free-arm output: version 0.12.1, the shipped
StrikeNet ONNX `fac2c51baaa75ee782196bdfe7452638cb48c7deddb21163b1ac6a0a72ae4457`, model meta
`v3-corpus` with its confidence band at 0.15–0.85, and RapidOCR's PP-OCRv6 small detection and
recognition models.

## What comes next

The same pages with the four ladder models at R2 (stage B2's pilot), once the smoke tests have run
and `prereg-1` is tagged; then the prompt ladder, and the test run after `prereg-2`.
