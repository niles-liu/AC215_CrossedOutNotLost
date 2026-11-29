"""The system test: one user's upload, review and export through the HTTP API, with the real
detector in its child process and local storage."""

import csv
import io

from fastapi.testclient import TestClient

import src.backend.app as backend
from tests.test_batches import upload
from tests.test_detect import _pdf, _png

client = TestClient(backend.app)

EXPORT_TYPES = {
    "json": "application/json",
    "csv": "text/csv",
    "markdown": "text/markdown",
    "text": "text/plain",
}


def export(batch_id: str) -> dict[str, str]:
    out = {}
    for fmt, content_type in EXPORT_TYPES.items():
        r = client.get(f"/api/batches/{batch_id}/export", params={"format": fmt})
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith(content_type)
        out[fmt] = r.text
    return out


def test_a_user_uploads_reviews_and_exports(local_store):
    # Each page reads "Barometer Thermometer / Pressure" with Thermometer struck through: two
    # born-digital pages, then the same page as a scan, which the model has to read.
    created = upload(("log.pdf", _pdf(pages=2)), ("scan.png", _png()))
    assert (created["status"], created["name"]) == ("processing", "2 files")
    url = f"/api/batches/{created['id']}"

    batch = client.get(url).json()
    assert (batch["status"], batch["pages"], batch["processed"]) == ("ready", 3, 1.0)
    assert (batch["autoAccepted"], batch["queued"], batch["warnings"]) == (3, 0, [])
    assert created["id"] in [b["id"] for b in client.get("/api/batches").json()]

    items = client.get(f"{url}/items").json()
    assert [(i["id"], i["file"], i["page"], i["text"], i["detector"]) for i in items] == [
        ("p1-w1", "log.pdf", 1, "Thermometer", "struck"),
        ("p2-w1", "log.pdf", 2, "Thermometer", "struck"),
        ("p3-w1", "scan.png", 3, "Thermometer", "struck"),
    ]
    assert all(i["decisions"] == [] for i in items)
    assert items[0]["confidence"] is None  # read from the PDF's own drawing, not by the model
    assert items[2]["confidence"] > 0.5

    for page in (1, 2, 3):
        r = client.get(f"{url}/pages/{page}")
        assert (r.status_code, r.headers["content-type"]) == (200, "image/png")
        assert r.content.startswith(b"\x89PNG")
    assert client.get(f"{url}/pages/4").status_code == 404

    before = export(created["id"])
    assert before["markdown"].count("~~Thermometer~~") == 3
    assert "Thermometer" not in before["text"]

    # The reviewer overrules the detector on page 1 and agrees with it on the scan.
    overruled = {"verdict": "not_struck", "value": "Thermometer", "reviewer": "wz"}
    agreed = {"verdict": "struck", "value": "Thermometer", "reviewer": "wz"}
    r = client.put(f"{url}/decisions/p1-w1", json=overruled)
    assert r.status_code == 200, r.text
    decision = r.json()
    assert decision == overruled | {"at": decision["at"]}
    assert client.put(f"{url}/decisions/p3-w1", json=agreed).status_code == 200

    reviewed = client.get(f"{url}/items").json()
    assert [[(d["verdict"], d["reviewer"]) for d in i["decisions"]] for i in reviewed] == [
        [("not_struck", "wz")],
        [],
        [("struck", "wz")],
    ]
    assert [i["detector"] for i in reviewed] == ["struck"] * 3  # the detector's call is kept

    after = export(created["id"])
    rows = client.get(f"{url}/export").json()
    assert [(row["page"], row["final"], row["decidedBy"], row["at"]) for row in rows[:2]] == [
        (1, "not_struck", "wz", decision["at"]),
        (2, "struck", "detector", None),
    ]
    assert (rows[2]["page"], rows[2]["final"], rows[2]["decidedBy"]) == (3, "struck", "wz")
    table = list(csv.DictReader(io.StringIO(after["csv"])))
    assert [(row["file"], row["final"], row["decidedBy"]) for row in table] == [
        ("log.pdf", "not_struck", "wz"),
        ("log.pdf", "struck", "detector"),
        ("scan.png", "struck", "wz"),
    ]

    pdf_md, scan_md = after["markdown"].split("# scan.png")
    assert pdf_md == (
        "# log.pdf\n\nBarometer Thermometer\nPressure\n\nBarometer ~~Thermometer~~\nPressure\n\n"
    )
    assert "~~Thermometer~~" in scan_md
    pdf_text, scan_text = after["text"].split("# scan.png")
    assert pdf_text == "# log.pdf\n\nBarometer Thermometer\nPressure\n\nBarometer\nPressure\n\n"
    assert "Thermometer" not in scan_text

    # Undoing the decision gives the page back to the detector.
    assert client.delete(f"{url}/decisions/p1-w1", params={"reviewer": "wz"}).status_code == 204
    assert "Thermometer" not in export(created["id"])["text"]
