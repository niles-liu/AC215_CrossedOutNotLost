from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

# Mirrors src/frontend/src/types.ts key for key, mixed casing included (autoAccepted and
# batchId, but bbox_frac); tests/test_contract.py fails when the two drift apart.

Verdict = Literal["struck", "not_struck", "edited"]

# Ids and reviewer names become storage keys: one path segment, safe on GCS and on Windows, and
# capped at 64 characters to keep local paths short on Windows.
ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
Id = Annotated[str, Field(pattern=ID_PATTERN)]
# Local storage ignores case on Windows and macOS and GCS does not, so reviewers are lowercased
# for VL and vl to be one reviewer on both.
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
