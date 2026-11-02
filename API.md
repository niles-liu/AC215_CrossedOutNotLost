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

Detect struck-through words in a page scan or a PDF with `pdf-strikethrough-detect` 0.14.0 and its
shipped model. A born-digital PDF page is read exactly from its drawings. A scanned page or image
goes through RapidOCR word boxes, stroke geometry and StrikeNet. An image is read at the
resolution its metadata gives, or 200 dpi if none; one claiming under 100 dpi (a camera's
placeholder) is read as 200 dpi, with a warning, and one over 300 dpi is scaled down to 200.

Each file is detected in its own process, stopped if it runs past 300 s. A scanned page takes
seconds to minutes on a CPU, most of it in OCR. Each server worker detects one file at a time and
holds at most 2, counting the one running; past that it answers 503.

**Request** — `multipart/form-data`, at most 32 MB with a `Content-Length`

| Field | Type | Description |
|-------|------|-------------|
| `file` | file | A PNG, JPEG, TIFF (each frame a page) or PDF of at most 5 pages |

The pages to be rendered hold at most 60 megapixels in all: an image's as stored, a scanned PDF
page's at 200 dpi. A born-digital page is not rendered and does not count. No page to be
rendered may be more than 100 times as long as it is wide.

**Example**
```bash
curl -X POST http://localhost:8000/api/detect \
  -F "file=@page.png"
```

**Response** `200` — `DetectResult`
```json
{
  "filename": "page.png",
  "page_count": 1,
  "page_sources": ["scanned"],
  "words": [
    {
      "page": 1,
      "text": "Thermometer",
      "chars": "Thermometer",
      "bbox_frac": [0.535, 0.2255, 0.898, 0.451],
      "partial": false,
      "final": true,
      "confidence": 1.0
    }
  ],
  "passages": [{ "page": 1, "text": "Thermometer", "bbox_frac": [0.535, 0.2255, 0.898, 0.451] }],
  "markdown": "Barometer ~~Thermometer~~\nPressure",
  "clean_text": "Barometer\nPressure",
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
| 411 | Missing `Content-Length` header, or a chunked body |
| 413 | Body larger than 32 MB, more than 5 pages, or pages over 60 megapixels in all |
| 415 | Unsupported file type (only `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.pdf`) |
| 422 | Missing `file`, a name over 255 characters, an image that is not a readable PNG, JPEG or TIFF, a `.pdf` that is not a readable PDF, a password-protected PDF, or a page too narrow to read |
| 500 | The detector failed |
| 503 | The worker's queue is full; retry after the `Retry-After` seconds |
| 504 | Detection ran past 300 s |

---

### `POST /api/upload`

Upload one or more page scans, photos or PDFs as a batch for review.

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
| 400 | A malformed multipart body |
| 411 | Missing `Content-Length` header, or a chunked body |
| 413 | Upload exceeds 100 MB or more than 50 files |
| 415 | Unsupported file type (only `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.pdf`) |
| 422 | Missing `files`, or a file name over 255 characters |
| 503 | GCS storage is unavailable |

Its id is a UUIDv7, so ids sort by upload time. Until a worker runs the detector, an uploaded
batch stays `processing`.

## Response headers

All responses except `/health` and CORS preflights include:

| Header | Description |
|--------|-------------|
| `X-Request-ID` | 8-character hex ID for correlating with server logs |

## Schemas

Full schema definitions are in the OpenAPI spec at `/openapi.json`. The Pydantic source models
live in `model/detect.py` (StruckWord, Passage, DetectResult), `model/review.py` (Batch,
ReviewItem, AutoCell, Decision), and `model/metrics.py` (ModelMetrics,
BenchmarkResponse).
