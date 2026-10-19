import re
from statistics import median
from typing import Any

# "DAY BULB" is a transcription slip on one USS Bear page; "WET BULB" must not match.
DRY_BULB = re.compile(r"\bd[a-z]y\s*bulb", re.IGNORECASE)

Box = tuple[float, float, float, float]


def box_of(cell: dict[str, Any]) -> Box:
    x0, y0, x1, y1 = cell["box"][:4]
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def find_header(cells: list[dict[str, Any]]) -> Box | None:
    """The dry-bulb column's header cell; the narrowest match, since a header merged with its
    neighbours also matches."""
    matches = [box_of(c) for c in cells if DRY_BULB.search(c.get("text") or "")]
    return min(matches, key=lambda b: b[2] - b[0]) if matches else None


def column_cells(
    cells: list[dict[str, Any]],
    header: Box,
    min_header_cover: float = 0.5,
    min_cell_share: float = 0.3,
    max_gap: float = 3.0,
) -> list[dict[str, Any]]:
    """The cells under the header, top to bottom, up to the first gap of more than max_gap
    median cell heights (a second table lower on the page is not this column).

    A value cell must cover at least min_header_cover of the header's width, and the header at
    least min_cell_share of the cell's: the printed header is often split ("AIR," beside
    "DRY BULB") under one value column, while a cell spanning the table covers it too."""
    hx0, _, hx1, hy1 = header
    below = []
    for cell in cells:
        if DRY_BULB.search(cell.get("text") or ""):
            continue
        x0, y0, x1, y1 = box_of(cell)
        if x1 <= x0 or y1 <= y0 or (y0 + y1) / 2 <= hy1:
            continue
        overlap = min(x1, hx1) - max(x0, hx0)
        if overlap >= min_header_cover * (hx1 - hx0) and overlap >= min_cell_share * (x1 - x0):
            below.append(cell)
    below.sort(key=lambda c: box_of(c)[1])
    if not below:
        return []
    limit = max_gap * median(box_of(c)[3] - box_of(c)[1] for c in below)
    column = [below[0]]
    for cell in below[1:]:
        if box_of(cell)[1] - box_of(column[-1])[3] > limit:
            break
        column.append(cell)
    return column


def iou(a: Box, b: Box) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - ix * iy
    return ix * iy / union if union > 0 else 0.0


def drop_duplicates(cells: list[dict[str, Any]], max_iou: float = 0.5) -> list[dict[str, Any]]:
    """The cells with each double annotation of one reading kept once: a later cell overlapping
    a kept one by more than max_iou is the same reading (the dataset has a few)."""
    kept: list[dict[str, Any]] = []
    for cell in cells:
        if all(iou(box_of(cell), box_of(k)) <= max_iou for k in kept):
            kept.append(cell)
    return kept


def is_column_number(cell: dict[str, Any], cells: list[dict[str, Any]]) -> bool:
    """A printed column number (the forms number their columns under the headers): an integer n
    whose nearest neighbours in its row read n - 1 on the left and n + 1 on the right. A reading
    row can't match, since the right-hand neighbour is the wet bulb, which never reads above the
    dry bulb."""
    text = (cell.get("text") or "").strip()
    if not text.isdigit():
        return False
    x0, y0, x1, y1 = box_of(cell)
    cx = (x0 + x1) / 2
    left: tuple[float, str] | None = None
    right: tuple[float, str] | None = None
    # Neighbouring boxes overlap by a few dozen pixels, so neighbours are found by their centres.
    for other in cells:
        if other is cell:
            continue
        ox0, oy0, ox1, oy1 = box_of(other)
        if min(y1, oy1) - max(y0, oy0) < 0.5 * min(y1 - y0, oy1 - oy0):
            continue
        ocx = (ox0 + ox1) / 2
        other_text = (other.get("text") or "").strip()
        if ocx < cx and (left is None or ocx > left[0]):
            left = (ocx, other_text)
        if ocx > cx and (right is None or ocx < right[0]):
            right = (ocx, other_text)
    n = int(text)
    return (
        left is not None and right is not None and (left[1], right[1]) == (str(n - 1), str(n + 1))
    )


def scale_for(cells: list[dict[str, Any]], target_px: float) -> float:
    """The page scale that brings the median cell height to target_px."""
    heights = [box_of(c)[3] - box_of(c)[1] for c in cells]
    return target_px / median(heights)


def inset(box: Box, dx: float, dy: float) -> Box:
    """Shrink a box by dx and dy on each side, never past its centre."""
    x0, y0, x1, y1 = box
    dx = min(dx, (x1 - x0) / 2 - 1)
    dy = min(dy, (y1 - y0) / 2 - 1)
    return (x0 + max(dx, 0), y0 + max(dy, 0), x1 - max(dx, 0), y1 - max(dy, 0))
