# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-04. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, from checks of HWG and the shipped
model on 11/3, and from the training decisions of 11/4.

- **Niles:**
  - Training code that runs on a laptop, shaped like the class's model-training demo, with
    StrikeNet as the pretrained base, in three new pipeline stages, each a container run as
    `python -m pipeline.<stage> --in <dir> --out <dir>` on local folders. It stays in this repo
    until the fine-tune proves better (see the package work below). `hwg` is done (PR #24),
    `train` by Thu 11/5, `printed` by Sat 11/7; a real run on Vertex, through Wilson's pipeline
    and logged to W&B online, by Sun 11/8. All of it runs on a laptop's CPU in minutes: Vertex is
    only for the evidence run.
    - `hwg`: HWG (Zenodo 21560739, checked by md5) as the package's `crops.jsonl` and `crops/`,
      labelled `struck` or `clean`; the pipeline's run writes it to
      `gs://ac215-group8-pipeline-data/training/hwg/`, so no copy by hand. Split by writer
      (`src/pipeline/hwg/split_rule.toml`): GoBo's 40 writers 28/6/6, drawn within six strata of
      real strikes; written's 17 writers 9/4/4; all of ASAP to test, which gets no crops. The seed
      (8) and the drawn `split.json` are committed and never change (it is G3's split). Train is
      52,992 crops from 37 writers, val 11,554 from 10.
      - Note: only the synthetic, written and collected parts have images; IAM's rows in
        collected and all of SOW's are labels only. Synthetic is drawn from GoBo, and every clean
        GoBo crop in collected is byte-identical to a synthetic one, so GoBo's writers split
        jointly across both. Drop the `circled` crops outside test (a circle is not a strike
        through the word) and any image under both labels (3 pairs). HWG's crops are tight (ink
        fills ~95% of the height) where the package's are about half ink, so `hwg` sets paper of
        245 and up to white, which also removes a label cue (synthetic's struck crops have
        pure-white paper, their clean twins mostly don't), then pads 0.45 × the height above and
        below. `--dump-crops` can't measure this: it keeps only strike candidates, already
        resized.
    - `train`: `cnn._build_torch_net` from the pinned 0.14.0 with the shipped model's weights,
      fine-tuned on `hwg`'s training writers and logged to W&B (offline without a key), with flags
      for epochs, learning rate, batch, seed and `--limit`. Reads `hwg` and `printed`. Writes
      `strike_verdict_cnn.onnx` and its meta, a `metrics.json` scoring the shipped model and the
      new one on `hwg`'s validation writers (never G3's test writers) and on `printed`, and a
      `manifest.json` with the W&B run link, the inputs' hashes (`crops.jsonl` carries each
      crop's pixel hash), the seed and the commit. `--epochs 0` scores the shipped model alone:
      the smoke test and the baseline.
      - Note: the whole net trains, at a low learning rate (Adam, about 1e-4), with plain BCE: no
        class weights, since train is about half struck (each synthetic strike has its clean
        twin), though written alone is 90% struck. No augmentation, no early stopping and no
        recalibration, so nothing is chosen on the crops the comparison uses.
      - Note: both models keep the shipped thresholds (`p_hi` 0.85, `p_lo` 0.15); the new meta
        copies the shipped one but for `version`. Recalibrating is package work (below). AUC
        sits beside the thresholds, since fine-tuning on balanced data also moves the model's
        confidence.
      - Note: the shipped ONNX folds BatchNorm into its first three convs. Their weights go into
        `net.0`, `net.4` and `net.8` with each BatchNorm set to identity, which matches ONNX
        Runtime to 2e-5; a test checks that against the shipped file. Keep BatchNorm frozen while
        fine-tuning: in training mode it moves the logits by up to 19 at the first step. In eval
        mode the identity folds back on export, so the ONNX has the shipped file's shape; a test
        loads it with the package's own loader (`PDF_STRIKETHROUGH_MODEL_DIR`, which also points
        the app or the benchmark at a new model with no release) and checks it scores as torch
        did.
      - Note: its own `pyproject.toml` and container, as `hwg`'s, with torch from the CPU-only
        index (the default Linux wheel brings about 2 GB of CUDA), `onnx` for the export, and
        `tracking.py` copied into the image. CI also runs mypy.
      - What counts as beating the shipped model, fixed on 11/4 before any run. On the same crops,
        both models at p ≥ 0.85 (the share between the thresholds reported too), by source and
        class, never pooled across them (val is 96% synthetic), with a per-writer breakdown and
        AUC by source:
        - handwriting, on HWG's real validation crops: recall on real strikes (written's 384,
          GoBo's 33) is higher than the shipped model's, and the share of real clean words
          (written's 48, and synthetic's 5,544 clean crops, which are GoBo's own handwriting)
          called struck rises by at most 0.5 points;
        - print, on `printed`: recall on struck words and the share of live words called struck
          each within 1 point of the shipped model's, pooled, with each strike type reported.
    - `printed`: a printed check, for evaluation only. Pages from G0's generator (`bench/g0.py`
      on `frontier-benchmark-b1`, pinned at `70bc407`) with Niles's seed 20261104, a build the
      size of G0-dev, rendered at 200 dpi; each word cut with the package's `word_crop_px` from
      the generator's word box and labelled `struck` if it has a struck span (masked words left
      out), into `crops.jsonl` and `crops/` as `hwg` writes them, with the word's strike type
      and style. It doesn't block `train`.
      - Note: PREREG's "Held out from training" bars any model that later runs as an arm (the
        retrained package will) from training or tuning on G0's dev, test or held-back seeds,
        BRESSAY's test split (G5), G4's pages or bills published after G2's cutoff, and choosing
        the model counts as tuning. The generator with another seed is allowed: 20261104 is
        neither G0's dev seed (20261008) nor its test seed (20261009), its sha256 is not the
        held-back seed's, and nothing else in PREREG uses it. Train on printed crops only if the
        check shows print getting worse, and then from a seed other than the check's. Bills from
        before G2's cutoff and BRESSAY's training split are allowed too, but are more work: later.
  - Package work after the training, not graded (`pdf-strikethrough-detect` 0.15.0 or later):
    - once the fine-tune passes `train`'s rule above (handwriting better, print no worse),
      `train`'s builder and loader move into the package as public API, with the new weights
      and thresholds recalibrated on crops the comparison didn't use (MS4);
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
  - A Vertex AI Pipelines workflow, `hwg` and `printed` → `train`, reusing Niles's containers,
    end to end by Sun 11/8. Its run is the real training run, logged to W&B online.
    - Note: build the images with `--platform linux/amd64` and pass `GIT_COMMIT` to each step
      (PR #24 has `hwg`'s details). Linux greys about 1 in 60 of HWG's crops a level differently
      from a Mac; each crop's pixel hash records which a run used.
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
