# API Reference

## Base URL

| Environment | URL |
|-------------|-----|
| Local dev | `http://localhost:8000` |
| Production | `http://<EXTERNAL_IP>` (from `kubectl get svc climate-data-rescue`) |

## Interactive docs

When the server is running, interactive API documentation is available at:

- **Swagger UI**: `/docs`
- **ReDoc**: `/redoc`
- **OpenAPI JSON**: `/openapi.json`

## Endpoints

### `GET /health`

Health check used by Kubernetes readiness and liveness probes.

**Response** `200`
```json
{ "status": "ok" }
```

---

### `GET /api/metrics`

Returns benchmark results comparing model performance on the strikethrough detection task.

**Response** `200` — `BenchmarkResponse`
```json
{
  "benchmark": "Climate Data Rescue - Strikethrough Detection",
  "date": "2026-10-15",
  "dataset": "NARA Ship Logbook Scans (dry-bulb temperature column)",
  "num_pages": 500,
  "models": [
    {
      "name": "Fine-tuned CNN (HWG)",
      "provider": "Ours",
      "type": "fine_tuned_cnn",
      "accuracy": 91.2,
      "f1_score": 0.923,
      "precision": 0.934,
      "recall": 0.912,
      "latency_ms": 52,
      "cost_per_1k_pages": 0.0
    }
  ]
}
```

---

### `POST /api/detect`

Detect struck-through words in a single page image. Currently returns mock data; the response
schema matches the production model output.

**Request** — `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `file` | file | A single page image (PNG, JPEG, TIFF, or PDF) |

**Example**
```bash
curl -X POST http://localhost:8000/api/detect \
  -F "file=@logbook_page_042.png"
```

**Response** `200` — `DetectResult`
```json
{
  "filename": "logbook_page_042.png",
  "page_count": 1,
  "page_sources": ["scanned"],
  "words": [
    {
      "page": 1,
      "text": "72",
      "bbox_frac": [0.45, 0.32, 0.48, 0.35],
      "partial": false,
      "final": true,
      "confidence": 0.94
    }
  ],
  "passages": ["72 (struck, corrected to 74)"],
  "markdown": "~~72~~ → 74",
  "clean_text": "74",
  "warnings": ["Mock detection: real model not yet integrated"]
}
```

**Errors**

| Status | Cause |
|--------|-------|
| 422 | Missing `file` field |

---

### `POST /api/upload`

Upload one or more logbook page scans to GCS for batch processing.

**Request** — `multipart/form-data`

| Field | Type | Description |
|-------|------|-------------|
| `files` | file[] | One or more page images (PNG, JPEG, TIFF, or PDF) |

**Example**
```bash
curl -X POST http://localhost:8000/api/upload \
  -F "files=@page1.png" \
  -F "files=@page2.pdf"
```

**Response** `200` — `Batch`
```json
{
  "id": "019a3c1e5b2a7d4c8e6f0a1b2c3d4e5f",
  "name": "2 files",
  "project": "Climate Data Rescue",
  "pages": 4,
  "status": "processing",
  "processed": 0,
  "autoAccepted": 0,
  "queued": 0,
  "error": null
}
```

**Errors**

| Status | Cause |
|--------|-------|
| 411 | Missing `Content-Length` header, or a chunked body |
| 413 | Upload exceeds 100 MB or more than 50 files |
| 415 | Unsupported file type (only `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.pdf`) |
| 503 | GCS storage is unavailable |

The batch is saved to `batches/{id}/batch.json` and listed by `GET /api/batches`. Its id is a
UUIDv7, so ids sort by upload time. Until upload runs the detector, an uploaded batch stays
`processing`.

---

### `GET /api/batches`

Every batch, in descending id order: newest first for uploads. A corrupt record is skipped and
logged as a warning; a storage failure is a 503.

**Example**
```bash
curl http://localhost:8000/api/batches
```

**Response** `200` — `Batch[]` (each as in `POST /api/upload`)

**Errors**

| Status | Cause |
|--------|-------|
| 503 | Storage is unavailable |

---

### `PUT /api/batches/{batch_id}/decisions/{item_id}`

Record one reviewer's decision on a review item. Each reviewer's decision is stored separately
(`decisions/{batch_id}/{item_id}/{reviewer}.json`), so two reviewers never overwrite each other;
a reviewer who decides again replaces their own. The server dates the decision.

`batch_id`, `item_id` and `reviewer` are 1–64 letters, digits, `_` or `-`, starting with a letter
or digit. Reviewers are case-insensitive and stored lowercased. The batch must be `ready` and hold
the item, which only test fixtures do until upload runs the detector.

**Request** — `application/json`, at most 16 KB with a `Content-Length`

| Field | Type | Description |
|-------|------|-------------|
| `verdict` | `"struck"` \| `"not_struck"` \| `"edited"` | The reviewer's call |
| `value` | string, ≤ 256 characters | The cell's value after review |
| `reviewer` | string | The reviewer's id |

**Example**
```bash
curl -X PUT http://localhost:8000/api/batches/019a3c1e5b2a7d4c8e6f0a1b2c3d4e5f/decisions/p1-dry_bulb-r12 \
  -H "Content-Type: application/json" \
  -d '{"verdict": "edited", "value": "73", "reviewer": "VL"}'
```

**Response** `200` — the stored `Decision`
```json
{ "verdict": "edited", "value": "73", "reviewer": "vl", "at": "2026-11-01T14:00:02.481605Z" }
```

**Errors**

| Status | Cause |
|--------|-------|
| 404 | No such batch, or no such review item in it |
| 409 | The batch is not ready for review |
| 411 | Missing `Content-Length` header, or a chunked body |
| 413 | Body larger than 16 KB |
| 422 | An invalid id, reviewer or decision |
| 500 | The stored batch or its items are corrupt |
| 503 | Storage is unavailable |

## Response headers

All responses (except `/health`) include:

| Header | Description |
|--------|-------------|
| `X-Request-ID` | 8-character hex ID for correlating with server logs |

## Schemas

Full schema definitions are in the OpenAPI spec at `/openapi.json`. The Pydantic source models
live in `model/detect.py` (StruckWord, DetectResult), `model/review.py` (Batch, ReviewItem,
AutoCell, DecisionRequest, Decision), and `model/metrics.py` (ModelMetrics, BenchmarkResponse).
