# Roadmap

The plan for MS2 to MS5, as of 2026-10-19. Everyone must be able to explain every part at each TF
meeting.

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

- **Niles:** nothing left. PR #4 (pipeline stages, Z0's log) is merged; the benchmark's results
  move to MS3.
- **Wilson:** UoS ingest to the layout in `src/pipeline/README.md`, under DVC with a GCS remote;
  `docker compose` running the stages; `samples/` with a run log; IAM; the screenshot; GKE write
  access to the uploads bucket; README's Deployment section (still describes EKS).
- **Vivian:** the deck. HWG is out (slides 9, 11–12); fill `\tbd` from Z0's log; the benchmark
  slide shows the package's dev free-arms results (`frontier-benchmark-b1`,
  `benchmarks/frontier/results/dev-free-arms/`). Merge it before `milestone2` is cut.
- **All:** walkthrough Monday, run-through Tuesday; move `milestone2` to the final `main` and submit
  its hash.

## Later

- **MS3:** the review API (detection, batches, decisions, export) in place of the frontend's mocks;
  HWG and a Vertex AI fine-tune once G3's split is fixed; W&B; Cloud Run, Cloud Logging and a
  Vertex AI Pipelines workflow; the logbook set G4 labelled; the frontier benchmark's B3 results,
  with their tables in `experiments/frontier-benchmark/`. Z0's next iterations: remove printed
  ruling before scoring, score at nearby scales, hand-label.
- **MS4:** the review app wired to the API; design doc; coverage ≥50%.
- **MS5:** Pulumi, GKE scaling demo, retraining behind a gate, coverage ≥70%.

## Held-out data

Never train or tune on G0's dev, test or held-back seeds, BRESSAY's test split (G5), G4's pages, or
bill versions after 2026-06-30. G3's HWG split is fixed before any HWG training. Pages listed in
`src/pipeline/g4_ineligible.json` never join G4.

## Open decisions

- **Where model code lives:** training here and inference upstream in the package, or everything
  in the package.
- **Logbook collection** beyond MS2's UoS pages. NARA's Catalog API needs a key from
  `Catalog_API@nara.gov`.
- **Cell mapping (O5)** beyond UoS's annotated boundaries: hand templates, Label Studio boxes, or
  table detection trained on UoS.
- **How K′ is measured**, before MS3.

## Risks

- **Printed ruling reads as strikes** (Z0, 10/18), and Z0's mid-band scores move with a sub-1%
  rescale.
- **No transcription gives cell positions or flags strikes,** so O5 needs table detection and K′
  may need redefining.
- **The app pins the package from PyPI,** so anything it needs ships upstream first.
