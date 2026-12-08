# Crossed Out, Not Lost: Strikethrough-Aware Document Reading

AC215 (Fall 2026) project by Niles Liu, Wilson Zhu and Vivian Liu.

Upload a scan or phone photo of a document: handwritten notes and drafts first, then printed scans
and PDFs. The app highlights crossed-out words, returns the clean text with the deletions listed,
and sends the words it is unsure of to human review. Detection builds on
[`pdf-strikethrough-detect`](https://pypi.org/project/pdf-strikethrough-detect/), an open-source
package by Niles Liu, installed from PyPI. The project fine-tunes its strike model on handwriting.
A gate after training lets a model through only if it beats the shipped one, and a model it
passes reaches the app as a package release ([Model validation gate](#model-validation-gate)).
MS3's fine-tune did not pass ([its results](experiments/2026-11-04-fine-tune.md)).

## Changes since MS4

- **Kubernetes:** the app serves from a GKE cluster at `http://35.255.117.249`, two replicas on
  two nodes, deployed by CI on every merge to `main`. Cloud Run stays beside it until 12/15, on
  the same uploads bucket. See [Deployment](#deployment).
- **Scaling:** replicas scaled from two to four under load and back down by hand, with the
  commands and the log in [Scaling](#scaling).
- **Replicas share batches:** a lease per batch decides which replica runs it, so any number of
  them can serve one bucket.
- **Retraining:** a training run starts on its own when the pipeline code or the training data
  changes, and its model is published only if it passes the gate against the shipped one. See
  [Training on Vertex AI](#training-on-vertex-ai) and
  [Model validation gate](#model-validation-gate).

## Changes since MS3

- **Review flow:** the app now takes a user from upload to export. The Batches tab uploads scans
  and shows each batch's progress, the Review tab shows each flagged word on its page for a
  reviewer to confirm, overrule or correct, and the Export tab downloads the result as clean text,
  Markdown, CSV or JSON with who decided each word. See [Using the app](#using-the-app).
- **Review API:** an upload is detected once by a background worker and saved; batches, items,
  page images, decisions, undo and export are routes under `/api/batches`. A handwritten upload
  skips detection and goes to a reviewer to transcribe. See [API.md](API.md).
- **One command:** `docker compose up --build app` starts the API and the frontend on
  `http://localhost:8000` with no configuration. See
  [Run with Docker Compose](#run-with-docker-compose).
- **Tests:** a system test of upload → review → export with the real detector
  (`tests/test_system.py`), and frontend tests of the review and export screens.
- **Coverage in CI:** CI measures backend coverage (91%), fails under 50%, and posts the report
  to the run's summary; its `build` job starts the app with Docker Compose and checks that it
  answers.
- **Documents:** the application design in [`docs/design.md`](docs/design.md) and the testing
  strategy and commands in [`docs/testing.md`](docs/testing.md).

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

## Run with Docker Compose

One command builds the image and starts the application. It needs Docker and nothing else: no
`.env`, no API key, no cloud credentials.

```bash
docker compose up --build app
```

Then open **http://localhost:8000**. The one container serves both halves:

| URL | What |
|---|---|
| `http://localhost:8000/` | The web app (the built React frontend) |
| `http://localhost:8000/api/...` | The REST API ([API.md](API.md)) |
| `http://localhost:8000/docs` | Interactive API docs |
| `http://localhost:8000/health` | Health check, `{"status":"ok"}` |

The first build takes a few minutes. Uploads and their results are kept in a Docker volume
(`uploads` in the compose file), so they are still there after a restart. Stop with Ctrl-C, then:

```bash
docker compose down app       # remove the container, keep the uploads
docker compose down -v app    # remove the container and delete the uploads
```

The service has to be named, in `up` and in `down`: a bare `docker compose up --build` runs the
data [pipeline](#pipeline) and not the app.

## Using the app

The app opens on the Benchmark tab; the three lettered tabs are the review flow, in order.

1. **A. Batches: upload.** Drop files on the box, or click it to choose them: PDF, TIFF, JPG or
   PNG, up to 50 files and 100 MB per upload. Each upload becomes a batch in the table below, with
   a progress bar while its pages are detected (a scanned page takes a few seconds) and then the
   number of words to review. A file that could not be read is listed under the batch with the
   reason. Tick **Handwritten** before uploading to skip detection and transcribe each page by
   hand. To try it, upload `samples/Tennessee-BB-43-1946-01_10.png`.
2. **B. Review: decide.** Click a batch's name or its count. Enter your initials under
   **Reviewer** first; decisions are recorded under them. The page is on the left with a box on
   each word the detector made a call on, and the current word on the right with the detector's call. Choose
   **Confirm struck** (`Y`), **Not struck** (`N`) or **Edit value** (`E`) to correct the word's
   text; `←` and `→` move between words, and **undo** takes your decision back. Zoom the page
   with the wheel, a pinch, or `+`, `-` and `0`, and drag to move it. On a handwritten batch the
   one action is **Transcribe**. The line under the title counts the unsure words reviewed.
3. **C. Export: download.** The table lists every one of those words, its final call (struck or kept)
   and who made it, the detector or a reviewer; **Reviewer decisions only** hides the detector's.
   The buttons download the batch as **Clean text** (`.txt`, struck words removed), **Markdown**
   (struck words as `~~word~~`), **CSV** or **Provenance JSON** (one row per word).

The picker beside the title of Review and Export switches between batches that are ready.

**Benchmark** shows the frontier benchmark's results: the package the app runs against four
frontier models, on printed bills and handwriting. **Set** and **Metric** (Misses, Leakage, F1)
choose what the bars show, with each system's cost and time per page beside them, and **Table
view** lists every metric.

## Run the app locally

For development, the backend and the frontend run separately, each reloading on a change. The
backend, from the repo root after the setup above:

```bash
uv run uvicorn src.backend.app:app --reload    # http://localhost:8000, interactive docs at /docs
```

The frontend, in a second terminal. It needs Node.js 22, the version CI uses (the frontend tests
fail on Node 18); run `corepack enable` once to get the pnpm version `package.json` pins.

```bash
cd src/frontend
pnpm install
pnpm dev                                       # http://localhost:5173, passes /api to port 8000
```

It needs no cloud credentials. Without `GCS_BUCKET`, uploads are saved under `_uploads/`
(git-ignored), and without `API_KEYS`, no route needs a key. A scanned page takes a few
seconds to detect on a laptop, the first after a start longer while the models load; a
born-digital PDF page takes well under one.

## Testing

The strategy, the tools, every suite's command and what CI runs are in
[`docs/testing.md`](docs/testing.md). The two commands used most, from the repo root:

```bash
uv run pytest --cov=src/backend --cov=model --cov-report=term-missing --cov-fail-under=70
(cd src/frontend && pnpm install && pnpm test)
```

The first runs the backend suite, the system test included, and prints coverage of the backend
(92%; CI fails under 70%). The second runs the frontend's Vitest suite.

## Secrets

Copy `.env.example` to `.env` and fill it in; `.env` is git-ignored. Credential files, such as a
GCP service-account JSON, go in a `secrets/` folder beside the repo, never inside it. In
production, secrets go in Secret Manager (`climate-data-rescue-api-keys`, `wandb-api-key`) and
other settings as environment variables in `k8s/configmap.yaml` and `cloudrun/service.yaml`.
The cluster's copy of the API key is a Kubernetes secret that `deploy.sh` fills from Secret
Manager.

## Project Structure

How the components fit together, with the architecture, data flow and sequence diagrams, is in
the application design document, [`docs/design.md`](docs/design.md).

```
AC215_CrossedOutNotLost/
  benchmarks/frontier/    # Frontier-model benchmark plan
  cloudrun/               # Cloud Run service spec, what deploy.sh and CI apply
  deploy.sh               # One-command deploy to the GKE cluster and Cloud Run
  docker-compose.yml      # The app (`up --build app`) and the data pipeline's four stages
  docs/design.md          # Application design document
  docs/testing.md         # Testing strategy, tools and how to run each suite
  docs/evidence/          # The scaling demo's log and screenshot, and MS3's W&B run and Cloud Run curl
  docs/slides/            # Milestone presentation decks (Beamer), one folder per milestone
  experiments/            # Experiment logs: Z0, and the fine-tune's results and decisions
  k8s/                    # The GKE manifests, what deploy.sh and CI apply to the cluster
  milestone-guidelines/   # AC215 course milestone requirements
  model/                  # Shared Pydantic schemas (metrics, detection, review contract)
  samples/                # One-page pipeline run artifacts
  src/backend/            # FastAPI backend (detection, uploads, review, metrics, health)
  src/frontend/           # React + Vite frontend (batch, review, export, benchmark tabs)
  src/labeling/           # Label Studio tasks and labels for hand labelling
  src/pipeline/           # Data pipeline stages, one container per stage; vertex/ chains the training ones
  tests/                  # Test suite (pytest); the frontend's is in its src/__tests__/
  openapi.yaml            # The API's OpenAPI document, pinned to the app by a test
  ROADMAP.md              # Open work for the current milestone, by owner
```

## API

The backend exposes a REST API for strikethrough detection and review, served from the GKE cluster
at `http://35.255.117.249`, from Cloud Run at
`https://climate-data-rescue-407207039939.us-central1.run.app` (interactive docs at `/docs` on
both) and locally on port 8000. On both deployments, `POST /api/detect`, `POST /api/upload` and every route under
`/api/batches` need an `X-API-Key` header, which the web app asks for once a session; locally none
is needed. The key is in Secret Manager
(`gcloud secrets versions access latest --secret climate-data-rescue-api-keys`).
See [API.md](API.md) for endpoints, schemas and curl examples, and [`openapi.yaml`](openapi.yaml)
for the OpenAPI document. [`docs/evidence/cloud-run-curl.txt`](docs/evidence/cloud-run-curl.txt)
and its screenshot [`cloud-run-curl.png`](docs/evidence/cloud-run-curl.png) show the deployed
service answering.

## Monitoring

Structured JSON logs are shipped to Cloud Logging automatically, from the cluster's pods and from
Cloud Run. Two log-based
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
`printtrain` (print to learn from) → `train`, then `gate`, which passes the model on only if it
beats the shipped one. Each runs on a laptop's CPU in minutes, and on Vertex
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
Vertex custom job (`e2-standard-4`, CPU only, the `pipeline-train` image) and logs to W&B online,
and `gate` checks its model ([Model validation gate](#model-validation-gate)).
The stages run unchanged, as the containers in `src/pipeline/`; `src/pipeline/vertex/` adds the
KFP pipeline, a submit script and the step wrapper that moves each stage's folder through GCS
(`gs://ac215-group8-pipeline-data/training/<run>/`). Details, and what the run showed, are in
[the pipeline README](src/pipeline/README.md#the-training-stages-on-vertex-ai).

**Automated retraining.** A run starts on its own
([`.github/workflows/retrain.yaml`](.github/workflows/retrain.yaml)) on a push to `main` that
touches the training stages, the Vertex pipeline or the files that define the training data; a
change to documents alone, or to `data/ingest.dvc` (Z0's pages, a test set), starts nothing. The
workflow builds the stage images for the commit with Cloud Build, submits the pipeline as run
`<date>-<short sha>-<run number>` and waits for it, then reads the run's `gate.json` and writes
the verdict and each clause to the workflow run's summary on GitHub. The verdict is also in the
bucket, at `gs://ac215-group8-pipeline-data/training/<run>/gate.json`. A rejection leaves the job
green, since it is the gate's result; the job fails only if the build or the pipeline fails. Runs
do not overlap: a second waits for the first. One takes about 30 minutes, about 10 for the images
and 20 for the pipeline. No run releases a model to the app
([Model validation gate](#model-validation-gate)). To start one by hand:

```bash
gh workflow run retrain.yaml                              # a full run of main
gh workflow run retrain.yaml -f train_args="--steps 0"    # a smoke run: trains nothing
```

The commands below remain for a run from a laptop:

```bash
# Images for HEAD, built by Cloud Build (about 10 minutes)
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

## Model validation gate

Every pipeline run ends with `gate` (`src/pipeline/train/gate.py`), which decides whether the new
model may go on. It reads `train`'s `metrics.json`, where both models are scored on the same crops,
and passes the model only when all four clauses of the comparison rule hold. The rule is recipe 2's,
fixed before its run ([decision record](experiments/2026-11-04-fine-tune-decisions.md)).

**Thresholds.** Each model is judged at its own `p_hi`, the score at and above which it calls a
word struck. The shipped model is judged at 0.85, as it ships. The new model is judged at the
`p_hi` that catches as many of the held-out calibration writers' real strikes as the shipped model
does at 0.85, the lowest over their two sources, so that neither source catches fewer. Scores are
rounded to 3 decimals, as the package rounds them.

**Metrics.** They are counted on HWG's validation writers, by source (`written`, `gobo`,
`synthetic`), and on `printed`, a printed check drawn from G0's generator.

| Clause | Metric | The new model passes if |
|---|---|---|
| Handwriting false strikes | Clean words called struck, in `written` and in `synthetic` | No more than the shipped model in either source, and fewer in one |
| Handwriting recall | Struck words caught, in `written` and in `gobo` | At least the shipped model's count less max(2, ⌈3% of n⌉), in each source |
| Print recall | Printed struck words caught, pooled | Falls by at most 1 point |
| Print false strikes | Live printed words called struck, pooled, and the live decoys (N2, N3) | Rises by at most 1 point pooled, and by at most 2 on the decoys |

**What the gate does.** It writes `gate.json` with the verdict, the reason and every clause's
counts, beside the run's other outputs in `gs://ac215-group8-pipeline-data/training/<run>/`. Only
`beats: true` passes. A clause that cannot be decided, such as after `train --steps 0`, which
trains nothing, counts as a rejection, and so does a run with `--limit`, which is judged on a
sample of the crops. A rejected model goes no further, and the run still succeeds, since the
rejection is its result. For a model that passes, the gate first checks that the model and its
meta, which holds its thresholds, are the files `train` scored. It then publishes them to
`gs://ac215-group8-pipeline-data/models/strikenet/<run>/`, with `gate.json` written last, so a
folder holding `gate.json` is complete. Nothing there is ever replaced: a run name that has
published a model before is refused. To run the gate locally on a `train` output:

```bash
uv run --project src/pipeline/train python -m src.pipeline.train.gate --in data/train --out data/gate
```

**From a passed model to the app.** Runs start on their own when the pipeline code or the training
data changes ([Training on Vertex AI](#training-on-vertex-ai)), and each ends at the gate, but no
run releases a model. A passed model ships as a release of
`pdf-strikethrough-detect`. Bumping the pin in `pyproject.toml` and merging to `main` deploys it,
since CI deploys every merge. The release is the one manual step, on purpose: HWG's validation
writers and `printed` have already judged earlier models (see "Held-out data" in `CLAUDE.md`).
So a run that passes is not yet evidence of a better model, and a person checks it first on
writers no model has been judged on.

**Last verdict.** Recipe 2's model (11/4) failed one clause. It caught 345 of `written`'s 384 real
strikes, and the rule needed 350, the shipped model's 362 less 12. Every other clause held, so the
app runs the shipped model.

## Deployment

The app image is a multi-stage build with production dependencies only. It serves
`src.backend.app:app` with gunicorn on port 8000 and checks `/health`.

```bash
docker build -t climate-data-rescue .
docker run -p 8000:8000 climate-data-rescue
```

The same image runs in two places, which share the uploads bucket and the API key. Detect, upload
and the review routes need the key on both ([API.md](API.md)).

| | GKE | Cloud Run |
|---|---|---|
| URL | `http://35.255.117.249` | `https://climate-data-rescue-407207039939.us-central1.run.app` |
| Where | cluster `climate-data-rescue`, `us-central1-a`, two e2-standard-2 nodes | service `climate-data-rescue`, `us-central1` |
| Spec | [`k8s/`](k8s/) | [`cloudrun/service.yaml`](cloudrun/service.yaml) |
| Instances | two replicas, scaled by hand | zero to two, by load |
| Each one | 0.25 to 1 vCPU, 1 to 2 GiB | 2 vCPU, 2 GiB, CPU between requests too |

The cluster is the deployment. Cloud Run stays until 12/15 as an HTTPS address for the same app,
and is deleted after that. Both run as the service account `climate-data-rescue-run@`, the pods
through Workload Identity, and a batch uploaded to one may be run by the other: the
[batch lease](docs/design.md) gives each batch to one instance.

### Setup

You need `gcloud` logged in as an owner of the project, `kubectl`, and `gke-gcloud-auth-plugin`
(`gcloud components install gke-gcloud-auth-plugin`). No local Docker.

```bash
bash deploy.sh
```

creates whatever is missing and deploys to both:

1. the Artifact Registry repo, the uploads bucket, the runtime service account and the API key
   secret with a fresh key;
2. the image, built by Cloud Build as `app:<commit>`;
3. the reserved address `climate-data-rescue` and the cluster, with Workload Identity (about five
   minutes the first time);
4. the cluster's copy of the API key, then `k8s/` with the image pinned to the commit, a wait for
   the rollout and a check of `/health`;
5. the Cloud Run spec with the same image, and its `/health`.

In another project, set `PROJECT_ID` at the top of `deploy.sh` and put that project's reserved
address in `k8s/service.yaml`; the script stops and names the address if the two differ.

### Deploy

CI deploys every push to `main` (`.github/workflows/ci.yaml`, job `deploy`), so merging is a
deploy: it builds and pushes `app:<commit>`, applies `k8s/` with that image, waits for the
rollout, checks `/health`, then does the same for Cloud Run. A rollout adds one new pod and waits
for it to be ready before stopping an old one, and a stopping pod hands its batches over.

To deploy by hand, or roll back to an earlier commit's image:

```bash
gcloud container clusters get-credentials climate-data-rescue --zone us-central1-a
TAG=$(git rev-parse HEAD)    # or any commit CI has built
kubectl kustomize k8s/ | sed "s#app:latest#app:$TAG#" | kubectl apply -f -
kubectl rollout status deployment/climate-data-rescue
kubectl rollout undo deployment/climate-data-rescue    # back to the previous rollout

sed "s#app:latest#app:$TAG#" cloudrun/service.yaml \
  | gcloud run services replace - --region us-central1 --project ac215-group8
```

### Scaling

Replicas are scaled by hand. Each replica runs one batch at a time, so more replicas finish more
batches at once:

```bash
kubectl scale deployment/climate-data-rescue --replicas=4    # up
kubectl rollout status deployment/climate-data-rescue
kubectl get pods -l app=climate-data-rescue -o wide
kubectl logs -l app=climate-data-rescue --prefix --tail=-1 | grep 'Batch processed'   # who ran what
kubectl scale deployment/climate-data-rescue --replicas=1    # down
kubectl get events --sort-by=.lastTimestamp | grep -E 'Scaled|Killing'
```

**Evidence:** [`docs/evidence/gke-scaling.txt`](docs/evidence/gke-scaling.txt) is the log of
these commands on 12/8. Two replicas became four in 11 s; eight one-page batches uploaded at once
were all ready 100 s later, five run by the four pods and three by the Cloud Run instance; the
deployment then went down to one replica, kept answering `/health`, and back to two.
The screenshot [`gke-scaling.png`](docs/evidence/gke-scaling.png) shows a second, shorter pass:
two replicas to four and back to two, with `/health` answering after.

The next deploy puts the count back to the two in
`k8s/deployment.yaml`.

### Teardown

```bash
gcloud container clusters delete climate-data-rescue --zone us-central1-a
gcloud compute addresses delete climate-data-rescue --region us-central1
gcloud run services delete climate-data-rescue --region us-central1
```

MS2's cluster (`http://35.232.173.5`) was deleted on 11/9; this one is new, from the same
manifests.

## Known issues and limitations

- **Handwriting.** The package misses most strikes on handwriting, so a batch marked handwritten
  skips detection, and a reviewer transcribes each of its pages. No fine-tune has beaten the
  shipped model ([Model validation gate](#model-validation-gate)), and a new one needs writers no
  model has been judged on.
- **Plain HTTP on the cluster.** The cluster's address has no certificate, so browsers call it
  not secure; Cloud Run's address is HTTPS.
- **One detection at a time per instance.** `/api/detect` holds two requests at a time and
  answers `503` with `Retry-After` beyond that. Each batch runs on one replica, one file at a
  time: more replicas finish more batches at once, not one batch sooner.
- **Batches start over.** If the instance running a batch stops, another runs it again from its
  first file. That happens within 20 s after a clean shutdown, or within about 80 s if the
  instance dies, once its lease has run out.
- **No database.** Each batch is a folder of objects. Listing batches reads every batch's record,
  so the dashboard slows as batches pile up, and nothing deletes an old batch.
- **One shared API key.** There are no user accounts. Reviewers are told apart only by the
  initials they enter, and anyone with the key sees every batch.
- **Limits.** An upload takes at most 50 files and 100 MB, and `/api/detect` at most 32 MB.
  Detection of one file stops after 300 s. Pages and total pixels are capped as in
  [API.md](API.md).
- **Windows.** Up to three pipeline tests fail on Windows, on line endings, a symlink and a temporary
  folder's permissions. CI runs on Linux.
