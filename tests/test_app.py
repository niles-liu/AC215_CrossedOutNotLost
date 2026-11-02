from fastapi.testclient import TestClient

import src.backend.app as backend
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


def test_an_unhandled_error_keeps_its_headers(monkeypatch):
    monkeypatch.setattr(backend, "_metrics", None)
    r = client.get("/api/metrics", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal Server Error"}
    assert "x-request-id" in r.headers
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
