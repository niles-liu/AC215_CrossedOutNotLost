# Crossed Out, Not Lost: Strikethrough-Aware Document Reading

AC215 (Fall 2026) project by Niles Liu, Wilson Zhu and Vivian Liu.

Upload a scan or phone photo of a document: handwritten notes and drafts first, then printed scans
and PDFs. The app highlights crossed-out words, returns the clean text with the deletions listed,
and sends the words it is unsure of to human review. Detection builds on
[`pdf-strikethrough-detect`](https://pypi.org/project/pdf-strikethrough-detect/), an open-source
package by Niles Liu, installed from PyPI. The project fine-tunes its strike model on handwriting
and would ship the result through a package release once it beats the shipped model, which MS3's
fine-tune did not ([its results](experiments/2026-11-04-fine-tune.md)).

## Changes since MS2

- **Direction:** strikethrough-aware document reading, handwritten notes and drafts first, then
  printed scans and PDFs, in place of ship logbooks alone.
- **Working API:** `POST /api/detect` runs `pdf-strikethrough-detect` 0.14.2 on an uploaded scan or
  PDF and returns each word's verdict, the clean text and the deletions. See [API.md](API.md).
- **Benchmark tab:** `/api/metrics` and the app's Benchmark tab show the frontier benchmark's
  results 2 on G2 and G5, in place of MS2's placeholder numbers.
- **Uploads and storage:** hardened, with the review contract for MS4 in `model/review.py`.
- **Monitoring:** structured JSON logs to Cloud Logging, log-based metrics and a dashboard. See
  [MONITORING.md](MONITORING.md).
- **Labelling:** Label Studio for hand labels, with its images in GCS (`src/labeling/`).
- **Experiment tracking:** training runs log to Weights & Biases. See
  [Experiment Tracking](#experiment-tracking).
- **Training on Vertex AI:** the fine-tune's four stages (`hwg`, `printed`, `printtrain` →
  `train`) run as one Vertex AI Pipelines run, with `train` a Vertex custom job logged to W&B. See
  [Training on Vertex AI](#training-on-vertex-ai) and the evidence in [`docs/evidence/`](docs/evidence/).
- **Cloud Run:** the API and the web app serve from Cloud Run at
  `https://climate-data-rescue-407207039939.us-central1.run.app`, deployed by CI from
  `cloudrun/service.yaml`; MS2's GKE cluster was retired. See [Deployment](#deployment).
- **API document:** the OpenAPI spec is committed as [`openapi.yaml`](openapi.yaml).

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
production, secrets go in Secret Manager (`climate-data-rescue-api-keys`, `wandb-api-key`) and
other settings as environment variables in `cloudrun/service.yaml`.

## Project Structure

```
AC215_CrossedOutNotLost/
  benchmarks/frontier/    # Frontier-model benchmark plan
  cloudrun/               # Cloud Run service spec, what deploy.sh and CI apply
  docker-compose.yml      # Pipeline orchestration (ingest → preprocess → baseline → evaluate)
  docs/evidence/          # MS3's screenshots: the W&B run, a curl against Cloud Run
  docs/slides/            # Milestone presentation decks (Beamer), one folder per milestone
  experiments/            # Experiment logs: Z0, and the fine-tune's results and decisions
  k8s/                    # MS2's GKE manifests, retired 11/9 (Cloud Run serves the API)
  milestone-guidelines/   # AC215 course milestone requirements
  model/                  # Shared Pydantic schemas (metrics, review contract)
  samples/                # One-page pipeline run artifacts
  src/backend/            # FastAPI backend (detection, uploads, review, metrics, health)
  src/frontend/           # React + Vite frontend (batch, review, export, benchmark tabs)
  src/labeling/           # Label Studio tasks and labels for hand labelling
  src/pipeline/           # Data pipeline stages, one container per stage; vertex/ chains the training ones
  tests/                  # Test suite
  openapi.yaml            # The API's OpenAPI document, pinned to the app by a test
  ROADMAP.md              # Open work for the current milestone, by owner
```

## API

The backend exposes a REST API for strikethrough detection and review, served from Cloud Run at
`https://climate-data-rescue-407207039939.us-central1.run.app` (interactive docs at `/docs`) and
locally on port 8000. `POST /api/detect` and `POST /api/upload` need an `X-API-Key` header; the key
is in Secret Manager (`gcloud secrets versions access latest --secret climate-data-rescue-api-keys`).
See [API.md](API.md) for endpoints, schemas and curl examples, and [`openapi.yaml`](openapi.yaml)
for the OpenAPI document. [`docs/evidence/cloud-run-curl.txt`](docs/evidence/cloud-run-curl.txt)
and its screenshot [`cloud-run-curl.png`](docs/evidence/cloud-run-curl.png) show the deployed
service answering.

## Monitoring

Structured JSON logs are shipped to Cloud Logging automatically on Cloud Run. Two log-based
metrics (error rate, request latency) and a Cloud Monitoring dashboard are configured. See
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

StrikeNet's fine-tune adds four stages in three containers, since `printtrain` runs from
`printed`'s: `hwg` (HWG's handwriting, split by writer), `printed` (a printed check) and
`printtrain` (print to learn from) → `train`. Each runs on a laptop's CPU in minutes, and on Vertex
AI Pipelines as one run ([Training on Vertex AI](#training-on-vertex-ai)). Their commands are in the same README, and what
each run found is in [`experiments/2026-11-04-fine-tune.md`](experiments/2026-11-04-fine-tune.md).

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

The fine-tune's two verdict runs are on W&B, linked from
[its experiment log](experiments/2026-11-04-fine-tune.md).

## Training on Vertex AI

The fine-tune is reproduced as one run of the ML pipeline on Vertex AI Pipelines: `hwg`,
`printed` and `printtrain` build the data in parallel, then `train` fine-tunes StrikeNet as a
Vertex custom job (`e2-standard-4`, CPU only, the `pipeline-train` image) and logs to W&B online.
The stages run unchanged, as the containers in `src/pipeline/`; `src/pipeline/vertex/` adds the
KFP pipeline, a submit script and the step wrapper that moves each stage's folder through GCS
(`gs://ac215-group8-pipeline-data/training/<run>/`). Details, and what the run showed, are in
[the pipeline README](src/pipeline/README.md#the-training-stages-on-vertex-ai).

```bash
# Images for HEAD, built by Cloud Build (a few minutes)
gcloud builds submit --config src/pipeline/vertex/cloudbuild.yaml \
    --substitutions _TAG=$(git rev-parse HEAD) --project ac215-group8 .
# A smoke run (train --steps 0 scores the shipped model alone), then the run itself
uv run --project src/pipeline/vertex python -m src.pipeline.vertex.submit --train-args "--steps 0" --wait
uv run --project src/pipeline/vertex python -m src.pipeline.vertex.submit --wait
```

`submit` prints the run's console URL (`--tag <commit>` when HEAD has moved since the images were
built). The W&B key comes from the Secret Manager secret
`wandb-api-key`; the pipeline runs as `vertex-pipelines@ac215-group8.iam.gserviceaccount.com`.
The run's `train/manifest.json` in GCS holds the W&B run's URL, and `train/metrics.json` the
numbers, which also sit beside the Mac run's in the
[experiment log](experiments/2026-11-04-fine-tune.md).

**Evidence:** MS3's run is `2026-11-10-3ab73f9` (main's `3ab73f9` images, a smoke run with
`--steps 0` first), under `gs://ac215-group8-pipeline-data/training/2026-11-10-3ab73f9/`; its W&B
page is [`docs/evidence/wandb-train-run.png`](docs/evidence/wandb-train-run.png), and its numbers
are in the [experiment log](experiments/2026-11-04-fine-tune.md).

## Deployment

The app image is a multi-stage build with production dependencies only. It serves
`src.backend.app:app` with gunicorn on port 8000 and checks `/health`.

```bash
docker build -t climate-data-rescue .
docker run -p 8000:8000 climate-data-rescue
```

It runs on **Cloud Run** as the service `climate-data-rescue` in `us-central1`, at
`https://climate-data-rescue-407207039939.us-central1.run.app`. Its configuration is
[`cloudrun/service.yaml`](cloudrun/service.yaml): 2 vCPU and 2 GiB, four concurrent requests per
instance, a 600 s request timeout, zero to two instances, the gen2 execution environment, the
service account `climate-data-rescue-run@` (which writes the uploads bucket) and `API_KEYS` from
Secret Manager. The service is public; detect and upload need the key ([API.md](API.md)).

One-command deploy, which also creates what is missing (the Artifact Registry repo, the bucket,
the secret with a fresh key, the service account):

```bash
bash deploy.sh
```

It builds the image with Cloud Build as `app:<commit>`, applies the spec with that image and
checks `/health`. CI does the same on every push to `main` (`.github/workflows/ci.yaml`, job
`deploy`), so merging is a deploy. To redeploy by hand, or roll back to an earlier commit's image:

```bash
TAG=$(git rev-parse HEAD)    # or any commit CI has built
sed "s#app:latest#app:$TAG#" cloudrun/service.yaml \
  | gcloud run services replace - --region us-central1 --project ac215-group8
gcloud run revisions list --service climate-data-rescue --region us-central1   # what is serving
```

MS2's GKE deployment (`k8s/`, `http://35.232.173.5`) was retired on 11/9; the manifests stay as
history.
