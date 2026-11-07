"""HWG's handwritten strike-out crops as StrikeNet training data, split by writer.

Writes <out>/train/ and <out>/val/, each in the package's training layout (crops.jsonl rows
{crop, label, ...} beside crops/), <out>/rows.jsonl (every gt.csv row with its writer and part,
and why it was dropped if it was) and <out>/manifest.json. G3's test writers are listed in
rows.jsonl but get no crops. The split is split.json's, drawn once by `pipeline.hwg.draw`.
"""

import argparse
import hashlib
import http.client
import io
import json
import logging
import shutil
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import numpy as np
from PIL import Image
from pdf_strikethrough.lines import to_gray_u8

from ..common import MANIFEST, StageError, git_commit, sha256_file, stage_output, write_jsonl
from . import data

log = logging.getLogger("pipeline.hwg")

# HWG's crops are tight (ink ~95% of their height); the package's crops of generated text at
# 200 dpi have ink at 0.43-0.53 of theirs. White of 0.45 x the height above and below lands at ~0.5.
PAD_FRAC = 0.45
# Paper this light becomes white. Synthetic's struck crops have pure-white paper and their clean
# twins mostly don't: a label cue a model could learn instead of the strike.
SNAP = 245
# Seconds the download may wait to connect, or for its next bytes, before it fails rather than hangs
TIMEOUT = 60


def prepare(image_bytes: bytes) -> np.ndarray:
    """Grey as the package greys a page (alpha over white, colour by luminance), paper snapped to
    white, then padded with white above and below."""
    with Image.open(io.BytesIO(image_bytes)) as f:
        im = f if f.mode in ("L", "LA", "RGB", "RGBA") else f.convert("RGBA")
        grey = to_gray_u8(np.array(im))
    grey = np.where(grey >= SNAP, 255, grey).astype(np.uint8)
    pad = round(PAD_FRAC * grey.shape[0])
    out = np.full((grey.shape[0] + 2 * pad, grey.shape[1]), 255, dtype=np.uint8)
    out[pad : pad + grey.shape[0]] = grey
    return out


def download(path: Path) -> None:
    """The zip from Zenodo. A refused, broken or stalled download is a refusal with its reason; a
    short one fails the md5 check."""
    log.info("downloading %s", data.ZENODO_URL)
    try:
        with urlopen(data.ZENODO_URL, timeout=TIMEOUT) as response, open(path, "wb") as f:
            shutil.copyfileobj(response, f, 1 << 20)
    # URLError, HTTPError and a timeout are OSErrors; a chunked body cut short is an HTTPException
    except (OSError, http.client.HTTPException) as e:
        raise StageError(
            f"downloading the zip from Zenodo failed ({e!r}); rerun the step"
        ) from None


def pixels_sha256(pixels: np.ndarray) -> str:
    """The crop as the model sees it. Its PNG's bytes vary with the zlib build, its pixels don't;
    crops.jsonl carries this, so the manifest's hash of crops.jsonl pins every crop."""
    h = hashlib.sha256(f"{pixels.shape[0]}x{pixels.shape[1]}:".encode())
    h.update(np.ascontiguousarray(pixels, dtype=np.uint8).tobytes())
    return h.hexdigest()


def run(out: Path, zip_path: Path, split_path: Path | None = None) -> dict[str, Any]:
    split_path = split_path or data.SPLIT
    if not split_path.exists():
        raise StageError(
            f"no {split_path}: set the seed in split_rule.toml, commit it, then run the draw "
            "(python -m pipeline.hwg.draw) and commit split.json"
        )
    split = json.loads(split_path.read_text(encoding="utf-8"))
    part_of = {w: p for p, ws in split["writers"].items() for w in ws}
    data.check_md5(zip_path)

    with zipfile.ZipFile(zip_path) as zf:
        members = set(zf.namelist())
        rows = data.read_rows(zf)
        recs: list[dict[str, Any]] = []
        by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            rec: dict[str, Any] = {
                "subset": r.subset,
                "name": r.name,
                "label": r.label,
                "strike_type": r.strike_type,
                "source": r.source,
                "writer": r.writer,
                "part": None,
                "sha256": None,
                "dropped": None,
            }
            recs.append(rec)
            if r.member not in members:
                rec["dropped"] = "no-image"
                continue
            if r.writer not in part_of:
                raise StageError(f"writer {r.writer} ({r.subset}/{r.name}) is not in {split_path}")
            rec["part"] = part_of[r.writer]
            rec["sha256"] = hashlib.sha256(zf.read(r.member)).hexdigest()
            by_hash[rec["sha256"]].append(rec)
            # Circled is not a strike through the word; G3 still scores the test writers' by type.
            if r.strike_type == "circled" and rec["part"] != "test":
                rec["dropped"] = "circled"

        for digest, same in by_hash.items():
            if len({x["label"] for x in same}) > 1:
                for x in same:
                    x["dropped"] = "label-conflict"
                continue
            if len({x["part"] for x in same}) > 1:
                raise StageError(f"image {digest[:12]} is in two parts; the split would leak")
            kept = [x for x in same if x["dropped"] is None]
            for x in kept[1:]:
                x["dropped"] = "duplicate"
                x["duplicate_of"] = f"{kept[0]['subset']}/{kept[0]['name']}"

        crop_rows: dict[str, list[dict[str, Any]]] = {"train": [], "val": []}
        for part in crop_rows:
            (out / part / "crops").mkdir(parents=True)
        counts: Counter[str] = Counter()
        for r, rec in zip(rows, recs):
            if rec["dropped"] or rec["part"] not in crop_rows:
                continue
            crop = f"crops/{rec['sha256'][:16]}.png"
            pixels = prepare(zf.read(r.member))
            Image.fromarray(pixels).save(out / rec["part"] / crop)
            crop_rows[rec["part"]].append(
                {
                    "crop": crop,
                    "label": r.label,
                    "source": r.source,
                    "writer": r.writer,
                    "strike_type": r.strike_type,
                    "sha256": rec["sha256"],
                    "pixels_sha256": pixels_sha256(pixels),
                    "name": f"{r.subset}/{r.name}",
                }
            )
            counts[f"{rec['part']}/{r.source}/{r.label}"] += 1

    outputs = [out / "rows.jsonl"]
    write_jsonl(outputs[0], recs)
    for part, part_rows in crop_rows.items():
        outputs.append(out / part / "crops.jsonl")
        write_jsonl(outputs[-1], part_rows)

    manifest: dict[str, Any] = {
        "stage": "hwg",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "data_version": f"zenodo:{data.ZENODO_DOI} md5:{data.EXPECTED_MD5}",
        "source": "HWG Dataset (Zenodo 21560739), CC-BY 4.0: synthetic, written, collected",
        "params": {
            "pad_frac": PAD_FRAC,
            "snap": SNAP,
            "seed": split["rule"]["seed"],
            "split_sha256": sha256_file(split_path),
        },
        "counts": dict(sorted(counts.items())),
        "dropped": dict(sorted(Counter(x["dropped"] for x in recs if x["dropped"]).items())),
        "outputs": {p.relative_to(out).as_posix(): sha256_file(p) for p in outputs},
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log.info("%s", ", ".join(f"{k} {v}" for k, v in manifest["counts"].items()))
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="output directory")
    parser.add_argument("--zip", dest="zip_path", type=Path, default=None, help="local zip path")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")

    try:
        with stage_output(args.out_dir, "hwg") as out:
            if args.zip_path is not None:
                run(out, args.zip_path)
            else:
                with tempfile.TemporaryDirectory() as td:
                    zip_path = Path(td) / "hwg.zip"
                    download(zip_path)
                    run(out, zip_path)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
