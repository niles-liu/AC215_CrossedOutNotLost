# Roadmap

What is open for MS4, due Tue 12/1 at 10:00 PM ET, as of 2026-11-19. Broad for now; owners and
dates get filled in as the work is split. Rubric: `milestone-guidelines/milestone4.md`.

MS4's bar: the app is deployment-ready locally. One command brings every service up, the frontend
works with the backend end to end, and nothing needs manual setup.

## Build (through ~11/24)

- **Upload worker (Niles):** each uploaded file runs through detection once, and its result is
  saved with `page_words` so the export can rebuild the text as reviewed with `render_text`.
- **Review API and its frontend (Vivian):** batches, items, page images, decisions, undo and export,
  to the contract in `model/review.py`; the mocked batch list, review and export screens move onto it.
- **One-command local run:** the API and web app join `docker-compose.yml`, with their local URLs
  in the README.

## Prove it (~11/24 to 11/30)

- **End-to-end tests** of the upload, review and export flow, run in CI.
- **Coverage:** `pytest-cov` in CI, at least 50% on the API and backend.
- **Usability pass:** loading, error and empty states on every screen.
- **Application design doc:** wireframes and user flow, solution and technical architecture, data
  flow and sequence diagrams, API contract summary, code organization.
- **Test doc:** tools used and how to run each suite locally.
- **Demo:** a screenshot or short recording of the frontend working end to end.

## Submit (12/1)

- Cut `milestone4`, put its full hash on Canvas, and present the MS4 deck.

## Cut

- Z0's hand-label audit: `src/labeling/` stays as tooling.
- A package release with fine-tuned weights: MS3's fine-tune did not beat the shipped model.
