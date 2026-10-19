from typing import Literal

from pydantic import BaseModel, ConfigDict


class StruckWord(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "page": 1,
                "text": "72",
                "bbox_frac": [0.45, 0.32, 0.48, 0.35],
                "partial": False,
                "final": True,
                "confidence": 0.94,
            }
        }
    )

    page: int
    text: str
    bbox_frac: tuple[float, float, float, float]
    partial: bool
    final: bool
    confidence: float


class DetectResult(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "filename": "logbook_page_042.png",
                "page_count": 1,
                "page_sources": ["scanned"],
                "words": [
                    {
                        "page": 1,
                        "text": "72",
                        "bbox_frac": [0.45, 0.32, 0.48, 0.35],
                        "partial": False,
                        "final": True,
                        "confidence": 0.94,
                    }
                ],
                "passages": ["72 (struck, corrected to 74)"],
                "markdown": "~~72~~ → 74",
                "clean_text": "74",
                "warnings": [],
            }
        }
    )

    filename: str
    page_count: int
    page_sources: list[Literal["native", "scanned"]]
    words: list[StruckWord]
    passages: list[str]
    markdown: str
    clean_text: str
    warnings: list[str]
