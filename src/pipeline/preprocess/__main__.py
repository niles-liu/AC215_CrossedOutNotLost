"""Cut the dry-bulb column's cells out of each logbook page, at the scale the strike CNN expects.

Reads  <in>/uos/pages/<stem>.jpg and <in>/uos/cells.jsonl ({page, box, text} per annotated cell).
Writes <out>/pages/<stem>.png (grey, rescaled), <out>/crops/<stem>/<id>.png (what the CNN sees,
for audit), <out>/crops.jsonl and <out>/manifest.json.
"""

import logging
import sys
from collections import defaultdict

import numpy as np
from PIL import Image

from ..common import read_jsonl, stage_args, write_jsonl, write_manifest
from .cells import DRY_BULB, box_of, column_cells, find_header, inset, is_column_number, scale_for

log = logging.getLogger("pipeline.preprocess")

# The CNN's crop margins (5 px across, 7 px down) are set for 200 dpi words, so each page is
# rescaled until its median dry-bulb cell is about one 200 dpi line tall.
TARGET_CELL_PX = 40
# Cell boxes sit on the printed ruling; shrinking them by a little more than the CNN's margin
# keeps the ruling out of the crop.
INSET_PX = (6, 8)
MIN_HEADER_COVER = 0.5
MIN_CELL_SHARE = 0.3
MAX_GAP = 3.0
PARAMS = {
    "target_cell_px": TARGET_CELL_PX,
    "inset_px": list(INSET_PX),
    "min_header_cover": MIN_HEADER_COVER,
    "min_cell_share": MIN_CELL_SHARE,
    "max_gap": MAX_GAP,
    "header_pattern": DRY_BULB.pattern,
}

Image.MAX_IMAGE_PIXELS = 400_000_000


def main(argv: list[str] | None = None) -> int:
    args = stage_args(__doc__ or "", argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    from pdf_strikethrough import word_crop_px

    pages_dir = args.in_dir / "uos" / "pages"
    cells_path = args.in_dir / "uos" / "cells.jsonl"
    by_page: dict[str, list[dict]] = defaultdict(list)
    for cell in read_jsonl(cells_path):
        by_page[cell["page"]].append(cell)

    rows, used, skipped = [], [], {}
    for stem in sorted(by_page):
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
        if column and is_column_number(column[0], by_page[stem]):
            column = column[1:]
        if not column:
            skipped[stem] = "no dry-bulb header" if header is None else "no cells under the header"
            continue

        scale = scale_for(column, TARGET_CELL_PX)
        with Image.open(image_path) as img:
            size = (round(img.width * scale), round(img.height * scale))
            img.draft("L", size)
            gray = img.convert("L").resize(size, Image.Resampling.LANCZOS)
        args.out_dir.joinpath("pages").mkdir(parents=True, exist_ok=True)
        gray.save(args.out_dir / "pages" / f"{stem}.png")
        page = np.asarray(gray)
        width, height = size

        for row, cell in enumerate(column):
            x0, y0, x1, y1 = (v * scale for v in box_of(cell))
            bx0, by0, bx1, by1 = inset((x0, y0, x1, y1), *INSET_PX)
            bbox_frac = (bx0 / width, by0 / height, bx1 / width, by1 / height)
            cell_id = f"{stem}-r{row:02d}"
            crop = word_crop_px(page, bbox_frac)
            if crop is not None:
                crop_path = args.out_dir / "crops" / stem / f"{cell_id}.png"
                crop_path.parent.mkdir(parents=True, exist_ok=True)
                Image.fromarray(np.clip(crop, 0, 255).astype(np.uint8)).save(crop_path)
            rows.append(
                {
                    "id": cell_id,
                    "page": stem,
                    "row": row,
                    "box": list(box_of(cell)),
                    "bbox_frac": [round(v, 6) for v in bbox_frac],
                    "text": cell.get("text") or "",
                    "scale": round(scale, 6),
                }
            )
        used.append(image_path)
        log.info("%s: %d dry-bulb cells, scale %.3f", stem, len(column), scale)

    if not rows:
        log.error("no dry-bulb cells on any page; skipped: %s", skipped)
        return 1
    write_jsonl(args.out_dir / "crops.jsonl", rows)
    write_manifest(
        args.in_dir,
        args.out_dir,
        "preprocess",
        [cells_path, *used],
        PARAMS,
        n_pages=len(used),
        n_cells=len(rows),
        skipped=skipped,
    )
    log.info("%d cells from %d pages; %d pages skipped", len(rows), len(used), len(skipped))
    return 0


if __name__ == "__main__":
    sys.exit(main())
