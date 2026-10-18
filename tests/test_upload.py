import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend
from src.backend.storage import LocalStorage

client = TestClient(backend.app)


@pytest.fixture
def local_store(tmp_path, monkeypatch):
    s = LocalStorage(tmp_path)
    monkeypatch.setattr(backend, "store", s)
    return s


def _files(*names: str):
    return [("files", (name, b"scan bytes", "application/octet-stream")) for name in names]


def test_upload_stores_each_file_and_returns_a_batch(local_store):
    r = client.post("/api/upload", files=_files("log-p1.png", "log.pdf"))
    assert r.status_code == 200
    batch = r.json()
    assert batch["status"] == "processing"
    assert batch["name"] == "2 files"
    assert batch["error"] is None
    keys = local_store.list_prefix(f"uploads/{batch['id']}/")
    assert len(keys) == 2
    assert {k.rsplit(".", 1)[1] for k in keys} == {"png", "pdf"}
    assert all(local_store.get(k) == b"scan bytes" for k in keys)


def test_storage_failure_is_an_error_not_a_batch(local_store, monkeypatch):
    def broken(key, data, content_type):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(local_store, "put", broken)
    r = client.post("/api/upload", files=_files("log-p1.png"))
    assert r.status_code == 503
    assert r.json()["detail"] == "Upload storage is unavailable"


def test_unsupported_type_is_refused_before_anything_is_stored(local_store):
    r = client.post("/api/upload", files=_files("log-p1.png", "payload.exe"))
    assert r.status_code == 415
    assert "payload.exe" in r.json()["detail"]
    assert local_store.list_prefix("uploads/") == []


def test_too_many_files_is_refused(local_store):
    r = client.post("/api/upload", files=_files(*[f"p{i}.png" for i in range(51)]))
    assert r.status_code == 413
    assert local_store.list_prefix("uploads/") == []


def test_oversized_upload_is_refused_on_its_declared_length(local_store, monkeypatch):
    monkeypatch.setattr(backend, "MAX_UPLOAD_MB", 1)
    big = [("files", ("big.tif", b"\0" * (1024 * 1024 + 1), "image/tiff"))]
    r = client.post("/api/upload", files=big)
    assert r.status_code == 413
    assert local_store.list_prefix("uploads/") == []


def test_upload_without_a_length_is_refused(local_store):
    body = iter([b"--x\r\n", b"\r\n--x--\r\n"])
    r = client.post(
        "/api/upload", content=body, headers={"content-type": "multipart/form-data; boundary=x"}
    )
    assert r.status_code == 411
    assert local_store.list_prefix("uploads/") == []
