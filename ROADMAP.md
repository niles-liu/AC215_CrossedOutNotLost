# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-01. Each item has one owner; an
item with a backup passes to that person if it is not on track by its date.

- **Niles:**
  - The review contract for flagged words, so Vivian can build the review endpoints: what an item
    is (a word from `/api/detect`), how an upload becomes a batch, the verdicts, and whose
    decision a read-back shows when two reviewers decided one item.
  - Training code that runs on a laptop: fix G3's HWG split first, then HWG ingest and a fine-tune
    with printed-ruling hard negatives from outside Z0's 40 pages, logged to W&B and writing to
    Wilson's training contract. A real run by Sun 11/8. The fine-tuned model reaches the app
    through a release of `pdf-strikethrough-detect`.
  - Z1: commit the ruling filter and rerun Z0's cells, logged to W&B.
  - Review Wilson's pipeline PRs for data paths and held-out leaks.
- **Wilson:**
  - MS2's leftover `uv run dvc push`, until `uv run dvc status -c` reports `data/ingest` in sync.
  - W&B: the team's project, its key in Secret Manager.
  - The training container's contract (due Fri 10/30), his call. Niles's suggestions, to take or
    leave: `python -m pipeline.train --in <dir> --out <dir>` plus hyperparameter flags; outputs
    `strike_verdict_cnn.onnx`, `metrics.json` and a `manifest.json` with the W&B run link; a
    smoke mode (`--epochs 1 --limit 64`) for the toy run and CI; W&B offline without a key;
    scoring as its own stage; evaluate scores HWG's validation part, never Z0's 40 pages or G3's
    test split.
  - A Vertex AI custom training job (the image in Artifact Registry, a submit script, one run
    logged to W&B) on the toy run by Wed 11/4. Request GPU quota now if the CNN needs more than
    CPU.
  - A Vertex AI Pipelines workflow, preprocess → train → evaluate, reusing the stage containers
    and reading from GCS, end to end by Sun 11/8.
  - Cloud Run serving the API, reachable by the TF, by Wed 11/4, with redeploy steps in README and
    Cloud Logging in `MONITORING.md`. Give it 2 GiB, 2 vCPU, a concurrency of 2 and a 10-minute
    request timeout. Its service account must list, read and overwrite objects in the upload
    bucket. Cloud Run takes at most 32 MiB per HTTP/1 request, below `/api/upload`'s 100 MB cap.
  - CI's GKE deploy, failing since 11/1: the latest `gcloud` crashes in `gke-gcloud-auth-plugin`
    (pin an earlier one), and the job only sets the image, so `k8s/`'s memory limits never reach
    the cluster (run `kubectl apply -k k8s/` first).
  - Evidence in `docs/`: the W&B run, and a `curl` against Cloud Run.
  - Z0's audit: an independent pass over about a tenth of its cells, in his own Label Studio
    instance, for an agreement number. Backup labeller for the rest.
  - If there is time, `pytest-cov` in CI, ahead of MS4's 50%.
- **Vivian:**
  - Z0's audit: all 835 cells, exported to Niles by Thu 11/6. Backup: Wilson.
  - Its write-up: `z0-summary` and an experiment log in `experiments/`, by Sun 11/8. Backup:
    Niles.
  - The rest of the review API in place of `mockBatches.ts`, once Niles posts the contract: a
    batch's items, reading back its decisions, undo (`DELETE` on a decision) and export, guarded
    against spreadsheet formulas. A draft PR by Wed 11/4; if it is not close, it moves to MS4.
    Backup: Niles.
  - `/api/metrics`: results 1's published numbers in place of `src/backend/sample_metrics.json`,
    each labelled by its set. Niles reviews.
  - `API.md` for every endpoint, its `curl` examples run against Cloud Run, by Sun 11/8. Backup:
    Niles.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9. Backup:
    Niles.
  - The MS3 deck (`docs/slides/ms3/`) and README's "changes since MS2" section. Owners send her
    their figures and numbers by Sun 11/8.
  - If there is time, the upload flow pointed at the real `/api/detect`.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.
