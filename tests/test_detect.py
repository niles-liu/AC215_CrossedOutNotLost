import asyncio
import io
import logging
import multiprocessing
import os
import time

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import src.backend.app as backend
from model.detect import DetectResult
from src.backend import detection

client = TestClient(backend.app)

FONT_SIZE = 22


def _page(doc: pymupdf.Document) -> None:
    page = doc.new_page(width=360, height=110)
    page.insert_text((20, 45), "Barometer", fontsize=FONT_SIZE)
    page.insert_text((190, 45), "Thermometer", fontsize=FONT_SIZE)
    page.insert_text((20, 90), "Pressure", fontsize=FONT_SIZE)
    end = 190 + pymupdf.get_text_length("Thermometer", fontsize=FONT_SIZE)
    y = 45 - FONT_SIZE * 0.3
    page.draw_line((188, y), (end + 2, y), width=1.6)


def _pdf(pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        _page(doc)
    return doc.tobytes()


def _png() -> bytes:
    with pymupdf.open(stream=_pdf()) as doc:
        return doc[0].get_pixmap(dpi=200, colorspace=pymupdf.csGRAY).tobytes("png")


def _scanned_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=360, height=110)
    page.insert_image(page.rect, stream=_png())
    return doc.tobytes()


def _image(fmt: str, size: tuple[int, int] = (20, 20), frames: int = 1) -> bytes:
    out = io.BytesIO()
    first, *rest = [Image.new("L", size, 255) for _ in range(frames)]
    first.save(out, fmt, save_all=frames > 1, append_images=rest)
    return out.getvalue()


def _raw_pdf(objects: list[str]) -> bytes:
    """A PDF of these objects, numbered from 1, the first being the catalog."""
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n".encode()
    return out + f"startxref\n{xref}\n%%EOF\n".encode()


def _stream(entries: str, data: str) -> str:
    return f"<< {entries} /Length {len(data)} >>\nstream\n{data}\nendstream"


def _cyclic_page_tree() -> bytes:
    return _raw_pdf(
        [
            "<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Pages /Kids [2 0 R] /Count 1 /Parent 2 0 R >>",
        ]
    )


def _nested_forms(depth: int) -> bytes:
    """A page of a few hundred bytes whose drawing repeats ten times per level: 10**depth lines."""
    form = "/Type /XObject /Subtype /Form /BBox [0 0 360 110]"
    forms = [_stream(form, "10 50 m 300 50 l S")] + [
        _stream(f"{form} /Resources << /XObject << /X {number} 0 R >> >>", " ".join(["/X Do"] * 10))
        for number in range(5, 5 + depth)
    ]
    return _raw_pdf(
        [
            "<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 110] /Contents 4 0 R "
            f"/Resources << /XObject << /X {4 + len(forms)} 0 R >> >> >>",
            _stream("", "q /X Do Q"),
            *forms,
        ]
    )


def _die(conn, ext, data, deadline_s):
    os._exit(3)


def _detect(name: str, data: bytes):
    return client.post("/api/detect", files={"file": (name, data, "application/octet-stream")})


@pytest.fixture
def in_process(monkeypatch):
    monkeypatch.setattr(backend, "_answer_in_child", detection.answer)


@pytest.fixture
def no_detection(monkeypatch):
    import pdf_strikethrough as st

    def detected(*args, **kwargs):
        raise AssertionError("a refused file reached the detector")

    monkeypatch.setattr(st, "detect_pdf", detected)
    monkeypatch.setattr(st, "detect_image_file", detected)


def test_a_born_digital_strike_is_read_exactly_in_a_child_process(caplog):
    with caplog.at_level(logging.INFO):
        r = _detect("log.pdf", _pdf())
    assert r.status_code == 200
    result = DetectResult.model_validate(r.json())
    assert result.filename == "log.pdf"
    assert result.page_sources == ["native"]
    [word] = result.words
    assert (word.page, word.text, word.chars) == (1, "Thermometer", "Thermometer")
    assert word.final and not word.partial
    assert word.confidence is None
    assert [p.text for p in result.passages] == ["Thermometer"]
    assert "~~Thermometer~~" in result.markdown
    assert "Thermometer" not in result.clean_text
    [record] = [rec for rec in caplog.records if rec.getMessage() == "Detection complete"]
    assert (record.pages, record.word_count, record.struck, record.warnings) == (1, 1, 1, [])
    assert multiprocessing.active_children() == []


def test_a_file_refused_in_the_child_process_is_refused_to_the_client():
    r = _detect("scan.png", b"not an image")
    assert r.status_code == 422
    assert r.json()["detail"] == "The file is not a readable image"


def test_a_detection_past_its_deadline_is_stopped(monkeypatch, caplog):
    monkeypatch.setattr(backend, "DETECT_TIMEOUT_S", 0.001)
    r = _detect("log.pdf", _pdf())
    assert r.status_code == 504
    assert r.json()["detail"] == "Detection ran past 0.001 s"
    assert "Detection timed out" in caplog.messages
    assert multiprocessing.active_children() == []


def test_a_file_that_keeps_the_detector_busy_is_killed_at_the_deadline(monkeypatch):
    monkeypatch.setattr(backend, "DETECT_TIMEOUT_S", 15)
    start = time.monotonic()
    r = _detect("log.pdf", _nested_forms(depth=7))
    assert r.status_code == 504
    assert time.monotonic() - start < 25
    assert multiprocessing.active_children() == []


def test_a_detection_process_that_dies_is_500(monkeypatch, caplog):
    monkeypatch.setattr(detection, "run", _die)
    r = _detect("log.pdf", _pdf())
    assert r.status_code == 500
    [record] = [rec for rec in caplog.records if rec.getMessage() == "Detection process died"]
    assert record.exit_code == 3


def test_pages_count_from_one(in_process):
    r = _detect("log.pdf", _pdf(pages=2))
    assert r.status_code == 200
    assert r.json()["page_count"] == 2
    assert [w["page"] for w in r.json()["words"]] == [1, 2]
    assert [p["page"] for p in r.json()["passages"]] == [1, 2]


@pytest.mark.parametrize(("name", "make"), [("scan.png", _png), ("scan.pdf", _scanned_pdf)])
def test_a_scanned_strike_is_found_by_the_model(name, make, in_process):
    r = _detect(name, make())
    assert r.status_code == 200
    result = DetectResult.model_validate(r.json())
    assert result.page_sources == ["scanned"]
    [word] = [w for w in result.words if w.final]
    assert word.text == "Thermometer"
    assert word.confidence is not None and word.confidence > 0.5
    assert "Thermometer" not in result.clean_text


@pytest.mark.parametrize("name", ["notes.txt", "scan.gif", "upload"])
def test_an_unsupported_type_is_415(name, in_process, no_detection):
    r = _detect(name, b"bytes")
    assert r.status_code == 415
    assert name in r.json()["detail"]


def test_a_request_without_a_file_is_422():
    assert client.post("/api/detect").status_code == 422


def test_an_overlong_file_name_is_422_and_not_echoed(in_process, no_detection):
    r = _detect("a" * 256 + ".exe", b"bytes")
    assert r.status_code == 422
    assert "a" * 256 not in r.text


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("scan.png", b""),
        ("scan.png", b"not an image"),
        ("scan.png", _png()[:200]),
        ("scan.jpg", _pdf()),
        ("scan.png", _image("BMP")),
        ("log.pdf", _png()),
        ("log.pdf", b""),
        ("log.pdf", b"not a pdf"),
        ("log.pdf", _pdf()[:60]),
        ("log.pdf", _cyclic_page_tree()),
    ],
)
def test_an_unreadable_file_is_422(name, data, in_process, no_detection):
    assert _detect(name, data).status_code == 422


def test_a_pdf_whose_page_tree_changes_while_detected_is_422(monkeypatch, in_process):
    import pdf_strikethrough as st

    def detected(*args, **kwargs):
        raise st.InvalidPdfError("the PDF's page tree changed from 3 to 1 pages")

    monkeypatch.setattr(st, "detect_pdf", detected)
    r = _detect("log.pdf", _pdf())
    assert r.status_code == 422
    assert r.json()["detail"] == detection.NOT_A_PDF


def test_a_password_protected_pdf_is_422(in_process, no_detection):
    doc = pymupdf.open()
    _page(doc)
    locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    r = _detect("log.pdf", locked)
    assert r.status_code == 422
    assert r.json()["detail"] == "The PDF is password-protected"


def test_too_many_pages_is_413(monkeypatch, in_process, no_detection):
    monkeypatch.setattr(detection, "MAX_PAGES", 1)
    assert _detect("log.pdf", _pdf(pages=2)).status_code == 413
    assert _detect("scan.tif", _image("TIFF", frames=2)).status_code == 413


@pytest.mark.parametrize(("name", "make"), [("scan.png", _png), ("scan.pdf", _scanned_pdf)])
def test_pages_too_large_to_hold_are_413(name, make, monkeypatch, in_process, no_detection):
    monkeypatch.setattr(detection, "MAX_MPIX", 0.1)
    r = _detect(name, make())
    assert r.status_code == 413
    assert r.json()["detail"] == "The pages are larger than 0.1 megapixels in all"


def test_a_born_digital_page_is_not_sized_since_it_is_never_rendered(monkeypatch, in_process):
    monkeypatch.setattr(detection, "MAX_MPIX", 0.1)
    assert _detect("log.pdf", _pdf()).status_code == 200


def test_a_page_too_narrow_to_read_is_422(in_process, no_detection):
    r = _detect("strip.png", _image("PNG", size=(3000, 10)))
    assert r.status_code == 422
    assert r.json()["detail"] == "Page 1 is too narrow to read"


def test_a_failure_in_the_detector_is_500(monkeypatch, in_process):
    def broken(ext, data):
        raise RuntimeError("model missing")

    monkeypatch.setattr(detection, "detect", broken)
    r = _detect("log.pdf", _pdf())
    assert r.status_code == 500
    assert r.json()["detail"] == "Detection failed"


def test_an_oversized_request_is_refused_before_it_is_read(monkeypatch, no_detection):
    monkeypatch.setattr(backend, "MAX_DETECT_MB", 1)
    r = _detect("scan.png", b"\0" * (1024 * 1024 + 1))
    assert r.status_code == 413
    assert r.json()["detail"] == "Request body is larger than 1 MB"


def test_a_body_without_a_plain_length_is_refused(no_detection):
    r = client.post(
        "/api/detect",
        content=iter([b"--x\r\n", b"\r\n--x--\r\n"]),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert r.status_code == 411


def test_a_full_queue_is_503_with_a_retry_time(monkeypatch, no_detection):
    monkeypatch.setattr(backend, "_detect_pending", backend.MAX_DETECT_QUEUE)
    r = _detect("scan.png", _png())
    assert r.status_code == 503
    assert r.headers["retry-after"] == "30"


def test_the_queue_holds_its_limit_and_frees_every_place(monkeypatch):
    def slow(ext, data):
        time.sleep(0.5)
        empty = {"page_count": 1, "page_sources": ["native"], "words": [], "passages": []}
        return 200, empty | {"markdown": "", "clean_text": "", "warnings": []}

    monkeypatch.setattr(backend, "_answer_in_child", slow)

    async def send_all() -> list[int]:
        transport = httpx.ASGITransport(app=backend.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
            files = {"file": ("log.pdf", b"%PDF", "application/pdf")}
            sends = backend.MAX_DETECT_QUEUE + 1
            requests = [http.post("/api/detect", files=files) for _ in range(sends)]
            return [r.status_code for r in await asyncio.gather(*requests)]

    statuses = asyncio.run(send_all())
    assert sorted(statuses) == [200] * backend.MAX_DETECT_QUEUE + [503]
    assert backend._detect_pending == 0


def test_a_refused_file_frees_its_place_in_the_queue(in_process):
    assert _detect("scan.png", b"not an image").status_code == 422
    assert backend._detect_pending == 0
