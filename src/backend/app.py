import asyncio
import hmac
import json
import logging
import multiprocessing
import os
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, BinaryIO, Literal

from fastapi import FastAPI, Form, HTTPException, Query, Request, Response, Security, UploadFile
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles

from model.detect import DetectResult, Passage, StruckWord
from model.metrics import BenchmarkResponse
from model.review import (
    BATCH_ID,
    ITEM_ID,
    REVIEWER,
    Batch,
    Decision,
    DecisionIn,
    ExportRow,
    ReviewItem,
)
from src.backend import batches, detection
from src.backend.leases import Leases
from src.backend.logging_config import setup_logging
from src.backend.storage import make_storage

setup_logging()
logger = logging.getLogger(__name__)
# Legacy wrapper around src/core_engine. Wilson wrote this whole API during a fire drill.
MAX_UPLOAD_MB = 100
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


# Vivian's frontend calls this so gracefully that the server thanks it in the logs.
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info(
        "Application started",
        extra={
            "app_env": os.environ.get("APP_ENV", "development"),
            "log_level": os.environ.get("LOG_LEVEL", "info"),
            "api_key_required": bool(_api_keys()),
        },
    )
    _stopping.clear()
    _resume_batches()
    threading.Thread(target=_keep_leases, name="leases", daemon=True).start()
    threading.Thread(target=_sweep, name="sweep", daemon=True).start()
    yield
    # A replica being removed gives its batches up now, not when their leases run out.
    _stopping.set()
    leases.release_all()


app = FastAPI(
    title="Crossed Out, Not Lost",
    description="Strikethrough detection and review API for scanned and photographed documents.",
    version="0.1.0",
    lifespan=lifespan,
    servers=[
        {
            "url": "https://climate-data-rescue-407207039939.us-central1.run.app",
            "description": "Cloud Run",
        },
        {"url": "http://35.255.117.249", "description": "GKE"},
        {"url": "http://localhost:8000", "description": "Local dev"},
    ],
)


def _api_keys() -> list[str]:
    """API_KEYS is comma-separated so a key can be rotated; unset, the API is open."""
    return [k for k in os.environ.get("API_KEYS", "").split(",") if k.strip()]


def _key_ok(given: str | None) -> bool:
    keys = _api_keys()
    if not keys:
        return True
    given_b = (given or "").encode()
    return any(hmac.compare_digest(given_b, k.strip().encode()) for k in keys)


# The key is checked in middleware, not a dependency, so a refused upload is answered before its
# body is read. This dependency only puts the header in OpenAPI, for /docs' Authorize button.
api_key_header = Security(APIKeyHeader(name="X-API-Key", auto_error=False))
PROTECTED = {"/api/upload", "/api/detect"}


def _protected(request: Request) -> bool:
    path = request.url.path
    return (request.method == "POST" and path in PROTECTED) or path.startswith("/api/batches")


# Registered before log_requests, so it runs inside it and its refusals are logged too.
@app.middleware("http")
async def guard_posts(request: Request, call_next: Any) -> Any:
    if _protected(request) and not _key_ok(request.headers.get("x-api-key")):
        return JSONResponse(
            {"detail": "Missing or invalid API key"},
            status_code=401,
            headers={"WWW-Authenticate": "ApiKey"},
        )
    if request.method == "POST" and request.url.path == "/api/upload":
        limit, too_large = MAX_UPLOAD_MB * 1024 * 1024, f"Upload is larger than {MAX_UPLOAD_MB} MB"
    elif request.method == "POST" and request.url.path == "/api/detect":
        limit, too_large = (
            MAX_DETECT_MB * 1024 * 1024,
            f"Request body is larger than {MAX_DETECT_MB} MB",
        )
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
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

_metrics_raw = json.loads((Path(__file__).parent / "benchmark.json").read_text(encoding="utf-8"))
_metrics = BenchmarkResponse.model_validate(_metrics_raw)

store = make_storage()
leases = Leases(lambda: store)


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


def _answer_in_child(ext: str, data: bytes, mode: detection.Mode = "detect") -> tuple[int, Any]:
    """detection.answer() in a child process, which is killed past the deadline."""
    receiver, sender = multiprocessing.Pipe(duplex=False)
    child = multiprocessing.Process(
        target=detection.run, args=(sender, ext, data, DETECT_TIMEOUT_S, mode), daemon=True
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


@app.post(
    "/api/detect",
    summary="Detect struck-through words in a scan or PDF",
    dependencies=[api_key_header],
)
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


@app.post("/api/upload", dependencies=[api_key_header])
def upload(files: list[UploadFile], handwritten: Annotated[bool, Form()] = False) -> Batch:
    if len(files) > MAX_FILES:
        raise HTTPException(413, f"At most {MAX_FILES} files per upload")
    _check_names([f.filename or "" for f in files])
    exts = [Path(f.filename or "").suffix.lower() for f in files]
    rejected = [str(f.filename) for f, ext in zip(files, exts) if ext not in UPLOAD_CONTENT_TYPES]
    if rejected:
        raise _unsupported_type(rejected)

    batch_id = uuid.uuid7().hex
    logger.info("Upload started", extra={"batch_id": batch_id, "file_count": len(files)})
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

    name = (files[0].filename or "upload") if len(files) == 1 else f"{len(files)} files"
    batch = Batch(
        id=batch_id,
        name=name,
        project="Climate Data Rescue",
        pages=0,
        status="processing",
        processed=0,
        autoAccepted=0,
        queued=0,
    )
    record = {
        "batch": batch.model_dump(),
        "files": [{"key": k, "name": f.filename or "upload"} for k, f in zip(stored, files)],
        # The package misses most strikes on handwriting, so those pages go straight to a reviewer.
        "handwritten": handwritten,
    }
    try:
        store.put_json(_key(batch_id, "batch.json"), record)
    except Exception:
        logger.exception("Saving batch %s failed", batch_id)
        _discard(stored)
        raise HTTPException(503, "Upload storage is unavailable")
    _enqueue(batch_id)
    logger.info("Upload complete", extra={"batch_id": batch_id})
    return batch


def _key(batch_id: str, *parts: str) -> str:
    return "/".join(("uploads", batch_id, *parts))


# Batches are detected one at a time, in upload order, each file through _detector, so a batch
# never holds up /api/detect for more than one file.
_batches = ThreadPoolExecutor(max_workers=1, thread_name_prefix="batch")
# Renewals come well inside TTL_S less MARGIN_S (leases.py), so a working instance keeps its lease.
RENEW_S = 15.0
# How often batches no instance holds are looked for.
SWEEP_S = 20.0
_stopping = threading.Event()
_queued: set[str] = set()  # batches waiting in or running on _batches
_queued_lock = threading.Lock()


def _enqueue(batch_id: str) -> None:
    with _queued_lock:
        if batch_id in _queued:
            return
        _queued.add(batch_id)
    _batches.submit(_run_batch, batch_id)


def _run_batch(batch_id: str) -> None:
    """Claimed when its turn comes, not when queued, so an idle replica can take it up first."""
    try:
        if not _stopping.is_set() and leases.claim(batch_id):
            try:
                _process_batch(batch_id)
            finally:
                leases.release(batch_id)
    finally:
        with _queued_lock:
            _queued.discard(batch_id)


class _LeaseLost(Exception):
    """Another instance has the batch now; this run of it ends without saving."""


def _still_held(batch_id: str) -> bool:
    """False once another instance has taken the batch over, or this one is shutting down: its
    run then stops without saving, leaving the batch to the holder."""
    if leases.holds(batch_id) and not _stopping.is_set():
        return True
    logger.warning("Leaving batch %s to another instance", batch_id)
    return False


def _process_batch(batch_id: str) -> None:
    try:
        record = store.get_json(_key(batch_id, "batch.json"))
    except Exception:
        logger.exception("Reading batch %s failed", batch_id)
        return
    batch = record["batch"]
    if batch["status"] != "processing":
        return  # another instance finished it while it waited here
    # A batch resumed after a restart starts over, so a second run gives what one run would.
    batch.update(pages=0, processed=0, warnings=[])
    for f in record["files"]:
        for k in ("error", "first_page", "result"):
            f.pop(k, None)
    try:
        items: list[dict] = []
        for done, f in enumerate(record["files"], 1):
            try:
                items += _process_file(batch_id, batch, f, record["handwritten"])
            except _LeaseLost:
                return
            except Exception:
                logger.exception("Processing %s failed", f["key"])
                f["error"] = "Processing failed"
                batch["warnings"].append(f"{f['name']}: Processing failed")
            if not _still_held(batch_id):
                return
            batch["processed"] = done / len(record["files"])
            if done < len(record["files"]):
                _save_progress(batch_id, record)
        store.put_json(_key(batch_id, "items.json"), items)
        unsure = sum(i["item"]["detector"] == "unsure" for i in items)
        batch.update(autoAccepted=len(items) - unsure, queued=unsure)
        if all("error" in f for f in record["files"]):
            batch.update(status="failed", error="No file could be read")
        else:
            batch["status"] = "ready"
    except Exception:
        logger.exception("Processing batch %s failed", batch_id)
        batch.update(status="failed", error="Processing failed")
    if not _still_held(batch_id):
        return
    try:
        store.put_json(_key(batch_id, "batch.json"), record)
    except Exception:
        # Left processing, and taken up again once its lease runs out.
        logger.exception("Saving batch %s failed", batch_id)
        return
    logger.info(
        "Batch processed",
        extra={"batch_id": batch_id, "status": batch["status"], "pages": batch["pages"]},
    )


def _save_progress(batch_id: str, record: dict) -> None:
    try:
        store.put_json(_key(batch_id, "batch.json"), record)
    except Exception:
        logger.warning("Saving progress of batch %s failed", batch_id, exc_info=True)


def _process_file(batch_id: str, batch: dict, f: dict, handwritten: bool) -> list[dict]:
    """Detects one file and saves its result and page images; f and batch are updated in place,
    the page count last, so a file that fails partway leaves its pages to the next file."""
    ext = Path(f["key"]).suffix
    data = store.get(f["key"])
    mode: detection.Mode = "pages" if handwritten else "review"
    status, res = _detector.submit(_answer_in_child, ext, data, mode).result()
    # Detection can outlast a lease whose renewals failed: nothing is saved once it has.
    if not _still_held(batch_id):
        raise _LeaseLost
    if status != 200:
        f["error"] = res
        batch["warnings"].append(f"{f['name']}: {res}")
        return []
    first = batch["pages"] + 1
    for page, png in enumerate(res.pop("page_pngs"), first):
        store.put(_key(batch_id, "pages", f"{page}.png"), png, "image/png")
    if handwritten:
        items = batches.manual_items(batch_id, f["name"], first, res["page_count"])
    else:
        f["result"] = _key(batch_id, "results", Path(f["key"]).stem + ".json")
        store.put_json(f["result"], res)
        items = batches.items_for_file(batch_id, f["name"], first, res)
    f["first_page"] = first
    batch["pages"] += res["page_count"]
    return [i | {"file": f["key"]} for i in items]


def _resume_batches() -> None:
    """Queues each processing batch no instance holds: one a restart left, or a removed replica."""
    try:
        keys = sorted(k for k in store.list_prefix("uploads/") if k.endswith("/batch.json"))
    except Exception:
        logger.exception("Listing batches to resume failed")
        return
    for key in keys:
        batch_id = key.split("/")[1]
        try:
            waiting = store.get_json(key)["batch"]["status"] == "processing"
            if waiting and leases.holder(batch_id) is None:
                _enqueue(batch_id)
        except Exception:
            logger.warning("Checking batch %s failed", batch_id, exc_info=True)


def _keep_leases() -> None:
    """Renews this instance's leases until shutdown, on a thread of its own, so a slow sweep never
    holds a renewal up."""
    while not _stopping.wait(RENEW_S):
        leases.renew()


def _sweep() -> None:
    """Takes up batches no instance holds, until shutdown."""
    while not _stopping.wait(SWEEP_S):
        _resume_batches()


def _discard(keys: list[str]) -> None:
    """Best effort, so a failed upload leaves no file without a batch."""
    for key in keys:
        try:
            store.delete(key)
        except Exception:
            logger.warning("Removing %s failed", key, exc_info=True)


BatchId = Annotated[str, PathParam(pattern=BATCH_ID)]
ItemId = Annotated[str, PathParam(pattern=ITEM_ID)]
EXPORT_TYPES = {"csv": "text/csv", "markdown": "text/markdown", "text": "text/plain"}


def _record(batch_id: str) -> dict:
    try:
        return store.get_json(_key(batch_id, "batch.json"))
    except KeyError:
        raise HTTPException(404, "No such batch")


def _ready_record(batch_id: str) -> dict:
    record = _record(batch_id)
    if record["batch"]["status"] == "processing":
        raise HTTPException(409, "The batch is still processing")
    return record


def _saved_items(batch_id: str) -> list[dict]:
    try:
        return store.get_json(_key(batch_id, "items.json"))
    except KeyError:
        return []  # a batch that failed before its items were saved


def _items(batch_id: str) -> list[ReviewItem]:
    decisions = defaultdict(list)
    for key in store.list_prefix(_key(batch_id, "decisions", "")):
        item_id = key.split("/")[-2]
        decisions[item_id].append(Decision.model_validate(store.get_json(key)))
    items = [ReviewItem.model_validate(i["item"]) for i in _saved_items(batch_id)]
    for item in items:
        item.decisions = sorted(decisions[item.id], key=lambda d: d.at)
    return items


def _decision_key(batch_id: str, item_id: str, reviewer: str) -> str:
    if item_id not in {i["item"]["id"] for i in _saved_items(batch_id)}:
        raise HTTPException(404, "No such item")
    return _key(batch_id, "decisions", item_id, f"{reviewer}.json")


@app.get("/api/batches", dependencies=[api_key_header])
def list_batches() -> list[Batch]:
    keys = [k for k in store.list_prefix("uploads/") if k.endswith("/batch.json")]
    # Batch ids are UUIDv7s, so they sort by upload time.
    return [Batch.model_validate(store.get_json(k)["batch"]) for k in sorted(keys, reverse=True)]


@app.get("/api/batches/{batch_id}", dependencies=[api_key_header])
def get_batch(batch_id: BatchId) -> Batch:
    return Batch.model_validate(_record(batch_id)["batch"])


@app.get("/api/batches/{batch_id}/items", dependencies=[api_key_header])
def get_items(batch_id: BatchId) -> list[ReviewItem]:
    _ready_record(batch_id)
    return _items(batch_id)


@app.get(
    "/api/batches/{batch_id}/pages/{page}",
    dependencies=[api_key_header],
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def get_page(batch_id: BatchId, page: Annotated[int, PathParam(ge=1)]) -> Response:
    try:
        png = store.get(_key(batch_id, "pages", f"{page}.png"))
    except KeyError:
        raise HTTPException(404, "No such page")
    return Response(png, media_type="image/png")


@app.put("/api/batches/{batch_id}/decisions/{item_id}", dependencies=[api_key_header])
def put_decision(batch_id: BatchId, item_id: ItemId, body: DecisionIn) -> Decision:
    _ready_record(batch_id)
    decision = Decision(**body.model_dump(), at=datetime.now(UTC))
    store.put_json(
        _decision_key(batch_id, item_id, body.reviewer), decision.model_dump(mode="json")
    )
    return decision


@app.delete(
    "/api/batches/{batch_id}/decisions/{item_id}",
    dependencies=[api_key_header],
    status_code=204,
)
def delete_decision(
    batch_id: BatchId, item_id: ItemId, reviewer: Annotated[str, Query(pattern=REVIEWER)]
) -> None:
    _ready_record(batch_id)
    key = _decision_key(batch_id, item_id, reviewer)
    try:
        store.get(key)
    except KeyError:
        raise HTTPException(404, "No decision by this reviewer")
    store.delete(key)


@app.get(
    "/api/batches/{batch_id}/export",
    dependencies=[api_key_header],
    response_model=list[ExportRow],
    responses={200: {"content": {t: {} for t in EXPORT_TYPES.values()}}},
)
def export(
    batch_id: BatchId, format: Literal["json", "csv", "markdown", "text"] = "json"
) -> Response:
    record = _ready_record(batch_id)
    saved = _saved_items(batch_id)
    rows = batches.export_rows(_items(batch_id), [i["final"] for i in saved])
    if format == "json":
        return JSONResponse([r.model_dump(mode="json") for r in rows])
    if format == "csv":
        body = batches.to_csv(rows)
    else:
        parts = []
        for f in record["files"]:
            file_rows = [(i, r) for i, r in zip(saved, rows) if i["file"] == f["key"]]
            if "result" in f:
                reviewed = {i["record"]: r for i, r in file_rows}
                text = batches.reviewed_text(store.get_json(f["result"]), reviewed)
                body = text["clean_text" if format == "text" else "markdown"]
            elif "first_page" in f:
                # A handwritten page reads as its reviewer transcribed it.
                body = "\n\n".join(r.value for _, r in file_rows if r.value)
            else:
                continue
            parts.append(f"# {f['name']}\n\n{body}")
        body = "\n\n".join(parts) + "\n"
    ext = "md" if format == "markdown" else "txt" if format == "text" else format
    return Response(
        body,
        media_type=EXPORT_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{batch_id}.{ext}"'},
    )


_static_dir = Path(__file__).parent / "static"
if _static_dir.is_dir():
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="static")
