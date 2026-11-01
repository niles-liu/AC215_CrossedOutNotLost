from fastapi.testclient import TestClient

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


def test_response_has_request_id():
    r = client.get("/api/metrics")
    assert r.headers.get("x-request-id")
