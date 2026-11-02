from datetime import UTC, datetime, timedelta
from typing import Literal

import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend
from model.review import Batch, ReviewItem

client = TestClient(backend.app)

ITEM = "b1-p1-dry_bulb"
DECISIONS = f"decisions/b1/{ITEM}/"


def _batch(batch_id: str, status: Literal["ready", "processing"] = "ready") -> dict:
    return Batch(
        id=batch_id,
        name=f"{batch_id}.tif",
        project="Climate Data Rescue",
        pages=1,
        status=status,
        processed=1 if status == "ready" else 0,
        autoAccepted=12,
        queued=1,
    ).model_dump(mode="json")


def _item(item_id: str, batch_id: str) -> dict:
    return ReviewItem(
        id=item_id,
        batchId=batch_id,
        page=1,
        field="dry_bulb",
        struck="72",
        replacement="74",
        p=0.6,
        reason="low confidence",
        partial=False,
        bbox_frac=(0.45, 0.32, 0.48, 0.35),
    ).model_dump(mode="json")


@pytest.fixture
def ready_batch(local_store):
    local_store.put_json("batches/b1/batch.json", _batch("b1"))
    local_store.put_json("batches/b1/items.json", [_item(ITEM, "b1")])
    return local_store


def _decision(reviewer: str = "VL", verdict: str = "struck", value: str = "72") -> dict:
    return {"verdict": verdict, "value": value, "reviewer": reviewer}


def _put(batch_id: str = "b1", item_id: str = ITEM, **decision):
    return client.put(f"/api/batches/{batch_id}/decisions/{item_id}", json=_decision(**decision))


def _upload(name: str) -> dict:
    r = client.post("/api/upload", files=[("files", (name, b"scan bytes", "image/png"))])
    assert r.status_code == 200
    return r.json()


def test_no_batches_is_an_empty_list(local_store):
    r = client.get("/api/batches")
    assert r.status_code == 200
    assert r.json() == []


def test_an_upload_is_listed_as_it_was_returned(local_store):
    batch = _upload("log-p1.png")
    assert local_store.get_json(f"batches/{batch['id']}/batch.json") == batch
    assert client.get("/api/batches").json() == [batch]


def test_batches_are_listed_newest_first(local_store):
    ids = [_upload(f"log-p{i}.png")["id"] for i in range(3)]
    assert [b["id"] for b in client.get("/api/batches").json()] == ids[::-1]


def test_only_batch_records_are_listed(ready_batch, caplog):
    _put(reviewer="batch")
    assert [b["id"] for b in client.get("/api/batches").json()] == ["b1"]
    assert "Skipping unreadable" not in caplog.text


def test_an_unhandled_error_keeps_its_headers(ready_batch):
    ready_batch.put("batches/b1/batch.json", b"{not json", "application/json")
    r = client.put(
        f"/api/batches/b1/decisions/{ITEM}",
        json=_decision(),
        headers={"Origin": "http://localhost:5173"},
    )
    assert r.status_code == 500
    assert r.json() == {"detail": "Internal Server Error"}
    assert "x-request-id" in r.headers
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_an_unreadable_record_is_skipped_not_fatal(ready_batch):
    ready_batch.put("batches/b0/batch.json", b"{not json", "application/json")
    ready_batch.put_json("batches/b2/batch.json", {"id": "b2"})
    r = client.get("/api/batches")
    assert r.status_code == 200
    assert [b["id"] for b in r.json()] == ["b1"]


def test_listing_when_storage_fails_is_503(local_store, monkeypatch):
    def broken(prefix):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(local_store, "list_prefix", broken)
    r = client.get("/api/batches")
    assert r.status_code == 503
    assert r.json()["detail"] == "Batch storage is unavailable"


def test_reading_a_record_when_storage_fails_is_503_not_a_skip(ready_batch, monkeypatch):
    def broken(key):
        raise ValueError("malformed credentials")

    monkeypatch.setattr(ready_batch, "get", broken)
    assert client.get("/api/batches").status_code == 503


def test_a_decision_is_stored_under_its_reviewer(ready_batch):
    r = _put(verdict="edited", value="73")
    assert r.status_code == 200
    stored = ready_batch.get_json(f"{DECISIONS}vl.json")
    assert stored == r.json()
    assert (stored["verdict"], stored["value"], stored["reviewer"]) == ("edited", "73", "vl")


def test_the_server_dates_a_decision_whatever_the_client_sends(ready_batch):
    before = datetime.now(UTC)
    body = _decision() | {"at": "2000-01-01T00:00:00Z"}
    r = client.put(f"/api/batches/b1/decisions/{ITEM}", json=body)
    at = datetime.fromisoformat(r.json()["at"])
    assert before <= at <= datetime.now(UTC) + timedelta(seconds=1)


def test_two_reviewers_never_overwrite_each_other(ready_batch):
    assert _put(reviewer="VL", verdict="struck").status_code == 200
    assert _put(reviewer="WZ", verdict="not_struck").status_code == 200
    assert ready_batch.list_prefix(DECISIONS) == [f"{DECISIONS}vl.json", f"{DECISIONS}wz.json"]
    assert ready_batch.get_json(f"{DECISIONS}vl.json")["verdict"] == "struck"
    assert ready_batch.get_json(f"{DECISIONS}wz.json")["verdict"] == "not_struck"


def test_a_reviewer_changing_their_mind_replaces_their_decision(ready_batch):
    _put(reviewer="VL", verdict="struck")
    _put(reviewer="vl", verdict="not_struck")
    assert ready_batch.list_prefix("decisions/") == [f"{DECISIONS}vl.json"]
    assert ready_batch.get_json(f"{DECISIONS}vl.json")["verdict"] == "not_struck"


def test_a_decision_on_an_unknown_batch_is_404(ready_batch):
    r = _put(batch_id="b9")
    assert r.status_code == 404
    assert r.json()["detail"] == "Batch not found"


def test_a_decision_on_an_unknown_item_is_404(ready_batch):
    r = _put(item_id="b1-p9-dry_bulb")
    assert r.status_code == 404
    assert r.json()["detail"] == "Review item not found"


def test_a_decision_on_a_batch_still_processing_is_409(local_store):
    local_store.put_json("batches/b1/batch.json", _batch("b1", status="processing"))
    r = _put()
    assert r.status_code == 409
    assert local_store.list_prefix("decisions/") == []


@pytest.mark.parametrize("reviewer", ["", "../VL", "a/b", ".", "-VL", "V L", "VL\n", "x" * 65])
def test_a_reviewer_name_that_is_not_a_safe_key_is_422(ready_batch, reviewer):
    assert _put(reviewer=reviewer).status_code == 422
    assert ready_batch.list_prefix("decisions/") == []


@pytest.mark.parametrize("bad_id", ["%2E%2E", "-b1", "a%25b", "b1%0A", "x" * 65])
@pytest.mark.parametrize("which", ["batch_id", "item_id"])
def test_an_id_that_is_not_a_safe_key_is_422(ready_batch, which, bad_id):
    assert _put(**{which: bad_id}).status_code == 422
    assert ready_batch.list_prefix("decisions/") == []


@pytest.mark.parametrize(
    "body",
    [
        _decision(verdict="maybe"),
        _decision(value="7" * 257),
        {"verdict": "struck", "value": "72"},
    ],
)
def test_an_invalid_decision_is_422(ready_batch, body):
    r = client.put(f"/api/batches/b1/decisions/{ITEM}", json=body)
    assert r.status_code == 422
    assert ready_batch.list_prefix("decisions/") == []


def test_an_oversized_body_is_refused_before_it_is_read(ready_batch, monkeypatch):
    monkeypatch.setattr(backend, "MAX_JSON_KB", 1)
    r = client.put(
        f"/api/batches/b1/decisions/{ITEM}",
        content=b'{"pad": "' + b"x" * 1024 + b'"}',
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413
    assert ready_batch.list_prefix("decisions/") == []


def test_a_body_without_a_plain_length_is_refused(ready_batch):
    url = f"/api/batches/b1/decisions/{ITEM}"
    chunked = client.put(url, content=iter([b"{}"]), headers={"content-type": "application/json"})
    assert chunked.status_code == 411
    both = client.put(
        url,
        content=b"{}",
        headers={
            "content-type": "application/json",
            "content-length": "2",
            "transfer-encoding": "chunked",
        },
    )
    assert both.status_code == 411
    assert both.headers.get("x-request-id")


def test_saving_a_decision_when_storage_fails_is_503(ready_batch, monkeypatch):
    def broken(key, obj):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(ready_batch, "put_json", broken)
    r = _put()
    assert r.status_code == 503
    assert r.json()["detail"] == "Batch storage is unavailable"


def test_reading_a_batch_when_storage_fails_is_503(ready_batch, monkeypatch):
    def broken(key):
        raise RuntimeError("no credentials")

    monkeypatch.setattr(ready_batch, "get", broken)
    assert _put().status_code == 503


def test_browsers_may_put_from_an_allowed_origin():
    r = client.options(
        f"/api/batches/b1/decisions/{ITEM}",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PUT"},
    )
    assert r.status_code == 200
    assert "PUT" in r.headers["access-control-allow-methods"]
