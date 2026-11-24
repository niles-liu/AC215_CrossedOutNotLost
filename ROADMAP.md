# Roadmap

What is open for MS4, due Tue 12/1 at 10:00 PM ET, as of 2026-11-24, by owner. Rubric:
`milestone-guidelines/milestone4.md`.

MS4's bar: the app is deployment-ready locally. One command brings every service up, the frontend
works with the backend end to end, and nothing needs manual setup.

## Niles: backend and the cut

- **Upload worker:** each uploaded file runs through detection once, and its result is saved with
  `page_words` so the export can rebuild the text as reviewed with `render_text`.
- **Review API:** batches, items, page images, decisions, undo and export, to the contract in
  `model/review.py`. Merged by Thu 11/26 so the frontend can move onto it.
- **Handwriting:** a "handwritten" choice at upload. With no model key set, those files skip the
  package and enter the queue as needing manual review. The model route is MS5.
- **Cut** `milestone4` on 12/1 and put its full hash on Canvas.

## Wilson: tests, CI, containers, git and docs

- **Frontend Dockerfile**, and the API and web app in `docker-compose.yml`: one command, no manual
  config. Up by Sat 11/28.
- **Integration tests:** API, storage and detection together.
- **System tests:** upload, review and export through the running stack.
- **Coverage:** `pytest-cov` in CI with a report, at least 50% on the API and backend.
- **Pipeline and git:** CI stays green, branches and PRs merged, `main` ready to cut on 11/30.
- **Application design doc:** wireframes from MS1/MS2 and the user flow, solution and technical
  architecture, data flow and sequence diagrams, API contract summary, code organization.
- **Test doc:** tools used and how to run each suite locally.
- **README:** the app's components, setup, usage, and the local URLs.

## Vivian: frontend and presentation

- **Frontend on the API:** the batch list, review and export screens move off `mockBatches.ts`.
- **Usability pass:** loading, error and empty states on every screen.
- **Demo:** a screenshot or short recording of the frontend working end to end (by Sun 11/29).
- **MS4 deck**, presented on 12/1.

## Cut

- Z0's hand-label audit: `src/labeling/` stays as tooling.
- A package release with fine-tuned weights: MS3's fine-tune did not beat the shipped model.
