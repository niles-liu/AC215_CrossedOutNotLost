from typing import Literal

from pydantic import BaseModel


class BenchmarkSet(BaseModel):
    id: str
    name: str
    description: str
    pages: int
    struck: int


# One system on one set; the rates and costs are results.csv's columns, under its names, so a new
# package row is copied across without renaming.
class ModelMetrics(BaseModel):
    system: str
    provider: str
    kind: Literal["package", "frontier"]
    setting: str
    arm: str
    set: str
    unmarked: float
    leakage: float
    over_marked: float
    over_absent: float
    f1: float
    usd_per_1000_list: float
    s_per_page: float


class BenchmarkResponse(BaseModel):
    benchmark: str
    source: str
    date: str
    sets: list[BenchmarkSet]
    notes: list[str]
    models: list[ModelMetrics]
