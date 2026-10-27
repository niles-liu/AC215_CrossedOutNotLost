# Roadmap

What is still open for MS3 to MS5, as of 2026-10-27. Everyone must be able to explain every part at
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

- **MS3:**
  - The review API (detection, batches, decisions, export) in place of the frontend's mocks. PR
    #5's JSON logs, `API.md` and `MONITORING.md` are on `main`, but `/api/detect` returns a mock,
    and `/api/metrics` serves placeholder numbers no run produced (`src/backend/sample_metrics.json`):
    swap in the benchmark's published results, labelled by their own sets (no logbook set until G4).
  - HWG and a Vertex AI fine-tune once G3's split is fixed, with hard negatives from outside Z0's
    40 pages; W&B; Cloud Run, Cloud Logging and a Vertex AI Pipelines workflow.
  - Z0's next iterations: remove printed ruling before scoring, score at nearby scales, and
    hand-label all 835 of its cells (`src/labeling/README.md`; who labels is open, below).
  - The frontier benchmark: label the logbook set G4 and run it, with the tables in
    `experiments/frontier-benchmark/`. Results 1 (B3) has been public since 10/19 (Zenodo
    10.5281/zenodo.23481018); results 2 (a scorer fix and B4) is held to go out with G4.
  - Left from MS2 (Wilson): `uv run dvc push`, so the GCS remote holds `data/ingest`; `uv run
    dvc status -c` says whether it is in sync.
- **MS4:** the review app wired to the API; design doc; coverage ≥50%.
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

## Open decisions

- **Who labels Z0's audit:** one person, or two independent passes (a Label Studio instance each)
  for an agreement number. Settle it before the first label.
- **Which NARA logbooks feed the pool** (PREREG, on `frontier-benchmark-b1`, fixes NARA; UoS's US
  naval pages are used up). First a person checks the strike rate: Z0's 36 flags held at most one
  strike by eye, and its unflagged cells are unchecked, while G4 wants about 100 struck cells in
  about 50 test pages. If strikes are rare, widen the columns or pick logbooks with more
  corrections. NARA's Catalog API needs a key from `Catalog_API@nara.gov`.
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
- **Strikes may be too rare** on NARA's dry-bulb column to fill G4's struck cells (Z0's 36 flags:
  at most one by eye).
- **No transcription gives cell positions or flags strikes,** so O5 needs table detection.
- **The app pins the package from PyPI,** so anything it needs ships upstream first.
