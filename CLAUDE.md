# CLAUDE.md

## Project

AC215 project: a strikethrough-aware document reader. A scan or photo goes in; crossed-out words come back highlighted, with the clean text, and uncertain words go to human review (see README.md).
Application repo (not a publishable Python package). Python 3.14+, managed with uv. MIT licensed.

## Commands

### Backend (Python)
- Install: `uv sync --group deploy` (core, dev and the API's FastAPI, as CI; the tests need it) or `uv sync --all-groups` (everything)
- Run dev server: `uv run uvicorn src.backend.app:app --reload`
- Test: `uv run pytest`
- Test with coverage, as CI: `uv run pytest --cov=src/backend --cov=model --cov-report=term-missing --cov-report=xml --cov-fail-under=70`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Format check: `uv run ruff format --check .`
- Type check: `uv run mypy .`

### Frontend (TypeScript / React), from `src/frontend`
- `pnpm install`, `pnpm dev` (proxies the API to port 8000), `pnpm build`
- Biome: `pnpm lint` / `pnpm lint:fix`, `pnpm format` / `pnpm format:fix`

### Docker, GKE & Cloud Run
- Run the app: `docker compose up --build app` (http://localhost:8000; stop with `docker compose down app`, since the service is behind a profile)
- Docker build: `docker build -t climate-data-rescue .`
- Deploy: `bash deploy.sh` (Cloud Build → Artifact Registry → the GKE cluster from `k8s/`, then Cloud Run from `cloudrun/service.yaml`)
- Cluster access: `gcloud container clusters get-credentials climate-data-rescue --zone us-central1-a` (needs `gke-gcloud-auth-plugin`, in `$(gcloud info --format='value(installation.sdk_root)')/bin`)
- Scale by hand: `kubectl scale deployment/climate-data-rescue --replicas=N`

### Vertex AI (the training pipeline), from the repo root
- Images: `gcloud builds submit --config src/pipeline/vertex/cloudbuild.yaml --substitutions _TAG=$(git rev-parse HEAD) .`
- Submit: `uv run --project src/pipeline/vertex python -m src.pipeline.vertex.submit [--train-args "--steps 0"] [--wait]`
- Test: `uv run --project src/pipeline/vertex pytest tests/pipeline/test_vertex.py`
- Automatic: `.github/workflows/retrain.yaml` builds and submits on a push to main that touches the training stages or their data files; by hand, `gh workflow run retrain.yaml [-f train_args="--steps 0"]`

## Dependency groups

- Default (`[project.dependencies]`): core runtime — numpy, pillow, scipy, onnxruntime, pydantic
- `dev`: ruff (pinned 0.16.10), pytest, pytest-cov, mypy, httpx, the detector, dvc — local development only
- `deploy`: gunicorn, uvicorn, fastapi and the detector (`pdf-strikethrough-detect[rapidocr]`) — production serving and the API tests
- `tracking`: wandb — experiment tracking (`src/pipeline/tracking.py`)
- `frontier`: provider SDKs (anthropic, google-genai, openai) — benchmark experiments

Add deps with `uv add <pkg>` (core) or `uv add --group <group> <pkg>`.

## Project structure

- `src/backend/` — Python FastAPI backend (`app.py`; `detection.py`, which `/api/detect` runs in a child process per file; `leases.py`, which replica runs each upload batch; `benchmark.json`, the benchmark tab's numbers)
- `src/frontend/` — TypeScript React frontend (Vite); built output goes to `src/frontend/dist/`
- `model/` — shared Pydantic data schemas (`metrics.py`; `review.py` and `detect.py`, which mirror `src/frontend/src/types.ts` key for key, pinned by `tests/test_contract.py`)
- `src/pipeline/` — the data pipeline, one container per stage (ingest, preprocess, baseline Z0, evaluate), each with its own `pyproject.toml`, `uv.lock` and `Dockerfile`; orchestrated by `docker-compose.yml` at the root (which also holds the `app` service, behind a profile); stage contract and run commands in its `README.md`. The training stages (`hwg`, `printed`, `printtrain`, `train`) and the gate after them (`train.gate`, which publishes a model only if it beats the shipped one) chain on Vertex AI Pipelines through `src/pipeline/vertex/` (KFP pipeline, submit script, the in-container step wrapper and its Cloud Build config)
- `src/labeling/` — Label Studio tooling for hand labels; Z0's audit, its one project, was cut, so nothing is owed
- `experiments/` — one committed log per experiment (`YYYY-MM-DD-<name>.md`): Z0's with its histogram, and the fine-tune's, every run's results, with its decision record (`-decisions.md`) beside it
- `samples/` — one-page pipeline run artifacts (UoS CC-BY 4.0)
- `benchmarks/frontier/` — frontier model comparison experiments (PLAN.md, PREREG.md); has its own pinned venv (`benchmarks/frontier/.venv`) and `requirements.txt`, separate from the project root
- `cloudrun/` — the Cloud Run service spec (`service.yaml`), what `deploy.sh` and CI apply
- `k8s/` — the GKE manifests (kustomize), what `deploy.sh` and CI apply to the cluster `climate-data-rescue`
- `docs/design.md`, `docs/testing.md` — MS4's application design document and test documentation
- `docs/evidence/` — the scaling demo's log and screenshot (`gke-scaling.txt`, `.png`) and MS3's screenshots (the W&B run, a curl against Cloud Run), linked from README
- `tests/` — pytest test suite (`test_system.py` is the system test: upload, review, export)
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

The retraining workflow's runs (`.github/workflows/retrain.yaml`) are judged by the gate on those
same spent sets, so a pass there chooses nothing. A model the gate publishes is released only
after a person checks it on writers no model has been judged on. Nothing releases one
automatically.

Z0's 40 pages are a test set too: from 10/27 nothing is trained, tuned or selected on them.

## Environment variables

Copy `.env.example` to `.env` (gitignored). Required API keys for frontier benchmarks:
`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY`, plus `GOVINFO_API_KEY` for G2.
Credential files (e.g. a GCP service-account JSON) go in `../secrets/`, outside the repo.
Uploads go to the bucket named by `GCS_BUCKET`; unset, they go to `UPLOAD_DIR` (default
`_uploads/`), so the app runs with no cloud credentials. On Cloud Run the service writes the bucket
as `climate-data-rescue-run@ac215-group8.iam.gserviceaccount.com` and reads `API_KEYS` from the
Secret Manager secret `climate-data-rescue-api-keys`; `deploy.sh` grants both.
W&B runs (`src/pipeline/tracking.py`) read `WANDB_API_KEY` (the team's service-account key; unset,
runs log offline) and log to team `wilpappi-harvard-university` (in the
`wilpappi-harvard-university-org` organization, which W&B does not log to directly), project
`climate-data-rescue`; `WANDB_ENTITY` / `WANDB_PROJECT` override them.

## Pipeline

- Run: `GIT_COMMIT=$(git rev-parse HEAD) docker compose up --build`; stage details, data layout and
  local run commands in `src/pipeline/README.md`
- `DATA_DIR` env var overrides the data mount (default `./data`); set it when Docker can't access the project dir
- DVC tracks `data/ingest/` with GCS remote `gs://ac215-group8-pipeline-data`; push with `uv run dvc push`
- MS3's Vertex evidence run ran the training stages unchanged: what each step needs, and what was checked in their images, is in `src/pipeline/README.md`'s "The training stages on Vertex AI". It reran recipe 2 once and decided nothing; later runs start from the retraining workflow and decide no release either

## Deployment

- Docker multi-stage build: builder installs deps with uv, final image runs as non-root `app` user
- Serves on port 8000 via gunicorn with one uvicorn worker; health endpoint at `/health`
- GKE cluster `climate-data-rescue` in `us-central1-a` (two e2-standard-2 nodes, Workload Identity),
  from `k8s/`: two replicas, 250m–1 CPU and 1–2 GiB each, behind a LoadBalancer on the reserved
  address `climate-data-rescue`. URL: `http://35.255.117.249` (plain HTTP). Pods act as
  `climate-data-rescue-run@`; the API key is a Kubernetes secret `deploy.sh` copies from Secret Manager
- Cloud Run service `climate-data-rescue` in `us-central1`, public, from `cloudrun/service.yaml`,
  kept beside the cluster until 2026-12-15 on the same bucket (CPU is not throttled, so it runs the
  batches it claims):
  2 vCPU / 2 GiB, concurrency 4, 600 s timeout, 0–2 instances, gen2; the API key still guards
  detect, upload and the review routes (`/api/batches`). URL: `https://climate-data-rescue-407207039939.us-central1.run.app`
- Image registry: Artifact Registry at `us-central1-docker.pkg.dev/ac215-group8/climate-data-rescue/`
  (`app:<sha>` and the pipeline's `pipeline-<stage>:<sha>`)
- Deploy: `bash deploy.sh` (Cloud Build builds and pushes `app:<sha>`, creates the bucket, secret,
  service account, address and cluster if missing, applies both specs with the image pinned to HEAD)
- CI/CD: GitHub Actions (`.github/workflows/ci.yaml`) — lint, test with coverage (fails under 70%), build and start the app with compose on PRs; on push to main,
  builds, pushes and applies `k8s/` and `cloudrun/service.yaml` with the image pinned to the commit
  (a deploy puts the replica count back to the manifest's two)
- Retraining: `.github/workflows/retrain.yaml` — on a push to main that touches the training
  stages or their data files (or by hand), builds the stage images, runs the Vertex pipeline and
  reports the gate's verdict in the run's summary; a rejection leaves the job green, and no run
  releases a model
- CI deploy and the retraining workflow require `GCP_SA_KEY` GitHub secret (the service account JSON contents)
- Secrets go in Secret Manager (`climate-data-rescue-api-keys`, `wandb-api-key`), non-sensitive
  config as env in `k8s/configmap.yaml` and `cloudrun/service.yaml`
- Deploy deps are in the `deploy` group — never install `dev` in production images

## Frontier benchmark

`benchmarks/frontier/` has its own venv (setup in README.md) and pins
`pdf-strikethrough-detect==0.12.1`. Design in `PLAN.md`, rules in `PREREG.md`; status and next
steps in `benchmarks/frontier/README.md` on the `frontier-benchmark-b1` branch.
