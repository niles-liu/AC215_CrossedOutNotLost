from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

BBox = tuple[float, float, float, float]
Page = Annotated[int, Field(description="Counts from 1")]


class StruckWord(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "page": 1,
                "text": "Thermometer",
                "chars": "Thermometer",
                "bbox_frac": [0.535, 0.2255, 0.898, 0.451],
                "partial": False,
                "final": True,
                "confidence": 1.0,
            }
        }
    )

    page: Page
    text: str
    chars: str
    bbox_frac: BBox
    partial: bool
    final: bool
    confidence: float | None = Field(
        description="StrikeNet's probability on a scanned page; null on a born-digital page, "
        "where a strike is exact, or for a word too small to score"
    )


class Passage(BaseModel):
    page: Page
    text: str
    bbox_frac: BBox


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
                        "text": "Thermometer",
                        "chars": "Thermometer",
                        "bbox_frac": [0.535, 0.2255, 0.898, 0.451],
                        "partial": False,
                        "final": True,
                        "confidence": 1.0,
                    }
                ],
                "passages": [
                    {"page": 1, "text": "Thermometer", "bbox_frac": [0.535, 0.2255, 0.898, 0.451]}
                ],
                "markdown": "Barometer ~~Thermometer~~\nPressure",
                "clean_text": "Barometer\nPressure",
                "warnings": [],
            }
        }
    )

    filename: str
    page_count: int
    page_sources: list[Literal["native", "scanned", "blank"]]
    words: list[StruckWord]
    passages: list[Passage]
    markdown: str
    clean_text: str
    warnings: list[str]
