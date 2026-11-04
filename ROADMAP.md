# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-03. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, and from checks of HWG and the shipped
model on 11/3.

- **Niles:**
  - Training code that runs on a laptop, shaped like the class's model-training demo, with
    StrikeNet as the pretrained base, in two new pipeline stages, each a container run as
    `python -m pipeline.<stage> --in <dir> --out <dir>` on local folders. It stays in this repo
    until the fine-tune proves better (see the package work below). Both stages by Thu 11/5; a
    real run on Vertex, through Wilson's pipeline and logged to W&B online, by Sun 11/8.
    - `hwg`: HWG (Zenodo 21560739, checked by md5) as the package's `crops.jsonl` and `crops/`,
      labelled `struck` or `clean`, and copied to
      `gs://ac215-group8-pipeline-data/training/hwg/` for Wilson's pipeline. Split by writer
      (`src/pipeline/hwg/split_rule.toml`): GoBo's 40 writers 28/6/6, drawn within six strata of
      real strikes; written's 17 writers 9/4/4; all of ASAP to test, which gets no crops. Niles
      commits the seed, then the drawn `split.json`, before any training run on HWG, `--limit`
      runs included (it is G3's split).
      - Note: only the synthetic, written and collected parts have images; IAM's rows in
        collected and all of SOW's are labels only. Synthetic is drawn from GoBo, and every clean
        GoBo crop in collected is byte-identical to a synthetic one, so GoBo's writers split
        jointly across both. Drop the `circled` crops outside test (a circle is not a strike
        through the word) and any image under both labels (3 pairs). HWG's crops are tight (ink
        fills ~95% of the height) where the package's are about half ink, so `hwg` sets paper of
        245 and up to white, which also removes a label cue (synthetic's struck crops have
        pure-white paper, their clean twins mostly don't), then pads 0.45 × the height above and
        below. `--dump-crops` can't measure this: it keeps only strike candidates, already
        resized. Written is 90% struck: weight or subsample.
    - `train`: `cnn._build_torch_net` from the pinned 0.14.0 with the shipped model's weights,
      fine-tuned on the training writers and logged to W&B (offline without a key), with flags
      for epochs, learning rate, batch, seed and `--limit`. Writes `strike_verdict_cnn.onnx` and
      its meta, a `metrics.json` scoring the shipped model and the new one on the validation
      writers (never G3's test writers), and a `manifest.json` with the W&B run link, the inputs'
      hashes, the seed and the commit.
      - Note: the shipped ONNX folds BatchNorm into its first three convs. Their weights go into
        `net.0`, `net.4` and `net.8` with each BatchNorm set to identity, which matches ONNX
        Runtime to 2e-5; a test checks that against the shipped file. Keep BatchNorm frozen while
        fine-tuning: in training mode it moves the logits by up to 19 at the first step.
      - Note: before the first real run, write down what counts as beating the shipped model: on
        the real validation crops (written, and GoBo's real strikes), both models at fixed
        thresholds and by AUC. Report by source and class, never pooled (val is 94% synthetic),
        and don't calibrate thresholds on the crops the comparison uses.
  - Package work after the training, not graded (`pdf-strikethrough-detect` 0.15.0 or later):
    - once the fine-tune beats the shipped model on the validation writers and is no worse on a
      printed check from outside the benchmark (G0's generator with a fresh seed, or bills from
      before G2's cutoff; never G2, G5 or G3's test writers), `train`'s builder and loader move
      into the package as public API, with the new weights (MS4);
    - pages a malformed PDF loses with no warning, and a file MuPDF repairs while reading it
      raising `IndexError` mid-detection (the app answers it with a 422 meanwhile);
    - long thin pages that take minutes, in RapidOCR and in line finding (the app's narrow-page
      refusal stays meanwhile);
    - TIFF frames decoded only when read, warnings as `{code, page, message}`, and the CLI's
      doubled warnings and its tracebacks on some damaged images.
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
    - Note: the course requires a README section on reproducing a training run (W&B setup, the
      job's configuration); nobody else owns it.
  - A Vertex AI Pipelines workflow, `hwg` → `train`, reusing Niles's containers, end to end by
    Sun 11/8. Its run is the real training run, logged to W&B online.
    - Note: the course also requires a README section on running the ML pipeline. A stage replaces
      `--out` by renaming a folder, which Vertex's `/gcs/` mount may refuse: run each stage on
      local folders and copy to and from GCS.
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
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker, the text as reviewed in the export (each
file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) and the package
release with the fine-tuned weights, once they prove better (Niles); the whole review API (batch
list, items, page images, decisions, undo, export) and its frontend, to the contract in
`model/review.py` (Vivian); the upload flow pointed at the real `/api/detect`; `pytest-cov` toward
MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed. Also cut from MS3: a separate `score` stage (`train` scores both models, and
MS5's deploy gate is where one belongs) and `train --smoke`'s self-drawn crops (`--limit` covers
quick runs).
