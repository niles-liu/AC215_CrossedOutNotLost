"""The upload worker: each uploaded file is detected once, in the background, and saved."""

import copy

from fastapi.testclient import TestClient

import src.backend.app as backend
from src.backend import detection
from tests.test_detect import _pdf

client = TestClient(backend.app)

WORD = {
    "page": 0,
    "text": "Thermometer",
    "chars": "Thermometer",
    "char_span": [0, 11],
    "partial": False,
    "bbox_frac": [0.5, 0.2, 0.9, 0.5],
    "tier": "auto",
    "verdict": "struck",
    "final": True,
    "cnn_prob": 0.97,
}
RESULT = {
    "page_count": 1,
    "page_sources": ["scanned"],
    "words": [
        WORD,
        WORD | {"text": "Pressure", "chars": "Pressure", "verdict": "unsure", "final": False},
    ],
    "page_words": [
        {
            "page": 0,
            "drop_overlaid": False,
            "words": [
                {"text": "Barometer", "bbox_frac": [0.0, 0.2, 0.3, 0.5], "record": None},
                {"text": "Thermometer", "bbox_frac": [0.5, 0.2, 0.9, 0.5], "record": 0},
                {"text": "Pressure", "bbox_frac": [0.0, 0.6, 0.3, 0.9], "record": 1},
            ],
        }
    ],
    "markdown": "Barometer ~~Thermometer~~ Pressure",
    "clean_text": "Barometer Pressure",
    "passages": [],
    "warnings": [],
}


def fake_detector(ext, data, mode="detect"):
    if data == b"unreadable":
        return 422, "The file is not a readable image"
    pages = 2 if ext == ".pdf" else 1
    res = copy.deepcopy(RESULT) | {"page_count": pages, "page_pngs": [b"png"] * pages}
    res["words"] = [w | {"page": p} for p in range(pages) for w in res["words"]]
    if mode == "pages":
        return 200, {"page_count": pages, "page_pngs": res["page_pngs"]}
    return 200, res


def drain() -> None:
    backend._batches.submit(lambda: None).result()


def upload(*files: tuple[str, bytes], **data) -> dict:
    r = client.post(
        "/api/upload",
        files=[("files", (name, body, "application/octet-stream")) for name, body in files],
        data=data,
    )
    assert r.status_code == 200, r.text
    drain()
    return r.json()


def record(store, batch_id: str) -> dict:
    return store.get_json(f"uploads/{batch_id}/batch.json")


def test_each_file_is_detected_once_and_its_result_saved(local_store, fake, monkeypatch):
    calls = []
    monkeypatch.setattr(
        backend, "_answer_in_child", lambda *a: calls.append(a[0]) or fake_detector(*a)
    )
    batch = upload(("a.png", b"scan"), ("b.pdf", b"pdf"))
    assert calls == [".png", ".pdf"]
    saved = record(local_store, batch["id"])
    assert saved["batch"] | {"warnings": []} == batch | {
        "status": "ready",
        "processed": 1.0,
        "pages": 3,
        "autoAccepted": 3,
        "queued": 3,
    }
    results = local_store.list_prefix(f"uploads/{batch['id']}/results/")
    assert len(results) == 2
    assert all("page_words" in local_store.get_json(k) for k in results)
    assert all("page_pngs" not in local_store.get_json(k) for k in results)
    assert local_store.list_prefix(f"uploads/{batch['id']}/pages/") == [
        f"uploads/{batch['id']}/pages/{n}.png" for n in (1, 2, 3)
    ]


def test_items_number_pages_across_the_batch(local_store, fake):
    batch = upload(("a.png", b"scan"), ("b.pdf", b"pdf"))
    items = local_store.get_json(f"uploads/{batch['id']}/items.json")
    assert [i["item"]["id"] for i in items] == [
        "p1-w1",
        "p1-w2",
        "p2-w1",
        "p2-w2",
        "p3-w1",
        "p3-w2",
    ]
    assert [i["item"]["file"] for i in items[::2]] == ["a.png", "b.pdf", "b.pdf"]
    assert [i["item"]["detector"] for i in items[:2]] == ["struck", "unsure"]
    assert items[0]["item"]["confidence"] == 0.97


def test_a_file_that_fails_is_a_warning_not_a_failed_batch(local_store, fake):
    batch = upload(("a.png", b"unreadable"), ("b.png", b"scan"))
    saved = record(local_store, batch["id"])["batch"]
    assert saved["status"] == "ready"
    assert saved["pages"] == 1
    assert saved["warnings"] == ["a.png: The file is not a readable image"]


def test_a_batch_fails_only_when_every_file_does(local_store, fake):
    batch = upload(("a.png", b"unreadable"), ("b.png", b"unreadable"))
    saved = record(local_store, batch["id"])["batch"]
    assert (saved["status"], saved["error"], saved["processed"]) == (
        "failed",
        "No file could be read",
        1.0,
    )
    assert len(saved["warnings"]) == 2


def test_a_storage_failure_fails_only_its_file(local_store, fake, monkeypatch):
    put = local_store.put
    failed = []

    def first_page_fails_once(key, data, content_type):
        if key.endswith("/pages/1.png") and not failed:
            failed.append(key)
            raise RuntimeError("bucket blip")
        put(key, data, content_type)

    monkeypatch.setattr(local_store, "put", first_page_fails_once)
    batch = upload(("a.png", b"scan"), ("b.png", b"scan"))
    saved = record(local_store, batch["id"])
    assert (saved["batch"]["status"], saved["batch"]["pages"]) == ("ready", 1)
    assert saved["batch"]["warnings"] == ["a.png: Processing failed"]
    items = client.get(f"/api/batches/{batch['id']}/items").json()
    assert {(i["page"], i["file"]) for i in items} == {(1, "b.png")}


def test_a_batch_a_restart_interrupted_is_run_again_from_the_start(local_store, fake):
    batch = upload(("a.png", b"scan"), ("b.pdf", b"pdf"))
    saved = record(local_store, batch["id"])
    saved["batch"].update(status="processing", processed=0.5, warnings=["stale"])
    local_store.put_json(f"uploads/{batch['id']}/batch.json", saved)
    backend._resume_batches()
    drain()
    resumed = record(local_store, batch["id"])["batch"]
    assert (resumed["status"], resumed["pages"], resumed["warnings"]) == ("ready", 3, [])


def test_the_upload_answers_before_detection_runs(local_store, monkeypatch):
    import threading

    release = threading.Event()

    def held(ext, data, mode="detect"):
        release.wait(10)
        return fake_detector(ext, data, mode)

    monkeypatch.setattr(backend, "_answer_in_child", held)
    r = client.post("/api/upload", files=[("files", ("a.png", b"scan", "image/png"))])
    assert r.json()["status"] == "processing"
    assert record(local_store, r.json()["id"])["batch"]["status"] == "processing"
    release.set()
    drain()
    assert record(local_store, r.json()["id"])["batch"]["status"] == "ready"


def test_a_real_pdf_is_saved_with_its_page_words_and_image(local_store, monkeypatch):
    monkeypatch.setattr(backend, "_answer_in_child", detection.answer)
    batch = upload(("log.pdf", _pdf()))
    assert record(local_store, batch["id"])["batch"]["status"] == "ready"
    [key] = local_store.list_prefix(f"uploads/{batch['id']}/results/")
    result = local_store.get_json(key)
    assert [w["record"] for w in result["page_words"][0]["words"]] == [None, 0, None]
    png = local_store.get(f"uploads/{batch['id']}/pages/1.png")
    assert png.startswith(b"\x89PNG")
