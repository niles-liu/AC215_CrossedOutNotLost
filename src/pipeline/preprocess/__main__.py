"""Cut the dry-bulb column's cells out of each logbook page, at the scale the strike CNN expects.

Reads  <in>/uos/pages/<stem>.jpg and <in>/uos/cells.jsonl ({page, box, text} per annotated cell).
Writes <out>/pages/<stem>.png (grey, rescaled), <out>/crops/<stem>/<id>.png (what the CNN sees,
for audit), <out>/crops.jsonl and <out>/manifest.json.
"""

import logging
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, UnidentifiedImageError

from ..common import (
    SAFE_NAME,
    StageError,
    read_jsonl,
    stage_args,
    stage_output,
    write_jsonl,
    write_manifest,
)
from .cells import (
    DRY_BULB,
    box_of,
    column_cells,
    drop_duplicates,
    find_header,
    inset,
    is_column_number,
    scale_for,
)

log = logging.getLogger("pipeline.preprocess")

# The CNN's crop margins (5 px across, 7 px down) are set for 200 dpi words, so each page is
# rescaled until its median dry-bulb cell is about one 200 dpi line tall.
TARGET_CELL_PX = 40
# Shrinking each box by a little more than the CNN's margin keeps the cell's own border out of
# the crop. Ruling that crosses the digits themselves stays in (experiments/2026-10-18-z0-uos.md).
INSET_PX = (6, 8)
MIN_HEADER_COVER = 0.5
MIN_CELL_SHARE = 0.3
MAX_GAP = 3.0
DUPLICATE_IOU = 0.5
PARAMS = {
    "target_cell_px": TARGET_CELL_PX,
    "inset_px": list(INSET_PX),
    "min_header_cover": MIN_HEADER_COVER,
    "min_cell_share": MIN_CELL_SHARE,
    "max_gap": MAX_GAP,
    "duplicate_iou": DUPLICATE_IOU,
    "header_pattern": DRY_BULB.pattern,
}
EXIF_ORIENTATION = 0x0112

Image.MAX_IMAGE_PIXELS = 400_000_000


def valid_cell(cell: Any) -> bool:
    box = cell.get("box") if isinstance(cell, dict) else None
    return (
        isinstance(cell, dict)
        and isinstance(cell.get("page"), str)
        and isinstance(box, list)
        and len(box) >= 4
        and all(isinstance(v, (int, float)) for v in box[:4])
    )


def clamp(v: float) -> float:
    return min(1.0, max(0.0, v))


def load_page(path: Path, scale: float) -> Image.Image:
    """The page in grey, rescaled. Refuses an EXIF-rotated scan: its cell boxes could be in
    either orientation."""
    with Image.open(path) as img:
        orientation = img.getexif().get(EXIF_ORIENTATION)
        if orientation not in (None, 1):
            raise ValueError(f"EXIF orientation {orientation}")
        size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
        # Decoded in grey at full size: a JPEG draft at the target size would shrink the page
        # by 1/2 or 1/4 inside the decoder depending on which side of 0.25 the scale falls, and
        # the UoS pages' scales straddle it, which alone changed 16 of Z0's verdicts.
        img.draft("L", img.size)
        return img.convert("L").resize(size, Image.Resampling.LANCZOS)


def run(in_dir: Path, out: Path) -> dict[str, Any]:
    from pdf_strikethrough import word_crop_px

    pages_dir = in_dir / "uos" / "pages"
    cells_path = in_dir / "uos" / "cells.jsonl"
    if not cells_path.exists():
        raise StageError(f"{cells_path} is missing; run the ingest stage first")
    by_page: dict[str, list[dict]] = defaultdict(list)
    malformed = 0
    for cell in read_jsonl(cells_path):
        if valid_cell(cell):
            by_page[cell["page"]].append(cell)
        else:
            malformed += 1

    rows: list[dict[str, Any]] = []
    used: list[Path] = []
    skipped: dict[str, str] = {}
    duplicates = 0
    for stem in sorted(by_page):
        if not SAFE_NAME.fullmatch(stem):
            skipped[stem] = "unsafe page name"
            continue
        image_path = pages_dir / f"{stem}.jpg"
        if not image_path.exists():
            skipped[stem] = "no page image"
            continue
        header = find_header(by_page[stem])
        column = (
            column_cells(by_page[stem], header, MIN_HEADER_COVER, MIN_CELL_SHARE, MAX_GAP)
            if header
            else []
        )
        kept = drop_duplicates(column, DUPLICATE_IOU)
        duplicates += len(column) - len(kept)
        column = kept
        if column and is_column_number(column[0], by_page[stem]):
            column = column[1:]
        if not column:
            skipped[stem] = "no dry-bulb header" if header is None else "no cells under the header"
            continue

        scale = scale_for(column, TARGET_CELL_PX)
        try:
            gray = load_page(image_path, scale)
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as e:
            skipped[stem] = f"unreadable page image: {e}"
            continue
        (out / "pages").mkdir(exist_ok=True)
        gray.save(out / "pages" / f"{stem}.png")
        page = np.asarray(gray)
        width, height = gray.size

        for row, cell in enumerate(column):
            x0, y0, x1, y1 = (v * scale for v in box_of(cell))
            bx0, by0, bx1, by1 = inset((x0, y0, x1, y1), *INSET_PX)
            bbox_frac = (
                clamp(bx0 / width),
                clamp(by0 / height),
                clamp(bx1 / width),
                clamp(by1 / height),
            )
            cell_id = f"{stem}-r{row:02d}"
            crop = word_crop_px(page, bbox_frac)
            if crop is not None:
                crop_path = out / "crops" / stem / f"{cell_id}.png"
                crop_path.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(np.clip(crop, 0, 255).astype(np.uint8)).save(crop_path)
            rows.append(
                {
                    "id": cell_id,
                    "page": stem,
                    "row": row,
                    "box": list(box_of(cell)),
                    # Unrounded: the baseline re-crops from it, and a rounded fraction can
                    # truncate to the next pixel and score a different crop than this audit one.
                    "bbox_frac": list(bbox_frac),
                    "text": cell.get("text") or "",
                    "scale": round(scale, 6),
                }
            )
        used.append(image_path)
        log.info("%s: %d dry-bulb cells, scale %.3f", stem, len(column), scale)

    if not rows:
        raise StageError(f"no dry-bulb cells on any page; skipped: {skipped}")
    write_jsonl(out / "crops.jsonl", rows)
    write_manifest(
        in_dir,
        out,
        "preprocess",
        [cells_path, *used],
        PARAMS,
        n_pages=len(used),
        n_cells=len(rows),
        duplicates_dropped=duplicates,
        malformed_rows=malformed,
        skipped=skipped,
    )
    log.info(
        "%d cells from %d pages; %d pages skipped, %d duplicate cells and %d malformed rows dropped",
        len(rows),
        len(used),
        len(skipped),
        duplicates,
        malformed,
    )
    return {"n_cells": len(rows), "skipped": skipped}


def main(argv: list[str] | None = None) -> int:
    args = stage_args(__doc__ or "", argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        with stage_output(args.out_dir, "preprocess") as out:
            run(args.in_dir, out)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
