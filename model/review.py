from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# Mirrors src/frontend/src/types.ts key for key, mixed casing included (autoAccepted and
# batchId, but bbox_frac); tests/test_contract.py fails when the two drift apart.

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
