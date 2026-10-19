import functools
import json
import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, BinaryIO

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from model.detect import DetectResult, StruckWord
from model.metrics import BenchmarkResponse
from model.review import Batch
from src.backend.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

GCS_BUCKET = os.environ.get("GCS_BUCKET", "ac215-group8-climate-uploads")
MAX_UPLOAD_MB = 100
MAX_FILES = 50
UPLOAD_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info(
        "Application started",
        extra={
            "app_env": os.environ.get("APP_ENV", "development"),
            "log_level": os.environ.get("LOG_LEVEL", "info"),
        },
    )
    yield


app = FastAPI(
    title="Climate Data Rescue",
    description="Strikethrough detection API for historical ship logbook scans.",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def log_requests(request: Request, call_next: Any) -> Any:
    if request.url.path == "/health":
        return await call_next(request)

    request_id = uuid.uuid4().hex[:8]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - start) * 1000
        logger.exception(
            "Unhandled error",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "duration_ms": round(duration_ms, 1),
            },
        )
        raise
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s %s",
        request.method,
        request.url.path,
        response.status_code,
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round(duration_ms, 1),
        },
    )
    response.headers["X-Request-ID"] = request_id
    return response


@app.middleware("http")
async def limit_upload_size(request: Request, call_next: Any) -> Any:
    if request.method == "POST" and request.url.path == "/api/upload":
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
        if int(length) > MAX_UPLOAD_MB * 1024 * 1024:
            return JSONResponse(
                {"detail": f"Upload is larger than {MAX_UPLOAD_MB} MB"}, status_code=413
            )
    return await call_next(request)


_cors_origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_metrics_raw = json.loads((Path(__file__).parent / "sample_metrics.json").read_text())
_metrics = BenchmarkResponse.model_validate(_metrics_raw)


@functools.cache
def _bucket() -> Any:
    from google.cloud import storage

    return storage.Client().bucket(GCS_BUCKET)


def _upload_to_gcs(file: BinaryIO, destination: str, content_type: str) -> None:
    _bucket().blob(destination).upload_from_file(file, content_type=content_type, rewind=True)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/metrics")
def metrics() -> BenchmarkResponse:
    return _metrics


def _mock_detect(filename: str) -> DetectResult:
    return DetectResult(
        filename=filename,
        page_count=1,
        page_sources=["scanned"],
        words=[
            StruckWord(
                page=1,
                text="72",
                bbox_frac=(0.45, 0.32, 0.48, 0.35),
                partial=False,
                final=True,
                confidence=0.94,
            ),
            StruckWord(
                page=1,
                text="68",
                bbox_frac=(0.45, 0.40, 0.48, 0.43),
                partial=False,
                final=True,
                confidence=0.87,
            ),
        ],
        passages=["72 (struck, corrected to 74)", "68 (struck, corrected to 67)"],
        markdown="~~72~~ → 74\n~~68~~ → 67",
        clean_text="74\n67",
        warnings=["Mock detection: real model not yet integrated"],
    )


@app.post("/api/detect", summary="Detect struck-through words in a page image")
async def detect(file: UploadFile) -> DetectResult:
    await file.read()
    filename = file.filename or "upload"
    result = _mock_detect(filename)
    logger.info(
        "Detection complete",
        extra={"file_name": filename, "word_count": len(result.words)},
    )
    return result


@app.post("/api/upload")
def upload(files: list[UploadFile]) -> Batch:
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"At most {MAX_FILES} files per upload")
    exts = [Path(f.filename or "").suffix.lower() for f in files]
    rejected = [f.filename for f, ext in zip(files, exts) if ext not in UPLOAD_CONTENT_TYPES]
    if rejected:
        raise HTTPException(
            415,
            f"Unsupported file type: {', '.join(map(str, rejected))}. "
            f"Upload {', '.join(UPLOAD_CONTENT_TYPES)}",
        )

    batch_id = uuid.uuid4().hex[:12]
    logger.info("Upload started", extra={"batch_id": batch_id, "file_count": len(files)})
    total_pages = 0
    for f, ext in zip(files, exts):
        blob_name = f"uploads/{batch_id}/{uuid.uuid4().hex[:8]}{ext}"
        try:
            _upload_to_gcs(f.file, blob_name, UPLOAD_CONTENT_TYPES[ext])
        except Exception:
            logger.exception("Upload of %s to gs://%s failed", f.filename, GCS_BUCKET)
            raise HTTPException(503, "Upload storage is unavailable")
        total_pages += 3 if ext == ".pdf" else 1

    name = (files[0].filename or "upload") if len(files) == 1 else f"{len(files)} files"
    logger.info("Upload complete", extra={"batch_id": batch_id, "pages": total_pages})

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
