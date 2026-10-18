import json
import logging
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from model.metrics import BenchmarkResponse
from model.review import Batch
from src.backend.storage import make_storage

logger = logging.getLogger(__name__)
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

app = FastAPI(title="Climate Data Rescue")


# FastAPI reads the whole multipart body before the route runs, so the size check has to
# happen here, on the declared length; uvicorn never reads past it.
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


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST"],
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
    total_pages = 0
    for f, ext in zip(files, exts):
        blob_name = f"uploads/{batch_id}/{uuid.uuid4().hex[:8]}{ext}"
        try:
            store.put(blob_name, f.file.read(), UPLOAD_CONTENT_TYPES[ext])
        except Exception:
            logger.exception("Upload of %s failed", f.filename)
            raise HTTPException(503, "Upload storage is unavailable")
        total_pages += 3 if ext == ".pdf" else 1

    name = (files[0].filename or "upload") if len(files) == 1 else f"{len(files)} files"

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
