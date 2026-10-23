# Roadmap

What is still open for MS2 to MS5, as of 2026-10-19. Everyone must be able to explain every part at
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
| Fri 12/11 | MS5 (24) | GKE + scaling demo · CD · ≥70% coverage · retraining behind a gate · video, blog, showcase 12/10 |

## MS2: left to do

The rest of MS2 is on `main`: the four stages run with one command (`samples/compose.log`), Z0 is
logged in `experiments/`, and the app is live on GKE.

- **Wilson:**
  - `uv run dvc push`, so the GCS remote holds `data/ingest` (PR #6 left it unchecked); then
    `uv run dvc status -c` should report it in sync.
  - A real screenshot of the running instances, in the deck and the repo: slide 5 shows typed
    `kubectl` output.
  - Check that the GKE app can write to the uploads bucket, with one upload at
    `http://35.232.173.5`.
- **Vivian, the deck (`vivian/ms2-slides`):**
  - Slide 5's `kubectl get svc` line runs past its box, and slide 10's bucket URL past the slide.
  - Slide 16's "7–11 CPU-seconds" has no source in the repo: cite one or drop it.
  - Merge it into `main` by PR, adding `docs/slides/` to README's Project Structure.
- **All:** run-through Tuesday; then move `milestone2` to `main`'s final commit and submit that
  hash on Canvas.

## Later

- **MS3:**
  - The review API (detection, batches, decisions, export) in place of the frontend's mocks. PR #5
    (JSON logs for Cloud Logging, a mock `/api/detect`, `API.md`, `MONITORING.md`) is a start; it
    conflicts with `main` and re-adds `model/detect.py`, which `main` dropped.
  - HWG and a Vertex AI fine-tune once G3's split is fixed; W&B; Cloud Run, Cloud Logging and a
    Vertex AI Pipelines workflow.
  - Z0's next iterations: remove printed ruling before scoring, score at nearby scales,
    hand-label (Label Studio, `src/labeling/`: Z0's 36 flags and 100 random unflagged cells).
  - The frontier benchmark: label the logbook set G4 and run it, with the tables in
    `experiments/frontier-benchmark/`. Results 1 (B3) has been public since 10/19 (Zenodo
    10.5281/zenodo.23481018); results 2 (a scorer fix and B4) is held to go out with G4.
- **MS4:** the review app wired to the API; design doc; coverage ≥50%.
- **MS5:** Pulumi, GKE scaling demo, retraining behind a gate, coverage ≥70%.

## Held-out data

Never train or tune on G0's dev, test or held-back seeds, BRESSAY's test split (G5), G4's pages, or
bill versions after 2026-06-30. G3's HWG split is fixed before any HWG training. Pages listed in
`src/pipeline/g4_ineligible.json` never join G4. G4's pages are chosen and labelled by a person
(PREREG.md, "G3 and G4"): the Claude models are arms, so no Claude session picks, screens or labels
them.

## Decided

- **Model code (10/23):** training lives in this repo; the package gets the trained model and any
  inference change, released to PyPI before the app uses them.

## Open decisions

- **Which NARA logbooks become G4** (PREREG fixes NARA; UoS's US naval pages are used up). NARA's
  Catalog API needs a key from `Catalog_API@nara.gov`.
- **Cell mapping (O5)** beyond UoS's annotated boundaries: hand templates, Label Studio boxes, or
  table detection trained on UoS.
- **How K′ is measured**, before MS3.

## Risks

- **Printed ruling reads as strikes** (Z0, 10/18), and Z0's mid-band scores move with a sub-1%
  rescale.
- **No transcription gives cell positions or flags strikes,** so O5 needs table detection and K′
  may need redefining.
- **The app pins the package from PyPI,** so anything it needs ships upstream first.
