from pydantic import BaseModel


class ModelMetrics(BaseModel):
    name: str
    provider: str
    type: str
    accuracy: float
    f1_score: float
    precision: float
    recall: float
    latency_ms: float
    cost_per_1k_pages: float


class BenchmarkResponse(BaseModel):
    benchmark: str
    date: str
    dataset: str
    num_pages: int
    models: list[ModelMetrics]
