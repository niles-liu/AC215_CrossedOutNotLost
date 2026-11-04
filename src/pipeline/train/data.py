"""Crops in the package's training layout (crops.jsonl rows {crop, label, ...} beside crops/), read
back, checked against each row's pixel hash and kept as std_crop makes them, one byte a pixel."""

import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from pdf_strikethrough.cnn import CROP_H, CROP_W, std_crop

from ..common import StageError, pixels_sha256, read_jsonl

LABELS = {"struck": 1.0, "clean": 0.0}
CROP = re.compile(r"crops/[A-Za-z0-9][A-Za-z0-9._-]*\.png")


def read_rows(path: Path, keys: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    if not path.is_file():
        raise StageError(f"no {path}; run the stage that writes it")
    rows = read_jsonl(path)
    if not rows:
        raise StageError(f"{path} has no crops")
    for n, row in enumerate(rows, start=1):
        missing = [k for k in ("crop", "label", "pixels_sha256", *keys) if k not in row]
        if missing:
            raise StageError(f"{path}:{n}: no {', '.join(missing)}")
        if row["label"] not in LABELS:
            raise StageError(f"{path}:{n}: label {row['label']!r} is neither struck nor clean")
        if not CROP.fullmatch(str(row["crop"])):
            raise StageError(f"{path}:{n}: crop {row['crop']!r} is not a file in crops/")
    return rows


def pack(std: np.ndarray) -> np.ndarray:
    """std_crop's values are 1 - k/255 for whole k, so a byte holds each exactly."""
    return np.rint((1.0 - std) * 255.0).astype(np.uint8)


def unpack(packed: np.ndarray) -> np.ndarray:
    return 1.0 - packed.astype(np.float32) / 255.0


def load(stage_dir: Path, rows: list[dict[str, Any]]) -> np.ndarray:
    """Each row's crop, std_crop'd and packed: (N, CROP_H, CROP_W) uint8. Refuses a crop whose
    pixels are not the ones its row hashes."""
    out = np.empty((len(rows), CROP_H, CROP_W), np.uint8)
    for i, row in enumerate(rows):
        path = stage_dir / row["crop"]
        try:
            with Image.open(path) as im:
                pixels = np.asarray(im)
        except OSError as e:
            raise StageError(f"{path}: {e}; rerun the stage that wrote it") from None
        if pixels_sha256(pixels) != row["pixels_sha256"]:
            raise StageError(
                f"{path} is not the crop its row hashes; rerun the stage that wrote it"
            )
        out[i] = pack(std_crop(pixels))
    return out


def labels(rows: list[dict[str, Any]]) -> np.ndarray:
    return np.array([LABELS[r["label"]] for r in rows], dtype=np.float32)
