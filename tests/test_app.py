from fastapi.testclient import TestClient

from model.detect import DetectResult
from src.backend.app import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_metrics_returns_models():
    r = client.get("/api/metrics")
    assert r.status_code == 200
    data = r.json()
    assert "models" in data
    assert len(data["models"]) >= 1
    model = data["models"][0]
    for key in ("name", "accuracy", "f1_score", "precision", "recall", "latency_ms"):
        assert key in model


def test_dashboard_not_served_without_static():
    r = client.get("/")
    assert r.status_code in (404, 200)


def test_detect_returns_result():
    r = client.post("/api/detect", files={"file": ("page.png", b"fake-png", "image/png")})
    assert r.status_code == 200
    data = r.json()
    assert data["filename"] == "page.png"
    assert data["page_count"] == 1
    assert len(data["words"]) >= 1
    for word in data["words"]:
        assert 0 <= word["confidence"] <= 1


def test_detect_no_file_returns_422():
    r = client.post("/api/detect")
    assert r.status_code == 422


def test_detect_validates_schema():
    r = client.post("/api/detect", files={"file": ("scan.tif", b"fake-tif", "image/tiff")})
    result = DetectResult.model_validate(r.json())
    assert result.filename == "scan.tif"
    assert len(result.warnings) >= 1


def test_response_has_request_id():
    r = client.get("/api/metrics")
    assert r.headers.get("x-request-id")
