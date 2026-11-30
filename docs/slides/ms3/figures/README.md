# MS3 figures

What each screenshot in the MS3 deck (`../main.tex`) shows. Slide numbers are the deck's page
numbers.

| File | Slide | What it shows |
|---|---|---|
| `wandb-train-run-crop.png` | 5 | The W&B overview of run `faithful-universe-5` (`ik1hh7ux`), the `train` stage as a Vertex AI custom job on 11/9: finished in 9m 27s, with its command, Python 3.14 and the worker's 2 CPUs. Cropped from [`docs/evidence/wandb-train-run.png`](../../../evidence/wandb-train-run.png). |
| `cloud-run-curl.png` | 9 | `curl -v` against the Cloud Run service's `/health`: HTTPS with Google's certificate, `HTTP/2 200` and `{"status":"ok"}`, on 2026-11-11 UTC. The slide shows the response's end. The same file as [`docs/evidence/cloud-run-curl.png`](../../../evidence/cloud-run-curl.png); the detect requests on that slide come from [`cloud-run-curl.txt`](../../../evidence/cloud-run-curl.txt). |
| `benchmark-tab.png` | source for 14 | The app's Benchmark tab on 11/14, run locally on `main` with the backend serving `src/backend/benchmark.json`: results 2 on US Senate bills, by misses. |
| `benchmark-tab-crop.png` | 14 | The same, cropped to the controls and the results table. |

As of MS3: the Benchmark tab and uploads use the live API. The batch list, review and export still run on
mock rows (`src/frontend/src/mockBatches.ts`) until MS4's review API, so the deck shows no
screenshot of them as if they were working.
