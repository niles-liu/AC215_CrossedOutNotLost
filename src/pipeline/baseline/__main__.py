"""Z0: score every dry-bulb cell with the strike CNN exactly as pdf-strikethrough-detect ships it.

Reads  <in>/crops.jsonl and <in>/pages/<stem>.png (the preprocess stage's output).
Writes <out>/scores.jsonl ({id, page, p, verdict}) and <out>/manifest.json.
"""

import logging
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from ..common import (
    SAFE_NAME,
    StageError,
    read_jsonl,
    require_upstream,
    sha256_file,
    stage_args,
    stage_output,
    write_jsonl,
    write_manifest,
)

log = logging.getLogger("pipeline.baseline")

ONNX_SHA256_PREFIX = "fac2c51b"


def pin_threads() -> None:
    """Run every onnxruntime session on one thread, so scores and timings don't depend on the
    machine's core count."""
    import onnxruntime as ort

    init = ort.InferenceSession.__init__
    if getattr(init, "pinned", False):
        return

    def pinned(self, model, sess_options=None, *args, **kwargs):
        opts = sess_options or ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        init(self, model, opts, *args, **kwargs)

    pinned.pinned = True  # type: ignore[attr-defined]
    ort.InferenceSession.__init__ = pinned  # type: ignore[method-assign]


def fingerprint() -> dict[str, Any]:
    """The model as shipped; refuses any other, so a Z0 score always means the released CNN."""
    import pdf_strikethrough as st
    from pdf_strikethrough import cnn

    if os.environ.get("PDF_STRIKETHROUGH_MODEL_DIR"):
        raise StageError("PDF_STRIKETHROUGH_MODEL_DIR is set; Z0 must use the shipped model")
    onnx = sha256_file(Path(cnn.__file__).with_name("strike_verdict_cnn.onnx"))
    if not onnx.startswith(ONNX_SHA256_PREFIX):
        raise StageError(f"strike_verdict_cnn.onnx is {onnx[:12]}…, not {ONNX_SHA256_PREFIX}…")
    return {"package": st.__version__, "model_sha256": onnx, "model_meta": st.get_model_meta()}


def run(in_dir: Path, out: Path) -> int:
    from pdf_strikethrough import score_word, verdict_of

    require_upstream(in_dir, "preprocess")
    model = fingerprint()
    crops_path = in_dir / "crops.jsonl"
    by_page: dict[str, list[dict]] = defaultdict(list)
    for crop in read_jsonl(crops_path):
        if not SAFE_NAME.fullmatch(str(crop.get("page"))):
            raise StageError(f"{crops_path}: unsafe page name {crop.get('page')!r}")
        by_page[crop["page"]].append(crop)

    scores, pages = [], []
    for stem, crops in sorted(by_page.items()):
        page_path = in_dir / "pages" / f"{stem}.png"
        with Image.open(page_path) as img:
            gray = np.asarray(img.convert("L"))
        pages.append(page_path)
        for crop in crops:
            try:
                p = score_word(gray, tuple(crop["bbox_frac"]))
            except ValueError as e:
                log.warning("%s: not scored (%s)", crop["id"], e)
                p = None
            verdict = "unscorable" if p is None else verdict_of(float(p))
            scores.append(
                {
                    "id": crop["id"],
                    "page": stem,
                    "p": None if p is None else round(float(p), 6),
                    "verdict": verdict,
                }
            )

    write_jsonl(out / "scores.jsonl", scores)
    meta = model["model_meta"]
    write_manifest(
        in_dir,
        out,
        "baseline",
        [crops_path, *pages],
        {"model": "shipped, untuned", "p_lo": meta["p_lo"], "p_hi": meta["p_hi"]},
        n_cells=len(scores),
        **model,
    )
    log.info("scored %d cells on %d pages", len(scores), len(pages))
    return len(scores)


def main(argv: list[str] | None = None) -> int:
    args = stage_args(__doc__ or "", argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    pin_threads()
    try:
        with stage_output(args.out_dir, "baseline") as out:
            run(args.in_dir, out)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
