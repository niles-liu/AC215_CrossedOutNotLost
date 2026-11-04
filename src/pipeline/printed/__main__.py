"""A printed check for train: G0's generator with Niles's seed, each word cut as the package cuts it.

Builds pages the size of G0-dev from g0.py (the frontier benchmark's generator, copied byte for byte
from commit 70bc407) with seed 20261104, renders each as the package renders a page and cuts every
word with `word_crop_px` from the generator's box. Writes <out>/crops.jsonl (rows {crop, label,
strike_type, style, strata, pixels_sha256, name}) beside <out>/crops/, and <out>/manifest.json.
For evaluation only.
"""

import argparse
import hashlib
import json
import logging
import sys
import tempfile
import types
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from collections.abc import Iterator
from typing import Any

import numpy as np
import pdf_strikethrough as st
import pymupdf
from PIL import Image

from ..common import (
    MANIFEST,
    StageError,
    git_commit,
    pixels_sha256,
    sha256_file,
    stage_output,
    write_jsonl,
)

log = logging.getLogger("pipeline.printed")

SEED = 20261104  # Niles's
# PREREG bars a future arm from training or tuning on G0's dev and test seeds and its held-back
# one, published only as the sha256 of its decimal string.
G0_SEEDS = (20261008, 20261009)
G0_HELDBACK_SHA256 = "031ad201d07a0c38a4d01b3563a2e19a0d198cd823da3162cd72ddef4a0d0e38"
GENERATOR = Path(__file__).with_name("g0.py")
GENERATOR_COMMIT = "70bc407751ea9e3933ea5c12176a0529677f5b80"
GENERATOR_SHA256 = "71e33bfab68689e9b99d6765b7f639ba23c44dea1c1f9ec6d14cec1d85955a9b"


def _not_here(*args: Any) -> Any:
    raise StageError("printed runs G0's build_split only, never its commands or G0's seeds")


def load_generator() -> types.ModuleType:
    """g0.py as committed at GENERATOR_COMMIT, refusing other bytes. The benchmark's bench.common
    is not here; the stand-in gives build_split what it uses. bench.common also turns PyMuPDF's
    quad corrections off when it is imported, which moves no box of G0's base-14 and Noto text
    under the pinned PyMuPDF, so the stand-in leaves that process-wide setting alone."""
    try:
        source = GENERATOR.read_bytes()
    except OSError:
        source = b""  # refused below, with how to restore it
    if hashlib.sha256(source).hexdigest() != GENERATOR_SHA256:
        raise StageError(
            f"{GENERATOR} is not G0's generator at {GENERATOR_COMMIT[:7]}; restore it with "
            f"`git show {GENERATOR_COMMIT[:7]}:benchmarks/frontier/bench/g0.py`"
        )
    common = types.ModuleType("bench.common")
    # No PDF is written under ROOT, so page records keep absolute paths and never call rel.
    common.ROOT = common.DATA = common.GT = Path("/nonexistent/frontier-benchmark")  # type: ignore[attr-defined]
    common.page_id = lambda set_, doc, page: f"{set_}.{doc}.p{page}"  # type: ignore[attr-defined]
    for name in ("read_jsonl", "rel", "seed", "sha256_file", "write_jsonl"):
        setattr(common, name, _not_here)
    bench = types.ModuleType("bench")
    bench.common = common  # type: ignore[attr-defined]
    g0 = types.ModuleType("g0")
    g0.__file__ = str(GENERATOR)
    saved = {name: sys.modules.get(name) for name in ("bench", "bench.common", "g0")}
    sys.modules.update({"bench": bench, "bench.common": common, "g0": g0})
    try:
        exec(compile(source, GENERATOR, "exec"), g0.__dict__)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module
    return g0


def refuse_g0_seeds(seed: int) -> None:
    if seed in G0_SEEDS or hashlib.sha256(str(seed).encode()).hexdigest() == G0_HELDBACK_SHA256:
        raise StageError(f"seed {seed} is one of G0's, which PREREG holds out from training")


def run(out: Path) -> dict[str, Any]:
    refuse_g0_seeds(SEED)
    # "dev" sizes the build as G0-dev (40% of each of G0-test's quotas); the seed is ours.
    return build(out, "printed", SEED, "dev", "G0-dev")


def _cut(g0: types.ModuleType, seed: int, split: str, td: Path) -> Iterator[tuple[dict, list]]:
    """G0's pages from `seed`, as many as `split`'s quotas take, each rendered as the package renders
    a page: per page, its record and its words, each with its crop's pixels (None when the word is
    masked or its box too small to cut)."""
    pages, _ = g0.build_split(split, seed, td)
    for page in pages:
        with pymupdf.open(page["pdf"]) as doc:
            gray = st.render_page_gray(doc[0])
        cuts = []
        for word in page["words"]:
            crop = None if word["masked"] else st.word_crop_px(gray, tuple(word["bbox"]))
            cuts.append((word, None if crop is None else crop.astype(np.uint8)))
        yield page, cuts


def pixel_hashes(seed: int, split: str, work: Path) -> set[str]:
    """The pixel hash of every crop a build from `seed` cuts, built again in a folder under `work`."""
    g0 = load_generator()
    with tempfile.TemporaryDirectory(dir=work) as td:
        return {
            pixels_sha256(px)
            for _, cuts in _cut(g0, seed, split, Path(td))
            for _, px in cuts
            if px is not None
        }


def digest(hashes: set[str]) -> str:
    return hashlib.sha256("\n".join(sorted(hashes)).encode()).hexdigest()


def build(
    out: Path, stage: str, seed: int, split: str, size: str, exclude: set[str] | None = None
) -> dict[str, Any]:
    """G0's pages from `seed`, as many as `split`'s quotas take, each word cut as the package cuts
    it into <out>/crops/, with crops.jsonl and the manifest, leaving out any crop whose pixel hash
    is in `exclude`. The caller has refused G0's seeds."""
    g0 = load_generator()
    commit = git_commit()  # before any file lands in an --out inside the checkout, marking it dirty
    (out / "crops").mkdir(parents=True)
    rows: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    dropped: Counter[str] = Counter()
    pdfs = {}
    with tempfile.TemporaryDirectory(dir=out) as td:  # not /tmp, which a container may not have
        for i, (page, cuts) in enumerate(_cut(g0, seed, split, Path(td))):
            pdfs[f"p{i:03d}"] = page["pdf_sha256"]
            for j, (word, pixels) in enumerate(cuts):
                if word["masked"]:
                    dropped["masked"] += 1
                    continue
                if pixels is None:
                    dropped["too-small"] += 1
                    continue
                pixels_hash = pixels_sha256(pixels)
                if exclude and pixels_hash in exclude:
                    dropped["in the printed check"] += 1
                    continue
                name = f"p{i:03d}-w{j:03d}"
                Image.fromarray(pixels).save(out / "crops" / f"{name}.png")
                label = "struck" if word["struck"] else "clean"
                rows.append(
                    {
                        "crop": f"crops/{name}.png",
                        "label": label,
                        # G0's strata: E1-E6 the strike type, S1-S7 its style, N* a live decoy
                        "strike_type": next((s for s in word["strata"] if s[0] == "E"), ""),
                        "style": next((s for s in word["strata"] if s[0] == "S"), ""),
                        "strata": word["strata"],
                        "pixels_sha256": pixels_hash,
                        "name": name,
                    }
                )
                counts.update([label, *(f"{label}/{s}" for s in word["strata"])])
    write_jsonl(out / "crops.jsonl", rows)

    manifest: dict[str, Any] = {
        "stage": stage,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": commit,
        "data_version": f"g0.py@{GENERATOR_COMMIT[:7]} seed:{seed} pymupdf:{pymupdf.__version__}",
        "source": "G0's generator (frontier-benchmark-b1, bench/g0.py) with Niles's seed",
        "generator": {"commit": GENERATOR_COMMIT, "sha256": GENERATOR_SHA256},
        "params": {"seed": seed, "size": size, "dpi": st.lines.RENDER_DPI},
        **({"excluded_pixels_sha256": digest(exclude)} if exclude is not None else {}),
        "package": st.__version__,
        "pages": pdfs,
        "counts": dict(sorted(counts.items())),
        "dropped": dict(sorted(dropped.items())),
        "outputs": {"crops.jsonl": sha256_file(out / "crops.jsonl")},
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    logging.getLogger(f"pipeline.{stage}").info(
        "%d pages, %d struck and %d clean words", len(pdfs), counts["struck"], counts["clean"]
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="output directory")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        with stage_output(args.out_dir, "printed") as out:
            run(out)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
