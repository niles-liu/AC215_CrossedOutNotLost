import json
import os
import uuid
from pathlib import Path

from fastapi import FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from model.detect import Batch
from model.metrics import BenchmarkResponse

app = FastAPI(title="Climate Data Rescue")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_metrics_raw = json.loads((Path(__file__).parent / "sample_metrics.json").read_text())
_metrics = BenchmarkResponse.model_validate(_metrics_raw)

GCS_BUCKET = os.environ.get("GCS_BUCKET", "ac215-group8-climate-uploads")


def _upload_to_gcs(data: bytes, destination: str, content_type: str) -> str:
    from google.cloud import storage

    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET)
    blob = bucket.blob(destination)
    blob.upload_from_string(data, content_type=content_type)
    return f"gs://{GCS_BUCKET}/{destination}"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/metrics")
def metrics() -> BenchmarkResponse:
    return _metrics


@app.post("/api/upload")
async def upload(files: list[UploadFile]) -> Batch:
    batch_id = uuid.uuid4().hex[:12]
    total_pages = 0

    for f in files:
        data = await f.read()
        filename = f.filename or "upload"
        content_type = f.content_type or "application/octet-stream"
        ext = Path(filename).suffix.lower()
        blob_name = f"uploads/{batch_id}/{uuid.uuid4().hex[:8]}{ext}"

        try:
            _upload_to_gcs(data, blob_name, content_type)
        except Exception:
            pass

        total_pages += 3 if ext == ".pdf" else 1

    name = files[0].filename or "upload" if len(files) == 1 else f"{len(files)} files"

    return Batch(
        id=batch_id,
        name=name,
        project="Climate Data Rescue",
        pages=total_pages,
        status="processing",
        processed=0,
        autoAccepted=0,
        queued=0,
    )


_static_dir = Path(__file__).parent / "static"
if _static_dir.is_dir():
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="static")
