# Application Design Document

Crossed Out, Not Lost: a strikethrough-aware document reader. A scan, photo or PDF goes in; the
app finds the crossed-out words, sends the ones the detector is unsure of to a human reviewer, and
exports the text with every call traceable to the detector or a reviewer.

This document follows the Milestone 4 rubric, one section per item:

1. [User interface and primary user flow](#1-user-interface-and-primary-user-flow)
2. [Solution architecture](#2-solution-architecture)
3. [Technical architecture](#3-technical-architecture)
4. [Data flow](#4-data-flow)
5. [Sequence diagram](#5-sequence-diagram)
6. [API contract summary](#6-api-contract-summary)
7. [Code organization](#7-code-organization)

Run it locally with `docker compose up --build app`, then open `http://localhost:8000`: the
frontend is at `/`, the API under `/api`, interactive API docs at `/docs` and the health check at
`/health`. The `app` service sits behind a Compose profile, so it starts only when named; a bare
`docker compose up --build` runs the baseline pipeline alone. Uploads go to a named volume.

The same image is deployed on a GKE cluster at `http://35.255.117.249` and, until 12/15, on Cloud
Run at `https://climate-data-rescue-407207039939.us-central1.run.app`. Setup is in the
[README](../README.md), the tests in [testing.md](testing.md).

## 1. User interface and primary user flow

### Wireframes and mockups

MS1's wireframe set the three screens the app keeps: a batch dashboard, a review queue and an
export with provenance.

![MS1 wireframe: batch dashboard, review queue, export and provenance](slides/ms2/figures/ms1-wireframe.png)

MS2's mockup of the batch dashboard, built in React. At MS2 only the upload was real; the rows
shown, and the review and export screens, ran on mock data.

![MS2 mockup of the batch dashboard](slides/ms2/figures/batch-dashboard.png)

MS3's Benchmark tab, a fourth screen added to the three above. This one is a screenshot of the
running app, with the numbers the tab still shows.

![MS3 screenshot of the Benchmark tab](slides/ms3/figures/benchmark-tab.png)

What each figure is, and where it was used, is recorded in
[`slides/ms2/figures/README.md`](slides/ms2/figures/README.md) and
[`slides/ms3/figures/README.md`](slides/ms3/figures/README.md) (written for MS3, when review and
export still ran on mock rows). The walk-through below shows each step of the app as built for
MS4, in screenshots of the running app on `samples/Tennessee-BB-43-1946-01_10.png`, listed in
[`slides/ms4/figures/README.md`](slides/ms4/figures/README.md).

What changed between the wireframe and the app as built:

- The review screen shows the real page image in a zoomable viewer, not a schematic page.
- Export has four formats (clean text, Markdown, CSV, JSON) where the wireframe had two.
- A "Handwritten" option at upload skips the detector and asks a reviewer to transcribe each page.
- The wireframe's "why flagged" line, its project label and its model and data version footer were
  not built. The review panel shows the detector's call and its probability instead.

### Primary user flow

The app is a single page with four tabs in one navigation bar: **A. Batches**, **B. Review**,
**C. Export** and **Benchmark**. Routing is by URL hash (`#/batches`, `#/review/<batch id>`,
`#/export/<batch id>`); any other hash, including none, shows the Benchmark tab, so that is the
screen the app opens on.

When the server has API keys set (as on Cloud Run), the first request it refuses with `401` makes
the browser prompt for the key. The key is kept in `sessionStorage` for the tab and sent as
`X-API-Key` from then on. Locally, with no keys set, there is no prompt.

**Step 1: upload (A. Batches).** The user drops files on the drop zone or picks them: PDF, TIFF,
JPG or PNG, up to 50 files and 100 MB in one upload. Ticking "Handwritten" first sends every page
to manual transcription instead of detection. The drop zone reads "Uploading…" and its file picker
is disabled until the server answers. The new batch then appears at the top of the table.

![Step 1: the batch dashboard before an upload, with the drop zone, the Handwritten option and the empty state](slides/ms4/figures/flow-1-upload.png)

**Step 2: watch the batch (A. Batches).** Each row shows the batch name, its page count, a
progress bar and a "To review" cell. While any batch is processing, the page asks the server for
the batch list every 2 seconds, so the bar fills as each file finishes. When a batch is ready, its
name becomes a link and "To review" shows either the number of unsure words, linking to the
review queue, or "Nothing flagged · export", linking to export. A line under the table totals the
auto-accepted and unsure words.

![Step 2: the uploaded scan processing, its row reading "processing…"](slides/ms4/figures/flow-2-processing.png)

| State | What the user sees |
|---|---|
| Loading | "Loading batches…" |
| Empty | "No batches yet. Upload a scan above to start." |
| List fails to load | The error, with a "retry" link |
| No supported file chosen | "No supported files. Upload .pdf, .tif, …" under the drop zone |
| Server refuses the upload | A failed row with the server's reason (e.g. the 413 or 415 detail) |
| Batch processing | "processing…" and a partial progress bar |
| One file of several fails | A warning under the batch name naming the file and the reason |
| Every file fails | "failed" and the batch's error |

**Step 3: review (B. Review).** The queue opens on the first word that still needs a decision.
A batch picker in the title switches between ready batches.

- Left, the page viewer: the page image with a box on every item on that page, the current one
  highlighted. An item is a word the detector made a call on, auto-accepted or unsure. Clicking
  a box selects that word. The page zooms from 100% to
  1000% with the wheel, a pinch, a double click, the − / + / Fit buttons or the `-`, `+` and `0`
  keys, and drags to move. When zoomed in, the current word is brought to the middle as the
  reviewer moves on.
- Right, the review panel: a reviewer field (initials, remembered in `localStorage`), "Item n of
  m" with ← → buttons, the word as read (struck through when the current call is struck), the
  detector's call (`struck`, `not struck` or `unsure`) with its probability, and a note when only
  some letters are struck.
- Decisions: **Confirm struck** (`Y`), **Not struck** (`N`) or **Edit value** (`E`), which opens a
  field to correct the word. A decision is saved to the server at once, and the queue moves to the
  next undecided flagged word.
- Undo: under a decided word the panel reads, for example, "Confirmed struck by vl · undo". Undo
  removes that reviewer's decision, and the word falls back to the detector's call.
- A progress line counts "n of m flagged words reviewed" and links to export when all are done.
  It counts the unsure words only, the same number as the dashboard's "To review"; the item
  counter and the boxes cover every item.
- For a handwritten batch, each page is one item covering the whole page; the panel offers
  **Transcribe** and a text area in place of the three buttons.

![Step 3: the review queue at 515%, the current word boxed, decided "Not struck by vl", all 39 flagged words reviewed](slides/ms4/figures/flow-3-review.png)

| State | What the user sees |
|---|---|
| No batch ready | "No batches are ready for review yet." |
| Items loading | "Loading <batch name>…" |
| Items fail to load | The error, with a "retry" link |
| Batch has no items | "Nothing flagged in <batch name>. Go to export" |
| Page image loading or failing | "Loading page n…", or the error in the page card |
| Reviewer field empty or invalid | A warning, and the decision buttons are disabled |
| Saving | "Saving…", buttons disabled |
| Save or undo fails | The error under the buttons; the word keeps its earlier state |

**Step 4: export (C. Export).** A table lists every item with its file, page, final call
(struck or kept) and who decided it: `detector` or the reviewer. "Reviewer decisions only" filters
the table to what a human changed or confirmed. Four buttons download the batch as **Clean text**
(struck words left out), **Markdown** (struck words as `~~word~~`), **CSV** and **Provenance
JSON**; the button reads "Preparing…" while the file is fetched.

![Step 4: export, each word's final call and who decided it (detector or vl), with the four downloads](slides/ms4/figures/flow-4-export.png)

| State | What the user sees |
|---|---|
| No batch ready | "No batches are ready to export yet." |
| Rows loading | "Loading <batch name>…" |
| Rows fail to load | The error, with a "retry" link |
| No flagged words | "No words were flagged in <batch name>; the text exports as read." |
| Download fails | The error under the buttons |

**Benchmark tab.** Independent of the flow above and needing no key: it loads the frontier
benchmark's results from `GET /api/metrics` and shows, per test set (US Senate bills,
handwriting) and per metric (misses, leakage, F1), a bar for the package the app runs and for
each frontier model, with cost and seconds per page. A fold-out table has every metric. It shows
"Loading metrics…" while loading and the error if the request fails.

## 2. Solution architecture

The system has two halves that meet only through artifacts: an **online application** that serves
users, and an **offline pipeline** that measures and trains the strike model.

```mermaid
flowchart LR
    user["Reviewer in a browser"]

    subgraph online["Online application: one container"]
        spa["React SPA, static files"]
        api["FastAPI service"]
        worker["Batch worker thread"]
        child["Detection child process"]
        pkg["pdf-strikethrough-detect 0.14.2"]
    end

    store[("Storage: local directory or GCS bucket")]
    logs["Cloud Logging and Monitoring"]

    subgraph offline["Offline pipeline"]
        z0["Baseline stages: ingest, preprocess, baseline, evaluate"]
        trainst["Training stages: hwg, printed, printtrain, train"]
        vertex["Vertex AI Pipelines"]
        wandb["Weights and Biases"]
        dvc[("Pipeline bucket, DVC remote")]
        bench["Frontier benchmark"]
    end

    subgraph delivery["Build and deploy"]
        ci["GitHub Actions"]
        registry["Artifact Registry"]
        run["GKE cluster and Cloud Run"]
    end

    user -->|"HTTPS"| spa
    spa -->|"JSON over /api"| api
    api --> worker
    api --> child
    worker --> child
    child --> pkg
    api <--> store
    worker <--> store
    api -->|"JSON logs on stdout"| logs

    z0 --> dvc
    vertex -->|"runs"| trainst
    trainst --> dvc
    trainst -->|"metrics"| wandb
    bench -->|"benchmark.json, committed"| api
    trainst -.->|"a better model would ship as a package release"| pkg

    ci -->|"image per commit"| registry
    registry --> run
    run -.->|"hosts"| online
```

**Components**

- **Browser SPA.** The React app in `src/frontend/`. It holds no data of its own beyond the API
  key and the reviewer's initials; every screen is drawn from API responses.
- **FastAPI service** (`src/backend/app.py`). Serves the built SPA as static files and the REST
  API from one process. It validates requests, checks the API key, stores uploads, and answers the
  review and export routes from what is in storage.
- **Batch worker.** A single background thread in the service process. It takes uploaded batches
  in order and runs each file through detection, saving results, page images and progress to
  storage. There is no separate queue service. Replicas share the work through a lease per batch
  (`src/backend/leases.py`): an instance runs a batch only while it holds the batch's lease,
  which it renews every 15 s, and any instance takes over a `processing` batch whose lease has
  run out (60 s without a renewal) or was given up by an instance shutting down. A holder whose
  renewals fail saves nothing more once its lease is within 15 s of running out, so the instance
  that takes the batch over never has its results overwritten.
- **Detection child process** (`src/backend/detection.py`). Each file is detected in a fresh child
  process, which the parent kills after 300 s. A malformed PDF or image can then cost one request,
  not the server.
- **`pdf-strikethrough-detect`.** The detector, an open-source package installed from PyPI and
  used as released. Per [API.md](../API.md), a born-digital PDF page is read from its drawings,
  and a scanned page goes through RapidOCR word boxes, stroke geometry and the StrikeNet CNN.
- **Storage** (`src/backend/storage.py`). Everything the app keeps (uploads, batch records, page
  images, detection results, review items, decisions) is objects under `uploads/<batch id>/`, in
  a local directory or a GCS bucket. There is no database.
- **Offline pipeline** (`src/pipeline/`). Containerized stages that build data, score the shipped
  model (the Z0 baseline) and fine-tune StrikeNet. The training stages also run as one Vertex AI
  Pipelines run, logging to Weights & Biases. Pipeline data is versioned with DVC in a GCS bucket.
- **Frontier benchmark** (`benchmarks/frontier/`). Compares the package with four frontier models.
  Its results reach the app as a committed file, `src/backend/benchmark.json`.
- **Build and deploy.** GitHub Actions lints, tests and builds on every pull request, and on a
  push to `main` builds the image, pushes it to Artifact Registry and applies `k8s/` to the GKE
  cluster and `cloudrun/service.yaml` to Cloud Run.

**How the halves connect.** The offline pipeline does not feed the running app directly. A model
that beat the shipped one would be released in the package and reach the app as a version bump.
MS3's fine-tune did not beat it ([results](../experiments/2026-11-04-fine-tune.md)), so the app
runs the package's shipped model.

**Known limits of this design.** The batch worker lives in the serving process, so batch
processing shares the instance's CPU with requests. A batch whose instance stops starts over on
another one, from its first file. If an instance shuts down cleanly, another takes its batch up
within 20 s; if it dies, within about 80 s, once the lease has run out.

## 3. Technical architecture

### Technologies

Versions are the pinned ones where a pin exists, otherwise the version locked in `uv.lock` or
`pnpm-lock.yaml`.

| Layer | Technology | Version | Where |
|---|---|---|---|
| Frontend | React, TypeScript | 18.3.1, 5.9.3 (locked) | `src/frontend/src/` |
| Frontend build | Vite, pnpm, Node | 6.4.4 (locked), 10.11.0 (pinned), 22 (image) | `src/frontend/`, `Dockerfile` |
| Frontend lint and test | Biome, Vitest, Testing Library, happy-dom | 1.9.4, 5.0.5 (locked) | `src/frontend/biome.json`, `src/frontend/src/__tests__/` |
| Backend | Python, FastAPI, Pydantic | 3.14, 0.143.0, 2.14.1 (locked) | `src/backend/`, `model/` |
| Serving | gunicorn with one uvicorn worker | 26.2.0, 0.54.0 (locked) | `Dockerfile` |
| Detection | `pdf-strikethrough-detect[rapidocr]` | 0.14.2 (pinned) | `pyproject.toml`, `deploy` group |
| Detection internals | RapidOCR, PyMuPDF, ONNX Runtime, Pillow | 3.10.0, 1.28.2, 1.31.0, 12.3.0 (locked) | via the package |
| Storage | Local filesystem, or Google Cloud Storage | `google-cloud-storage` 3.17.1 | `src/backend/storage.py` |
| Packaging | Docker multi-stage build, Docker Compose | `node:22-slim`, `python:3.14-slim` | `Dockerfile`, `docker-compose.yml` |
| Python tooling | uv, Ruff, mypy, pytest | Ruff 0.16.10 (pinned) | `pyproject.toml` |
| Hosting | GKE, two e2-standard-2 nodes, two replicas scaled by hand | | `k8s/` |
| Hosting, until 12/15 | Cloud Run, gen2, 2 vCPU and 2 GiB, 0 to 2 instances | | `cloudrun/service.yaml` |
| Secrets | Secret Manager | | `climate-data-rescue-api-keys`, `wandb-api-key` |
| Observability | JSON logs to Cloud Logging, log-based metrics, a dashboard | | `src/backend/logging_config.py`, [MONITORING.md](../MONITORING.md) |
| CI/CD | GitHub Actions | | `.github/workflows/ci.yaml` |
| Pipeline | One container per stage, each with its own `pyproject.toml` and `uv.lock` | package 0.13.0 (baseline), 0.14.0 (training) | `src/pipeline/` |
| Training | PyTorch (CPU build), exported to ONNX | `torch>=2.9` | `src/pipeline/train/` |
| Orchestration | Docker Compose (baseline), Kubeflow Pipelines v2 on Vertex AI (training) | `kfp>=2.14` | `docker-compose.yml`, `src/pipeline/vertex/` |
| Experiment tracking | Weights & Biases | `wandb>=0.31.0` | `src/pipeline/tracking.py` |
| Data versioning | DVC with a GCS remote | `dvc[gs]>=3.50` | `gs://ac215-group8-pipeline-data` |
| Labelling | Label Studio | 1.23.2 (pinned image) | `src/labeling/`, `docker-compose.yml` |

### Design patterns

| Pattern | What it does here | Where |
|---|---|---|
| One image for frontend and API | The Docker build compiles the SPA and copies it to `src/backend/static`, which FastAPI mounts at `/`. One container, one port, one origin, so the browser needs no CORS setup and the app starts with one command. | `Dockerfile`, end of `src/backend/app.py` |
| Storage abstraction | A `Storage` protocol (`put`, `put_file`, `get`, `delete`, `list_prefix`, `put_json`, `get_json`, and the conditional pair `get_versioned` / `put_if`) with `LocalStorage` and `GcsStorage` behind it. `make_storage()` picks GCS when `GCS_BUCKET` is set and a local directory otherwise, so the app runs with no cloud credentials. | `src/backend/storage.py` |
| Object store as the only state | A batch is a folder of objects: `batch.json`, the uploaded files, `pages/<n>.png`, `results/<file>.json`, `items.json`, `lease.json` and `decisions/<item>/<reviewer>.json`. Any instance can answer any request, and a restart loses nothing but work in flight. | `src/backend/app.py` |
| Background batch worker | `POST /api/upload` stores the files, writes `batch.json` with `status: "processing"`, hands the batch to a one-thread executor and returns at once. The client polls for progress. | `_batches`, `_process_batch` |
| Lease per batch | A batch runs only on the instance holding `lease.json`, an owner and an expiry. A claim or renewal is a conditional write (GCS's `if_generation_match`), so of two instances claiming at once one wins. One background thread renews held leases every 15 s, and another queues `processing` batches whose lease is missing or has run out every 20 s. A holder checks its lease after each detection and stops without saving once it is taken, or within 15 s of running out. | `src/backend/leases.py`, `_run_batch`, `_keep_leases` |
| Child process per file | Detection runs in a `multiprocessing` child that answers over a pipe. The parent kills it at 300 s; the child also sets its own alarm and makes itself the first target of the OOM killer. | `_answer_in_child`, `src/backend/detection.py` |
| Single detector with a bounded queue | One detection runs at a time per server process. `/api/detect` holds at most two requests and answers `503` with `Retry-After` past that; batches share the same detector one file at a time, so a batch never blocks `/api/detect` for more than one file. | `_detector`, `MAX_DETECT_QUEUE` |
| Shared schemas | Pydantic models in `model/` are the wire format. `src/frontend/src/types.ts` mirrors them key for key, and a test fails when the two drift. | `model/`, `tests/test_contract.py` |
| Committed OpenAPI document | `openapi.yaml` is generated from the app, and a test fails when it no longer matches. | `src/backend/openapi.py`, `tests/test_openapi.py` |
| API-key auth in middleware | An `X-API-Key` header is checked, in constant time, before the request body is read. Keys come from `API_KEYS`, comma-separated so a key can be rotated; unset, the API is open. | `guard_posts` in `src/backend/app.py` |
| Limits before work | Body size, file count, file type, page count and total pixels are each checked before the expensive step that follows. | `guard_posts`, `upload`, `_check_pages` |
| Validated ids as storage keys | Batch ids, item ids and reviewer names are matched against patterns before they become part of a storage key, and `LocalStorage` refuses a key that resolves outside its root. | `model/review.py`, `src/backend/storage.py` |
| One decision per item and reviewer | A decision is one object per item and reviewer, replaced when that reviewer decides again. The newest across reviewers counts; undo deletes one reviewer's object and the item falls back to the next newest, or the detector's call. Export computes the final call on read. | `put_decision`, `src/backend/batches.py` |
| Structured logging | Every log line is one JSON object with a severity; each request gets an `X-Request-ID` that also appears in its log line. | `src/backend/logging_config.py`, `log_requests` |
| Stage contract in the pipeline | Each stage reads the previous stage's folder, writes its own with a `manifest.json` (input hashes, parameters, commit), and replaces its output only on success. | [`src/pipeline/README.md`](../src/pipeline/README.md) |

## 4. Data flow

### Offline: data, baseline, training and benchmark

Data enters from public datasets, is preprocessed into word crops, and is scored or trained on.
What comes out is metrics and experiment logs, plus a candidate model.

```mermaid
flowchart TD
    uos["UoS Data Rescue logbook scans, Zenodo"]
    hwgsrc["HWG handwritten words, Zenodo"]
    g0["G0 printed page generator"]

    subgraph baselinechain["Baseline Z0, docker compose"]
        ingest["ingest: pages and cell boxes"]
        preprocess["preprocess: grey, rescale, crop cells"]
        baseline["baseline: shipped CNN scores each crop"]
        evaluate["evaluate: metrics.json, hist.png, log.md"]
    end

    subgraph trainchain["Fine-tune, local or Vertex AI Pipelines"]
        hwg["hwg: crops split by writer"]
        printed["printed: print crops for the check"]
        printtrain["printtrain: print crops to learn from"]
        train["train: fine-tune StrikeNet, set thresholds, score"]
        gate["gate: passes the model only if it beats the shipped one"]
    end

    dvc[("gs://ac215-group8-pipeline-data")]
    wandb["Weights and Biases run"]
    explog["experiments/ logs"]
    candidate["strike_verdict_cnn.onnx and metrics.json"]
    release["pdf-strikethrough-detect release on PyPI"]
    frontier["Frontier benchmark results"]
    benchjson["src/backend/benchmark.json"]
    appimg["Application image"]

    uos --> ingest --> preprocess --> baseline --> evaluate
    ingest -.->|"DVC"| dvc
    evaluate --> explog

    hwgsrc --> hwg
    g0 --> printed
    g0 --> printtrain
    hwg --> train
    printed --> train
    printtrain --> train
    train --> candidate
    train --> wandb
    train -.->|"stage folders as tars"| dvc
    candidate --> explog
    candidate --> gate
    gate -.->|"a passed model, as a release"| release

    release -->|"pinned 0.14.2"| appimg
    frontier --> benchjson --> appimg
```

- **Ingestion.** `ingest` downloads the UoS ship-logbook dataset and writes page images and cell
  boxes; `hwg` downloads HWG's handwritten words. DVC tracks `data/ingest/`.
- **Preprocessing.** `preprocess` greys and rescales each page and cuts one crop per cell. `hwg`,
  `printed` and `printtrain` write crops in the package's training layout, each row with a pixel
  hash.
- **Model.** `baseline` scores every crop with the shipped CNN, and `evaluate` turns the scores
  into metrics and a histogram. `train` fine-tunes StrikeNet from the shipped weights, exports
  ONNX, and scores both models on held-out writers and on print. `gate` publishes the new model
  only if those scores beat the shipped model's (README, "Model validation gate").
- **To the app.** Not by file copy. The app gets its model inside the pinned package, and its
  benchmark numbers from the committed `benchmark.json`.

Stage inputs, outputs and commands are in [`src/pipeline/README.md`](../src/pipeline/README.md).

### Online: an uploaded scan to an exported text

```mermaid
flowchart TD
    file["Scan, photo or PDF in the browser"]
    upload["POST /api/upload"]
    raw[("uploads/BATCH/FILE: the original file")]
    record[("batch.json: status, progress, file list")]
    worker["Batch worker"]
    child["Detection child process"]
    checks["Validate: format, at most 5 pages, at most 60 megapixels"]
    render["Render a PNG per page for review"]
    detect["Detect: PDF drawings, or OCR, stroke geometry and StrikeNet"]
    pages[("pages/N.png")]
    result[("results/FILE.json: words, verdicts, page text")]
    items[("items.json: one review item per flagged word")]
    decisions[("decisions/ITEM/REVIEWER.json")]
    reviewui["Review queue"]
    exportapi["GET /api/batches/ID/export"]
    exportui["Export table and downloads: text, Markdown, CSV, JSON"]

    file --> upload
    upload --> raw
    upload --> record
    record --> worker
    raw --> worker
    worker --> child
    child --> checks --> render --> detect
    render --> pages
    detect --> result
    result -->|"worker builds items"| items
    worker -->|"progress, then ready"| record
    items -->|"GET items"| reviewui
    pages -->|"GET pages"| reviewui
    reviewui -->|"PUT or DELETE decision"| decisions
    items --> exportapi
    decisions --> exportapi
    result --> exportapi
    exportapi --> exportui
```

- **Ingestion.** The upload route checks the key, the body size (100 MiB), the file count (50)
  and the extensions, then streams each file to storage under a generated name.
- **Preprocessing.** In the child process, the file is opened with a fixed list of decoders, its
  page count and pixel total are checked, and each page is rendered to a greyscale PNG of at most
  1600 px for the review screen.
- **Inference.** The package returns every candidate word with its box (as fractions of the
  page), whether the strike is partial, the CNN's probability where there is one, and a verdict:
  struck, clean or unsure.
- **API.** The worker turns each candidate into a review item. Unsure items are the review queue
  (`Batch.queued`); the rest are auto-accepted and can still be overturned. For a handwritten
  batch no detection runs, and each page becomes one unsure item.
- **Frontend.** The review queue reads items and page images, and writes decisions. Export joins
  items with their newest decisions; the text and Markdown formats re-render the saved detection
  result with the reviewed calls and corrected words, using the package's `render_text`.

`POST /api/detect` is a second, synchronous entry to the same detector for API clients: one file
in, the detection result out, nothing stored. The web app does not call it.

## 5. Sequence diagram

The primary flow: a user uploads a scan, waits for it to process, decides one flagged word and
downloads the export. Storage keys are relative to `uploads/<batch id>/`.

```mermaid
sequenceDiagram
    actor U as User
    participant F as Frontend SPA
    participant A as FastAPI service
    participant W as Batch worker thread
    participant D as Detection child process
    participant S as Storage

    U->>F: Drop files on the Batches tab
    F->>A: POST /api/upload, multipart files, X-API-Key
    A->>A: Middleware checks key and Content-Length
    A->>S: put each file
    A->>S: put batch.json, status processing
    A-)W: submit batch to the one-thread executor
    A-->>F: 200 Batch, status processing
    F-->>U: New row, processing

    loop Every 2 s while any batch is processing
        F->>A: GET /api/batches
        A->>S: read every batch.json
        A-->>F: Batch list with processed and pages
        F-->>U: Progress bar advances
    end

    loop For each file in the batch
        W->>S: get file bytes
        W->>D: start child, send extension, bytes and mode
        D->>D: validate, render page PNGs, run pdf-strikethrough-detect
        D-->>W: status and result over a pipe
        W->>D: kill and reap the child
        W->>S: put pages/N.png and results/FILE.json
        W->>S: put batch.json with progress
    end
    W->>S: put items.json
    W->>S: put batch.json, status ready, queued count

    F->>A: GET /api/batches
    A-->>F: Batch is ready, polling stops
    F-->>U: Row links to the review queue

    U->>F: Open the review queue
    F->>A: GET /api/batches/ID/items
    A->>S: read items.json and decisions
    A-->>F: ReviewItem list
    F->>A: GET /api/batches/ID/pages/1
    A->>S: get pages/1.png
    A-->>F: image/png
    F-->>U: Page with boxes, first undecided word selected

    U->>F: Press Y, Confirm struck
    F->>A: PUT /api/batches/ID/decisions/p1-w1
    A->>S: put decisions/p1-w1/REVIEWER.json
    A-->>F: Decision with server timestamp
    F-->>U: Next undecided word

    opt Undo
        U->>F: Click undo
        F->>A: DELETE /api/batches/ID/decisions/p1-w1?reviewer=vl
        A->>S: delete decisions/p1-w1/vl.json
        A-->>F: 204
    end

    U->>F: Open the Export tab
    F->>A: GET /api/batches/ID/export?format=json
    A->>S: read items.json and decisions
    A-->>F: ExportRow list
    F-->>U: Provenance table
    U->>F: Click Markdown
    F->>A: GET /api/batches/ID/export?format=markdown
    A->>S: read results and decisions
    A-->>F: text/markdown attachment
    F-->>U: File download
```

Points the diagram relies on:

- **How the frontend learns a batch is ready.** By polling. There is no websocket or
  server-sent event: while any listed batch has `status: "processing"`, the SPA calls
  `GET /api/batches` every 2 seconds, and stops when none has.
- **Until then, review is closed.** Items, decisions and export answer `409` while a batch is
  processing.
- **Failure paths.** If the child refuses a file (too many pages, unreadable, password-protected),
  runs past 300 s or dies, the worker records the reason on that file and in the batch's
  `warnings`, and goes on to the next file. If every file fails, the batch ends `failed`. If
  storage fails during upload, the files already stored are removed and the route answers `503`.
- **Handwritten batches.** The child only renders the page images; no detector runs.

## 6. API contract summary

Eleven operations on ten paths. "Key" means an `X-API-Key` header, required only when the
server has `API_KEYS` set (it has on Cloud Run; a plain local start has not). Shapes are the
Pydantic models in `model/`. Full schemas, limits, error tables and curl examples are in
[API.md](../API.md); the OpenAPI 3.1 document is [`openapi.yaml`](../openapi.yaml), also served
live at `/openapi.json` and browsable at `/docs`.

| Method | Path | Auth | Request | Response |
|---|---|---|---|---|
| `GET` | `/health` | none | | `200` `{"status": "ok"}` |
| `GET` | `/api/metrics` | none | | `200` `BenchmarkResponse`: `benchmark`, `source`, `date`, `sets[]`, `notes[]`, `models[]` |
| `POST` | `/api/detect` | key | `multipart/form-data`: `file` (PNG, JPEG, TIFF or PDF; 32 MiB, 5 pages) | `200` `DetectResult`: `filename`, `page_count`, `page_sources[]`, `words[]`, `passages[]`, `markdown`, `clean_text`, `warnings[]` |
| `POST` | `/api/upload` | key | `multipart/form-data`: `files`, repeated (up to 50, 100 MiB in all), optional `handwritten` boolean | `200` `Batch` with `status: "processing"` |
| `GET` | `/api/batches` | key | | `200` `Batch[]`, newest first |
| `GET` | `/api/batches/{batch_id}` | key | | `200` `Batch`: `id`, `name`, `project`, `pages`, `status`, `processed`, `autoAccepted`, `queued`, `error`, `warnings[]` |
| `GET` | `/api/batches/{batch_id}/items` | key | | `200` `ReviewItem[]`: `id`, `batchId`, `file`, `page`, `text`, `chars`, `partial`, `bbox_frac`, `confidence`, `detector`, `decisions[]` |
| `GET` | `/api/batches/{batch_id}/pages/{page}` | key | `page` counts from 1 | `200` `image/png` |
| `PUT` | `/api/batches/{batch_id}/decisions/{item_id}` | key | JSON `DecisionIn`: `verdict` (`struck` or `not_struck`), `value`, `reviewer` | `200` `Decision`: the same plus `at` |
| `DELETE` | `/api/batches/{batch_id}/decisions/{item_id}` | key | query `reviewer` | `204`, no body |
| `GET` | `/api/batches/{batch_id}/export` | key | query `format`: `json` (default), `csv`, `markdown` or `text` | `200` `ExportRow[]` (`file`, `page`, `text`, `chars`, `final`, `value`, `decidedBy`, `at`), or the file as an attachment |

Common error statuses, each with a JSON body `{"detail": "..."}` (a list of errors under `detail`
for FastAPI's own validation `422`s):

| Status | Meaning |
|---|---|
| `401` | Missing or wrong key |
| `404` | No such batch, item, page, or decision by that reviewer |
| `409` | The batch is still processing (items, decisions, export) |
| `411`, `413` | No `Content-Length`; body, file count, page count or pixels over the limit |
| `415` | Unsupported file type |
| `422` | Malformed id, missing field, or a file that cannot be read |
| `503` | Detection queue full (`/api/detect`), or storage unavailable (`/api/upload`) |
| `504` | Detection ran past 300 s |

Every response except `/health` and CORS preflights carries an `X-Request-ID` header that matches
the request's log line.

## 7. Code organization

The repo separates the frontend, the backend, the schemas they share, the data science pipeline,
the tests and the deployment configuration into their own top-level locations.

```
.
├── src/
│   ├── frontend/           Frontend: React + TypeScript SPA (Vite); its own package.json and tests
│   │   └── src/            Root (routing, polling), one file per screen, api.ts, types.ts
│   ├── backend/            Backend: FastAPI app, batch logic, detection child, storage, logging
│   ├── pipeline/           Data science: one container per stage, each with its own lockfile
│   │   ├── ingest/ preprocess/ baseline/ evaluate/     the Z0 baseline chain
│   │   ├── hwg/ printed/ printtrain/ train/            the fine-tune's data and training
│   │   └── vertex/         KFP pipeline, submit script and step wrapper for Vertex AI
│   └── labeling/           Label Studio tooling for hand labels
├── model/                  Shared Pydantic schemas: the API's wire format
├── tests/                  pytest suite: API, storage, contract, OpenAPI, pipeline, labeling
├── benchmarks/frontier/    Frontier-model benchmark: plan, pre-registration, pinned environment
├── experiments/            One committed log per experiment, with its decision record
├── samples/                One page's pipeline run artifacts
├── cloudrun/               Cloud Run service spec, applied by deploy.sh and CI
├── monitoring/             Cloud Monitoring dashboard definition
├── k8s/                    GKE manifests, applied by deploy.sh and CI
├── docs/                   This document, testing.md, evidence screenshots, milestone slides
├── .github/workflows/      CI: lint, type check, tests, frontend build, image build, deploy
├── Dockerfile              The application image: frontend build, Python build, runtime
├── docker-compose.yml      The app service, the baseline pipeline, Label Studio
├── deploy.sh               One-command deploy to the GKE cluster and Cloud Run
├── openapi.yaml            The API's OpenAPI document, pinned to the app by a test
├── API.md  MONITORING.md  README.md  ROADMAP.md
└── pyproject.toml  uv.lock Root Python project, with dependency groups
```

How the separation is kept:

- **Frontend and backend share no code**, only the wire format. `src/frontend/src/api.ts` is the
  one place the SPA calls the API, and `types.ts` is the one place it declares response shapes.
  `tests/test_contract.py` compares `types.ts` with `model/` field by field.
- **Backend modules have one job each.** `app.py` holds routes, middleware and the worker;
  `batches.py` builds review items and exports from saved results and touches no storage;
  `detection.py` is all that runs in the child process; `storage.py` is the only module that
  knows about the filesystem or GCS.
- **Data science is isolated from serving.** Each pipeline stage has its own `pyproject.toml`,
  `uv.lock` and `Dockerfile`, so training dependencies such as PyTorch never enter the application
  image. The application's dependencies are the root project's default and `deploy` groups; `dev`,
  `tracking` and `frontier` are separate groups that the image does not install.
- **Detection logic lives in the package, not here.** A change to how detection works is made in
  `pdf-strikethrough-detect` and arrives through a release.
- **Tests mirror the source tree**: `tests/` for the backend and schemas, `tests/pipeline/` and
  `tests/labeling/` for those packages, and `src/frontend/src/__tests__/` for the SPA. What they
  cover and how to run them is in [testing.md](testing.md).
