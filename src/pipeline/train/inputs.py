"""train's inputs, each refused unless it is what its stage wrote and what the fine-tune's decision
record (experiments/2026-11-04-fine-tune-decisions.md) fixes: hwg split by split.json (seed 8), the
held-out writers drawn once (seed 20261105), the printed check from seed 20261104, and printtrain
from 20261106 less the check's crops."""

import json
import re
from pathlib import Path
from typing import Any

from pdf_strikethrough import cnn

from ..common import StageError, require_upstream, sha256_file

SHIPPED = Path(cnn.__file__).parent
SHIPPED_SHA256 = "fac2c51baaa75ee782196bdfe7452638cb48c7deddb21163b1ac6a0a72ae4457"
SHIPPED_THRESHOLDS = (0.15, 0.85)  # 0.14.0's meta's (p_lo, p_hi): the shipped model as it ships
HWG_KEYS = ("writer", "source", "name")
HERE = Path(__file__).resolve().parent
SPLIT = HERE.parent / "hwg" / "split.json"
SPLIT_SHA256 = "2a008ef37090301c7a1492999ee1a41e600c0f0500a4031882b8fca0aa176346"  # also G3's
HELDOUT = HERE / "heldout.json"
HELDOUT_SHA256 = "6070b7dfb6f4fe1af01fb51245750dc3e4a1f28afa18aa852bdf59f3d13b1029"
PRINTED_SEED = 20261104  # the check's, Niles's, never one of G0's
PRINTTRAIN_SEED = 20261106  # the print train learns from, Niles's


def shipped_thresholds() -> tuple[float, float]:
    """The shipped model's (p_lo, p_hi) as its meta has them, refused unless they are 0.14.0's:
    the new model's thresholds are matched to them and it is judged against them."""
    meta = json.loads((SHIPPED / "strike_verdict_cnn.meta.json").read_text(encoding="utf-8"))
    got = (meta.get("p_lo"), meta.get("p_hi"))
    if got != SHIPPED_THRESHOLDS:
        raise StageError(
            f"the shipped model's meta has p_lo, p_hi {got}, not 0.14.0's {SHIPPED_THRESHOLDS}; "
            "reinstall the package"
        )
    return SHIPPED_THRESHOLDS


def section(manifest: dict[str, Any], key: str) -> dict[str, Any]:
    """manifest[key] if it is an object; else nothing, which the checks that read it refuse."""
    value = manifest.get(key)
    return value if isinstance(value, dict) else {}


def checked(stage_dir: Path, name: str, manifest: dict[str, Any]) -> Path:
    """stage_dir/name, refused unless it is the file the stage's manifest records: with each row's
    pixel hash, that pins every crop and label to what the stage wrote."""
    path = stage_dir / name
    if not path.is_file():
        raise StageError(f"no {path}; run the stage that writes it")
    if sha256_file(path) != section(manifest, "outputs").get(name):
        raise StageError(
            f"{path} is not the one its manifest records; rerun the stage that wrote it"
        )
    return path


def hwg(
    in_dir: Path, parts: tuple[str, ...] = ("train", "val")
) -> tuple[dict[str, Any], dict[str, Path]]:
    """hwg's manifest and its parts' crops.jsonl, split by the committed split.json."""
    if sha256_file(SPLIT) != SPLIT_SHA256:
        raise StageError(f"{SPLIT} is not the split drawn with seed 8, which never changes")
    manifest = require_upstream(in_dir, "hwg")
    if section(manifest, "params").get("split_sha256") != SPLIT_SHA256:
        raise StageError(f"{in_dir} was not split by {SPLIT}; rebuild hwg")
    return manifest, {p: checked(in_dir, f"{p}/crops.jsonl", manifest) for p in parts}


def g0_build(stage_dir: Path, stage: str, seed: int) -> tuple[dict[str, Any], Path]:
    """A printed or printtrain build's manifest and crops.jsonl, built from `seed`."""
    manifest = require_upstream(stage_dir, stage)
    if section(manifest, "params").get("seed") != seed:
        raise StageError(f"{stage_dir} was not built from seed {seed}; rebuild {stage}")
    return manifest, checked(stage_dir, "crops.jsonl", manifest)


def left_out(printtrain: dict[str, Any]) -> str:
    """The digest of the check's crops printtrain's manifest says it left out, refused unless it
    records one."""
    digest = printtrain.get("excluded_pixels_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise StageError("printtrain's manifest records no printed check left out; rebuild it")
    return digest


def heldout() -> dict[str, Any]:
    """The held-out draw's writers: `calibration`, and the `folds` the rest fall into."""
    if sha256_file(HELDOUT) != HELDOUT_SHA256:
        raise StageError(f"{HELDOUT} is not the draw made with seed 20261105, which never changes")
    held = json.loads(HELDOUT.read_text(encoding="utf-8"))
    if held.get("split_sha256") != SPLIT_SHA256:
        raise StageError(f"{HELDOUT} was not drawn from {SPLIT}")
    writers: dict[str, Any] = held["writers"]
    return writers


def check_writers(rows: dict[str, list[dict[str, Any]]], split: dict[str, Any]) -> None:
    """Every crop's writer is in split.json, in the part its folder names: G3's test writers never
    reach training or the comparison."""
    part_of = {w: p for p, ws in split["writers"].items() for w in ws}
    for part, part_rows in rows.items():
        for row in part_rows:
            got = part_of.get(row["writer"])
            if got != part:
                kind = (
                    "a G3 test writer" if got == "test" else f"in split.json's {got or 'no'} part"
                )
                raise StageError(
                    f"hwg's {part}/ holds {row['name']} by {row['writer']}, {kind}; rebuild hwg "
                    "from the committed split.json"
                )


def fold_of(held: dict[str, Any], rows: list[dict[str, Any]]) -> list[int]:
    """Each training row's fold, or -1 for a calibration writer's; refuses a writer the draw left
    out, which only another split.json could hold."""
    fold = {w: i for i, ws in enumerate(held["folds"]) for w in ws}
    fold |= {w: -1 for w in held["calibration"]}
    if missing := sorted({r["writer"] for r in rows} - fold.keys()):
        raise StageError(f"hwg's train/ holds writers the held-out draw never saw: {missing}")
    return [fold[r["writer"]] for r in rows]


def page_folds(rows: list[dict[str, Any]], folds: int) -> list[int]:
    """printtrain's folds: page p in (p // 3) % folds, since G0 sets page p in font p % 3, so each
    fold holds every font; a crop repeated across pages stays in its first page's fold."""
    if bad := next((r["name"] for r in rows if not re.fullmatch(r"p\d+-w\d+", r["name"])), None):
        raise StageError(f"printtrain's crop {bad!r} names no page; rebuild printtrain")
    page = [int(r["name"][1:].split("-", 1)[0]) for r in rows]
    first: dict[str, int] = {}
    for r, p in zip(rows, page):
        first[r["pixels_sha256"]] = min(p, first.get(r["pixels_sha256"], p))
    return [(first[r["pixels_sha256"]] // 3) % folds for r in rows]
