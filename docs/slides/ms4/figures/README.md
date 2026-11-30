# MS4 figures

What each screenshot shows. All four are of the app as built for MS4, run locally on `main` on
2026-11-29 (`docker compose up --build app`, `http://localhost:8000`), with
`samples/Tennessee-BB-43-1946-01_10.png` uploaded and reviewed as `vl`. They illustrate the primary
user flow in [`docs/design.md`](../../../design.md) and are on the MS4 deck's (`../main.tex`)
slides 4 to 6. Slide numbers are the deck's page numbers.

| File | Step | Slide | What it shows |
|---|---|---|---|
| `flow-1-upload.png` | 1, upload | 4 | The batch dashboard before any upload: the drop zone, the Handwritten option and the empty state "No batches yet. Upload a scan above to start." |
| `flow-2-processing.png` | 2, watch the batch | 4 | The sample just uploaded: its row reads "processing…". Pages and the bar stay at 0 until the file finishes, since a one-file batch goes from 0 to done in one step. |
| `flow-3-review.png` | 3, review | 5 | The review queue zoomed to 515%, the current word "SHEET" in the dashed box, the detector's call (not struck, p=0.01, partial) and the reviewer's decision "Not struck by vl · undo". All 39 flagged words reviewed. |
| `flow-4-export.png` | 4, export | 6 | Export + provenance: each word's final call (kept or struck) and who decided it, `detector` or `vl`, above the four downloads (clean text, Markdown, CSV, provenance JSON). |
