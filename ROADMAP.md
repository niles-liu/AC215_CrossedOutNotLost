# Roadmap

What is open for MS4, due Tue 12/1 at 10:00 PM ET, as of 2026-11-25, by owner. Rubric:
`milestone-guidelines/milestone4.md` (from the [course page](https://harvard-iacs.github.io/2026-AC215/milestone4/)).

MS4's bar: the app is deployment-ready locally. One command brings every service up, the frontend
works with the backend end to end, and nothing needs manual setup.

## Niles: backend and the cut

- **Cut** `milestone4` on 12/1 and put its full hash on Canvas.

## Wilson: tests, CI, containers, git and docs

- **Frontend Dockerfile**, and the API and web app in `docker-compose.yml`: one command, no manual
  config. Up by Sat 11/28.
- **Integration tests:** API, storage and detection together.
- **System tests:** upload, review and export through the running stack. The rubric asks for
  end-to-end tests of the frontend too, so at least one should drive the web app, not only the API.
- **Coverage:** `pytest-cov` in CI with a report, at least 50% on the API and backend.
- **Pipeline and git:** CI stays green, branches and PRs merged, `main` ready to cut on 11/30.
- **Application design doc:** wireframes from MS1/MS2 and the user flow, solution and technical
  architecture, data flow and sequence diagrams, API contract summary, code organization.
- **Test doc:** the testing strategy (what the unit, integration and system tests each cover,
  and why), the tools used (pytest, pytest-cov, Vitest), and how to run each suite locally.
- **README:** the app's components, setup, usage, and the local URLs.

## Vivian: frontend and presentation

- **Frontend on the API:** done in `vivian/frontend-api`, waiting on its PR. The batch list,
  review and export screens run on the review API, the mocks are gone, and the page zooms and pans
  like a map. The same PR fixes local uploads in Docker (`/app/_uploads` owned by `app`).
- **Usability pass:** loading, error and empty states on every screen (in the PR above; check
  each with the server stopped and with no batches), and a clean layout at desktop widths.
- **Demo:** a screenshot or short recording of the frontend working end to end (by Sun 11/29):
  upload, review, export. Commit it to `docs/evidence/` and link it from README.
- **MS4 deck**, presented on 12/1: 15 minutes to our TF, then Q&A. What we built, why, and
  what is next, with the repo open to show files when asked.

## Everyone: the Q&A

- The TF asks each of us about any part: code, configs, infrastructure, tests and design. "I
  didn't do that part" is not an accepted answer, so each of us walks through the others' work
  before 12/1.

## Cut

- Z0's hand-label audit: `src/labeling/` stays as tooling.
- A package release with fine-tuned weights: MS3's fine-tune did not beat the shipped model.
