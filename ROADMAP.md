# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-05. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, from checks of HWG and the shipped
model on 11/3, and from the training runs of 11/4, whose decisions and results are now in
`experiments/`.

- **Niles:**
  - PR #25 (`printed`, `printtrain` and `train`, a draft built on PR #24's `hwg`): release it once
    PR #24 merges, and merge both with a merge commit, not squash, since the experiment log cites
    commits on their branches.
    - Note: every run's results are in `experiments/2026-11-04-fine-tune.md`, and the decisions
      behind them, as written before each run, in `experiments/2026-11-04-fine-tune-decisions.md`.
      The fine-tune does not beat the shipped model under its rule, so the app keeps 0.14.0's
      weights. HWG's validation writers and `printed` are spent: no new model is judged on them.
  - Figures and numbers for Vivian's deck by Sun 11/8, from the experiment log.
  - Package work after the training, not graded (`pdf-strikethrough-detect` 0.15.0 or later):
    - pages a malformed PDF loses with no warning, and a file MuPDF repairs while reading it
      raising `IndexError` mid-detection (the app answers it with a 422 meanwhile);
    - long thin pages that take minutes, in RapidOCR and in line finding (the app's narrow-page
      refusal stays meanwhile);
    - TIFF frames decoded only when read, warnings as `{code, page, message}`, and the CLI's
      doubled warnings and its tracebacks on some damaged images;
    - fine-tuned weights, with `train`'s builder and loader as public API and thresholds
      recalibrated on crops the comparison didn't use, only once a fine-tune passes a rule on
      writers no model has been judged on (MS4 at the earliest).
      - Note: PREREG also allows training on bills from before G2's cutoff and on BRESSAY's
        training split, which are more work.
- **Wilson:**
  - MS2's leftover `uv run dvc push`, until `uv run dvc status -c` reports `data/ingest` in sync.
  - W&B: the key in Secret Manager.
    - Note: the project is set up: team `wilpappi-harvard-university`, project
      `climate-data-rescue`, runs started with `src/pipeline/tracking.py`'s `init_run`, which
      reads `WANDB_API_KEY` (and `WANDB_ENTITY` / `WANDB_PROJECT` to override). Secret Manager's
      API is not yet enabled on `ac215-group8`.
      Vertex can't inject a secret as an env var, so the submit script fetches the key and passes
      it, with `GIT_COMMIT`. The evidence run must log online.
  - A Vertex AI custom training job (the image in Artifact Registry, a submit script, one run
    logged to W&B) by Wed 11/4, on any small trainer image (the course's `model-training` demo
    will do): it proves Vertex, W&B and Secret Manager, and Niles's `train` image replaces it from
    Thu 11/5. CPU is enough for the 79k-parameter CNN, so no GPU quota.
    - Note: the `train` image is ready to replace it, checked on 11/5 (the pipeline item below).
    - Note: the course requires a README section on reproducing a training run (W&B setup, the
      job's configuration); nobody else owns it.
  - A Vertex AI Pipelines workflow, `hwg`, `printed` and `printtrain` → `train`, reusing Niles's
    containers, end to end by Sun 11/8. Its run is MS3's evidence run, logged to W&B online; the
    verdict on recipe 2 comes from Niles's run on his Mac (`experiments/2026-11-04-fine-tune.md`).
    It is the course's serverless training on Vertex AI, one run logged and reproducible, and its
    ML workflow on Vertex AI Pipelines (`milestone-guidelines/milestone3.md`).
    - Note: Niles's side is done. `src/pipeline/README.md`'s "The training stages on Vertex AI"
      has each step's image, command, inputs, outputs, environment, resources and exit codes, and
      what was checked on 11/5 at `cbd03f2`. The three images built for amd64; the data stages
      wrote the Mac's outputs in them; `train --steps 0` scored the shipped model exactly as the
      Mac did; and `train`'s tests passed in its image. Nothing in the stages needs changing.
    - Note: what's left, in order. Enable Secret Manager on `ac215-group8` and store the team's W&B
      key. Build the three images and push them to Artifact Registry. Write the submit script and
      the pipeline. Run it once, end to end. Put the W&B run in `docs/evidence/`. Write README's
      two sections (below and above).
    - Note, for whoever runs it, a Claude session included: the run is recipe 2's verdict run
      again, since `train`'s defaults are recipe 2. Its numbers go beside the Mac run's and decide
      nothing, so it runs once, and again only after a crash before `metrics.json` is written.
      Don't change a stage's code or `train`'s defaults, and don't run `tune` or `simulate`. A smoke
      test can pass `train` `--steps 0`, which trains nothing; no other flag. HWG's split, the
      held-out writers and the seeds are fixed (CLAUDE.md, "Held-out data").
    - Note: ask Niles only if a stage exits 2 for a reason its message doesn't fix, or fails some
      other way.
    - Note: build the images with `--platform linux/amd64` and pass `GIT_COMMIT` to each step
      (PR #24 has `hwg`'s details). A machine can grey a few of HWG's crops a level differently
      (arm64 Linux 1 in 60; amd64, emulated on a Mac, none), and `printtrain` rasterizes 6 crops
      differently on amd64; each crop's pixel hash records which a run used.
    - Note: the course also requires a README section on running the ML pipeline. A stage replaces
      `--out` by renaming a folder, which Vertex's `/gcs/` mount may refuse: run each stage on
      local folders and copy to and from GCS.
    - Note: the run writes `hwg`'s output to `gs://ac215-group8-pipeline-data/training/hwg/`, so no
      copy by hand, and the other stages' beside it.
    - Note: run the `train` step as a Vertex custom job, as the course's `ml-workflow` demo does,
      and the one run is the evidence for both the job and the pipeline.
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
  - CI's GKE deploy authenticates with `get-gke-credentials` now (the latest `gcloud` crashed in
    `gke-gcloud-auth-plugin`). Left for MS5, which grades continuous deployment: the job only
    sets the image and never applies `k8s/`.
  - Evidence in `docs/evidence/`, linked from README: the W&B run, and a `curl` against Cloud Run.
- **Vivian:**
  - `API.md` for every endpoint, its `curl` examples run against GKE, by Sun 11/8.
    - Note: `/api/upload` only stores the files and returns a placeholder batch until MS4's
      worker (`pages` counts a PDF as 3), so say so.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9.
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
    - Note: the fine-tune's results are in `experiments/2026-11-04-fine-tune.md`, as the MS2 deck
      cited Z0's log: all three recipes side by side, each run's tables, the search, recipe 3's
      simulation, the W&B runs, and how to rerun each. Numbers for the deck come from there.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker, the text as reviewed in the export (each
file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) and a package
release with fine-tuned weights, once a fine-tune proves better on writers no model has been judged
on (Niles; MS3's did not); the whole review API (batch list, items, page images, decisions, undo,
export) and its frontend, to the contract in `model/review.py` (Vivian); the upload flow pointed at
the real `/api/detect`; `pytest-cov` toward MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed. Also cut from MS3: a separate `score` stage (`train` scores both models, and
MS5's deploy gate is where one belongs) and `train --smoke`'s self-drawn crops (`--limit` covers
quick runs).
