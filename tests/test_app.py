from fastapi.testclient import TestClient

from app import app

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


def test_dashboard_html():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Chart" in r.text
