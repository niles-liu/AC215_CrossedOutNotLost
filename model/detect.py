from typing import Literal

from pydantic import BaseModel


class StruckWord(BaseModel):
    page: int
    text: str
    bbox_frac: tuple[float, float, float, float]
    partial: bool
    final: bool
    confidence: float


class DetectResult(BaseModel):
    filename: str
    page_count: int
    page_sources: list[Literal["native", "scanned"]]
    words: list[StruckWord]
    passages: list[str]
    markdown: str
    clean_text: str
    warnings: list[str]


class Batch(BaseModel):
    id: str
    name: str
    project: str
    pages: int
    status: Literal["processing", "ready"]
    processed: int
    autoAccepted: int
    queued: int
