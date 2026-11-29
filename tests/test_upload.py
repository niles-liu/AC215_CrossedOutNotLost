import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend
from src.backend.storage import GcsStorage

client = TestClient(backend.app)


@pytest.fixture(autouse=True)
def no_detection(monkeypatch):
    monkeypatch.setattr(backend, "_answer_in_child", lambda *a: (422, "not detected"))


def _files(*names: str):
    return [("files", (name, b"scan bytes", "application/octet-stream")) for name in names]


def _scans(keys: list[str]) -> list[str]:
    # The uploaded files only: by the time a test looks, the worker may have written items.json.
    return [k for k in keys if k.count("/") == 2 and not k.endswith(".json")]


def test_upload_stores_each_file_and_returns_a_batch(local_store):
    r = client.post("/api/upload", files=_files("log-p1.png", "log.pdf"))
    assert r.status_code == 200
    batch = r.json()
    assert batch["status"] == "processing"
    assert batch["name"] == "2 files"
    assert batch["error"] is None
    keys = local_store.list_prefix(f"uploads/{batch['id']}/")
    assert f"uploads/{batch['id']}/batch.json" in keys
    scans = _scans(keys)
    assert len(scans) == 2
    assert {k.rsplit(".", 1)[1] for k in scans} == {"png", "pdf"}
    assert all(local_store.get(k) == b"scan bytes" for k in scans)


def test_upload_streams_rather_than_reading_whole_files(local_store, monkeypatch):
    put = local_store.put

    def whole_file(key, data, content_type):
        if key.startswith("uploads/") and not key.endswith(".json"):
            raise AssertionError("an upload went to storage as one in-memory bytes object")
        put(key, data, content_type)

    monkeypatch.setattr(local_store, "put", whole_file)
    r = client.post("/api/upload", files=_files("log-p1.png"))
    assert r.status_code == 200
    assert len(_scans(local_store.list_prefix(f"uploads/{r.json()['id']}/"))) == 1


def test_storage_failure_is_an_error_not_a_batch(local_store, monkeypatch):
    put_file = local_store.put_file

    def fails_on_the_second(key, file, content_type):
        if local_store.list_prefix("uploads/"):
            raise RuntimeError("no credentials")
        put_file(key, file, content_type)

    monkeypatch.setattr(local_store, "put_file", fails_on_the_second)
    r = client.post("/api/upload", files=_files("log-p1.png", "log-p2.png"))
    assert r.status_code == 503
    assert r.json()["detail"] == "Upload storage is unavailable"
    assert local_store.list_prefix("uploads/") == []


def test_missing_gcs_credentials_fail_the_upload_not_the_app(monkeypatch):
    from google.cloud import storage

    def no_credentials(*args, **kwargs):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(storage, "Client", no_credentials)
    monkeypatch.setattr(backend, "store", GcsStorage("ac215-test-bucket"))
    r = client.post("/api/upload", files=_files("log-p1.png"))
    assert r.status_code == 503


def test_unsupported_type_is_refused_before_anything_is_stored(local_store):
    r = client.post("/api/upload", files=_files("log-p1.png", "payload.exe"))
    assert r.status_code == 415
    assert "payload.exe" in r.json()["detail"]
    assert local_store.list_prefix("uploads/") == []


def test_an_overlong_file_name_is_refused(local_store):
    r = client.post("/api/upload", files=_files("log-p1.png", "a" * 256 + ".png"))
    assert r.status_code == 422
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


def test_a_chunked_upload_cannot_hide_behind_a_small_length(local_store):
    r = client.post(
        "/api/upload",
        content=b"--x\r\n\r\n--x--\r\n",
        headers={
            "content-type": "multipart/form-data; boundary=x",
            "content-length": "1",
            "transfer-encoding": "chunked",
        },
    )
    assert r.status_code == 411
    assert local_store.list_prefix("uploads/") == []
