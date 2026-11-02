# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-01. Each item has one owner; an
item with a backup passes to that person if it is not on track by its date.

- **Niles:**
  - The upload worker: after `/api/upload` answers, detection runs on each file in the
    background, saves the batch's items and page images, and fills in its counts. By Sun 11/8.
  - Training code that runs on a laptop, shaped like the class's model-training demo, with
    StrikeNet as the pretrained base: fix G3's HWG split first, then HWG ingest, a fine-tune with
    printed-ruling hard negatives from outside Z0's 40 pages, logged to W&B, and a stage scoring
    it on HWG's validation part (never Z0's 40 pages or G3's test split). Each stage is a
    container run as `python -m pipeline.<stage> --in <dir> --out <dir>`; train takes
    hyperparameter flags, writes `strike_verdict_cnn.onnx`, `metrics.json` and a `manifest.json`
    with the W&B run link, and logs offline without a key. Its `--smoke` mode (one epoch on 64
    crops it draws itself, so it needs no data) by Tue 11/3, for Wilson's toy run and CI; a real
    run by Sun 11/8.
- **Wilson:**
  - MS2's leftover `uv run dvc push`, until `uv run dvc status -c` reports `data/ingest` in sync.
  - W&B: the team's project, its key in Secret Manager.
  - A Vertex AI custom training job (the image in Artifact Registry, a submit script, one run
    logged to W&B) on the toy run by Wed 11/4. CPU is enough for the 79k-parameter CNN, so no GPU
    quota.
  - A Vertex AI Pipelines workflow, HWG ingest → train → evaluate, reusing Niles's training
    containers and reading from GCS, end to end by Sun 11/8.
  - Cloud Run serving the API, reachable by the TF, by Wed 11/4, with redeploy steps in README and
    Cloud Logging in `MONITORING.md`. Give it 2 GiB, 2 vCPU, a concurrency of 2 and a 10-minute
    request timeout, and keep its CPU allocated after a response (instance-based billing): the
    upload worker runs after `/api/upload` answers. Its service account must list, read and
    overwrite objects in the upload bucket. Cloud Run takes at most 32 MiB per HTTP/1 request,
    below `/api/upload`'s 100 MB cap.
  - CI's GKE deploy, failing since 10/30: the latest `gcloud` crashes in `gke-gcloud-auth-plugin`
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
  - The rest of the review API in place of `mockBatches.ts`, to the review contract at the top of
    `model/review.py`: a batch's items with their decisions, its page images, undo (`DELETE` on a
    decision) and export, guarded against spreadsheet formulas. A draft PR by Wed 11/4; if it is
    not close, it moves to MS4. Backup: Niles.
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
