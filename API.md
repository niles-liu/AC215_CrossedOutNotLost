# API Reference

## Base URL

| Environment | URL |
|-------------|-----|
| Local dev | `http://localhost:8000` |
| Production (GKE) | `http://35.255.117.249` |
| Production (Cloud Run, until 12/15) | `https://climate-data-rescue-407207039939.us-central1.run.app` |

Production is a GKE cluster (`k8s/`), at a reserved address over plain HTTP. Until 12/15 a Cloud
Run service in `us-central1` (`cloudrun/service.yaml`) runs beside it on the same bucket and key;
its URL is fixed to the project and service name and is HTTPS with Google's certificate. The web
app is served from the same URL as the API on each. MS2's GKE deployment at
`http://35.232.173.5` was retired on 11/9.

The examples below call `$BASE`, and `$KEY` for the routes that need it (see Auth), so set
them first:

```bash
BASE=http://localhost:8000    # or https://climate-data-rescue-407207039939.us-central1.run.app
KEY='paste-the-key-here'      # see "Read the key"; not needed locally
```

## Auth

| Endpoint | Auth |
|----------|------|
| `GET /health`, `GET /api/metrics`, `/docs`, `/redoc`, `/openapi.json` | none |
| `POST /api/detect`, `POST /api/upload`, every method under `/api/batches` | `X-API-Key: <key>` header |

A missing or wrong key is refused before the body is read:

```
HTTP/1.1 401 Unauthorized
WWW-Authenticate: ApiKey

{"detail": "Missing or invalid API key"}
```

The keys come from `API_KEYS`, a comma-separated list where any key works:
- In production, it comes from the Secret Manager secret `climate-data-rescue-api-keys`, which
  `deploy.sh` creates; Cloud Run reads it when an instance starts and the cluster has a copy as
  a Kubernetes secret. It is never committed.
- Unset (local dev, the tests), no key is needed.

The web app asks for the key on its first `401` and keeps it for the browser tab. In `/docs`,
use **Authorize**.

**Read the key:**

```bash
gcloud secrets versions access latest --secret climate-data-rescue-api-keys --project ac215-group8
```

**Rotate the key:**
1. Set `API_KEYS` to `old,new` and hand out `new`.
2. Later, set it to `new` alone.

Each change is a new secret version, and a redeploy after it, since an instance reads the secret
when it starts and the service's `latest` is resolved per revision:

```bash
printf '%s' "$KEYS" | gcloud secrets versions add climate-data-rescue-api-keys \
  --project ac215-group8 --data-file=-
bash deploy.sh    # or push to main; either makes a new revision
```

## Interactive docs

When the server is running, interactive API documentation is available at:

- **Swagger UI**: `/docs`
- **ReDoc**: `/redoc`
- **OpenAPI JSON**: `/openapi.json`

The same OpenAPI 3.1 document is committed as [`openapi.yaml`](openapi.yaml), with the Cloud Run,
GKE and local servers listed, so a client or a mock server can be generated from it without running
the app. It is regenerated with `uv run python -m src.backend.openapi openapi.yaml`, and
`tests/test_openapi.py` fails when it drifts from the app. The service's own configuration on
Cloud Run (resources, scaling, environment and the secret) is
[`cloudrun/service.yaml`](cloudrun/service.yaml).

## Endpoints

### `GET /health`

Health check used by Cloud Run's startup probe.

**Example**
```bash
curl $BASE/health
```

**Response** `200`
```json
{ "status": "ok" }
```

---

### `GET /api/metrics`

Returns the frontier benchmark's results for the benchmark tab: the package the app runs and four
frontier models, each on US Senate bills (G2) and handwriting (G5). The numbers come from
`src/backend/benchmark.json`, copied from the benchmark's `results.csv` tables with their column
names; RESULTS.md on the `frontier-benchmark-b1` branch defines each one.

**Example**
```bash
curl $BASE/api/metrics
```

**Response** `200` — `BenchmarkResponse` (shortened: one set, one row, two notes)
```json
{
  "benchmark": "Frontier benchmark, results 2",
  "source": "benchmarks/frontier/results/test/results.csv and results/p-app/results.csv on the frontier-benchmark-b1 branch at df1323e; RESULTS.md defines each column",
  "date": "2026-11-07",
  "sets": [
    {
      "id": "G5",
      "name": "Handwriting",
      "description": "143 handwritten pages of Brazilian Portuguese essays from BRESSAY's test split",
      "pages": 143,
      "struck": 828
    }
  ],
  "notes": ["Rates are shares of sub-tokens: ...", "$ / 1,000 pages is at list price; ..."],
  "models": [
    {
      "system": "Claude Opus 5.5",
      "provider": "Anthropic",
      "kind": "frontier",
      "setting": "R2 on C2",
      "arm": "opus-5-5:R2:C2",
      "set": "G5",
      "unmarked": 0.2741545893719807,
      "leakage": 0.10024154589371981,
      "over_marked": 0.0018517883474503617,
      "over_absent": 0.0058125578683858575,
      "f1": 0.782042940793754,
      "usd_per_1000_list": 34.28527272727273,
      "s_per_page": 11.2
    }
  ]
}
```

- Each row in `models` is one system on one set, so a row is identified by `arm` and `set`
  together.
- `unmarked` (misses), `leakage`, `over_marked` and `over_absent` are shares of sub-tokens, and
  `f1` is struck-word F1, each from 0 to 1. `usd_per_1000_list` is at list price.
- `kind` is `package` or `frontier`.

---

### `POST /api/detect`

Detect struck-through words in a page scan or a PDF with `pdf-strikethrough-detect` 0.14.2 and its
shipped model. A born-digital PDF page is read exactly from its drawings. A scanned page or image
goes through RapidOCR word boxes, stroke geometry and StrikeNet. An image is read at the
resolution its metadata gives, or 200 dpi if none; one claiming under 100 dpi (a camera's
placeholder) is read as 200 dpi, with a warning, and one over 300 dpi is scaled down to 200.

Each file is detected in its own process, stopped if it runs past 300 s. A scanned page takes
seconds to minutes on a CPU, most of it in OCR. Each server worker detects one file at a time and
holds at most 2, counting the one running; past that it answers 503.

On Cloud Run (2 vCPU), a 1600 × 2400 scanned page took 21 to 24 s, and the first request after
the service scaled to zero a few seconds more for the cold start; a small born-digital PDF page
takes well under a second.

**Request** — `multipart/form-data`, at most 32 MiB with a `Content-Length`

| Field | Type | Description |
|-------|------|-------------|
| `file` | file | A PNG, JPEG, TIFF (each frame a page) or PDF of at most 5 pages |

The pages to be rendered hold at most 60 megapixels in all: an image's as stored, a scanned PDF
page's at 200 dpi. A born-digital page is not rendered and does not count. No page to be
rendered may be more than 100 times as long as it is wide.

**Example**
```bash
curl -X POST $BASE/api/detect \
  -H "X-API-Key: $KEY" \
  -F "file=@page.pdf"
```

**Response** `200` — `DetectResult`, for a born-digital PDF with a line drawn through "63"
(coordinates shortened)
```json
{
  "filename": "page.pdf",
  "page_count": 1,
  "page_sources": ["native"],
  "words": [
    {
      "page": 1,
      "text": "63",
      "chars": "63",
      "bbox_frac": [0.3704, 0.5531, 0.4234, 0.7249],
      "partial": false,
      "final": true,
      "confidence": null
    }
  ],
  "passages": [{ "page": 1, "text": "63", "bbox_frac": [0.37043, 0.55312, 0.42338, 0.72488] }],
  "markdown": "Barometer reading\nThermometer ~~63~~ 60",
  "clean_text": "Barometer reading\nThermometer 60",
  "warnings": []
}
```

- `page_sources` holds one of `native`, `scanned` or `blank` per page.
- `words` lists each candidate the detector kept. Those with `final: true` are reported struck;
  the rest it did not confirm. `chars` is the struck part of `text`, and `partial`
  says it is not all of it.
- `confidence` is StrikeNet's probability for a scanned word. It is `null` on a born-digital page,
  where a strike is exact, and for a scanned word too small to score.
- Pages count from 1, and `bbox_frac` is `[x0, y0, x1, y1]` as fractions of the page, from its
  top left.
- `markdown` marks struck words `~~like this~~`, and `clean_text` leaves them out.
- `warnings` are the detector's own messages: they count pages from 0 and can name package
  options this API does not take.

**Errors**

| Status | Cause |
|--------|-------|
| 400 | A malformed multipart body |
| 401 | Missing or wrong `X-API-Key` (only when the server has `API_KEYS`) |
| 411 | Missing `Content-Length` header, or a chunked body |
| 413 | Body larger than 32 MiB, more than 5 pages, or pages over 60 megapixels in all |
| 415 | Unsupported file type (only `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.pdf`) |
| 422 | Missing `file`, a name over 255 characters, an image that is not a readable PNG, JPEG or TIFF, a `.pdf` that is not a readable PDF, a password-protected PDF, or a page too narrow to read |
| 500 | The detector failed |
| 503 | The worker's queue is full; retry after the `Retry-After` seconds |
| 504 | Detection ran past 300 s |

---

### `POST /api/upload`

Upload one or more page scans, photos or PDFs as a batch for review.

The files are stored in the GCS bucket named by `GCS_BUCKET`, or under `UPLOAD_DIR` (default
`_uploads/`) when that is unset, and the batch comes back at once with `status: "processing"`.
A background worker then runs each file through detection once, in upload order, sharing
`/api/detect`'s single detector and its page, size and 300 s limits. As each file finishes,
`pages` and `processed` rise. When all are done the batch is `ready`, or `failed` if no file could
be read; a file that fails alone is named in `warnings`. Each batch is run by one instance at a
time, the one holding its lease (`uploads/<id>/lease.json`); if that instance stops, another one
(or the same one, restarted) runs the batch again from the start, within about 80 s.

With `handwritten=true`, the files skip the detector, which misses most strikes on handwriting:
each page comes back as one `unsure` item covering the page (`text` empty, `bbox_frac`
`[0, 0, 1, 1]`), for a reviewer to transcribe in the decision's `value`.

**Request** — `multipart/form-data`, at most 100 MiB and 50 files, with a `Content-Length`

| Field | Type | Description |
|-------|------|-------------|
| `files` | file[] | One or more page images (PNG, JPEG, TIFF, or PDF) |
| `handwritten` | boolean | Optional, default `false`: send every file to manual review |

**Example**
```bash
curl -X POST $BASE/api/upload \
  -H "X-API-Key: $KEY" \
  -F "files=@page1.png" \
  -F "files=@page2.pdf"
```

**Response** `200` — `Batch`
```json
{
  "id": "01a1a499fbe273a3a1391803005715d6",
  "name": "2 files",
  "project": "Climate Data Rescue",
  "pages": 0,
  "status": "processing",
  "processed": 0.0,
  "autoAccepted": 0,
  "queued": 0,
  "error": null,
  "warnings": []
}
```

**Errors**

| Status | Cause |
|--------|-------|
| 400 | A malformed multipart body |
| 401 | Missing or wrong `X-API-Key` (only when the server has `API_KEYS`) |
| 411 | Missing `Content-Length` header, or a chunked body |
| 413 | Upload larger than 100 MiB, or more than 50 files |
| 415 | Unsupported file type (only `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.pdf`) |
| 422 | Missing `files`, or a file name over 255 characters |
| 503 | Storage is unavailable |

Its id is a UUIDv7, so ids sort by upload time.

---

## Review

The review routes read what the worker saved. Every one needs the key when the server has
`API_KEYS`; a page image is then fetched with the header too, not by a plain `<img src>`.

Ids are checked before they reach storage: a batch id is 32 hex characters, an item id is
`p{page}-w{n}` (the batch's page, counted from 1 across its files, then the word's place among
that page's flags), and a reviewer is 1 to 64 of `a-z`, `0-9`, `_` and `-`. Anything else is a
`422`; an unknown batch, item or page is a `404`.

| Method | Path | Request | Response |
|--------|------|---------|----------|
| `GET` | `/api/batches` | | `Batch[]`, newest first |
| `GET` | `/api/batches/{id}` | | `Batch` |
| `GET` | `/api/batches/{id}/items` | | `ReviewItem[]` |
| `GET` | `/api/batches/{id}/pages/{n}` | | the page as `image/png` |
| `PUT` | `/api/batches/{id}/decisions/{item_id}` | `DecisionIn` | `Decision` |
| `DELETE` | `/api/batches/{id}/decisions/{item_id}?reviewer=vl` | | `204` |
| `GET` | `/api/batches/{id}/export?format=json\|csv\|markdown\|text` | | rows or a file |

Items, decisions and export answer `409` while the batch is processing.

### Items

One item per word the detector flagged. `detector` is the package's call: `struck`,
`not_struck` or `unsure`. Only `unsure` items are queued (`Batch.queued`); the rest count in
`autoAccepted`, and a reviewer can overturn them. `decisions` holds every reviewer's decision on
the item, oldest first. The newest counts, else the detector's call.

```json
{
  "id": "p1-w1",
  "batchId": "01a1a499fbe273a3a1391803005715d6",
  "file": "page1.png",
  "page": 1,
  "text": "Thermometer",
  "chars": "Thermometer",
  "partial": false,
  "bbox_frac": [0.53, 0.19, 0.89, 0.47],
  "confidence": 0.97,
  "detector": "struck",
  "decisions": []
}
```

### Decisions and undo

`PUT` saves one reviewer's decision on an item, replacing only that reviewer's earlier one;
`verdict` is `struck` or `not_struck`, and `value` is the word as it should read. The server
dates it. `DELETE` with the reviewer undoes it, and the item falls back to the next newest
decision, or the detector's call; with no decision by that reviewer it is a `404`.

```bash
curl -X PUT $BASE/api/batches/$ID/decisions/p1-w1 \
  -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"verdict": "not_struck", "value": "Thermometer", "reviewer": "vl"}'
curl -X DELETE "$BASE/api/batches/$ID/decisions/p1-w1?reviewer=vl" -H "X-API-Key: $KEY"
```

### Export

| `format` | Response |
|----------|----------|
| `json` (default) | `ExportRow[]`: per item `file`, `page`, `text`, `chars`, its `final` call, `value`, `decidedBy` (`detector` or the reviewer) and `at` |
| `csv` | The same rows as `text/csv`; a cell starting with `=`, `+`, `-`, `@`, a tab or a CR gets a leading `'`, unless it is a plain number |
| `markdown` | Each file's text as reviewed, struck words as `~~word~~`, rebuilt by the package's `render_text` |
| `text` | The same, with the struck words left out |

A handwritten file's text is its pages' transcriptions.

## Response headers

All responses except `/health` and CORS preflights include:

| Header | Description |
|--------|-------------|
| `X-Request-ID` | 8-character hex ID for correlating with server logs |

## Schemas

Full schema definitions are in the OpenAPI spec at `/openapi.json`. The Pydantic source models
live in `model/detect.py` (StruckWord, Passage, DetectResult), `model/review.py` (Batch,
ReviewItem, Decision, DecisionIn, ExportRow), and `model/metrics.py` (ModelMetrics,
BenchmarkResponse).
