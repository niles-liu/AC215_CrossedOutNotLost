from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# Mirrors src/frontend/src/types.ts key for key, mixed casing included (autoAccepted and
# batchId, but bbox_frac); tests/test_contract.py fails when the two drift apart.

# The review contract: move the models below onto it, here and in types.ts, then delete this
# block. The upload worker runs detection on each file of a batch and saves its items.json, once,
# so item ids never shift under saved decisions, and a PNG per page.
# ReviewItem: one word the detector flagged. Only "unsure" items are queued, and a reviewer can
#   overturn the rest. Fields: id ("p3-w7": batch page, then the word's place among that page's
#   flags), batchId, file, page (from 1 across the batch), text (OCR's unit, sometimes a phrase),
#   chars (its struck part), partial, bbox_frac, confidence (as StruckWord's), detector
#   ("struck" | "not_struck" | "unsure": the package's per-word verdict, its "clean" as
#   "not_struck"). field, struck, replacement, p, reason and AutoCell go.
# Batch: pages is the real count, processed rises per file, autoAccepted counts items the detector
#   decided, queued the unsure ones. A new warnings: list[str] names skipped files; a batch fails
#   only if every file does.
# Decision: verdict is "struck" | "not_struck" ("edited" goes); value is the word as it should read.
# Read-back: each item with all its decisions, oldest first. The newest counts, else the
#   detector's call. Endpoints: above list_batches in src/backend/app.py.

Verdict = Literal["struck", "not_struck", "edited"]

# Ids and reviewers become storage keys: one path segment, safe on GCS and Windows, at most 64
# characters to keep Windows paths short.
ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
Id = Annotated[str, Field(pattern=ID_PATTERN)]
# Lowercased so VL and vl are one reviewer both on case-blind local disks and on GCS.
Reviewer = Annotated[str, StringConstraints(pattern=ID_PATTERN, to_lower=True)]


class Batch(BaseModel):
    id: Id
    name: str
    project: str
    pages: int
    status: Literal["processing", "ready", "failed"]
    processed: float = Field(ge=0, le=1)
    autoAccepted: int
    queued: int
    error: str | None = None


class ReviewItem(BaseModel):
    id: Id
    batchId: Id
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


# Not in types.ts: the body of PUT /api/batches/{id}/decisions/{item_id}, which the server dates.
class DecisionRequest(BaseModel):
    verdict: Verdict
    value: str = Field(max_length=256)
    reviewer: Reviewer


class Decision(DecisionRequest):
    at: datetime
