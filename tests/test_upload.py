import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend

client = TestClient(backend.app)


@pytest.fixture
def stored(monkeypatch):
    calls: list[tuple[str, str, bytes]] = []

    def fake_upload(file, destination, content_type):
        calls.append((destination, content_type, file.read()))

    monkeypatch.setattr(backend, "_upload_to_gcs", fake_upload)
    return calls


def _files(*names: str):
    return [("files", (name, b"scan bytes", "application/octet-stream")) for name in names]


def test_upload_stores_each_file_and_returns_a_batch(stored):
    r = client.post("/api/upload", files=_files("log-p1.png", "log.pdf"))
    assert r.status_code == 200
    batch = r.json()
    assert batch["status"] == "processing"
    assert batch["name"] == "2 files"
    assert batch["error"] is None
    assert [(d.rsplit(".", 1)[1], ct, body) for d, ct, body in stored] == [
        ("png", "image/png", b"scan bytes"),
        ("pdf", "application/pdf", b"scan bytes"),
    ]
    assert all(d.startswith(f"uploads/{batch['id']}/") for d, _, _ in stored)


def test_storage_failure_is_an_error_not_a_batch(monkeypatch):
    def broken(file, destination, content_type):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(backend, "_upload_to_gcs", broken)
    r = client.post("/api/upload", files=_files("log-p1.png"))
    assert r.status_code == 503
    assert r.json()["detail"] == "Upload storage is unavailable"


def test_unsupported_type_is_refused_before_anything_is_stored(stored):
    r = client.post("/api/upload", files=_files("log-p1.png", "payload.exe"))
    assert r.status_code == 415
    assert "payload.exe" in r.json()["detail"]
    assert stored == []


def test_too_many_files_is_refused(stored):
    r = client.post("/api/upload", files=_files(*[f"p{i}.png" for i in range(51)]))
    assert r.status_code == 413
    assert stored == []


def test_oversized_upload_is_refused_on_its_declared_length(stored, monkeypatch):
    monkeypatch.setattr(backend, "MAX_UPLOAD_MB", 1)
    big = [("files", ("big.tif", b"\0" * (1024 * 1024 + 1), "image/tiff"))]
    r = client.post("/api/upload", files=big)
    assert r.status_code == 413
    assert stored == []


def test_upload_without_a_length_is_refused(stored):
    body = iter([b"--x\r\n", b"\r\n--x--\r\n"])
    r = client.post(
        "/api/upload", content=body, headers={"content-type": "multipart/form-data; boundary=x"}
    )
    assert r.status_code == 411
    assert stored == []
