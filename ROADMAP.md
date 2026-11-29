# Roadmap

What is left for MS4, due Tue 12/1 at 10:00 PM ET, as of 2026-11-29, by owner. Rubric:
`milestone-guidelines/milestone4.md` (from the [course page](https://harvard-iacs.github.io/2026-AC215/milestone4/)).

MS4 is graded in two places: the **repo**, from the `milestone4` branch, which holds the rubric's
deliverables, and the **deck**, our 15-minute talk to the TF on 12/1. Repo work lands on `main` by
Mon 11/30 so it can be cut on 12/1.

## Niles: submission

- **Cut** `milestone4` on 12/1 and put its full hash on Canvas.

## Wilson: repo

- **Compose:** the app in `docker-compose.yml`, so one command starts it with no manual config.
  The root image already builds the frontend and serves it with the API, and uploads work without
  `GCS_BUCKET`.
- **README:** the compose command and its local URL, and how to use the app: upload, review,
  export.
- **System test:** one test of the whole flow through the API: upload, review, export.
- **Coverage:** `pytest-cov` in CI with a report. `src/backend` and `model` are at 91% locally,
  over the 50% bar.
- **Application design doc:** wireframes from MS1/MS2 and the user flow, solution and technical
  architecture, data flow and sequence diagrams, API contract summary, code organization.
- **Test doc:** the testing strategy, the tools (pytest, pytest-cov, Vitest), and how to run each
  suite locally. It names the integration tests already there: the API with real detection
  (`test_detect.py`) and with storage too (`test_batches.py`).

## Vivian: deck

- **MS4 deck:** what we built, why, and what is next, with a screenshot or short recording of the
  frontend working end to end (upload, review, export). It need not be on the branch, and it can
  reuse the design doc's diagrams.
