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
  "id": "a1b2c3d4e5f6",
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
| 411 | Missing `Content-Length` header |
| 413 | Upload exceeds 100 MB or more than 50 files |
| 415 | Unsupported file type (only `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.pdf`) |
| 503 | GCS storage is unavailable |

## Response headers

All responses (except `/health`) include:

| Header | Description |
|--------|-------------|
| `X-Request-ID` | 8-character hex ID for correlating with server logs |

## Schemas

Full schema definitions are in the OpenAPI spec at `/openapi.json`. The Pydantic source models
live in `model/detect.py` (StruckWord, DetectResult), `model/review.py` (Batch, ReviewItem,
AutoCell, Decision), and `model/metrics.py` (ModelMetrics, BenchmarkResponse).
