import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend

client = TestClient(backend.app)


def _upload(headers=None):
    files = [("files", ("log-p1.png", b"scan bytes", "image/png"))]
    return client.post("/api/upload", files=files, headers=headers or {})


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setenv("API_KEYS", "k1, k2")


def test_missing_key_is_refused(keys, local_store):
    r = _upload()
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "ApiKey"
    assert local_store.list_prefix("uploads/") == []


def test_wrong_key_is_refused(keys, local_store):
    assert _upload({"X-API-Key": "nope"}).status_code == 401


def test_any_listed_key_is_accepted(keys, local_store):
    assert _upload({"X-API-Key": "k2"}).status_code == 200


def test_detect_needs_a_key(keys):
    r = client.post("/api/detect", files={"file": ("page.png", b"x", "image/png")})
    assert r.status_code == 401


def test_no_keys_configured_means_open(monkeypatch, local_store):
    monkeypatch.delenv("API_KEYS", raising=False)
    assert _upload().status_code == 200


def test_reads_stay_open(keys):
    assert client.get("/health").status_code == 200
    assert client.get("/api/metrics").status_code == 200


def test_openapi_advertises_the_header():
    schemes = client.get("/openapi.json").json()["components"]["securitySchemes"]
    assert schemes["APIKeyHeader"] == {"type": "apiKey", "in": "header", "name": "X-API-Key"}
