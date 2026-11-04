"""StrikeNet fine-tuned from the shipped weights on hwg's training writers, and both models scored.

Reads  <in>/train/ and <in>/val/ (the hwg stage's output) and <printed>/ (the printed stage's).
Writes <out>/strike_verdict_cnn.onnx and its .meta.json, which the package loads from
PDF_STRIKETHROUGH_MODEL_DIR; <out>/metrics.json, both models on hwg's validation writers and on
printed, with the rule for beating the shipped model; and <out>/manifest.json. With --epochs 0
nothing is trained and the shipped model is scored alone. The run is logged to W&B, offline
without a key, into <out>/wandb/ for `wandb sync`.
"""

import argparse
import contextlib
import importlib.util
import json
import logging
import math
import platform
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pdf_strikethrough as st
from pdf_strikethrough import cnn

from ..common import MANIFEST, StageError, git_commit, require_upstream, sha256_file, stage_output
from ..tracking import init_run
from . import data, metrics

log = logging.getLogger("pipeline.train")

SPLIT = Path(__file__).resolve().parents[1] / "hwg" / "split.json"
SPLIT_SHA256 = "2a008ef37090301c7a1492999ee1a41e600c0f0500a4031882b8fca0aa176346"  # also G3's
SHIPPED = Path(cnn.__file__).parent
SHIPPED_SHA256 = "fac2c51baaa75ee782196bdfe7452638cb48c7deddb21163b1ac6a0a72ae4457"
PRINTED_SEED = 20261104  # the one seed printed builds from (Niles's), never one of G0's
CHUNK = 4096  # crops scored at a time


def _at_least(minimum: int, below: int | None = None) -> Callable[[str], int]:
    def parse(text: str) -> int:
        if int(text) < minimum or (below is not None and int(text) >= below):
            span = f"{minimum} or more" if below is None else f"{minimum} to {below - 1}"
            raise argparse.ArgumentTypeError(f"must be {span}")
        return int(text)

    return parse


def _above_zero(text: str) -> float:
    if not 0 < float(text) < math.inf:
        raise argparse.ArgumentTypeError("must be above 0, and finite")
    return float(text)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--in", dest="in_dir", type=Path, required=True, help="hwg's output")
    parser.add_argument("--printed", type=Path, required=True, help="printed's output")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="this stage's")
    parser.add_argument("--epochs", type=_at_least(0), default=3, help="0: the shipped model alone")
    parser.add_argument("--lr", type=_above_zero, default=1e-4, help="Adam's learning rate")
    parser.add_argument("--batch", type=_at_least(1), default=64)
    seed = _at_least(0, below=2**32)  # numpy refuses a negative seed, torch one from 2**64
    parser.add_argument("--seed", type=seed, default=0, help="seeds the order and --limit")
    parser.add_argument("--limit", type=_at_least(1), help="at most this many crops of each input")
    return parser.parse_args(argv)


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


def score(model_dir: Path, x: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    """Each packed crop's p as the package's loader scores it from model_dir, and the model's
    meta."""
    cnn.set_model_dir(str(model_dir))
    try:
        meta = cnn.get_model_meta()
        p = [cnn.score_crops(data.unpack(x[i : i + CHUNK])) for i in range(0, len(x), CHUNK)]
    finally:
        cnn.set_model_dir(None)
    return np.concatenate(p), meta


def run(args: argparse.Namespace, out: Path) -> dict[str, Any]:
    needs = ("wandb", "torch", "onnx") if args.epochs else ("wandb",)
    # No origin is a namespace package: a folder called wandb/ in the working directory, say.
    if missing := [
        m for m in needs if getattr(importlib.util.find_spec(m), "origin", None) is None
    ]:
        raise StageError(
            f"no {' or '.join(missing)} here: run train in its own environment, "
            "uv run --project src/pipeline/train python -m src.pipeline.train ..."
        )
    shipped_onnx = SHIPPED / "strike_verdict_cnn.onnx"
    if sha256_file(shipped_onnx) != SHIPPED_SHA256:
        raise StageError(
            f"{shipped_onnx} is not the model pdf-strikethrough-detect 0.14.0 ships; reinstall it"
        )
    commit = git_commit()  # before any file lands in an --out inside the checkout, marking it dirty
    if sha256_file(SPLIT) != SPLIT_SHA256:
        raise StageError(f"{SPLIT} is not the split drawn with seed 8, which never changes")
    hwg = require_upstream(args.in_dir, "hwg")
    printed = require_upstream(args.printed, "printed")
    if section(hwg, "params").get("split_sha256") != SPLIT_SHA256:
        raise StageError(f"{args.in_dir} was not split by {SPLIT}; rebuild hwg")
    if section(printed, "params").get("seed") != PRINTED_SEED:
        raise StageError(f"{args.printed} was not built from seed {PRINTED_SEED}; rebuild printed")
    inputs = {
        "train": checked(args.in_dir, "train/crops.jsonl", hwg),
        "val": checked(args.in_dir, "val/crops.jsonl", hwg),
        "printed": checked(args.printed, "crops.jsonl", printed),
    }
    rows = {k: data.read_rows(inputs[k], ("writer", "source", "name")) for k in ("train", "val")}
    check_writers(rows, json.loads(SPLIT.read_text(encoding="utf-8")))
    rows["printed"] = data.read_rows(inputs["printed"], ("strata",))
    if args.limit:
        for k, rs in rows.items():
            if len(rs) > args.limit:
                # A generator each, so one input's draw never shifts another's
                keep = np.random.default_rng(args.seed).choice(len(rs), args.limit, replace=False)
                rows[k] = [rs[i] for i in np.sort(keep)]
    x = {k: data.load(path.parent, rows[k]) for k, path in inputs.items()}
    log.info("%s crops", ", ".join(f"{len(rs)} {k}" for k, rs in rows.items()))

    shipped_meta = json.loads((SHIPPED / "strike_verdict_cnn.meta.json").read_text("utf-8"))
    p_lo, p_hi = shipped_meta["p_lo"], shipped_meta["p_hi"]
    params = {k: getattr(args, k) for k in ("epochs", "lr", "batch", "seed", "limit")}
    import wandb

    try:
        wb = init_run("train", {**params, **{f"n_{k}": len(r) for k, r in rows.items()}}, dir=out)
    except (wandb.errors.Error, ValueError) as e:  # a bad WANDB_* setting: pydantic's ValueError
        raise StageError(
            f"W&B would not start the run ({e}); check WANDB_API_KEY, or unset it to log offline"
        ) from None
    try:
        val, prn = {}, {}
        val["shipped"], meta = score(SHIPPED, x["val"])
        prn["shipped"], _ = score(SHIPPED, x["printed"])
        models = {"shipped": {k: meta[k] for k in ("version", "sha256")}}
        losses: list[float] = []
        torch_used = None
        if args.epochs:
            from . import model

            # On Linux the trained weights depend on torch's thread count, so it is recorded
            torch_used = {
                "version": model.torch.__version__,
                "threads": model.torch.get_num_threads(),
            }
            net = model.load_shipped(shipped_onnx)
            losses = model.fine_tune(
                net,
                x["train"],
                data.labels(rows["train"]),
                epochs=args.epochs,
                lr=args.lr,
                batch=args.batch,
                seed=args.seed,
                log=lambda step, epoch, loss: wb.log({"loss": loss, "epoch": epoch}, step=step),
            )
            log.info("mean loss by epoch: %s", ", ".join(f"{v:.4f}" for v in losses))
            model.export(net, out, {**shipped_meta, "version": f"{shipped_meta['version']}+hwg"})
            val["new"], meta = score(out, x["val"])
            prn["new"], _ = score(out, x["printed"])
            models["new"] = {k: meta[k] for k in ("version", "sha256")}
        result = {
            "params": params,
            "p_lo": p_lo,
            "p_hi": p_hi,
            "models": models,
            "hwg_val": metrics.hwg_val(rows["val"], val, p_lo, p_hi),
            "printed": metrics.printed(rows["printed"], prn, p_lo, p_hi),
            "rule": metrics.rule(rows["val"], val, rows["printed"], prn, p_hi),
        }
        (out / "metrics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        wb.summary.update({"rule": result["rule"], "epoch_losses": losses})
        if wb.settings.mode in ("offline", "dryrun"):
            link = Path(wb.settings.sync_dir).resolve().relative_to(out.resolve()).as_posix()
        else:
            link = wb.url
        wb.finish()
    # A W&B service that dies mid-run makes every later call raise ConnectionResetError, its
    # exit hook too unless the teardown runs (and fails) here.
    except (wandb.errors.Error, ConnectionError) as e:
        with contextlib.suppress(Exception):
            wandb.teardown()
        raise StageError(f"W&B stopped during the run ({type(e).__name__}: {e}); rerun") from None
    except BaseException:
        wb.finish(exit_code=1)
        raise

    manifest: dict[str, Any] = {
        "stage": "train",
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": commit,
        "data_version": hwg.get("data_version"),
        "inputs": {
            "hwg/manifest.json": sha256_file(args.in_dir / MANIFEST),
            "hwg/train/crops.jsonl": sha256_file(inputs["train"]),
            "hwg/val/crops.jsonl": sha256_file(inputs["val"]),
            "printed/manifest.json": sha256_file(args.printed / MANIFEST),
            "printed/crops.jsonl": sha256_file(inputs["printed"]),
        },
        "upstream": {
            name: {k: m.get(k) for k in ("created", "git_commit", "data_version", "params")}
            for name, m in (("hwg", hwg), ("printed", printed))
        },
        "params": params,
        "crops": {k: len(rs) for k, rs in rows.items()},
        "wandb": link,
        "package": st.__version__,
        "torch": torch_used,
        "platform": platform.platform(),
        "epoch_losses": losses,
        "outputs": {p.name: sha256_file(p) for p in sorted(out.iterdir()) if p.is_file()},
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log.info("beats the shipped model: %s", result["rule"]["beats"])
    return manifest


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        with stage_output(args.out_dir, "train") as out:
            run(args, out)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
