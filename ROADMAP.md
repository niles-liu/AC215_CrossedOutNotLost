# Roadmap

What is still open for MS3 to MS5, as of 2026-11-01. Everyone must be able to explain every part at
each TF meeting.

## The project

Find struck-through values in NARA ship-logbook scans, starting with the dry-bulb column, link each
to its correction, and send low-confidence cells to human review. Detection builds on
`pdf-strikethrough-detect` (PyPI). Platform: GCP. Graders must be able to run the app without paid
services. The frontier benchmark (`frontier-benchmark-b1`) is the prompted-VLM baseline.

## Milestones

All due 10:00 PM ET; MS2–MS4 are a 15-minute TF presentation on a `milestoneN` branch.

| Due | Milestone | Asks for |
|---|---|---|
| Tue 10/20 | MS2 (14) | environment + screenshot · one-command containerized pipeline, `uv` per container · data versioning · baseline + experiment logs · app skeleton |
| Thu 11/12 | MS3 (18) | W&B · Vertex AI training and Pipelines · Cloud Run · Cloud Logging · documented, tested API |
| Tue 12/1 | MS4 (18) | design doc · front end wired to the API · CI · ≥50% coverage |
| Tue 12/15 | MS5 (24) | GKE + scaling demo · CD · ≥70% coverage · retraining behind a gate · video, blog, showcase 12/14 |

MS5's dates are the course site's as of 10/27; the `milestone-guidelines/` snapshot still has the
old ones. MS2 was submitted at `34d5313`.

## Open work

### MS3, due Thu 11/12

Each item has one owner. An item with a backup passes to that person if it is not on track by its
date, and anyone with too much says so at the next meeting, to hand it to Niles or Wilson.

- **Niles,** the model and the API behind it:
  - Training code that runs on a laptop: fix G3's HWG split first, then HWG ingest and a fine-tune
    with printed-ruling hard negatives from outside Z0's 40 pages, logged to W&B, writing the
    model and its metrics to Wilson's training contract. A real run by Sun 11/8.
  - Z1: commit the ruling filter and rerun Z0's cells, logged to W&B. Its settings were picked on
    those pages, so its score against the audit is optimistic.
  - G4's lead time, on his own time before MS4 starts:
    - The first six volumes' 120 pages are downloaded to `pages/` there, through the Catalog API
      (key in `.env` as `NARA_API_KEY`, 10,000 calls a month; `method/download_pages.py`, which
      takes the number of volumes per stratum). The other 18 volumes are fetched only if needed.
    - The strike-rate check, set up in `benchmarks/frontier/data/g4-candidates/` (git-ignored, on
      his laptop): 24 volumes drawn at random (12 pre-1941, 12 from 1941–1950, one per ship), 20
      random weather-table pages each. Work top-down, pre-1941 #1–3 then 1941–1950 #1–3, about an
      hour; per page, whether the dry-bulb column is legible and how many values are struck; per
      volume, y/n. Then a session works out how many pages G4-test needs for ~100 struck cells.
    - `selection.json` there holds the seed, the rules and the counts for G4's addendum. Two biases
      to state: volumes NARA never OCR'd are out, and so are pages whose headers it garbled.
  - Review Wilson's pipeline PRs for data paths and held-out leaks.
- **Wilson,** everything that runs on GCP:
  - MS2's leftover `uv run dvc push`, until `uv run dvc status -c` reports `data/ingest` in sync.
  - W&B: the team's project, its key in Secret Manager.
  - The training container's contract, by Fri 10/30 and his call: CLI arguments, GCS input and
    output, environment variables and output files. He builds the Vertex AI job on a toy run
    until Niles's training code lands. Niles's suggestions, to take or leave:
    - The other stages' shape: `python -m pipeline.train --in <dir> --out <dir>` plus
      hyperparameter flags, paths only; on Vertex the bucket is mounted at `/gcs/<bucket>/`.
    - Outputs: `strike_verdict_cnn.onnx` (the package's file name, so `PDF_STRIKETHROUGH_MODEL_DIR`
      loads it), `metrics.json`, and a `manifest.json` in the stages' format plus the W&B run link.
    - A smoke mode (`--epochs 1 --limit 64`) for the toy run and CI; until the code exists, a stub
      that writes the same three files.
    - Environment: `GIT_COMMIT`, `WANDB_API_KEY` from Secret Manager, `WANDB_PROJECT`; W&B offline
      without a key, so graders and CI can run it.
    - Scoring as its own stage, since baseline refuses any model but the shipped one: preprocess →
      train → score → evaluate.
    - Held-out guards: training refuses pages in `g4_ineligible.json` (exit 2), and evaluate scores
      HWG's validation part, never Z0's 40 pages or G3's test split.
  - A Vertex AI custom training job: the training image in Artifact Registry, a submit script and
    one reproducible run logged to W&B, on the toy run by Wed 11/4. New projects start with no GPU
    quota; request it this week if the CNN needs more than CPU.
  - A Vertex AI Pipelines workflow, preprocess → train → evaluate, reusing the stage containers
    and reading from GCS, end to end by Sun 11/8.
  - Cloud Run serving the API, reachable by the TF, by Wed 11/4: redeploy steps in README, Cloud
    Logging there and in `MONITORING.md`. Its service account must list, read and overwrite
    objects in the upload bucket, not only create them, or the review API answers 503. Give it
    2 GiB and 2 vCPU: the image runs one worker, a detection of a 40-megapixel page peaked at
    640 MB on a laptop, and a dense page took about 2 minutes on one laptop core. The worker
    holds at most 2 detections and answers 503 past that, so a concurrency of 2 makes Cloud Run
    add an instance instead; a detection can wait behind another of up to 300 s, so the request
    timeout wants 10 minutes. Cloud Run refuses an HTTP/1 request over 32 MiB, below
    `/api/upload`'s 100 MB cap.
  - CI's GKE deploy, failing as of 11/1, so GKE still serves the image from before #11:
    - `setup-gcloud` installs the latest `gcloud`, which crashes in `gke-gcloud-auth-plugin`
      (`'Credentials' object has no attribute 'private_key_id'`); pinning an earlier version is
      the likely fix.
    - The job only runs `kubectl set image`, so `k8s/deployment.yaml`'s new memory limits (1Gi
      request, 2Gi limit, which detection needs) never reach the cluster. Apply the manifests
      (`kubectl apply -k k8s/`) before the image, or the first real detection is killed at the
      old 512Mi.
  - Evidence in `docs/`: the W&B run, and a `curl` against Cloud Run.
  - Z0's audit: an independent pass over about a tenth of its cells, in his own Label Studio
    instance, for an agreement number. Backup labeller for the rest.
  - If there is time, `pytest-cov` in CI, ahead of MS4's 50%.
- **Vivian,** the labels, the review API and the deck:
  - Z0's audit: all 835 cells, exported to Niles by Thu 11/6. Backup: Wilson, not Niles, who has
    seen the 36 flags and would not label blind.
  - Its write-up: `z0-summary` and an experiment log in `experiments/`, presented in the deck, by
    Sun 11/8. Backup: Niles.
  - The rest of the review API (a batch's items, reading back its decisions, export) in place of
    `mockBatches.ts`, following Niles's two routes (layout under "Decided"). A draft PR by Wed
    11/4; if it is not close, it moves to MS4, since `/api/detect` is the API MS3 asks for.
    Backup: Niles. Still open in it:
    - Undo (the app's un-decide) needs `DELETE .../decisions/{item_id}` and a `Storage.delete`.
    - Read-back has to say whose decision the app shows when two reviewers decided one item.
    - Export guards against spreadsheet formulas: a value or batch name starting with `=`, `+`,
      `-` or `@`.
    - The mock's item ids built from `cloud_%` and `humidity_%` fail the id rule.
  - `/api/metrics`: results 1's published numbers in place of `src/backend/sample_metrics.json`,
    each labelled by its own set (no logbook set until G4). Niles reviews.
  - `API.md` for every endpoint, its `curl` examples run against Cloud Run, by Sun 11/8. Backup:
    Niles.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9. Backup:
    Niles.
  - The MS3 deck (`docs/slides/ms3/`) and README's "changes since MS2" section, which the rubric
    asks for. Owners send her their figures and numbers by Sun 11/8.
  - If there is time, the upload flow pointed at the real `/api/detect`, ahead of MS4.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

### Later

- **MS4:**
  - The frontier benchmark's G4: pick the pool, label it and run it, with the tables in
    `experiments/frontier-benchmark/`. Results 1 (B3) has been public since 10/19 (Zenodo
    10.5281/zenodo.23481018); results 2 (a scorer fix and B4) is held to go out with G4.
  - The review app wired to the API; design doc; coverage ≥50%.
- **MS5:** Pulumi, GKE scaling demo, retraining behind a gate, coverage ≥70%.

## Held-out data

Never train or tune on G0's dev, test or held-back seeds, BRESSAY's test split (G5), G4's pages,
bill versions after 2026-06-30, or, since 10/27, Z0's 40 audit pages (a test set; the trial
ruling filter's settings were picked on them on 10/24). G3's HWG split is fixed before
any HWG training. Pages listed in `src/pipeline/g4_ineligible.json` never join G4. G4's pages are
chosen and labelled by a person (PREREG.md, "G3 and G4"): the Claude models are arms, so no Claude
session picks, screens or labels them.

## Decided

- **Model code (10/23):** training lives in this repo; the package gets the trained model and any
  inference change, released to PyPI before the app uses them.
- **Z0's audit (10/27):** all 835 of Z0's cells are to be labelled, not its 36 flags and 100
  random ones. Each task shows the crop the CNN scored and the cell boxed in its rows. A digit
  written over another is not a strike, but is recorded. The labels are a test set: from 10/27
  nothing is trained, tuned or selected on the 40 pages.
- **G4's schema (10/27):** an overwrite is a state, not a strike type, and the strike types are
  HWG's nine, so G3 and G4 compare type by type (`src/labeling/configs/g4-cells.xml`, a draft
  until G4's addendum).
- **G4 and an app-dev set (10/27):** a person picks one pool of NARA pages, which is split at
  random, stratified by whether a page holds a struck cell (PREREG's quota), into G4-dev, G4-test
  and app-dev. App-dev is the app's NARA set for training and calibration; G4's pages stay held
  out.
- **K′ (10/27):** the SOW defines it through Old Weather: of the K cells holding a
  struck-and-rewritten value, K′ are those whose Old Weather transcription holds the struck value,
  and K″ remain with our flags. No Old Weather transcription has cell positions, so K′ will be
  counted from G4's own labels instead (each cell's live, struck and corrected values), with no Old
  Weather join. That redefines the SOW's K′; what it counts goes in G4's addendum.
- **G4 moves to MS4 (10/28):** MS3 does only its lead time (the key, the logbooks, the strike
  rate). PREREG sets no date for it; the "due MS3" in `benchmarks/frontier/README.md` on
  `frontier-benchmark-b1` predates this.
- **Z0's audit labellers and the review API (10/28):** as assigned under MS3, above.
- **Review API storage (10/31):** a batch is `batches/{id}/batch.json` and `items.json`; its
  decisions are `decisions/{batch}/{item}/{reviewer}.json`, one object per reviewer per item, so
  two reviewers never overwrite each other. Ids and reviewers are 1–64 letters, digits, `_` or
  `-`; reviewers are lowercased; the server dates each decision. Upload ids are UUIDv7s, so the
  list is newest first. Review items are test fixtures until upload runs the detector, and no
  demo batch comes from Z0's 40 pages (`samples/` holds one).
- **`/api/detect` (11/1):** the shipped model through `pdf-strikethrough-detect[rapidocr]`
  0.13.0, in the `deploy` group; the fine-tuned model replaces it through a PyPI release. Each
  file is detected in its own process, killed past 300 s, since a crafted PDF of a few KB, or a
  JPEG, can keep MuPDF or libjpeg busy for hours. The image runs one gunicorn worker, which
  detects one file at a time and holds at most 2. A request is at most 32 MB (Cloud Run's HTTP/1
  limit) and 5 pages, with at most 60 megapixels to render in all. The response follows the
  package: each kept candidate with its `final` verdict, StrikeNet's probability as `confidence`
  (null on a born-digital page), passages with their page and box, pages counted from 1.

## Open decisions

- **Which NARA logbooks feed the pool** (PREREG, on `frontier-benchmark-b1`, fixes NARA; UoS's US
  naval pages are used up). Niles's strike-rate check decides it. G4 wants about 100 struck cells
  in about 50 test pages; if strikes are rare, add the wet-bulb column or lower the target, in G4's
  addendum.
- **Who picks and labels the pool, and where:** G4's ~60 pages of boxes and values, before
  app-dev's, is on the order of 10 hours. With several labellers splitting the pages, one shared
  Label Studio instance beats laptops; the tenth that is double-labelled for agreement goes through
  a separate instance, since one instance shows every project to every account. G4's exported
  labels stay out of the pipeline's DVC remote.
- **Cell mapping (O5)** beyond UoS's annotated boundaries: hand templates, Label Studio boxes, or
  table detection trained on UoS.

## Risks

- **Printed ruling reads as strikes** (Z0, 10/18), and Z0's mid-band scores move with a sub-1%
  rescale.
- **Strikes may be too rare** on NARA's dry-bulb column to fill G4's struck cells (Z0's 36 flags
  held at most one by eye, and its unflagged cells are unchecked until the audit).
- **No transcription gives cell positions or flags strikes,** so O5 needs table detection.
- **The app pins the package from PyPI,** so anything it needs ships upstream first.
