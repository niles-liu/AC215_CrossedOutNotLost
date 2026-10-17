# CLAUDE.md

## Project

AC215 Climate Data Rescue — detecting struck-through entries in historical ship-logbook scans and linking each to its correction (see README.md).
Application repo (not a publishable Python package). Python 3.14+, managed with uv. MIT licensed.

## Commands

- Install: `uv sync` (core + dev, uv's default) or `uv sync --all-groups` (everything)
- Test: `uv run pytest`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Format check: `uv run ruff format --check .`
- Type check: `uv run mypy .`
- Docker build: `docker build -t climate-data-rescue .`
- K8s deploy: `kubectl apply -k k8s/`

## Dependency groups

- Default (`[project.dependencies]`): core runtime — numpy, pillow, scipy, onnxruntime
- `dev`: ruff (pinned 0.16.10), pytest, mypy — local development only
- `deploy`: gunicorn, uvicorn, fastapi — production serving, not installed locally
- `frontier`: provider SDKs (anthropic, google-genai, openai) — benchmark experiments

Add deps with `uv add <pkg>` (core) or `uv add --group <group> <pkg>`.

## Project structure

- `benchmarks/frontier/` — the frontier model benchmark, built here (PLAN.md, PREREG.md; commands and status in its `README.md`, code in `bench/`); has its own pinned venv (`benchmarks/frontier/.venv`) and `requirements.txt`, separate from the project root. Downloads and generated data land in its git-ignored `data/` and `runs/`
- `k8s/` — Kubernetes manifests, an AWS EKS draft (Kustomize base with deployment, service, ALB ingress, configmap); the target is GKE
- `tests/` — pytest test suite
- `milestone-guidelines/` — AC215 course requirements (read-only reference)
- `ROADMAP.md` — the plan for MS2 to MS5: platform (GCP), tracks, open work, decisions, risks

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
- G4's logbook pages, once chosen
- bill versions published after G2's cutoff (2026-06-30): the bill label factory writes to its own
  directory and takes only earlier ones

G3's HWG split is fixed, and its crops set aside by document, before the first HWG training run.

## Environment variables

Copy `.env.example` to `.env` (gitignored). Frontier benchmark credentials: `ANTHROPIC_API_KEY`;
`AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT` and the `AZURE_OPENAI_*DEPLOYMENT*` names (GPT-6 runs on Azure OpenAI); `GOOGLE_GENAI_USE_VERTEXAI`,
`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` and `BENCH_GCS_BUCKET` with Application Default Credentials (Gemini runs on Vertex AI);
`XAI_API_KEY`. G2 needs no key.
Credential files (e.g. a GCP service-account JSON) go in `../secrets/`, outside the repo.

## Deployment

- Docker multi-stage build: builder installs deps with uv, final image runs as non-root `app` user
- Serves on port 8000 via gunicorn + uvicorn workers; health endpoint at `/health`
- K8s manifests in `k8s/` are an AWS EKS draft with ALB ingress (HTTPS/443, redirect); the target is GKE (see ROADMAP.md)
- Secrets go in K8s Secrets (not committed), non-sensitive config in `k8s/configmap.yaml`
- Deploy deps are in the `deploy` group — never install `dev` in production images

## Frontier benchmark

The `benchmarks/frontier/` directory has its own isolated environment:
```bash
uv venv benchmarks/frontier/.venv --python 3.14
uv pip sync --python benchmarks/frontier/.venv benchmarks/frontier/requirements.txt
```
It pins `pdf-strikethrough-detect==0.12.1` from PyPI. See `PLAN.md` for experimental design and `PREREG.md` for the pre-registration protocol. The code is the `bench` package, run from `benchmarks/frontier/` as `python -m bench <command>` with that venv's Python; its tests run there with `python -m pytest tests`. The benchmark is in stage B2: its paid dev runs are done and its free steps to `prereg-2` remain; `benchmarks/frontier/README.md` has the status, the next step and the commands. `PLAN.md` and `PREREG.md` went public at `prereg-1`: keep course, milestone, grader, SOW and ROADMAP wording out of both.
