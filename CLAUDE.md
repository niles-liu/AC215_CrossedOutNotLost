# CLAUDE.md

## Project

AC215 project: a strikethrough-aware document reader. A scan or photo goes in; crossed-out words come back highlighted, with the clean text, and uncertain words go to human review (see README.md).
Application repo (not a publishable Python package). Python 3.14+, managed with uv. MIT licensed.

## Commands

### Backend (Python)
- Install: `uv sync --group deploy` (core, dev and the API's FastAPI, as CI; the tests need it) or `uv sync --all-groups` (everything)
- Run dev server: `uv run uvicorn src.backend.app:app --reload`
- Test: `uv run pytest`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Format check: `uv run ruff format --check .`
- Type check: `uv run mypy .`

### Frontend (TypeScript / React), from `src/frontend`
- `pnpm install`, `pnpm dev` (proxies the API to port 8000), `pnpm build`
- Biome: `pnpm lint` / `pnpm lint:fix`, `pnpm format` / `pnpm format:fix`

### Docker & K8s
- Docker build: `docker build -t climate-data-rescue .`
- K8s deploy: `kubectl apply -k k8s/`

## Dependency groups

- Default (`[project.dependencies]`): core runtime — numpy, pillow, scipy, onnxruntime
- `dev`: ruff (pinned 0.16.10), pytest, mypy — local development only
- `deploy`: gunicorn, uvicorn, fastapi and the detector (`pdf-strikethrough-detect[rapidocr]`) — production serving and the API tests
- `tracking`: wandb — experiment tracking (`src/pipeline/tracking.py`)
- `frontier`: provider SDKs (anthropic, google-genai, openai) — benchmark experiments

Add deps with `uv add <pkg>` (core) or `uv add --group <group> <pkg>`.

## Project structure

- `src/backend/` — Python FastAPI backend (`app.py`; `detection.py`, which `/api/detect` runs in a child process per file; `sample_metrics.json`)
- `src/frontend/` — TypeScript React frontend (Vite, Chart.js); built output goes to `src/frontend/dist/`
- `model/` — shared Pydantic data schemas (`metrics.py`; `review.py` and `detect.py`, which mirror `src/frontend/src/types.ts` key for key, pinned by `tests/test_contract.py`)
- `src/pipeline/` — the data pipeline, one container per stage but `printtrain`, which runs from `printed`'s (ingest, preprocess, baseline Z0, evaluate; and StrikeNet's fine-tune, hwg, printed and printtrain → train, its recipe chosen by `train.tune`, and `train.simulate`, which stopped recipe 3), each container with its own `pyproject.toml`, `uv.lock` and `Dockerfile`; Z0's chain orchestrated by `docker-compose.yml` at the root; stage contract and run commands in its `README.md`
- `src/labeling/` — Label Studio tooling for hand labels; Z0's audit, its one project, was cut, so nothing is owed
- `experiments/` — one committed log per experiment (`YYYY-MM-DD-<name>.md`): Z0's with its histogram, and the fine-tune's, every run's results, with its decision record (`-decisions.md`) beside it
- `samples/` — one-page pipeline run artifacts (UoS CC-BY 4.0)
- `benchmarks/frontier/` — frontier model comparison experiments (PLAN.md, PREREG.md); has its own pinned venv (`benchmarks/frontier/.venv`) and `requirements.txt`, separate from the project root
- `k8s/` — Kubernetes manifests (GKE Standard, zonal, LoadBalancer service, Kustomize base)
- `tests/` — pytest test suite
- `milestone-guidelines/` — AC215 course requirements (read-only reference)
- `ROADMAP.md` — open work for the current milestone, by owner; a finished item's decisions and results move to `experiments/`

## Conventions

- Line length: 100
- Ruff rules: E4, E7, E9, F (ignoring E741)
- Quote style: double quotes
- No comments unless the WHY is non-obvious
- Tests go in `tests/`, filenames `test_*.py`
- Detection is `pdf-strikethrough-detect` as released. A change to how detection works goes into
  the package and reaches this repo through a release, never as a workaround here

## Held-out data: never train or tune on it

The frontier benchmark's test data must never reach a model the project trains, tunes or selects:
- G0's dev, test and held-back seeds (`benchmarks/frontier/config/seeds.toml` on the
  `frontier-benchmark-b1` branch; the generator with other seeds is fine)
- BRESSAY's test split, all 199 pages (the benchmark's G5)
- bill versions published after G2's cutoff (2026-06-30): the bill label factory writes to its own
  directory and takes only earlier ones

G3's HWG split is fixed, and its crops set aside by document, before the first HWG training run.

HWG's validation writers and the `printed` check are spent for choosing a model: recipes 1 and 2
were judged on them, and recipe 3's plan made it the last attempt, so no new model is judged on
them (`experiments/2026-11-04-fine-tune.md`). A new fine-tune needs writers no model has been
judged on.

Z0's 40 pages are a test set too: from 10/27 nothing is trained, tuned or selected on them.

## Environment variables

Copy `.env.example` to `.env` (gitignored). Required API keys for frontier benchmarks:
`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY`, plus `GOVINFO_API_KEY` for G2.
Credential files (e.g. a GCP service-account JSON) go in `../secrets/`, outside the repo.
Uploads go to the bucket named by `GCS_BUCKET`; unset, they go to `UPLOAD_DIR` (default
`_uploads/`), so the app runs with no cloud credentials. On GKE the pod writes the bucket as the
`climate-data-rescue` KSA through Workload Identity; the node's own storage scope is read-only.
W&B runs (`src/pipeline/tracking.py`) read `WANDB_API_KEY` (the team's service-account key; unset,
runs log offline) and log to team `wilpappi-harvard-university` (in the
`wilpappi-harvard-university-org` organization, which W&B does not log to directly), project
`climate-data-rescue`; `WANDB_ENTITY` / `WANDB_PROJECT` override them.

## Pipeline

- Run: `GIT_COMMIT=$(git rev-parse HEAD) docker compose up --build`; stage details, data layout and
  local run commands in `src/pipeline/README.md`
- `DATA_DIR` env var overrides the data mount (default `./data`); set it when Docker can't access the project dir
- DVC tracks `data/ingest/` with GCS remote `gs://ac215-group8-pipeline-data`; push with `uv run dvc push`
- MS3's Vertex evidence run (Wilson's item in `ROADMAP.md`) runs the training stages unchanged: what each step needs, and what was checked in their images, is in `src/pipeline/README.md`'s "The training stages on Vertex AI". It reruns recipe 2 once and decides nothing

## Deployment

- Docker multi-stage build: builder installs deps with uv, final image runs as non-root `app` user
- Serves on port 8000 via gunicorn with one uvicorn worker; health endpoint at `/health`
- K8s manifests in `k8s/` target GKE Standard (zonal, 1x e2-standard-2, LoadBalancer service)
- Image registry: Artifact Registry at `us-central1-docker.pkg.dev/ac215-group8/climate-data-rescue/`
- Deploy: `bash deploy.sh` (builds, pushes, creates cluster if needed, applies k8s manifests)
- CI/CD: GitHub Actions (`.github/workflows/ci.yaml`) — lint, test, build on PRs; on push to main,
  applies all of `k8s/` with the image pinned to the commit
- CI deploy requires `GCP_SA_KEY` GitHub secret (the service account JSON contents)
- Secrets go in K8s Secrets (not committed), non-sensitive config in `k8s/configmap.yaml`
- Deploy deps are in the `deploy` group — never install `dev` in production images

## Frontier benchmark

`benchmarks/frontier/` has its own venv (setup in README.md) and pins
`pdf-strikethrough-detect==0.12.1`. Design in `PLAN.md`, rules in `PREREG.md`; status and next
steps in `benchmarks/frontier/README.md` on the `frontier-benchmark-b1` branch.
