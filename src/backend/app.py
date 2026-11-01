import json
import logging
import os
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter

from model.detect import DetectResult, StruckWord
from model.metrics import BenchmarkResponse
from model.review import ID_PATTERN, Batch, Decision, DecisionRequest, ReviewItem
from src.backend.logging_config import setup_logging
from src.backend.storage import make_storage

setup_logging()
logger = logging.getLogger(__name__)
MAX_UPLOAD_MB = 100
MAX_JSON_KB = 16
MAX_FILES = 50
UPLOAD_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
BATCH_STORAGE_UNAVAILABLE = "Batch storage is unavailable"

IdParam = Annotated[str, PathParam(pattern=ID_PATTERN)]
_review_items = TypeAdapter(list[ReviewItem])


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


# Registered before log_requests, so it runs inside it and its refusals are logged too.
@app.middleware("http")
async def limit_body_size(request: Request, call_next: Any) -> Any:
    if request.method == "POST" and request.url.path == "/api/upload":
        limit, too_large = MAX_UPLOAD_MB * 1024 * 1024, f"Upload is larger than {MAX_UPLOAD_MB} MB"
    elif request.method == "PUT":
        limit, too_large = MAX_JSON_KB * 1024, f"Request body is larger than {MAX_JSON_KB} KB"
    else:
        return await call_next(request)
    # A chunked body can run past its Content-Length, so only a plain declared length is trusted.
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or not length.isdigit():
        return JSONResponse({"detail": "Content-Length is required"}, status_code=411)
    if int(length) > limit:
        return JSONResponse({"detail": too_large}, status_code=413)
    return await call_next(request)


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


_cors_origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)

_metrics_raw = json.loads((Path(__file__).parent / "sample_metrics.json").read_text())
_metrics = BenchmarkResponse.model_validate(_metrics_raw)

store = make_storage()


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

    batch_id = uuid.uuid7().hex
    logger.info("Upload started", extra={"batch_id": batch_id, "file_count": len(files)})
    total_pages = 0
    for f, ext in zip(files, exts):
        blob_name = f"uploads/{batch_id}/{uuid.uuid4().hex[:8]}{ext}"
        try:
            store.put_file(blob_name, f.file, UPLOAD_CONTENT_TYPES[ext])
        except Exception:
            logger.exception("Upload of %s failed", f.filename)
            raise HTTPException(503, "Upload storage is unavailable")
        total_pages += 3 if ext == ".pdf" else 1

    name = (files[0].filename or "upload") if len(files) == 1 else f"{len(files)} files"
    batch = Batch(
        id=batch_id,
        name=name,
        project="Climate Data Rescue",
        pages=total_pages,
        status="processing",
        processed=0,
        autoAccepted=0,
        queued=0,
    )
    try:
        store.put_json(_batch_key(batch_id), batch.model_dump(mode="json"))
    except Exception:
        logger.exception("Saving batch %s failed", batch_id)
        raise HTTPException(503, "Upload storage is unavailable")
    logger.info("Upload complete", extra={"batch_id": batch_id, "pages": total_pages})
    return batch


# A batch is batches/{id}/batch.json and items.json. Its decisions are one object per reviewer
# per item, so two reviewers never overwrite each other and no write has to read first; they sit
# outside batches/ so listing batches never pages through them.
def _batch_key(batch_id: str) -> str:
    return f"batches/{batch_id}/batch.json"


def _items_key(batch_id: str) -> str:
    return f"batches/{batch_id}/items.json"


def _decision_key(batch_id: str, item_id: str, reviewer: str) -> str:
    return f"decisions/{batch_id}/{item_id}/{reviewer}.json"


def _read_json(key: str) -> Any:
    """The stored object; KeyError if absent, ValueError if corrupt, 503 if storage fails."""
    try:
        raw = store.get(key)
    except KeyError:
        raise
    except Exception:
        logger.exception("Reading %s failed", key)
        raise HTTPException(503, BATCH_STORAGE_UNAVAILABLE)
    return json.loads(raw)


def _load_batch(batch_id: str) -> Batch:
    try:
        return Batch.model_validate(_read_json(_batch_key(batch_id)))
    except KeyError:
        raise HTTPException(404, "Batch not found")


def _load_items(batch_id: str) -> list[ReviewItem]:
    try:
        return _review_items.validate_python(_read_json(_items_key(batch_id)))
    except KeyError:
        return []


@app.get("/api/batches", summary="List batches, newest first")
def list_batches() -> list[Batch]:
    try:
        keys = store.list_prefix("batches/")
    except Exception:
        logger.exception("Listing batches failed")
        raise HTTPException(503, BATCH_STORAGE_UNAVAILABLE)
    records = [k for k in keys if k.count("/") == 2 and k.endswith("/batch.json")]
    batches = []
    # Upload ids are UUIDv7s, so descending key order is newest first.
    for key in sorted(records, reverse=True):
        try:
            batches.append(Batch.model_validate(_read_json(key)))
        except KeyError:
            continue
        except ValueError:
            logger.warning("Skipping unreadable batch record %s", key, exc_info=True)
    return batches


@app.put(
    "/api/batches/{batch_id}/decisions/{item_id}",
    summary="Record one reviewer's decision on a review item",
)
def record_decision(batch_id: IdParam, item_id: IdParam, body: DecisionRequest) -> Decision:
    batch = _load_batch(batch_id)
    if batch.status != "ready":
        raise HTTPException(409, "Batch is not ready for review")
    if not any(item.id == item_id for item in _load_items(batch_id)):
        raise HTTPException(404, "Review item not found")

    decision = Decision(**body.model_dump(), at=datetime.now(UTC))
    key = _decision_key(batch_id, item_id, decision.reviewer)
    try:
        store.put_json(key, decision.model_dump(mode="json"))
    except Exception:
        logger.exception("Saving decision %s failed", key)
        raise HTTPException(503, BATCH_STORAGE_UNAVAILABLE)
    logger.info(
        "Decision recorded",
        extra={"batch_id": batch_id, "item_id": item_id, "verdict": decision.verdict},
    )
    return decision


_static_dir = Path(__file__).parent / "static"
if _static_dir.is_dir():
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="static")
