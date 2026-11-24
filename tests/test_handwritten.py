"""A handwritten upload skips the package and comes back as pages for a reviewer to read."""

from fastapi.testclient import TestClient

import src.backend.app as backend
from src.backend import detection
from tests.test_batches import upload
from tests.test_detect import _pdf

client = TestClient(backend.app)


def test_handwritten_pages_skip_the_package(local_store, fake, monkeypatch):
    modes = []
    monkeypatch.setattr(
        backend,
        "_answer_in_child",
        lambda ext, data, mode: (
            modes.append(mode) or (200, {"page_count": 2, "page_pngs": [b"png", b"png"]})
        ),
    )
    batch = upload(("notes.pdf", b"pdf"), handwritten="true")
    assert modes == ["pages"]
    saved = client.get(f"/api/batches/{batch['id']}").json()
    assert (saved["status"], saved["pages"], saved["queued"], saved["autoAccepted"]) == (
        "ready",
        2,
        2,
        0,
    )
    items = client.get(f"/api/batches/{batch['id']}/items").json()
    assert [(i["id"], i["detector"], i["text"], i["bbox_frac"]) for i in items] == [
        ("p1-w1", "unsure", "", [0.0, 0.0, 1.0, 1.0]),
        ("p2-w1", "unsure", "", [0.0, 0.0, 1.0, 1.0]),
    ]
    assert local_store.list_prefix(f"uploads/{batch['id']}/results/") == []


def test_an_upload_is_typed_unless_flagged(local_store, fake):
    batch = upload(("log.png", b"scan"))
    items = client.get(f"/api/batches/{batch['id']}/items").json()
    assert items[0]["text"] == "Thermometer"


def test_a_handwritten_page_exports_as_transcribed(local_store, fake):
    batch = upload(("notes.png", b"scan"), handwritten="true")
    body = {"verdict": "not_struck", "value": "Rain 2 in., ~~3~~", "reviewer": "vl"}
    client.put(f"/api/batches/{batch['id']}/decisions/p1-w1", json=body)
    text = client.get(f"/api/batches/{batch['id']}/export", params={"format": "text"}).text
    assert text == "# notes.png\n\nRain 2 in., ~~3~~\n"


def test_a_real_pdf_is_only_rendered(local_store, monkeypatch):
    import pdf_strikethrough as st

    def detected(*args, **kwargs):
        raise AssertionError("a handwritten file reached the detector")

    monkeypatch.setattr(st, "detect_pdf", detected)
    monkeypatch.setattr(backend, "_answer_in_child", detection.answer)
    batch = upload(("notes.pdf", _pdf(pages=2)), handwritten="true")
    saved = client.get(f"/api/batches/{batch['id']}").json()
    assert (saved["status"], saved["pages"]) == ("ready", 2)
    assert client.get(f"/api/batches/{batch['id']}/pages/2").content.startswith(b"\x89PNG")
