"""Label Studio tasks for Z0's audit (experiments/2026-10-18-z0-uos.md, next iteration 3; every
cell since 10/27, src/labeling/README.md).

Every cell Z0 flagged, plus a seeded random sample of the cells it didn't (or all of them),
shuffled together. A task holds only its two images' URLs and the cell's id, so neither the
labeller nor Label Studio's data table can tell a flag from a sampled cell; which is which goes to
a key file beside the tasks, with the seed. Label Studio keeps the tasks in import order, so the
seed is drawn fresh for each build and kept only in the key: a seed in the code would let anyone
replay the order and find the flags.
"""

import random
from typing import Any

from PIL import Image, ImageDraw

# Label Studio serves the files under LOCAL_FILES_DOCUMENT_ROOT at this path; docker-compose.yml
# mounts the pipeline's data folder there.
LOCAL_FILES = "/data/local-files/?d="
N_RANDOM = 100
# The context image is drawn this wide, veiled toward white outside the cell, and the cell is
# outlined in magenta so the box isn't read as ink.
CONTEXT_WIDTH_PX = 600
VEIL = 0.45
OUTLINE = (230, 0, 230)


def z0_sample(scores: list[dict[str, Any]], n_random: int, seed: int) -> list[tuple[str, str]]:
    """(cell id, "flag" or "random") for every struck verdict and n_random of the other cells,
    shuffled with the seed. Random cells come from the unflagged ones only, so the flags give
    precision and the sample the share of strikes Z0 missed."""
    flags = sorted(s["id"] for s in scores if s["verdict"] == "struck")
    rest = sorted(s["id"] for s in scores if s["verdict"] != "struck")
    if n_random > len(rest):
        raise ValueError(f"asked for {n_random} random cells, but only {len(rest)} are unflagged")
    rng = random.Random(seed)
    pairs = [(c, "flag") for c in flags] + [(c, "random") for c in rng.sample(rest, n_random)]
    rng.shuffle(pairs)
    return pairs


def z0_tasks(
    pairs: list[tuple[str, str]], crops: dict[str, dict[str, Any]], root: str
) -> list[dict[str, Any]]:
    """One task per cell: the URLs of the crop the CNN scored and of its context image, under
    root (a local-files path or a gs:// prefix), and the cell's id."""
    tasks = []
    for c, _ in pairs:
        page = crops[c]["page"]
        image, context = f"{root}/crops/{page}/{c}.png", f"{root}/context/{page}/{c}.jpg"
        tasks.append({"data": {"image": image, "context": context, "cell": c}})
    return tasks


def context_box(
    box: list[float], above: list[float] | None, below: list[float] | None
) -> tuple[float, float, float, float]:
    """The cell's box, in the scan's pixels, widened by its own width on each side and reaching
    over the rows above and below it, or by its own height where a row has no box."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    top = above[1] if above and above[1] < y0 else y0 - h
    bottom = below[3] if below and below[3] > y1 else y1 + h
    return (x0 - w, top, x1 + w, bottom)


def context_image(
    scan: Image.Image, box: list[float], around: tuple[float, float, float, float], scale: float
) -> Image.Image:
    """The scan around a cell (box and around in the scan's pixels, the scan decoded at scale),
    veiled outside the cell, drawn CONTEXT_WIDTH_PX wide, and the cell outlined."""
    left, top = max(0, round(around[0] * scale)), max(0, round(around[1] * scale))
    right = min(scan.width, round(around[2] * scale))
    bottom = min(scan.height, round(around[3] * scale))
    region = scan.crop((left, top, right, bottom)).convert("RGB")
    cell = (
        max(0, round(box[0] * scale) - left),
        max(0, round(box[1] * scale) - top),
        min(region.width, round(box[2] * scale) - left),
        min(region.height, round(box[3] * scale) - top),
    )
    out = Image.blend(region, Image.new("RGB", region.size, "white"), VEIL)
    out.paste(region.crop(cell), cell[:2])
    k = CONTEXT_WIDTH_PX / out.width
    out = out.resize((CONTEXT_WIDTH_PX, max(1, round(out.height * k))), Image.Resampling.LANCZOS)
    x0, y0, x1, y1 = (v * k for v in cell)
    ImageDraw.Draw(out).rectangle((x0 - 3, y0 - 3, x1 + 2, y1 + 2), outline=OUTLINE, width=2)
    return out
