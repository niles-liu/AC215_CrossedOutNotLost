import asyncio
import json
import logging
import multiprocessing
import os
import time
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, BinaryIO

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import TypeAdapter

from model.detect import DetectResult, Passage, StruckWord
from model.metrics import BenchmarkResponse
from model.review import ID_PATTERN, Batch, Decision, DecisionRequest, ReviewItem
from src.backend import detection
from src.backend.logging_config import setup_logging
from src.backend.storage import make_storage

setup_logging()
logger = logging.getLogger(__name__)
MAX_UPLOAD_MB = 100
MAX_JSON_KB = 16
MAX_FILES = 50
MAX_NAME_CHARS = 255
# Cloud Run takes at most 32 MiB in an HTTP/1 request.
MAX_DETECT_MB = 32
MAX_DETECT_QUEUE = 2
DETECT_TIMEOUT_S = 300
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
    description="Strikethrough detection and review API for scanned and photographed documents.",
    version="0.1.0",
    lifespan=lifespan,
)


# Registered before log_requests, so it runs inside it and its refusals are logged too.
@app.middleware("http")
async def limit_body_size(request: Request, call_next: Any) -> Any:
    if request.method == "POST" and request.url.path == "/api/upload":
        limit, too_large = MAX_UPLOAD_MB * 1024 * 1024, f"Upload is larger than {MAX_UPLOAD_MB} MB"
    elif request.method == "POST" and request.url.path == "/api/detect":
        limit, too_large = (
            MAX_DETECT_MB * 1024 * 1024,
            f"Request body is larger than {MAX_DETECT_MB} MB",
        )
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
        logger.exception(
            "Unhandled error",
            extra={"request_id": request_id, "method": request.method, "path": request.url.path},
        )
        # Answered here, not re-raised, so a 500 keeps its X-Request-ID and CORS headers.
        response = JSONResponse({"detail": "Internal Server Error"}, status_code=500)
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


def _unsupported_type(names: list[str]) -> HTTPException:
    return HTTPException(
        415, f"Unsupported file type: {', '.join(names)}. Upload {', '.join(UPLOAD_CONTENT_TYPES)}"
    )


# One detection at a time per worker, in a child process waited on from one thread, so queued
# requests hold neither a threadpool thread nor the event loop.
_detector = ThreadPoolExecutor(max_workers=1, thread_name_prefix="detect")
_detect_pending = 0
# On Linux, children fork from a server that imported the package once; OCR and the model still
# load in each child.
if multiprocessing.get_start_method() == "forkserver":
    multiprocessing.set_forkserver_preload(["src.backend.detection", "pdf_strikethrough"])


def _check_names(names: list[str]) -> None:
    """Runs before anything that echoes a name, such as a 415."""
    if any(len(name) > MAX_NAME_CHARS for name in names):
        raise HTTPException(422, f"File names are at most {MAX_NAME_CHARS} characters")


def _answer_in_child(ext: str, data: bytes) -> tuple[int, Any]:
    """detection.answer() in a child process, which is killed past the deadline."""
    receiver, sender = multiprocessing.Pipe(duplex=False)
    child = multiprocessing.Process(
        target=detection.run, args=(sender, ext, data, DETECT_TIMEOUT_S), daemon=True
    )
    child.start()
    sender.close()
    try:
        if not receiver.poll(DETECT_TIMEOUT_S):
            return 504, f"Detection ran past {DETECT_TIMEOUT_S} s"
        return receiver.recv()
    except EOFError, OSError:
        pass  # it died before answering, and is logged below once reaped
    finally:
        child.kill()
        child.join()
        receiver.close()
    logger.error("Detection process died", extra={"exit_code": child.exitcode})
    return 500, "Detection failed"


def _detect_file(filename: str, ext: str, file: BinaryIO) -> DetectResult:
    data = file.read()
    status, res = _answer_in_child(ext, data)
    if status == 504:
        logger.warning("Detection timed out", extra={"file_name": filename, "bytes": len(data)})
    if status != 200:
        raise HTTPException(status, res)
    return DetectResult(
        filename=filename,
        page_count=res["page_count"],
        page_sources=res["page_sources"],
        words=[
            StruckWord(
                page=w["page"] + 1,
                text=w["text"],
                chars=w["chars"],
                bbox_frac=w["bbox_frac"],
                partial=w["partial"],
                final=w["final"],
                confidence=w.get("cnn_prob"),
            )
            for w in res["words"]
        ],
        passages=[
            Passage(page=p["page"] + 1, text=p["text"], bbox_frac=p["bbox_frac"])
            for p in res["passages"]
        ],
        markdown=res["markdown"],
        clean_text=res["clean_text"],
        warnings=res["warnings"],
    )


@app.post("/api/detect", summary="Detect struck-through words in a scan or PDF")
async def detect(file: UploadFile) -> DetectResult:
    global _detect_pending
    filename = file.filename or "upload"
    _check_names([filename])
    ext = Path(filename).suffix.lower()
    if ext not in UPLOAD_CONTENT_TYPES:
        raise _unsupported_type([filename])
    if _detect_pending >= MAX_DETECT_QUEUE:
        logger.warning("Detection queue full", extra={"file_name": filename})
        raise HTTPException(
            503, "Detection is busy; try again shortly", headers={"Retry-After": "30"}
        )
    _detect_pending += 1
    try:
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(_detector, _detect_file, filename, ext, file.file)
    finally:
        _detect_pending -= 1
    logger.info(
        "Detection complete",
        extra={
            "file_name": filename,
            "pages": result.page_count,
            "word_count": len(result.words),
            "struck": sum(w.final for w in result.words),
            "warnings": result.warnings,
        },
    )
    return result


@app.post("/api/upload")
def upload(files: list[UploadFile]) -> Batch:
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"At most {MAX_FILES} files per upload")
    _check_names([f.filename or "" for f in files])
    exts = [Path(f.filename or "").suffix.lower() for f in files]
    rejected = [str(f.filename) for f, ext in zip(files, exts) if ext not in UPLOAD_CONTENT_TYPES]
    if rejected:
        raise _unsupported_type(rejected)

    batch_id = uuid.uuid7().hex
    logger.info("Upload started", extra={"batch_id": batch_id, "file_count": len(files)})
    total_pages = 0
    stored: list[str] = []
    for f, ext in zip(files, exts):
        blob_name = f"uploads/{batch_id}/{uuid.uuid4().hex[:8]}{ext}"
        try:
            store.put_file(blob_name, f.file, UPLOAD_CONTENT_TYPES[ext])
        except Exception:
            logger.exception("Upload of %s failed", f.filename)
            _discard(stored)
            raise HTTPException(503, "Upload storage is unavailable")
        stored.append(blob_name)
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
        _discard(stored)
        raise HTTPException(503, "Upload storage is unavailable")
    logger.info("Upload complete", extra={"batch_id": batch_id, "pages": total_pages})
    return batch


def _discard(keys: list[str]) -> None:
    """Best effort, so a failed upload leaves no file without a batch."""
    for key in keys:
        try:
            store.delete(key)
        except Exception:
            logger.warning("Removing %s failed", key, exc_info=True)


# A batch is batches/{id}/batch.json and items.json. Decisions are one object per reviewer per
# item, so no write overwrites another or reads first, and live outside batches/ so listing
# batches skips them.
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


# Still to come, by the review contract in model/review.py:
#   GET    /api/batches/{id}/items       each item with decisions: list[Decision]
#   GET    /api/batches/{id}/pages/{n}   batches/{id}/pages/{n}.png
#   DELETE /api/batches/{id}/decisions/{item_id}?reviewer=vl
#   GET    /api/batches/{id}/export?format=csv|json   a row per item: file, page, text, chars, its
#          final call, value, who decided ("detector" or the reviewer) and when. A CSV cell
#          starting with =, +, -, @, a tab or a CR gets a leading ', unless it is a plain number.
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
