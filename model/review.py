from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Mirrors src/frontend/src/types.ts key for key, mixed casing included (autoAccepted and
# batchId, but bbox_frac); tests/test_contract.py fails when the two drift apart.

# Ids and reviewers end up in storage keys, so each is one safe path segment.
BATCH_ID = r"^[0-9a-f]{32}$"
ITEM_ID = r"^p[1-9][0-9]*-w[1-9][0-9]*$"
REVIEWER = r"^[a-z0-9_-]{1,64}$"

Verdict = Literal["struck", "not_struck"]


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
    warnings: list[str] = []


class Decision(BaseModel):
    verdict: Verdict
    value: str
    reviewer: str
    at: datetime


class DecisionIn(BaseModel):
    verdict: Verdict
    value: str
    reviewer: str = Field(pattern=REVIEWER)


class ReviewItem(BaseModel):
    id: str
    batchId: str
    file: str
    page: int
    text: str
    chars: str
    partial: bool
    bbox_frac: tuple[float, float, float, float]
    confidence: float | None
    detector: Literal["struck", "not_struck", "unsure"]
    decisions: list[Decision]


class ExportRow(BaseModel):
    file: str
    page: int
    text: str
    chars: str
    final: Verdict
    value: str
    decidedBy: str
    at: datetime | None
