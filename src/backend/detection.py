"""Detection of one uploaded file, run in a child process: a crafted PDF or image can take
unbounded time or memory inside the C libraries that read it, and only a process can be killed."""

import io
import logging
import math
import signal
import warnings
from collections.abc import Iterable, Iterator
from multiprocessing.connection import Connection
from typing import Any

from PIL import Image, ImageSequence

from src.backend.logging_config import setup_logging

logger = logging.getLogger(__name__)
MAX_PAGES = 5
# Time and memory grow with the pixels detected, so the cap is on a file's pages together.
MAX_MPIX = 60
# Pillow picks a decoder by content, not extension, so only these ever parse an upload.
IMAGE_FORMATS = ("PNG", "JPEG", "TIFF")
NOT_AN_IMAGE = "The file is not a readable image"
NOT_A_PDF = "The file is not a readable PDF"


class Refused(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def run(conn: Connection, ext: str, data: bytes, deadline_s: float) -> None:
    """The child process's entry point."""
    # Ends itself a little past the parent's deadline, should the parent die before killing it.
    if hasattr(signal, "alarm"):
        signal.alarm(math.ceil(deadline_s) + 10)
    setup_logging()
    import pymupdf

    # MuPDF prints its messages as plain text, which a crafted PDF can shape into a fake JSON log,
    # and can print thousands for one file, so they go to the debug log.
    pymupdf.set_messages(pylogging=True, pylogging_level=logging.DEBUG)
    # The result carries the detector's warnings, and the parent logs them with the request.
    warnings.simplefilter("ignore")
    try:
        conn.send(answer(ext, data))
    finally:
        conn.close()


def answer(ext: str, data: bytes) -> tuple[int, Any]:
    """(200, the detector's result), or the status and detail to refuse the file with."""
    try:
        return 200, detect(ext, data)
    except Refused as e:
        return e.status, e.detail
    except Exception:
        logger.exception("Detection failed")
        return 500, "Detection failed"


def detect(ext: str, data: bytes) -> dict[str, Any]:
    return _detect_pdf(data) if ext == ".pdf" else _detect_image(data)


def _ocr() -> Any:
    import pdf_strikethrough as st

    # RapidOCR's own log lines are plain text among the JSON ones; its errors still show.
    return st.rapidocr_backend(params={"Global.log_level": "error"})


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


def _detect_image(data: bytes) -> dict[str, Any]:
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
        return st.detect_image_file(img, ocr=_ocr())


def _detect_pdf(data: bytes) -> dict[str, Any]:
    import pdf_strikethrough as st
    import pymupdf

    try:
        doc = st.open_pdf(data)
    except st.EncryptedPdfError:
        raise Refused(422, "The PDF is password-protected")
    except pymupdf.FileDataError:
        raise Refused(422, NOT_A_PDF)
    # A scanned page is rendered at the detector's working resolution; a born-digital one is not.
    scale = st.lines.RENDER_DPI / 72
    with doc:
        if not doc.is_pdf:
            raise Refused(422, NOT_A_PDF)
        try:
            _check_pages(
                (page.rect.width * scale, page.rect.height * scale)
                if st.classify_page_source(page) == "scanned"
                else None
                for page in doc
            )
            return st.detect_pdf(doc, ocr=_ocr())
        except pymupdf.mupdf.FzErrorFormat, pymupdf.mupdf.FzErrorSyntax:
            raise Refused(422, NOT_A_PDF)
        except IndexError:
            # MuPDF can find a broken page tree only partway through and repair it, losing pages.
            if not doc.is_repaired:
                raise
            raise Refused(422, NOT_A_PDF)
