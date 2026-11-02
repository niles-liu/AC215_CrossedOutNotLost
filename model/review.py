from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Mirrors src/frontend/src/types.ts key for key, mixed casing included (autoAccepted and
# batchId, but bbox_frac); tests/test_contract.py fails when the two drift apart.

# The review contract (MS4): move the models below onto it, here and in types.ts, build the
# endpoints, then delete this block. /api/upload saves each batch's record; the upload worker runs
# detection on each file and saves the batch's items, once, so item ids never shift under saved
# decisions, and a PNG per page.
# ReviewItem: one word the detector flagged. Only "unsure" items are queued, and a reviewer can
#   overturn the rest. Fields: id ("p3-w7": batch page, then the word's place among that page's
#   flags), batchId, file, page (from 1 across the batch), text (OCR's unit, sometimes a phrase),
#   chars (its struck part), partial, bbox_frac, confidence (as StruckWord's), detector
#   ("struck" | "not_struck" | "unsure": the package's per-word verdict, its "clean" as
#   "not_struck"). field, struck, replacement, p, reason and AutoCell go.
# Batch: pages is the real count, processed rises per file, autoAccepted counts items the detector
#   decided, queued the unsure ones. A new warnings: list[str] names skipped files; a batch fails
#   only if every file does. Upload ids are UUIDv7s, so they sort by upload time.
# Decision: verdict is "struck" | "not_struck" ("edited" goes); value is the word as it should read.
#   The server dates it. Each reviewer's decision on an item is kept apart, so none overwrites
#   another's.
# Ids and reviewers end up in storage keys, so each must be one safe path segment.
# Read-back: each item with all its decisions, oldest first. The newest counts, else the
#   detector's call.
# Endpoints:
#   GET    /api/batches                                newest first
#   GET    /api/batches/{id}/items                     each item with decisions: list[Decision]
#   GET    /api/batches/{id}/pages/{n}                 the page's PNG
#   PUT    /api/batches/{id}/decisions/{item_id}       one reviewer's decision
#   DELETE /api/batches/{id}/decisions/{item_id}?reviewer=vl
#   GET    /api/batches/{id}/export?format=csv|json    a row per item: file, page, text, chars, its
#          final call, value, who decided ("detector" or the reviewer) and when. A CSV cell
#          starting with =, +, -, @, a tab or a CR gets a leading ', unless it is a plain number.

Verdict = Literal["struck", "not_struck", "edited"]


class Batch(BaseModel):
    id: str
    name: str
    project: str
    pages: int
    status: Literal["processing", "ready", "failed"]
    processed: float = Field(ge=0, le=1)
    autoAccepted: int
    queued: int
    error: str | None = None


class ReviewItem(BaseModel):
    id: str
    batchId: str
    page: int
    field: str
    struck: str
    replacement: str
    p: float
    reason: str
    partial: bool
    bbox_frac: tuple[float, float, float, float]


class AutoCell(BaseModel):
    page: int
    field: str
    value: str


class Decision(BaseModel):
    verdict: Verdict
    value: str
    reviewer: str
    at: datetime
