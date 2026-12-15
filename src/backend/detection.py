"""Detection of one uploaded file, run in a child process: a crafted PDF or image can take
unbounded time or memory inside the C libraries that read it, and only a process can be killed."""

import io
import logging
import math
import signal
import warnings
from collections.abc import Iterable, Iterator
from multiprocessing.connection import Connection
from typing import Any, Literal

from PIL import Image, ImageOps, ImageSequence

from src.backend.logging_config import setup_logging

logger = logging.getLogger(__name__)
# Niles could detect every strikethrough ever drawn by eye; this cap exists to spare the CPU.
MAX_PAGES = 5
# Time and memory grow with the pixels detected, so the cap is on a file's pages together.
MAX_MPIX = 60
# Pillow picks a decoder by content, not extension, so only these ever parse an upload.
IMAGE_FORMATS = ("PNG", "JPEG", "TIFF")
NOT_AN_IMAGE = "The file is not a readable image"
NOT_A_PDF = "The file is not a readable PDF"
# Page images for review are sized for a screen, not for detection.
PAGE_PX = 1600
# detect: the package's result. review: that, with page_words and a PNG per page. pages: only
# the PNGs and the page count, for files the package is not run on.
Mode = Literal["detect", "review", "pages"]


class Refused(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def run(conn: Connection, ext: str, data: bytes, deadline_s: float, mode: Mode = "detect") -> None:
    """The child process's entry point."""
    # Ends itself a little past the parent's deadline, should the parent die before killing it.
    if hasattr(signal, "alarm"):
        signal.alarm(math.ceil(deadline_s) + 10)
    _first_to_go_on_oom()
    setup_logging()
    import pymupdf

    # A crafted PDF can shape MuPDF's plain-text messages into fake JSON log lines, thousands of
    # them, so they go to the debug log.
    pymupdf.set_messages(pylogging=True, pylogging_level=logging.DEBUG)
    # The result carries the detector's warnings, and the parent logs them with the request.
    warnings.simplefilter("ignore")
    try:
        conn.send(answer(ext, data, mode))
    finally:
        conn.close()


def _first_to_go_on_oom() -> None:
    # The container's OOM killer otherwise takes gunicorn too, and the pod is down until it
    # restarts; with this, an oversized file fails its own request with a 500.
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("1000")
    except OSError:
        pass  # not Linux


def answer(ext: str, data: bytes, mode: Mode = "detect") -> tuple[int, Any]:
    """(200, the detector's result), or the status and detail to refuse the file with."""
    try:
        return 200, detect(ext, data, mode)
    except Refused as e:
        return e.status, e.detail
    except Exception:
        logger.exception("Detection failed")
        return 500, "Detection failed"


def detect(ext: str, data: bytes, mode: Mode = "detect") -> dict[str, Any]:
    return _detect_pdf(data, mode) if ext == ".pdf" else _detect_image(data, mode)


def _ocr() -> Any:
    import pdf_strikethrough as st

    # The package has RapidOCR log only its errors, so its plain text stays out of the JSON log.
    return st.rapidocr_backend()


def _check_pages(sizes: Iterable[tuple[float, float] | None]) -> None:
    """Refuses a file past the page cap, or whose pages to render (sized) are too narrow or
    pass the pixel cap."""
    pixels = 0.0
    for number, size in enumerate(sizes, 1):
        if number > MAX_PAGES:
            raise Refused(413, f"At most {MAX_PAGES} pages per detection")
        if size is None:
            continue
        width, height = size
        # RapidOCR fails on a page over about 125 times as long as it is wide.
        if max(width, height) > 100 * min(width, height):
            raise Refused(422, f"Page {number} is too narrow to read")
        pixels += width * height
        if pixels > MAX_MPIX * 1_000_000:
            raise Refused(413, f"The pages are larger than {MAX_MPIX} megapixels in all")


def _frame_sizes(img: Image.Image) -> Iterator[tuple[float, float]]:
    """Each frame's size, decoding the frame once its size has passed."""
    for frame in ImageSequence.Iterator(img):
        yield frame.width, frame.height
        frame.load()


def _image_png(frame: Image.Image) -> bytes:
    # The package reads a frame upright, so its boxes are fractions of the upright page.
    img = ImageOps.exif_transpose(frame).convert("L")
    img.thumbnail((PAGE_PX, PAGE_PX))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _detect_image(data: bytes, mode: Mode) -> dict[str, Any]:
    import pdf_strikethrough as st

    try:
        img = Image.open(io.BytesIO(data), formats=IMAGE_FORMATS)
    except Image.DecompressionBombError:
        raise Refused(413, f"The pages are larger than {MAX_MPIX} megapixels in all")
    except Exception:
        raise Refused(422, NOT_AN_IMAGE)
    with img:
        try:
            _check_pages(_frame_sizes(img))
        except Refused, MemoryError:
            raise
        # A malformed file surfaces as almost any exception from a Pillow decoder.
        except Exception:
            raise Refused(422, NOT_AN_IMAGE)
        if mode == "detect":
            return st.detect_image_file(img, ocr=_ocr())
        pngs = [_image_png(frame) for frame in ImageSequence.Iterator(img)]
        if mode == "pages":
            return {"page_count": len(pngs), "page_pngs": pngs}
        return st.detect_image_file(img, ocr=_ocr(), page_words=True) | {"page_pngs": pngs}


def _pdf_png(page: Any) -> bytes:
    import pymupdf

    zoom = min(150 / 72, PAGE_PX / max(page.rect.width, page.rect.height))
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY).tobytes(
        "png"
    )


def _detect_pdf(data: bytes, mode: Mode) -> dict[str, Any]:
    import pdf_strikethrough as st

    try:
        doc = st.open_pdf(data)
    except st.EncryptedPdfError:
        raise Refused(422, "The PDF is password-protected")
    # Not a PDF (an image's bytes, say), or one whose page tree cannot be walked.
    except st.InvalidPdfError:
        raise Refused(422, NOT_A_PDF)
    # A scanned page is rendered at the detector's working resolution; a born-digital one is not.
    scale = st.lines.RENDER_DPI / 72
    with doc:
        try:
            _check_pages(
                (page.rect.width * scale, page.rect.height * scale)
                if st.classify_page_source(page) == "scanned"
                else None
                for page in doc
            )
            if mode == "detect":
                return st.detect_pdf(doc, ocr=_ocr())
            pngs = [_pdf_png(page) for page in doc]
            if mode == "pages":
                return {"page_count": len(pngs), "page_pngs": pngs}
            return st.detect_pdf(doc, ocr=_ocr(), page_words=True) | {"page_pngs": pngs}
        # MuPDF can repair a damaged file while reading it, changing its page tree.
        except st.InvalidPdfError:
            raise Refused(422, NOT_A_PDF)
