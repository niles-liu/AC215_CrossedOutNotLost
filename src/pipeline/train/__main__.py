"""StrikeNet fine-tuned from the shipped weights, its thresholds set on held-out writers, both scored.

Reads <in>/train/ and <in>/val/ (the hwg stage's output), <printed>/ (the printed check) and
<print-train>/ (printtrain's print, which it learns from). Fits on hwg's training writers less the
eight heldout.json holds out, and on printtrain, by the recipe; sets the new model's thresholds on
the held-out writers, matched to the shipped model's recall in each source. Writes
<out>/strike_verdict_cnn.onnx and its .meta.json, which the package loads from
PDF_STRIKETHROUGH_MODEL_DIR; <out>/metrics.json, both models on hwg's validation writers and on
printed, with the rules for beating the shipped model in
experiments/2026-11-04-fine-tune-decisions.md; and <out>/manifest.json. With --steps 0 nothing is
trained and the shipped model is scored alone. The run is logged to W&B, offline without a key, into
<out>/wandb/ for `wandb sync`.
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

from ..common import MANIFEST, StageError, git_commit, pixels_digest, sha256_file, stage_output
from ..tracking import init_run
from . import data, inputs, metrics
from .inputs import HWG_KEYS, SHIPPED
from .recipe import Recipe, seeds, shortfall

log = logging.getLogger("pipeline.train")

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


def _real(text: str) -> int | None:
    return None if text == "uniform" else _at_least(1)(text)


def _share(text: str) -> float | None:
    if text == "natural":
        return None
    if not 0 < float(text) < 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1, or natural")
    return float(text)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--in", dest="in_dir", type=Path, required=True, help="hwg's output")
    parser.add_argument("--printed", type=Path, required=True, help="the printed check's output")
    parser.add_argument("--print-train", type=Path, required=True, help="printtrain's output")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="this stage's")
    default = Recipe()
    parser.add_argument(
        "--steps", type=_at_least(0), default=default.steps, help="0: the shipped model alone"
    )
    parser.add_argument("--lr", type=_above_zero, default=default.lr, help="Adam's, at step 0")
    parser.add_argument("--batch", type=_at_least(2), default=default.batch)
    seed = _at_least(0, below=2**32)  # numpy refuses a negative seed, torch one from 2**64
    parser.add_argument("--seed", type=seed, default=default.seed, help="seeds every draw")
    parser.add_argument(
        "--real", type=_real, default=default.real, help="real crops a batch, or uniform"
    )
    parser.add_argument(
        "--written-clean", type=_share, default=default.written_clean, help="of the real draws"
    )
    parser.add_argument("--print-per-batch", type=_at_least(0), default=default.printed)
    parser.add_argument("--augment", action=argparse.BooleanOptionalAction, default=default.augment)
    parser.add_argument("--reink", action=argparse.BooleanOptionalAction, default=default.reink)
    parser.add_argument("--limit", type=_at_least(1), help="at most this many crops of each input")
    args = parser.parse_args(argv)
    try:
        args.recipe = Recipe(
            steps=args.steps,
            lr=args.lr,
            batch=args.batch,
            seed=args.seed,
            real=args.real,
            written_clean=args.written_clean,
            printed=args.print_per_batch,
            augment=args.augment,
            reink=args.reink,
        )
    except ValueError as e:
        parser.error(str(e))
    return args


def score(model_dir: Path, x: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    """Each packed crop's p as the package's loader scores it from model_dir, and the model's
    meta."""
    cnn.set_model_dir(str(model_dir))
    try:
        meta = cnn.get_model_meta()
        p = [cnn.score_crops(data.unpack(x[i : i + CHUNK])) for i in range(0, len(x), CHUNK)]
    finally:
        cnn.set_model_dir(None)
    return np.concatenate(p) if p else np.zeros(0), meta


def _sources(rows: list[dict[str, Any]]) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Each source's real strikes among the rows (written's, GoBo's collected), and the clean words."""
    source = np.array([r["source"] for r in rows])
    struck = np.array([r["label"] == "struck" for r in rows], bool)
    return {s: struck & (source == s) for s in ("written", "gobo")}, ~struck


def thresholds(
    rows: list[dict[str, Any]], scores: metrics.Scores, shipped: tuple[float, float]
) -> tuple[tuple[float, float], dict[str, Any]]:
    """The new model's (p_lo, p_hi) on the calibration writers, matched to the shipped model's
    recall in each source at its `shipped` thresholds, and how they were set: each source's, the
    pooled threshold and each writer's own, reported."""
    real, clean = _sources(rows)
    new, old = scores["new"], scores["shipped"]
    try:
        p_hi, how = metrics.matched_p_hi({s: (new[m], old[m]) for s, m in real.items()}, shipped[1])
    except ValueError as e:
        raise StageError(f"the calibration writers can't set p_hi: {e}") from None
    p_lo = metrics.matched_p_lo(new[clean], old[clean], shipped[0], p_hi)
    writer = np.array([r["writer"] for r in rows])
    strike = real["written"] | real["gobo"]
    how["by_writer"] = {
        w: metrics.matched_high(
            new[strike & (writer == w)], old[strike & (writer == w)], shipped[1]
        )
        for w in sorted(set(writer[strike]))
    }
    return (p_lo, p_hi), how


def conformal_of(rows: list[dict[str, Any]], p: np.ndarray) -> tuple[float, float] | None:
    """A model's thresholds by the package's 0.14.0 rule on the calibration writers: reported."""
    real, clean = _sources(rows)
    return metrics.conformal(p[real["written"] | real["gobo"]], p[clean])


def run(args: argparse.Namespace, out: Path) -> dict[str, Any]:
    recipe: Recipe = args.recipe
    needs = ("wandb", "torch", "onnx") if recipe.steps else ("wandb",)
    # No origin is a namespace package: a folder called wandb/ in the working directory, say.
    if missing := [
        m for m in needs if getattr(importlib.util.find_spec(m), "origin", None) is None
    ]:
        raise StageError(
            f"no {' or '.join(missing)} here: run train in its own environment, "
            "uv run --project src/pipeline/train python -m src.pipeline.train ..."
        )
    shipped_onnx = SHIPPED / "strike_verdict_cnn.onnx"
    if sha256_file(shipped_onnx) != inputs.SHIPPED_SHA256:
        raise StageError(
            f"{shipped_onnx} is not the model pdf-strikethrough-detect 0.14.0 ships; reinstall it"
        )
    commit = git_commit()  # before any file lands in an --out inside the checkout, marking it dirty
    hwg, hwg_files = inputs.hwg(args.in_dir)
    held = inputs.heldout()
    printed, printed_file = inputs.g0_build(args.printed, "printed", inputs.PRINTED_SEED)
    printtrain, printtrain_file = inputs.g0_build(
        args.print_train, "printtrain", inputs.PRINTTRAIN_SEED
    )
    rows = {k: data.read_rows(f, HWG_KEYS) for k, f in hwg_files.items()}
    inputs.check_writers(rows, json.loads(inputs.SPLIT.read_text(encoding="utf-8")))
    rows["printed"] = data.read_rows(printed_file, ("strata",))
    rows["printtrain"] = data.read_rows(printtrain_file, ("strata", "style", "strike_type"))
    check = {r["pixels_sha256"] for r in rows["printed"]}
    if inputs.left_out(printtrain) != pixels_digest(check):
        raise StageError(
            f"{args.print_train} did not leave out this printed check's crops; rebuild printtrain"
        )
    # The held-out writers' crops never reach the fit; refused before --limit draws
    train_rows = rows.pop("train")
    fold = inputs.fold_of(held, train_rows)
    rows["fit"] = [r for r, f in zip(train_rows, fold) if f >= 0]
    rows["calibration"] = [r for r, f in zip(train_rows, fold) if f < 0]
    if args.limit:
        draws = seeds(recipe.seed)["limit"].spawn(len(rows))
        for (k, rs), s in zip(sorted(rows.items()), draws):
            # The calibration writers' crops stay whole: their few real strikes set the thresholds
            if len(rs) > args.limit and k != "calibration":
                # A generator each, so one input's draw never shifts another's
                keep = np.random.default_rng(s).choice(len(rs), args.limit, replace=False)
                rows[k] = [rs[i] for i in np.sort(keep)]
    folders = {
        "fit": args.in_dir / "train",
        "calibration": args.in_dir / "train",
        "val": args.in_dir / "val",
        "printed": args.printed,
        "printtrain": args.print_train,
    }
    if recipe.steps and (problem := shortfall(recipe, rows["fit"], rows["printtrain"])):
        raise StageError(f"{problem}; a smaller recipe, or a larger --limit")
    x = {k: data.load(folders[k], rows[k]) for k in folders}
    log.info("%s crops", ", ".join(f"{len(rows[k])} {k}" for k in folders))

    shipped_meta = json.loads((SHIPPED / "strike_verdict_cnn.meta.json").read_text("utf-8"))
    params = {**recipe.params(), "limit": args.limit}
    import wandb

    try:
        wb = init_run("train", {**params, **{f"n_{k}": len(r) for k, r in rows.items()}}, dir=out)
    except (wandb.errors.Error, ValueError) as e:  # a bad WANDB_* setting: pydantic's ValueError
        raise StageError(
            f"W&B would not start the run ({e}); check WANDB_API_KEY, or unset it to log offline"
        ) from None
    try:
        cal, val, prn = {}, {}, {}
        cal["shipped"], meta = score(SHIPPED, x["calibration"])
        val["shipped"], _ = score(SHIPPED, x["val"])
        prn["shipped"], _ = score(SHIPPED, x["printed"])
        models = {"shipped": {k: meta[k] for k in ("version", "sha256")}}
        shipped = inputs.shipped_thresholds()
        real, _ = _sources(rows["calibration"])
        if recipe.steps and not any(
            (metrics.as_called(cal["shipped"][m]) >= shipped[1]).any() for m in real.values()
        ):  # refused before the fit, not after it
            raise StageError(
                "the calibration writers can't set p_hi: the shipped model calls none of their "
                "real strikes struck, so there is no recall to match"
            )
        conformal = {"shipped": conformal_of(rows["calibration"], cal["shipped"])}
        matched: dict[str, Any] | None = None
        losses: list[float] = []
        torch_used = None
        p_new: tuple[float, float] | None = None
        if recipe.steps:
            from . import model

            # On Linux the trained weights depend on torch's thread count, so it is recorded
            torch_used = {
                "version": model.torch.__version__,
                "threads": model.torch.get_num_threads(),
            }
            net = model.load_shipped(shipped_onnx)
            losses = model.fit(
                net,
                (x["fit"], rows["fit"]),
                (x["printtrain"], rows["printtrain"]),
                recipe,
                log=lambda step, lr, loss: wb.log({"loss": loss, "lr": lr}, step=step),
            )
            log.info("mean loss by tenth of the steps: %s", ", ".join(f"{v:.4f}" for v in losses))
            version = f"{shipped_meta['version']}+hwg-r2"
            model.export(net, out, {**shipped_meta, "version": version})
            # Thresholds from the exported file as the package scores it, then into its meta
            cal["new"], _ = score(out, x["calibration"])
            p_new, matched = thresholds(rows["calibration"], cal, shipped)
            conformal["new"] = conformal_of(rows["calibration"], cal["new"])
            training = {
                "recipe": recipe.params(),
                "inputs": {
                    "hwg/train/crops.jsonl": sha256_file(hwg_files["train"]),
                    "printtrain/crops.jsonl": sha256_file(printtrain_file),
                    "heldout.json": inputs.HELDOUT_SHA256,
                },
                "calibration": {
                    "rule": "the shipped model's recall at its p_hi, matched in each source",
                    "shipped": shipped,
                    "writers": held["calibration"],
                    "crops": len(rows["calibration"]),
                    **matched,
                },
                "package_version": st.__version__,
                "torch_version": torch_used["version"],
            }
            new_meta = {
                **shipped_meta,
                "version": version,
                "p_lo": p_new[0],
                "p_hi": p_new[1],
                "training": training,
            }
            (out / "strike_verdict_cnn.meta.json").write_text(
                json.dumps(new_meta, indent=1) + "\n", encoding="utf-8"
            )
            val["new"], meta = score(out, x["val"])
            prn["new"], _ = score(out, x["printed"])
            models["new"] = {k: meta[k] for k in ("version", "sha256")}
        judged = {"shipped": shipped, **({"new": p_new} if p_new else {})}
        # Rule v2 again with the new model at the pooled match, and with both at the package's
        # 0.14.0 thresholds: reported beside the judged rule, never judged
        reported: dict[str, Any] = {"rule_at_pooled_match": None, "rule_both_conformal": None}
        if matched is not None and matched["pooled"] is not None:
            at = {"shipped": shipped[1], "new": matched["pooled"]}
            reported["rule_at_pooled_match"] = metrics.rule(
                rows["val"], val, rows["printed"], prn, at
            )
        if (old := conformal["shipped"]) and (new := conformal.get("new")):
            at = {"shipped": old[1], "new": new[1]}
            reported["rule_both_conformal"] = metrics.rule(
                rows["val"], val, rows["printed"], prn, at
            )
        reported["rule_recipe_1"] = metrics.rule_recipe_1(rows["val"], val, rows["printed"], prn)
        result = {
            "params": params,
            "thresholds": {"judged": judged, "matched": matched, "conformal": conformal},
            "models": models,
            "calibration": metrics.hwg_part(rows["calibration"], cal, judged),
            "hwg_val": metrics.hwg_part(rows["val"], val, judged),
            "printed": metrics.printed(rows["printed"], prn, judged),
            "rule": metrics.rule(
                rows["val"], val, rows["printed"], prn, {m: t[1] for m, t in judged.items()}
            ),
            "reported": reported,
        }
        (out / "metrics.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        wb.summary.update({"rule": result["rule"], "loss_by_tenth": losses})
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
            "hwg/train/crops.jsonl": sha256_file(hwg_files["train"]),
            "hwg/val/crops.jsonl": sha256_file(hwg_files["val"]),
            "printed/manifest.json": sha256_file(args.printed / MANIFEST),
            "printed/crops.jsonl": sha256_file(printed_file),
            "printtrain/manifest.json": sha256_file(args.print_train / MANIFEST),
            "printtrain/crops.jsonl": sha256_file(printtrain_file),
            "heldout.json": inputs.HELDOUT_SHA256,
        },
        "upstream": {
            name: {k: m.get(k) for k in ("created", "git_commit", "data_version", "params")}
            for name, m in (("hwg", hwg), ("printed", printed), ("printtrain", printtrain))
        },
        "params": params,
        "crops": {k: len(rs) for k, rs in rows.items()},
        "wandb": link,
        "package": st.__version__,
        "torch": torch_used,
        "platform": platform.platform(),
        "loss_by_tenth": losses,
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
