# CLAUDE.md

## Project

AC215 project: a strikethrough-aware document reader. A scan or photo goes in; crossed-out words come back highlighted, with the clean text, and uncertain words go to human review (see README.md).
Application repo (not a publishable Python package). Python 3.14+, managed with uv. MIT licensed.

## Commands

### Backend (Python)
- Install: `uv sync` (core + dev, uv's default) or `uv sync --all-groups` (everything)
- Run dev server: `uv run uvicorn src.backend.app:app --reload`
- Test: `uv run pytest`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Format check: `uv run ruff format --check .`
- Type check: `uv run mypy .`

### Frontend (TypeScript / React)
- Install: `cd src/frontend && pnpm install`
- Dev server: `cd src/frontend && pnpm dev` (proxies API to backend on port 8000)
- Build: `cd src/frontend && pnpm build`
- Lint (Biome): `cd src/frontend && pnpm lint`
- Lint fix: `cd src/frontend && pnpm lint:fix`
- Format (Biome): `cd src/frontend && pnpm format`
- Format fix: `cd src/frontend && pnpm format:fix`

### Docker & K8s
- Docker build: `docker build -t climate-data-rescue .`
- K8s deploy: `kubectl apply -k k8s/`

## Dependency groups

- Default (`[project.dependencies]`): core runtime — numpy, pillow, scipy, onnxruntime
- `dev`: ruff (pinned 0.16.10), pytest, mypy — local development only
- `deploy`: gunicorn, uvicorn, fastapi and the detector (`pdf-strikethrough-detect[rapidocr]`) — production serving and the API tests
- `frontier`: provider SDKs (anthropic, google-genai, openai) — benchmark experiments

Add deps with `uv add <pkg>` (core) or `uv add --group <group> <pkg>`.

## Project structure

- `src/backend/` — Python FastAPI backend (`app.py`; `detection.py`, which `/api/detect` runs in a child process per file; `sample_metrics.json`)
- `src/frontend/` — TypeScript React frontend (Vite, Chart.js); built output goes to `src/frontend/dist/`
- `model/` — shared Pydantic data schemas (`metrics.py`; `review.py` and `detect.py`, which mirror `src/frontend/src/types.ts` key for key, pinned by `tests/test_contract.py`)
- `src/pipeline/` — the data pipeline, one container per stage (ingest, preprocess, baseline Z0, evaluate), each with its own `pyproject.toml`, `uv.lock` and `Dockerfile`; orchestrated by `docker-compose.yml` at the root; stage contract and run commands in its `README.md`. `g4_ineligible.json` lists logbook pages that may never join the frontier benchmark's G4
- `experiments/` — one committed log per pipeline run (`YYYY-MM-DD-<name>.md` plus its histogram)
- `samples/` — one-page pipeline run artifacts (UoS CC-BY 4.0)
- `benchmarks/frontier/` — frontier model comparison experiments (PLAN.md, PREREG.md); has its own pinned venv (`benchmarks/frontier/.venv`) and `requirements.txt`, separate from the project root
- `k8s/` — Kubernetes manifests (GKE Standard, zonal, LoadBalancer service, Kustomize base)
- `tests/` — pytest test suite
- `milestone-guidelines/` — AC215 course requirements (read-only reference)
- `ROADMAP.md` — open work for the current milestone, by owner

## Conventions

- Line length: 100
- Ruff rules: E4, E7, E9, F (ignoring E741)
- Quote style: double quotes
- No comments unless the WHY is non-obvious
- Tests go in `tests/`, filenames `test_*.py`

## Held-out data: never train or tune on it

The frontier benchmark's test data must never reach a model the project trains, tunes or selects:
- G0's dev, test and held-back seeds (`benchmarks/frontier/config/seeds.toml`; the generator with
  other seeds is fine)
- BRESSAY's test split, all 199 pages (the benchmark's G5)
- G4's logbook pages, once chosen. They are chosen by a person, never by an arm, and labelled
  with no arm's output in view (`PREREG.md`, "G3 and G4"). Claude Opus 5.5, Sonnet 5.5, Haiku 5.5
  and Fable 5.1 are arms, so a Claude session never chooses G4's pages, screens them for strikes,
  or labels them
- bill versions published after G2's cutoff (2026-06-30): the bill label factory writes to its own
  directory and takes only earlier ones

G3's HWG split is fixed, and its crops set aside by document, before the first HWG training run.

Z0's 40 audit pages are a test set too: from 10/27 nothing is trained, tuned or selected on them,
and their 835 cells, once hand-labelled, score every version of the detector
(`src/labeling/README.md`).

## Environment variables

Copy `.env.example` to `.env` (gitignored). Required API keys for frontier benchmarks:
`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY`, plus `GOVINFO_API_KEY` for G2.
Credential files (e.g. a GCP service-account JSON) go in `../secrets/`, outside the repo.
Uploads go to the bucket named by `GCS_BUCKET` (set on GKE by `k8s/configmap.yaml`); unset, they
go to `UPLOAD_DIR` (default `_uploads/`), so the app runs with no cloud credentials.

## Pipeline

- `docker-compose.yml` orchestrates the four stages: ingest → preprocess → baseline → evaluate
- Run: `GIT_COMMIT=$(git rev-parse HEAD) docker compose up --build`
- `DATA_DIR` env var overrides the data mount (default `./data`); set it when Docker can't access the project dir
- DVC tracks `data/ingest/` with GCS remote `gs://ac215-group8-pipeline-data`; push with `uv run dvc push`
- Stage details, data layout and local run commands: `src/pipeline/README.md`
- `samples/` has one page's full trace through the pipeline (UoS CC-BY 4.0)

## Deployment

- Docker multi-stage build: builder installs deps with uv, final image runs as non-root `app` user
- Serves on port 8000 via gunicorn with one uvicorn worker; health endpoint at `/health`
- K8s manifests in `k8s/` target GKE Standard (zonal, 1x e2-medium, LoadBalancer service)
- Image registry: Artifact Registry at `us-central1-docker.pkg.dev/ac215-group8/climate-data-rescue/`
- Deploy: `bash deploy.sh` (builds, pushes, creates cluster if needed, applies k8s manifests)
- CI/CD: GitHub Actions (`.github/workflows/ci.yaml`) — lint, test, build on PRs; deploy to GKE on push to main
- CI deploy requires `GCP_SA_KEY` GitHub secret (the service account JSON contents)
- Secrets go in K8s Secrets (not committed), non-sensitive config in `k8s/configmap.yaml`
- Deploy deps are in the `deploy` group — never install `dev` in production images

## Frontier benchmark

The `benchmarks/frontier/` directory has its own isolated environment:
```bash
uv venv benchmarks/frontier/.venv --python 3.14
uv pip sync --python benchmarks/frontier/.venv benchmarks/frontier/requirements.txt
```
It pins `pdf-strikethrough-detect==0.12.1` from PyPI. See `PLAN.md` for experimental design and `PREREG.md` for the pre-registration protocol. Its status and next steps are in `benchmarks/frontier/README.md` on the `frontier-benchmark-b1` branch.
