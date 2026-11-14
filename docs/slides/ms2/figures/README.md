# MS2 figures

What each screenshot and chart in the MS2 deck (`../main.tex`) shows. Slide numbers are the
deck's page numbers.

## Deployment

| File | Slide | What it shows |
|---|---|---|
| `gcp.png` | 5 | The Google Cloud console's GKE workloads page: the `climate-data-rescue` deployment healthy, one of one replica ready. |
| `gke.png` | 5 | The cluster's one node VM, an e2-medium in us-central1-a. On the slide, a `curl` of `/health` returning `{"status":"ok"}` sits below it. |

MS2 served the app from GKE at `http://35.232.173.5`. MS3 moved it to Cloud Run and retired GKE
on 11/9, so neither screenshot shows what serves today ([`../../../README.md`](../../../README.md),
"Deployment").

## Baseline Z0

| File | Slide | What it shows |
|---|---|---|
| `z0-flag-ruling.png` | 13 | A dry-bulb cell the shipped CNN flags at 1.00: a printed table line through the digits, not a strike. |
| `z0-flag-clean.png` | 13 | A clean reading the CNN flags at 0.99. |
| `z0-flag-strike.png` | 13 | A reading with a bar through the zero, flagged at 0.98: at most one of the 36 flags looked like a real strike. |
| `z0-hist.png` | 14 | Z0's score histogram over 835 dry-bulb cells: 85.4% clear, 10.3% unsure, 4.3% flagged. From `experiments/2026-10-18-z0-uos.md`. |

The flags were judged by eye, not hand-labelled, so the deck gives no precision figure.

## App

| File | Slide | What it shows |
|---|---|---|
| `ms1-wireframe.png` | 15 | MS1's wireframe: batch dashboard, review queue and export, the three screens the app keeps. |
| `batch-dashboard.png` | 16 | The React batch dashboard. Uploads were real (`POST /api/upload` to FastAPI, then GCS); review and export ran on mock data. |
| `benchmark-tab.png` | not in the deck | MS2's Benchmark tab with placeholder numbers. MS3 replaced them with the frontier benchmark's results ([`../../ms3/figures/README.md`](../../ms3/figures/README.md)). |
