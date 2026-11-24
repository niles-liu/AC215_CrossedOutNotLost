import csv
import io
import threading

import pytest
from fastapi.testclient import TestClient

import src.backend.app as backend
from tests.test_batches import drain, fake_detector, upload

client = TestClient(backend.app)


@pytest.fixture
def batch(local_store, fake):
    return upload(("log.png", b"scan"))


def decide(batch_id, item_id, verdict="not_struck", value="Thermometer", reviewer="vl"):
    body = {"verdict": verdict, "value": value, "reviewer": reviewer}
    return client.put(f"/api/batches/{batch_id}/decisions/{item_id}", json=body)


def test_batches_are_listed_newest_first(local_store, fake):
    first = upload(("a.png", b"scan"))
    second = upload(("b.png", b"unreadable"))
    listed = client.get("/api/batches").json()
    assert [b["id"] for b in listed] == [second["id"], first["id"]]
    assert [b["status"] for b in listed] == ["failed", "ready"]


def test_a_batch_is_read_back(batch):
    r = client.get(f"/api/batches/{batch['id']}")
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["pages"], r.json()["queued"]) == ("ready", 1, 1)


@pytest.mark.parametrize("batch_id", ["0" * 32, "..", "A" * 32])
def test_an_unknown_or_unsafe_batch_id_is_refused(local_store, batch_id):
    assert client.get(f"/api/batches/{batch_id}").status_code in (404, 422)


def test_items_carry_the_detectors_call(batch):
    items = client.get(f"/api/batches/{batch['id']}/items").json()
    assert [(i["id"], i["text"], i["detector"]) for i in items] == [
        ("p1-w1", "Thermometer", "struck"),
        ("p1-w2", "Pressure", "unsure"),
    ]
    assert items[0]["file"] == "log.png"
    assert items[0]["decisions"] == []


def test_items_wait_for_processing(local_store, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(
        backend, "_answer_in_child", lambda *a: release.wait(10) and fake_detector(*a)
    )
    r = client.post("/api/upload", files=[("files", ("a.png", b"scan", "image/png"))])
    batch_id = r.json()["id"]
    assert client.get(f"/api/batches/{batch_id}/items").status_code == 409
    assert decide(batch_id, "p1-w1").status_code == 409
    release.set()
    drain()
    assert client.get(f"/api/batches/{batch_id}/items").status_code == 200


def test_each_reviewers_decision_is_kept_oldest_first(batch):
    assert decide(batch["id"], "p1-w2", "struck", "Pressure", "vl").status_code == 200
    assert decide(batch["id"], "p1-w2", "not_struck", "Pressure", "nl").status_code == 200
    r = decide(batch["id"], "p1-w2", "struck", "Pressur", "vl")
    assert r.json()["at"]
    [_, item] = client.get(f"/api/batches/{batch['id']}/items").json()
    assert [(d["reviewer"], d["value"]) for d in item["decisions"]] == [
        ("nl", "Pressure"),
        ("vl", "Pressur"),
    ]


@pytest.mark.parametrize("reviewer", ["VL", "../x", ""])
def test_a_reviewer_is_one_safe_lowercase_segment(batch, reviewer):
    assert decide(batch["id"], "p1-w1", reviewer=reviewer).status_code == 422


def test_a_decision_on_an_unknown_item_is_404(batch):
    assert decide(batch["id"], "p9-w1").status_code == 404
    assert decide(batch["id"], "x1").status_code == 422


def test_undo_removes_only_that_reviewers_decision(batch):
    decide(batch["id"], "p1-w1", reviewer="vl")
    decide(batch["id"], "p1-w1", reviewer="nl")
    url = f"/api/batches/{batch['id']}/decisions/p1-w1"
    assert client.delete(url, params={"reviewer": "vl"}).status_code == 204
    assert client.delete(url, params={"reviewer": "vl"}).status_code == 404
    [item, _] = client.get(f"/api/batches/{batch['id']}/items").json()
    assert [d["reviewer"] for d in item["decisions"]] == ["nl"]


def test_undo_needs_a_reviewer(batch):
    r = client.delete(f"/api/batches/{batch['id']}/decisions/p1-w1")
    assert r.status_code == 422


def test_a_page_image_is_served(batch):
    r = client.get(f"/api/batches/{batch['id']}/pages/1")
    assert (r.status_code, r.headers["content-type"], r.content) == (200, "image/png", b"png")
    assert client.get(f"/api/batches/{batch['id']}/pages/2").status_code == 404
    assert client.get(f"/api/batches/{batch['id']}/pages/0").status_code == 422


def test_json_export_has_the_newest_call_per_item(batch):
    decide(batch["id"], "p1-w1", "not_struck", "Thermometer", "nl")
    decide(batch["id"], "p1-w1", "struck", "Thermometer", "vl")
    rows = client.get(f"/api/batches/{batch['id']}/export").json()
    assert [(r["final"], r["decidedBy"]) for r in rows] == [
        ("struck", "vl"),
        ("not_struck", "detector"),
    ]
    assert rows[1]["at"] is None


def test_csv_export_defuses_formulas_but_not_numbers(batch):
    decide(batch["id"], "p1-w1", value="=HYPERLINK(1)")
    decide(batch["id"], "p1-w2", value="-12.5")
    r = client.get(f"/api/batches/{batch['id']}/export", params={"format": "csv"})
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert [row["value"] for row in rows] == ["'=HYPERLINK(1)", "-12.5"]


def test_text_export_is_rebuilt_as_reviewed(batch):
    decide(batch["id"], "p1-w1", "not_struck", "Thermometer")
    decide(batch["id"], "p1-w2", "struck", "Pressure")
    url = f"/api/batches/{batch['id']}/export"
    markdown = client.get(url, params={"format": "markdown"}).text
    assert markdown.startswith("# log.png\n\n")
    assert "~~Pressure~~" in markdown and "~~Thermometer~~" not in markdown
    text = client.get(url, params={"format": "text"}).text
    assert "Thermometer" in text and "Pressure" not in text


def test_a_corrected_word_is_exported_as_corrected(batch):
    decide(batch["id"], "p1-w2", "not_struck", "Pressures")
    text = client.get(f"/api/batches/{batch['id']}/export", params={"format": "text"}).text
    assert "Pressures" in text


def test_a_batch_that_failed_exports_nothing(local_store, fake):
    failed = upload(("a.png", b"unreadable"))
    assert client.get(f"/api/batches/{failed['id']}/items").json() == []
    assert client.get(f"/api/batches/{failed['id']}/export").json() == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/batches"),
        ("get", "/api/batches/{id}/items"),
        ("get", "/api/batches/{id}/pages/1"),
        ("put", "/api/batches/{id}/decisions/p1-w1"),
        ("delete", "/api/batches/{id}/decisions/p1-w1?reviewer=vl"),
        ("get", "/api/batches/{id}/export"),
    ],
)
def test_every_review_route_needs_a_key(batch, monkeypatch, method, path):
    monkeypatch.setenv("API_KEYS", "k1")
    url = path.format(id=batch["id"])
    assert client.request(method, url).status_code == 401
    assert client.request(method, url, headers={"X-API-Key": "k1"}).status_code != 401
