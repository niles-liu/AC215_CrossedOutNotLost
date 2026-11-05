# Crossed Out, Not Lost: Strikethrough-Aware Document Reading

AC215 (Fall 2026) project by Niles Liu, Wilson Zhu and Vivian Liu.

Upload a scan or phone photo of a document: handwritten notes and drafts first, then printed scans
and PDFs. The app highlights crossed-out words, returns the clean text with the deletions listed,
and sends the words it is unsure of to human review. Detection builds on
[`pdf-strikethrough-detect`](https://pypi.org/project/pdf-strikethrough-detect/), an open-source
package by Niles Liu, installed from PyPI. The project fine-tunes its strike model on handwriting
and ships the result through a package release.

## Changes since MS2

- **Direction:** strikethrough-aware document reading, handwritten notes and drafts first, then
  printed scans and PDFs, in place of ship logbooks alone.
- **Working API:** `POST /api/detect` runs `pdf-strikethrough-detect` 0.14.0 on an uploaded scan or
  PDF and returns each word's verdict, the clean text and the deletions. See [API.md](API.md).
- **Uploads and storage:** hardened, with the review contract for MS4 in `model/review.py`.
- **Monitoring:** structured JSON logs to Cloud Logging, log-based metrics and a dashboard. See
  [MONITORING.md](MONITORING.md).
- **Labelling:** Label Studio for hand labels, with its images in GCS (`src/labeling/`).
- **Experiment tracking:** training runs log to Weights & Biases. See
  [Experiment Tracking](#experiment-tracking).
- **TBD by Sun 11/8:** the Vertex AI training job and the Vertex AI Pipelines workflow, each with
  how to reproduce it.

## Setup

Needs [uv](https://docs.astral.sh/uv/). The project runs on Python 3.14, which `uv sync` downloads
if it is missing.

```bash
git clone https://github.com/niles-liu/AC215_CrossedOutNotLost.git
cd AC215_CrossedOutNotLost
uv sync --group deploy          # core, dev and API dependencies (the tests need FastAPI)
uv run ruff check .             # lint
uv run ruff format --check .    # format
uv run pytest                   # tests
```

`uv sync --all-groups` installs every group, `frontier` and `tracking` included. Add a dependency
with `uv add <pkg>`, or `uv add --group dev <pkg>` for a dev-only one.

## Run the app locally

The backend, from the repo root after the setup above:

```bash
uv run uvicorn src.backend.app:app --reload    # http://localhost:8000, interactive docs at /docs
```

The frontend, in a second terminal. It needs Node.js; run `corepack enable` once to get the pnpm
version `package.json` pins.

```bash
cd src/frontend
pnpm install
pnpm dev                                       # http://localhost:5173, passes /api to port 8000
```

It needs no cloud credentials. Without `GCS_BUCKET`, uploads are saved under `_uploads/`
(git-ignored), and without `API_KEYS`, detect and upload need no key. A scanned page takes a few
seconds to detect on a laptop, the first after a start longer while the models load; a
born-digital PDF page takes well under one.

## Secrets

Copy `.env.example` to `.env` and fill it in; `.env` is git-ignored. Credential files, such as a
GCP service-account JSON, go in a `secrets/` folder beside the repo, never inside it. In
Kubernetes, secrets go in the `climate-data-rescue-secrets` Secret and other settings in
`k8s/configmap.yaml`.

## Project Structure

```
AC215_CrossedOutNotLost/
  benchmarks/frontier/    # Frontier-model benchmark plan
  docker-compose.yml      # Pipeline orchestration (ingest → preprocess → baseline → evaluate)
  docs/slides/            # Milestone presentation decks (Beamer), one folder per milestone
  experiments/            # Pipeline experiment logs
  k8s/                    # Kubernetes manifests (GKE)
  milestone-guidelines/   # AC215 course milestone requirements
  model/                  # Shared Pydantic schemas (metrics, review contract)
  samples/                # One-page pipeline run artifacts
  src/backend/            # FastAPI backend (detection, uploads, review, metrics, health)
  src/frontend/           # React + Vite frontend (batch, review, export, benchmark tabs)
  src/labeling/           # Label Studio tasks and labels for hand labelling
  src/pipeline/           # Data pipeline stages, one container per stage
  tests/                  # Test suite
  ROADMAP.md              # Open work for the current milestone, by owner
```

## API

The backend exposes a REST API for strikethrough detection and review. Interactive docs are available at
`/docs` when the server is running. See [API.md](API.md) for endpoint details, schemas, and
curl examples.

## Monitoring

Structured JSON logs are shipped to Cloud Logging automatically on GKE. Two log-based metrics
(error rate, request latency) and a Cloud Monitoring dashboard are configured. See
[MONITORING.md](MONITORING.md) for log access, sample queries, and dashboard setup.

## Frontier Benchmark

The benchmark has its own pinned environment, separate from the project's:

```bash
uv venv benchmarks/frontier/.venv --python 3.14
uv pip sync --python benchmarks/frontier/.venv benchmarks/frontier/requirements.txt
```

[`PLAN.md`](benchmarks/frontier/PLAN.md) gives the design and
[`PREREG.md`](benchmarks/frontier/PREREG.md) the pre-registered rules. API keys come from `.env`.

## Pipeline

The data pipeline runs in four containers (ingest → preprocess → baseline → evaluate), chained by
`docker compose`. Each stage reads the previous stage's output from `data/` and writes its own. The
baseline (Z0) scores the shipped model on annotated ship-logbook pages.

```bash
GIT_COMMIT=$(git rev-parse HEAD) docker compose up --build
```

Ingest downloads the 1.4 GB UoS dataset from Zenodo, so a first run takes about 6 minutes. If the
download drops, ingest fails and the later stages never start; run the command again. Each stage
writes to `data/<stage>/`, and evaluate's `metrics.json` and `hist.png` should match the copies in
`samples/`.

See [`src/pipeline/README.md`](src/pipeline/README.md) for stage details, data layout and local
run commands. Pipeline data is versioned with DVC (GCS remote `gs://ac215-group8-pipeline-data`).

## Experiment Tracking

Training runs log to Weights & Biases: team `wilpappi-harvard-university` (organization
`wilpappi-harvard-university-org`), project `climate-data-rescue`. Put the team's service-account
key in `.env` as `WANDB_API_KEY`; without it, runs log offline to `wandb/` and `wandb sync`
uploads them later. Stages start runs with `init_run` from `src/pipeline/tracking.py`, which
records the commit. To check the setup:

```bash
uv sync --group deploy --group tracking
uv run --env-file .env python -m src.pipeline.tracking   # prints the smoke run's URL
```

## Deployment

The app image is a multi-stage build with production dependencies only. It serves
`src.backend.app:app` with gunicorn on port 8000 and checks `/health`.

```bash
docker build -t climate-data-rescue .
docker run -p 8000:8000 climate-data-rescue
```

One-command deploy to GKE:

```bash
bash deploy.sh
```

This creates the GKE cluster (if needed), builds and pushes the image to Artifact Registry, and
applies the Kubernetes manifests. To deploy manually:

```bash
gcloud container clusters get-credentials climate-data-rescue --zone us-central1-a
kubectl apply -k k8s/
kubectl get pods -l app=climate-data-rescue
```
