# Testing

How the project is tested, with what, and how to run each suite by hand. The application's design
is in [design.md](design.md); setup and usage are in the [README](../README.md).

## Strategy

The tests go from one function to the whole application, in the levels below. Each is run by CI
on every pull request and every push to `main` ([What CI runs](#what-ci-runs)).

| Level | Where | What it covers |
|---|---|---|
| Unit | `tests/`, `tests/pipeline/`, `tests/labeling/` | One module at a time, with no detector and no network |
| Integration | `tests/test_detect.py`, `tests/test_batches.py` and the other API tests | The HTTP API through FastAPI's test client, with the real detector, and with storage |
| System | `tests/test_system.py` | One user's upload, review and export, end to end through the API |
| Frontend | `src/frontend/src/__tests__/` | The React components and the API client, in a simulated browser |
| Smoke | CI's `build` job | The built image started with Docker Compose answers on `/health` and `/` |

### Unit tests

- **Storage** (`tests/test_storage.py`): the local store's put, get, delete and list, keys that
  try to escape its root, writes that fail part-way, and the store chosen when `GCS_BUCKET` is
  unset. The GCS store is tested with a faked client; no bucket is touched.
- **Import** (`tests/test_smoke.py`): the core dependencies (numpy, Pillow, scipy) import.
- **Logging** (`tests/test_logging.py`): the JSON log formatter that Cloud Logging reads.
- **Schema contract** (`tests/test_contract.py`): the Pydantic models in `model/` and the
  TypeScript types in `src/frontend/src/types.ts` describe one wire format, key for key, so a
  renamed field fails here and not as `undefined` in the UI.
- **OpenAPI document** (`tests/test_openapi.py`): the committed `openapi.yaml` is the document the
  app generates.
- **Experiment tracking** (`tests/test_tracking.py`): the W&B entity, project and offline mode that
  `src/pipeline/tracking.py` chooses from the environment.
- **Retraining trigger** (`tests/test_retrain_trigger.py`): three tests on the paths that start
  `.github/workflows/retrain.yaml`: every source a stage image copies is watched, the Cloud Build
  config the workflow runs is watched, and documents and Z0's pointer file start nothing.
- **Pipeline stages** (`tests/pipeline/`): each stage's logic on small made-up inputs: cell
  finding (`test_cells.py`), manifests and checksums (`test_common.py`), ingest, the Z0 metrics,
  the `hwg`, `printed` and `train` data stages, the training loop (`test_train.py`), the gate after
  it (`test_gate.py`) and the Vertex pipeline's compiled spec (`test_vertex.py`). No test downloads a dataset or calls Google Cloud.
- **Labelling** (`tests/labeling/test_labeling.py`): sampling cells, building Label Studio tasks and
  parsing its exported labels, with no Label Studio running.

### Integration tests

These call the API through `fastapi.testclient.TestClient`, so the routing, validation, middleware
and error handling are the app's own.

- **`tests/test_detect.py`: the API with real detection.** `POST /api/detect` on PDFs and images
  built in the test: a born-digital strike read in the detector's child process, a scanned strike
  found by the model (a PNG and a scanned PDF), and the refusals: unsupported and
  unreadable files, password-protected PDFs, too many or too large pages, an oversized request, a
  detection past its deadline, a detector process that dies, and a full queue.
- **`tests/test_batches.py`: the API with detection and storage.** `POST /api/upload` and the
  background worker against a local store in a temporary directory: each file is detected once and
  its result saved, a file that fails is a warning and not a failed batch, a storage error fails
  only its file, a batch interrupted by a restart is run again, and a real PDF is saved with its
  page words and page image.
- **`tests/test_leases.py`: replicas sharing the work.** The conditional write a claim is made
  with, on both stores (GCS's against a faked bucket); the lease rules: a held batch can't be
  claimed, of two claims at once one wins, a lease that ran out is taken over and its old holder
  lets go, a holder stops before its lease runs out even when renewals fail, a write whose answer
  was lost still counts, a released lease can be taken at once; and the worker under them: a batch
  another instance holds runs only once its lease runs out, a batch queued twice runs once, an
  instance that loses its lease mid-batch saves nothing more, and the app's startup resumes
  batches while its shutdown gives the running one up.
- **The rest of the API**: `test_app.py` (health, metrics), `test_auth.py` (the `X-API-Key`
  check), `test_upload.py` (upload validation and limits), `test_review_api.py` (batches, items,
  page images, decisions, undo and the four export formats) and `test_handwritten.py` (handwritten
  uploads skip detection). Where a test is about the API and not the detector, detection is
  answered from a canned result (the `fake` fixture in `tests/conftest.py`), which keeps it fast.

### System test

`tests/test_system.py` is one test, `test_a_user_uploads_reviews_and_exports`. It uploads a
two-page PDF and a scanned PNG, waits for the batch to be ready, reads the flagged words and the
page images, exports in all four formats, records two reviewer decisions, checks that the JSON,
CSV, Markdown and text exports change to match, and undoes one decision. Nothing is faked: the
detector runs in its child process as in production, and uploads go to local storage, the same
store the Docker Compose app uses.

### Frontend tests

Vitest runs the files in `src/frontend/src/__tests__/` in happy-dom, a simulated browser, with
Testing Library rendering the components and `fetch` replaced by a mock. They cover the API client
(`api.test.ts`: requests, error messages, the API-key prompt), routing between the tabs
(`Root.test.tsx`), the benchmark table (`App.test.tsx`), a failed upload on the dashboard
(`upload.test.tsx`), the review queue's keys, reviewer check, undo, transcription and zoom
(`ReviewQueue.test.tsx`) and the export preview and download (`ExportView.test.tsx`).

### Smoke check of the container

CI's `build` job starts the application the way a user does, `docker compose up --build --wait
app`, waits for the image's health check, and requests `/health` and `/`. It shows that the image
builds, that the frontend is in it, and that the app starts with no configuration.

### Tests that skip

A test whose dependency is absent skips and says why; `uv run pytest -rs` lists the reasons.

- `tests/pipeline/test_train.py` needs torch and `tests/pipeline/test_vertex.py` needs `kfp`.
  Neither is in the project's environment, so both skip in the main run and are run in their own
  environments ([below](#the-train-and-vertex-suites)).
- `tests/labeling/test_studio_integration.py` carries the `integration` marker (declared in
  `pyproject.toml`): it needs a running Label Studio at `localhost:8080` and an API token, and
  skips without them.
- One test in `tests/test_tracking.py` needs `wandb`, which is in the `tracking` group.

## Tools

| Tool | Used for |
|---|---|
| [pytest](https://docs.pytest.org/) | The Python test runner |
| [pytest-cov](https://pytest-cov.readthedocs.io/) | Coverage of the backend, and the 70% threshold |
| FastAPI's `TestClient`, on [httpx](https://www.python-httpx.org/) | Calling the API in-process in the integration and system tests |
| [Vitest](https://vitest.dev/) | The frontend test runner |
| [Testing Library](https://testing-library.com/) (`@testing-library/react`, `jest-dom`) | Rendering components and asserting on what a user sees |
| [happy-dom](https://github.com/capricorn86/happy-dom) | The simulated browser the frontend tests run in |
| [ruff](https://docs.astral.sh/ruff/) | Python lint and format check |
| [mypy](https://mypy-lang.org/) | Python type check |
| [Biome](https://biomejs.dev/) | TypeScript lint and format check |
| GitHub Actions | Runs all of the above, and the container smoke check, on every pull request and push to `main` |

The Python tools are in the `dev` dependency group of `pyproject.toml`; the frontend tools are
`devDependencies` in `src/frontend/package.json`.

## Running the tests

Every command runs from the repo root unless it says otherwise.

### Setup

```bash
uv sync --group deploy
```

This installs the core, `dev` and `deploy` groups: the test tools, and the FastAPI app and detector
that the API tests import. It needs [uv](https://docs.astral.sh/uv/) only; uv downloads Python
3.14 if it is missing.

### The backend suite

```bash
uv run pytest
```

About 30 seconds in CI. As of 12/7 it ends `263 passed, 18 skipped`; the skips are the ones listed
under [Tests that skip](#tests-that-skip). On Windows up to three pipeline tests fail (line
endings change a pinned hash, and a symlink and a temporary-folder permission behave
differently); CI runs on Linux.

### With coverage

This is the command CI runs:

```bash
uv run pytest --cov=src/backend --cov=model --cov-report=term-missing --cov-report=xml --cov-fail-under=70
```

After the test results it prints one row per file: statements, statements missed, the percentage
covered, and under `Missing` the line numbers no test ran. The `TOTAL` row is the number the
threshold applies to. The last line is either `Required test coverage of 70% reached. Total
coverage: 92.09%` or a failure naming the shortfall, in which case the command exits non-zero. It
also writes `coverage.xml` (git-ignored) for tools that read it. To print the table again without
rerunning the tests:

```bash
uv run coverage report --format=markdown
```

### One file or one test

```bash
uv run pytest tests/test_system.py                  # one file
uv run pytest tests/test_app.py::test_health        # one test
uv run pytest tests/test_review_api.py -k export    # the tests whose name contains "export"
uv run pytest -rs                                   # the whole suite, listing each skip's reason
```

### The train and Vertex suites

`train` and the Vertex pipeline each have their own `pyproject.toml` and lock file, since torch and
`kfp` are not in the project's environment. `uv run --project` builds that environment on first use
(torch is a large download) and runs the tests in it:

```bash
uv run --locked --project src/pipeline/train pytest tests/pipeline/test_train.py
uv run --locked --project src/pipeline/vertex pytest tests/pipeline/test_vertex.py
```

As of 12/7: 134 passed in under a minute, and 7 passed in under a second.

### The Label Studio integration tests

These need Docker and a Label Studio account token; see
[`src/labeling/README.md`](../src/labeling/README.md) for the first start.

```bash
docker compose --profile labeling up label-studio
LABEL_STUDIO_USER_TOKEN=... uv run pytest tests/labeling/test_studio_integration.py -m integration
```

CI does not run them: they skip there, having no Label Studio.

### The frontend suite

Needs Node.js 22, the version CI uses: Vitest 5 does not support older ones, and under Node 18 the
`ExportView` tests time out. Run `corepack enable` once to get the pnpm version `package.json`
pins.

```bash
cd src/frontend
pnpm install
pnpm test
```

It ends `Tests  24 passed (24)` in about a second. `pnpm exec vitest run src/__tests__/api.test.ts`
runs one file, and `pnpm exec vitest` reruns on each save.

### Lint, format and type checks

```bash
uv run ruff check .             # Python lint
uv run ruff format --check .    # Python format; `uv run ruff format .` fixes it
uv run mypy .                   # Python types
cd src/frontend
pnpm lint                       # Biome lint and format; `pnpm lint:fix` fixes what it can
pnpm build                      # the TypeScript type check (tsc), then the production build
```

### The container smoke check

Needs Docker. This is what CI's `build` job does:

```bash
docker compose up --build --wait app
curl -fsS http://localhost:8000/health    # {"status":"ok"}
curl -fsS -o /dev/null http://localhost:8000/
docker compose down app
```

## What CI runs

[`.github/workflows/ci.yaml`](../.github/workflows/ci.yaml) runs on every pull request to `main`
and every push to `main`. Each job's result shows as a check on the pull request or commit.

| Job | Steps |
|---|---|
| `lint-and-test` | `uv sync --group deploy`; ruff lint; ruff format check; mypy; **Test with coverage** (the coverage command above, failing under 70%); the coverage summary and upload; the train suite and the Vertex suite, each in its own environment |
| `lint-and-build-frontend` | `pnpm install --frozen-lockfile`; Biome (`pnpm lint`); Vitest (`pnpm test`); `pnpm build`, on Node 22 |
| `build` | After both jobs above pass: `docker compose up --build --wait app`, then `curl` on `/health` and `/`; the container's logs are printed if it fails |
| `deploy` | On a push to `main` only, after `build`: builds and pushes the image, applies `k8s/` to the GKE cluster and `cloudrun/service.yaml` to Cloud Run, and checks `/health` on each |

A second workflow, `Retrain`
([`.github/workflows/retrain.yaml`](../.github/workflows/retrain.yaml)), is not a test job. On a push to `main` that touches the training stages or the files that define
their data, or when started by hand, it builds the stage images, runs the training pipeline on
Vertex AI and writes the gate's verdict to its run's summary. It fails only if the build or the
pipeline fails; a model the gate rejects leaves it green.

**Where the coverage report is.** Open the workflow run from the pull request's checks or the
repository's Actions tab:

- the run's **Summary** page shows the per-file table under "Coverage (src/backend, model)";
- the same page lists the artifact `coverage-xml`, which holds `coverage.xml`;
- the log of the **Test with coverage** step has the `term-missing` table with the uncovered line
  numbers.

The summary and the artifact are produced even when the test step fails, so a run that falls under
the threshold still shows its report.

## Coverage

- **Threshold:** 70%, the course's bar for Milestone 5. `--cov-fail-under=70` fails the test step,
  and so the pull request's check, below it.
- **What is measured:** line coverage of `src/backend` (the API, the upload worker and its
  leases, detection, storage, logging) and `model` (the shared schemas), over the whole backend
  suite.
- **Current number:** 92.09% (860 statements, 68 missed), measured on 12/7. By file:
  `leases.py` 94%, `storage.py` 94%, `app.py` 93%, `openapi.py` 88%, `detection.py` 79%, the rest
  100%.

### What the tests do not reach

By module and function, from the `Missing` column. Most are a storage or cloud call failing,
which the tests fake only where the failure changes what the user sees.

| Module | Function | Not tested |
|---|---|---|
| `src/backend/detection.py` | `run`, `_first_to_go_on_oom` | The child process's entry point and its OOM setting. They run in every detection, but in the child, which coverage does not record (below). |
| `src/backend/detection.py` | `_image_png`, `_detect_image` | An image upload's page PNGs (they too are made in the child) and the 413 for an image past the pixel limit inside Pillow's own bomb check. |
| `src/backend/app.py` | `upload` | Storage failing while the batch record is written: the 503 and the clean-up of the stored files. A failure on the file itself is tested. |
| `src/backend/app.py` | `_process_batch`, `_save_progress` | The batch record failing to read, to save its progress, or to save its end state; an unexpected error outside a file; and a lease lost after a file is saved but before the next file or the end state (a loss during detection is tested). |
| `src/backend/app.py` | `_resume_batches`, `_discard` | Listing or reading the batches failing during a sweep, and a stored file that can't be removed after a failed upload. |
| `src/backend/app.py` | `export` | The text and Markdown export of a batch one of whose files failed. |
| `src/backend/app.py` | module level | The forkserver preload (Linux only, so it counts as missed on Windows) and the mount of the built frontend, which exists only in the Docker image (CI's `build` job checks it answers). |
| `src/backend/leases.py` | `renew`, `release` | A storage error while renewing or releasing (a claim's is tested). |
| `src/backend/storage.py` | `GcsStorage` | `put`, `put_file`, `list_prefix`, `put_json`, `get_json` against a real bucket. No test touches GCS; the faked bucket covers `get`, `delete` and the conditional write. Also `make_storage` choosing GCS, and `LocalStorage.list_prefix` under a missing parent. |
| `src/backend/openapi.py` | `__main__` | The command that rewrites `openapi.yaml`; the test checks its output. |

### What is not measured

- Lines that run only inside the detector's child process. Coverage is recorded in the test
  process alone, so the child's entry point in `src/backend/detection.py` counts as missed
  although `test_detect.py` and `test_system.py` run it. The detection logic itself is counted,
  because most of `test_detect.py` calls it in-process.
- The pipeline (`src/pipeline/`) and the labelling tools (`src/labeling/`). They have their own
  suites in `tests/pipeline/` and `tests/labeling/`, which run in the same command but are left
  out of the number, so that it describes the application the user runs. The training stages'
  suites run in CI in their own environments.
- The frontend. Its tests run in CI, with no coverage measurement.
