# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-02. Each item has one owner; an
item with a backup passes to that person if it is not on track by its date. Notes under an item
come from a review of the repo on 11/1.

- **Niles:**
  - Training code that runs on a laptop, shaped like the class's model-training demo, with
    StrikeNet as the pretrained base, in three new pipeline stages, each a container run as
    `python -m pipeline.<stage> --in <dir> --out <dir>` on local folders:
    - `hwg`: fix G3's HWG split first, then HWG's crops and labels, also copied to
      `gs://ac215-group8-pipeline-data/training/hwg/` for Wilson's pipeline;
    - `train`: a fine-tune on HWG's labels, logged to W&B, with hyperparameter flags; writes
      `strike_verdict_cnn.onnx`, `metrics.json` and a `manifest.json` with the W&B run link, and
      logs offline without a key;
    - `score`: the model on HWG's validation part, never G3's test split.

    `python -m pipeline.train --smoke --out <dir>` (one epoch on 64 crops it draws itself, no
    `--in`) by Tue 11/3, for Wilson's toy run; all three containers by Thu 11/5; a real run by
    Sun 11/8.
  - Package work after the training, not graded (`pdf-strikethrough-detect` 0.15.0 or later):
    - a public builder for StrikeNet's network and a loader for the shipped weights, so `train`
      needs nothing private from the package (MS3's will use `cnn._build_torch_net`);
    - pages a malformed PDF loses with no warning, and a file MuPDF repairs while reading it
      raising `IndexError` mid-detection (the app answers it with a 422 meanwhile);
    - long thin pages that take minutes, in RapidOCR and in line finding (the app's narrow-page
      refusal stays meanwhile);
    - TIFF frames decoded only when read, warnings as `{code, page, message}`, and the CLI's
      doubled warnings and its tracebacks on some damaged images.
- **Wilson:**
  - MS2's leftover `uv run dvc push`, until `uv run dvc status -c` reports `data/ingest` in sync.
  - W&B: the team's project, its key in Secret Manager.
    - Note: name the project and the env vars the code reads (`WANDB_API_KEY`, `WANDB_PROJECT`).
      Vertex can't inject a secret as an env var, so the submit script fetches the key and passes
      it, with `GIT_COMMIT`. The evidence run must log online.
  - A Vertex AI custom training job (the image in Artifact Registry, a submit script, one run
    logged to W&B) on the toy run by Wed 11/4. CPU is enough for the 79k-parameter CNN, so no GPU
    quota.
    - Note: the course requires a README section on reproducing a training run (W&B setup, the
      job's configuration); nobody else owns it.
  - A Vertex AI Pipelines workflow, `hwg` → `train` → `score`, reusing Niles's containers and
    reading from GCS, end to end by Sun 11/8.
    - Note: the course also requires a README section on running the ML pipeline. A stage replaces
      `--out` by renaming a folder, which Vertex's `/gcs/` mount may refuse: run each stage on
      local folders and copy to and from GCS.
  - Cloud Run serving the API, reachable by the TF, by Wed 11/4, with redeploy steps in README and
    Cloud Logging in `MONITORING.md`. Give it 2 GiB, 2 vCPU, a concurrency of 2 and an 11-minute
    request timeout (a queued `/api/detect` can wait 300 s for the one ahead, then run 300 s). Its
    service account creates and deletes objects in the upload bucket (`roles/storage.objectUser`).
    Cloud Run takes at most 32 MiB per HTTP/1 request, below `/api/upload`'s 100 MB cap.
    - Note: the image listens on 8000 and Cloud Run expects 8080, so deploy with `--port 8000`.
    - Note: set `GCS_BUCKET` and `APP_ENV=production`. Without the bucket, uploads go into the
      container and vanish; the startup log says which storage it chose.
    - Note: README's deployment section says `app:app` (it is `src.backend.app:app`) and
      describes GKE. `MONITORING.md`'s filters and `monitoring/dashboard.json` are GKE's
      (`k8s_container`): move them to `cloud_run_revision`, or mark the dashboard MS5.
  - CI's GKE deploy, failing since 10/30: switch the job off until MS5, which grades continuous
    deployment, by Wed 11/4. The cause, for then: the latest `gcloud` crashes in
    `gke-gcloud-auth-plugin`, and the job never applies `k8s/`.
  - Evidence in `docs/evidence/`, linked from README: the W&B run, and a `curl` against Cloud Run.
- **Vivian:**
  - `API.md` for every endpoint, its `curl` examples run against Cloud Run, by Sun 11/8. Backup:
    Niles.
    - Note: "Production" still points at GKE (`kubectl get svc`). On Cloud Run an upload over
      32 MiB is refused before the app's 100 MB cap. `/api/upload` only stores the files and
      returns a placeholder batch until MS4's worker (`pages` counts a PDF as 3), so say so.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9. Backup:
    Niles.
    - Note: README's `uv sync` leaves out FastAPI (the `deploy` group), so `uv run pytest` fails;
      CI runs `uv sync --group deploy`. README never says how to start the app (`uv run uvicorn
      src.backend.app:app`, then `pnpm dev` in `src/frontend`), that uploads go to `_uploads/`
      without `GCS_BUCKET`, or that the first `/api/detect` takes minutes while models load.
  - The benchmark tab and `/api/metrics`: real numbers in place of the made-up
    `src/backend/sample_metrics.json`, by Sun 11/8. They are in the frontier benchmark's tables on
    the `frontier-benchmark-b1` branch (`git show origin/frontier-benchmark-b1:<path>`; its
    RESULTS.md defines each column): the four flagships at their best prompt from
    `benchmarks/frontier/results/test/results.csv`, and the package the app runs, 0.14.0, from
    the `P-app:0.14.0@0667f3f/P-native` and `/P-scan` rows of
    `benchmarks/frontier/results/p-app/results.csv`, on G2 (Senate bills) and G5 (handwriting),
    each labelled by its set. Niles adds package rows as he releases it, so keep the numbers in
    one data file that can be swapped without code changes, and reshape `ModelMetrics` and the
    charts to those columns. Rename the page's "Climate Data Rescue" header to the project's name.
    Niles reviews.
    - Note: the flagships' table is results 2, which supersedes the public results 1; use it. The
      flagships' best settings are the rows of RESULTS.md's "Every system at its best
      setting" table: `opus-5-5:R2:C2`, `gemini-4-argon:R5:C2-tiled`, `gpt-6-astra:R2:C2-tiled`,
      `grok-4-7:R2:C2`. Their seconds per page are `nan` in `results.csv`; take them from that
      table. `P-native` has no G5 row (handwriting has no PDF). One `dataset` field in
      `BenchmarkResponse` can't describe two sets, and rows keyed by model name collide across
      sets. Both CSVs start with a BOM: read them as `utf-8-sig`. The old name is also in
      `index.html`'s title and `app.py`'s.
  - The MS3 deck (`docs/slides/ms3/`) and README's "changes since MS2" section. Owners send her
    their figures and numbers by Sun 11/8.
    - Note: `docs/slides/ms3/` is empty; `ms2/main.tex` is the template. "Changes since MS2"
      compares against `milestone2` (34d5313): `git diff --stat origin/milestone2 main`.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker, the text as reviewed in the export (each
file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) and the package
release with the fine-tuned weights (Niles); the whole review API (batch list, items, page images,
decisions, undo, export) and its frontend, to the contract in `model/review.py` (Vivian); the
upload flow pointed at the real `/api/detect`; `pytest-cov` toward MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed.
