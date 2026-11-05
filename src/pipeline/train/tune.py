"""Choose train's recipe by cross-validation over hwg's fit writers and printtrain's pages.

Recipe 2's protocol in experiments/2026-11-04-fine-tune-decisions.md, config by config. It reads
hwg's train/ part and printtrain only: never hwg's val/, the printed check or the held-out
calibration writers' crops. Each config trains three times, on two folds' writers and pages, and is
scored on the third; on each fold its threshold matches the shipped model's recall in each source on
that fold's real strikes, as train sets p_hi. Writes <out>/configs/<name>.json as each config ends,
which a rerun with the same code picks up, and <out>/tune.json: every config, each decision and the
recipe chosen. Run it from a clean checkout.

    uv run --project src/pipeline/train python -m src.pipeline.train.tune --in data/hwg \\
        --print-train data/printtrain --out data/tune
"""

import argparse
import dataclasses
import hashlib
import importlib.util
import json
import logging
import math
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pdf_strikethrough as st

from ..common import MANIFEST, StageError, git_commit, read_manifest, sha256_file
from . import data, inputs, metrics
from .inputs import HWG_KEYS, SHIPPED, SHIPPED_SHA256
from .recipe import Recipe, shortfall

log = logging.getLogger("pipeline.train.tune")

FOLDS = 3
# What a config's result depends on, besides its recipe and inputs: a change here runs it again
CODE = ("data.py", "inputs.py", "metrics.py", "model.py", "recipe.py", "tune.py", "../common.py")
# The search's config 0, every field spelled out: Recipe's defaults are the recipe it chose
BASE = Recipe(
    steps=1300,
    lr=1e-4,
    batch=64,
    seed=0,
    real=None,
    written_clean=0.25,
    printed=16,
    augment=False,
    reink=False,
)
MARGIN = 2.0  # points the objective must fall by for a variant to replace an eligible incumbent
SOURCES = ("written", "gobo")  # real strikes' sources: written's and GoBo's collected
# The print guards' bounds, in points: recall the new model may lose, live words and decoys it may add
PRINT_BOUNDS = {"recall": Fraction(1, 2), "live": Fraction(1, 2), "decoys": Fraction(1)}


@dataclass
class Data:
    hx: np.ndarray  # hwg's fit crops, packed
    hrows: list[dict[str, Any]]
    hfold: np.ndarray
    px: np.ndarray  # printtrain's crops, packed
    prows: list[dict[str, Any]]
    pfold: np.ndarray
    shipped_h: np.ndarray  # the shipped model's p on each
    shipped_p: np.ndarray
    inputs: dict[str, str]  # what they are, by sha256
    shipped_at: tuple[float, float] = (0.15, 0.85)  # the shipped model's (p_lo, p_hi), its meta's


def load(in_dir: Path, print_train: Path) -> Data:
    from . import model

    hwg, files = inputs.hwg(in_dir, parts=("train",))
    held = inputs.heldout()
    printtrain, printtrain_file = inputs.g0_build(print_train, "printtrain", inputs.PRINTTRAIN_SEED)
    inputs.left_out(printtrain)  # train checks it against the check itself, which tune never reads
    rows = data.read_rows(files["train"], HWG_KEYS)
    inputs.check_writers({"train": rows}, json.loads(inputs.SPLIT.read_text(encoding="utf-8")))
    fold = inputs.fold_of(held, rows)
    hrows = [r for r, f in zip(rows, fold) if f >= 0]  # the calibration writers' never load
    prows = data.read_rows(printtrain_file, ("name", "strata", "style", "strike_type"))
    shipped = model.load_shipped(SHIPPED / "strike_verdict_cnn.onnx")
    shipped_at = inputs.shipped_thresholds()
    hx, px = data.load(in_dir / "train", hrows), data.load(print_train, prows)
    return Data(
        hx=hx,
        hrows=hrows,
        hfold=np.array([f for f in fold if f >= 0]),
        px=px,
        prows=prows,
        pfold=np.array(inputs.page_folds(prows, FOLDS)),
        shipped_h=model.scores(shipped, hx),
        shipped_p=model.scores(shipped, px),
        inputs={
            "hwg/train/crops.jsonl": sha256_file(files["train"]),
            "printtrain/crops.jsonl": sha256_file(printtrain_file),
            "heldout.json": inputs.HELDOUT_SHA256,
        },
        shipped_at=shipped_at,
    )


def _slack(n: int) -> int:
    return max(2, math.ceil(0.03 * n))


def _points(k: int, n: int) -> Fraction:
    return Fraction(100 * k, n) if n else Fraction(0)


def _recall_excess(part: dict[str, int]) -> Fraction:
    """Points of a source's real strikes the new model misses beyond the slack (0 if it holds)."""
    return _points(max(0, part["shipped"] - _slack(part["n"]) - part["new"]), part["n"])


def _clean_excess(clean: dict[str, dict[str, int]]) -> Fraction:
    """Points short of no more clean words called struck than the shipped model in either source
    and fewer in one (rule v2's clause 1): the least change that would make one source one word
    fewer and the other no more, in points of each source's clean words (0 if it holds). A source
    with no clean words can't be the one with fewer, as rule v2 gives it no verdict."""
    parts = list(clean.values())
    return min(
        (
            _points(max(0, c["new"] - c["shipped"] + 1), c["n"])
            + sum(
                (_points(max(0, o["new"] - o["shipped"]), o["n"]) for o in parts if o is not c),
                Fraction(0),
            )
            for c in parts
            if c["n"]
        ),
        default=Fraction(100),  # no clean word at all: the clause can't hold
    )


def _print_excess(name: str, part: dict[str, int]) -> Fraction:
    """Points by which print recall is lost, or live words or decoys added, beyond the bound."""
    change = part["shipped"] - part["new"] if name == "recall" else part["new"] - part["shipped"]
    return max(Fraction(0), _points(change, part["n"]) - PRINT_BOUNDS[name])


def gap(result: dict[str, Any]) -> Fraction:
    """How far a config falls short of eligibility: each guard's excess in points, summed, read
    exactly from its counts; 0 exactly when it is eligible."""
    return (
        sum((_recall_excess(r) for r in result["recall"].values()), Fraction(0))
        + _clean_excess(result["clean"])
        + sum((_print_excess(k, result["print"][k]) for k in PRINT_BOUNDS), Fraction(0))
    )


def judge(d: Data, p: np.ndarray, pp: np.ndarray) -> dict[str, Any]:
    """A config's out-of-fold scores against the shipped model's at its p_hi: the objective, per
    fold too, the guards, and diagnostics. Each fold's threshold is matched to the shipped model's
    recall in each source on that fold's real strikes, as train sets p_hi; both models call on p
    rounded to 3 decimals, as the package does."""
    source = np.array([r["source"] for r in d.hrows])
    struck = np.array([r["label"] == "struck" for r in d.hrows])
    real = struck & (source != "synthetic")
    at = d.shipped_at[1]
    matched = []
    for f in range(FOLDS):
        here = real & (d.hfold == f)
        strikes = {s: (p[here & (source == s)], d.shipped_h[here & (source == s)]) for s in SOURCES}
        try:
            matched.append(metrics.matched_p_hi(strikes, at))
        except ValueError as e:
            raise StageError(f"fold {f} can't set a threshold: {e}") from None
    t = np.array([threshold for threshold, _ in matched])
    called, shipped = metrics.as_called(p) >= t[d.hfold], metrics.as_called(d.shipped_h) >= at
    written_clean, gobo_clean = (source == "written") & ~struck, (source == "synthetic") & ~struck

    def counts(mask: np.ndarray) -> list[int]:
        return [
            int(called[mask & written_clean].sum()),
            int((mask & written_clean).sum()),
            int(called[mask & gobo_clean].sum()),
            int((mask & gobo_clean).sum()),
        ]

    every = np.ones(len(p), bool)
    recall = {}
    for s in SOURCES:
        m = struck & (source == s)
        n, new, old = int(m.sum()), int(called[m].sum()), int(shipped[m].sum())
        recall[s] = {"n": n, "new": new, "shipped": old, "holds": new >= old - _slack(n)}
    pstruck = np.array([r["label"] == "struck" for r in d.prows])
    decoy = np.array([any(s in metrics.DECOYS for s in r["strata"]) for r in d.prows])
    pcalled, pshipped = metrics.as_called(pp) >= t[d.pfold], metrics.as_called(d.shipped_p) >= at

    def change(mask: np.ndarray) -> dict[str, int]:
        return {
            "n": int(mask.sum()),
            "new": int(pcalled[mask].sum()),
            "shipped": int(pshipped[mask].sum()),
        }

    pr, live, dec = change(pstruck), change(~pstruck), change(~pstruck & decoy)
    clean = {
        s: {"n": int(m.sum()), "new": int(called[m].sum()), "shipped": int(shipped[m].sum())}
        for s, m in (("written", written_clean), ("gobo", gobo_clean))
    }
    guards = {
        "real_recall_by_source": all(r["holds"] for r in recall.values()),
        "clean_false_struck": _clean_excess(clean) == 0,
        "print_recall": _print_excess("recall", pr) == 0,
        "print_live": _print_excess("live", live) == 0,
        "print_decoys": _print_excess("decoys", dec) == 0,
    }
    counted = {
        "clean": clean,
        "recall": recall,
        "print": {"recall": pr, "live": live, "decoys": dec},
    }
    logit = np.log(np.clip(p, 1e-7, 1 - 1e-7) / np.clip(1 - p, 1e-7, 1))
    by_fold = [counts(d.hfold == f) for f in range(FOLDS)]
    return {
        "objective": round(float(exact(counts(every))), 3),
        "objective_by_fold": [round(float(exact(c)), 3) for c in by_fold],
        # [written clean called struck, of, GoBo clean called struck, of]: adoption reads these
        "objective_counts": counts(every),
        "objective_counts_by_fold": by_fold,
        "thresholds": [float(v) for v in t],  # on the 3-decimal scale already
        "matched": [how for _, how in matched],
        **counted,
        "guards": guards,
        "eligible": all(guards.values()),
        "gap": round(float(gap(counted)), 3),
        # stage 5's diagnostic: do clean written words score above clean GoBo ones?
        "written_minus_gobo_clean_logit": round(
            float(logit[written_clean].mean() - logit[gobo_clean].mean()), 4
        ),
        "auc": {
            "written": metrics.auc(p[struck & (source == "written")], p[written_clean]),
            "gobo": metrics.auc(p[struck & (source == "gobo")], p[gobo_clean]),
            "synthetic": metrics.auc(p[struck & (source == "synthetic")], p[gobo_clean]),
        },
    }


def out_of_fold(
    d: Data, recipe: Recipe, left_out: list[set[str]] | None = None
) -> tuple[np.ndarray, np.ndarray, list[list[float]]]:
    """Each crop's p from its fold's model, which fits on the other folds' writers (less any that
    left_out[fold] names) and pages; and each fit's mean loss by tenth of the steps."""
    from . import model

    writer = np.array([r["writer"] for r in d.hrows])
    fits = []
    for f in range(FOLDS):
        fit = d.hfold != f
        if left_out and left_out[f]:
            fit &= ~np.isin(writer, sorted(left_out[f]))
        fits.append((np.flatnonzero(fit), np.flatnonzero(d.pfold != f)))
    for f, (fit_h, fit_p) in enumerate(fits):
        hrows, prows = [d.hrows[i] for i in fit_h], [d.prows[i] for i in fit_p]
        if problem := shortfall(recipe, hrows, prows):
            raise StageError(f"the recipe can't be fed on fold {f}'s fit: {problem}")
    p, pp = np.empty(len(d.hrows)), np.empty(len(d.prows))
    losses = []
    for f, (fit_h, fit_p) in enumerate(fits):
        net = model.load_shipped(SHIPPED / "strike_verdict_cnn.onnx")
        losses.append(
            model.fit(
                net,
                (d.hx[fit_h], [d.hrows[i] for i in fit_h]),
                (d.px[fit_p], [d.prows[i] for i in fit_p]),
                recipe,
            )
        )
        p[d.hfold == f] = model.scores(net, d.hx[d.hfold == f])
        pp[d.pfold == f] = model.scores(net, d.px[d.pfold == f])
    return p, pp, losses


def cross_validate(d: Data, recipe: Recipe) -> dict[str, Any]:
    p, pp, losses = out_of_fold(d, recipe)
    return {**judge(d, p, pp), "loss_by_tenth": losses}


def exact(counts: list[int]) -> Fraction:
    """An objective from its counts, exactly: the mean of the two shares called struck, in points
    (a share with no word is 0)."""
    written, of_written, gobo, of_gobo = counts
    share = lambda k, n: Fraction(k, n) if n else Fraction(0)  # noqa: E731
    return 50 * (share(written, of_written) + share(gobo, of_gobo))


def replaces(variant: dict[str, Any], incumbent: dict[str, Any]) -> bool:
    """The search's adoption rule, for an eligible variant against an eligible incumbent, decided on
    exact counts: rounded objectives would refuse some exact 2-point falls and merge close folds."""
    lower = sum(
        exact(v) < exact(i)
        for v, i in zip(variant["objective_counts_by_fold"], incumbent["objective_counts_by_fold"])
    )
    return exact(variant["objective_counts"]) <= exact(incumbent["objective_counts"]) - MARGIN and (
        lower >= 2
    )


def choose(incumbent: dict[str, Any], variants: list[dict[str, Any]]) -> dict[str, Any]:
    """The incumbent after a stage. An eligible incumbent gives way only to a variant that replaces
    it. An ineligible one gives way to the eligible variant with the lowest objective; with none
    eligible, to the variant that falls shortest of eligibility, if shorter than the incumbent.
    The earliest wins a tie."""
    eligible = [v for v in variants if v["eligible"]]
    if incumbent["eligible"]:
        eligible = [v for v in eligible if replaces(v, incumbent)]
    if eligible or incumbent["eligible"]:
        return min(eligible, key=lambda v: exact(v["objective_counts"])) if eligible else incumbent
    closer = [v for v in variants if gap(v) < gap(incumbent)]
    return min(closer, key=gap) if closer else incumbent


def search(
    evaluate: Callable[[str, Recipe], dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The search: the base, then each stage's variants of the incumbent; the chosen config and each
    stage's decision."""
    inc = evaluate("0-base", BASE)
    decisions = [{"stage": 0, "incumbent": inc["name"]}]

    def stage(n: int, variants: list[tuple[str, Recipe]]) -> None:
        nonlocal inc
        tried = [evaluate(name, r) for name, r in variants]
        before, inc = inc["name"], choose(inc, tried)
        decisions.append(
            {
                "stage": n,
                "tried": [v["name"] for v in tried],
                "kept": before,
                "incumbent": inc["name"],
            }
        )

    r = lambda: Recipe(**inc["recipe"])  # noqa: E731
    stage(1, [("1-reink", dataclasses.replace(r(), reink=True))])
    stage(
        2,
        [
            (
                f"2-real{n}-augment",
                dataclasses.replace(r(), real=n, written_clean=0.25, augment=True),
            )
            for n in (5, 12, 24)
        ]
        + [("2-real12", dataclasses.replace(r(), real=12, written_clean=0.25, augment=False))],
    )
    n_print = 8 if inc["eligible"] else 24
    stage(3, [(f"3-print{n_print}", dataclasses.replace(r(), printed=n_print))])
    stage(4, [("4-steps2600", dataclasses.replace(r(), steps=2600))])
    if r().real is not None:
        share = 0.5 if inc["written_minus_gobo_clean_logit"] > 0 else None
        name = "5-written-clean-" + ("half" if share else "natural")
        stage(5, [(name, dataclasses.replace(r(), written_clean=share))])
    if not inc["eligible"]:
        stage(6, [("6-print32", dataclasses.replace(r(), printed=32))])
    return inc, decisions


def code_sha256() -> str:
    h = hashlib.sha256()
    for name in CODE:
        h.update((Path(__file__).parent / name).read_bytes())
    return h.hexdigest()


def environment() -> dict[str, Any]:
    """What else a config's result depends on: the package that scores and ships the model, torch
    and its thread count (on Linux the weights depend on it), numpy, and the kind of machine."""
    import torch

    return {
        "package": st.__version__,
        "torch": torch.__version__,
        "threads": torch.get_num_threads(),
        "numpy": np.__version__,
        "machine": f"{platform.system()} {platform.machine()}",
    }


def _write(path: Path, value: Any) -> None:
    """JSON written whole or not at all, so a run cut short leaves no half file to resume from."""
    tmp = path.with_name(f"{path.name}.tmp")
    tmp.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def claim(out: Path) -> None:
    """--out made tune's before any crop loads: missing, empty, or an earlier tune's output, which
    a rerun resumes. Anything else is refused rather than written into."""
    if out.exists() and not out.is_dir():
        raise StageError(f"{out} is not a folder")
    previous = read_manifest(out) if out.is_dir() else None
    if previous is not None and previous.get("stage") != "tune":
        raise StageError(f"{out} holds a {previous.get('stage')} output; not writing into it")
    if previous is None and out.is_dir() and any(out.iterdir()):
        raise StageError(f"{out} holds something other than a tune output; not writing into it")
    try:
        (out / "configs").mkdir(parents=True, exist_ok=True)
        if previous is None:
            _write(out / MANIFEST, {"stage": "tune"})
    except OSError as e:
        raise StageError(f"can't write to {out}: {e.strerror or e}") from None


def run(args: argparse.Namespace) -> dict[str, Any]:
    commit = git_commit()
    if commit is None or commit.endswith("-dirty"):
        raise StageError("tune from a clean checkout, so its record names the code that ran")
    out: Path = args.out_dir
    claim(out)
    d = load(args.in_dir, args.print_train)
    key = {"code": code_sha256(), "inputs": d.inputs, "environment": environment()}
    results: dict[str, dict[str, Any]] = {}

    def evaluate(name: str, recipe: Recipe) -> dict[str, Any]:
        path = out / "configs" / f"{name}.json"
        try:
            saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        except OSError, ValueError:
            saved = None  # unreadable: run it again
        if isinstance(saved, dict) and saved.get("key") == key:
            if saved.get("recipe") == recipe.params():
                log.info("%s: as before, %.2f", name, saved["objective"])
                results[name] = saved
                return saved
        got = {"name": name, "recipe": recipe.params(), "key": key, **cross_validate(d, recipe)}
        _write(path, got)
        log.info("%s: objective %.2f, eligible %s", name, got["objective"], got["eligible"])
        results[name] = got
        return got

    chosen, decisions = search(evaluate)
    record = {
        "stage": "tune",
        "git_commit": commit,
        "inputs": d.inputs,
        "environment": key["environment"],
        "folds": {"hwg_writers": FOLDS, "printtrain_pages": "(page // 3) % 3"},
        "configs": results,
        "decisions": decisions,
        "chosen": {
            "name": chosen["name"],
            "recipe": chosen["recipe"],
            "eligible": chosen["eligible"],
        },
    }
    _write(out / "tune.json", record)
    _write(out / MANIFEST, {"stage": "tune", "git_commit": commit, "inputs": d.inputs})
    log.info("chosen: %s (eligible %s)", chosen["name"], chosen["eligible"])
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--in", dest="in_dir", type=Path, required=True, help="hwg's output")
    parser.add_argument("--print-train", type=Path, required=True, help="printtrain's output")
    parser.add_argument("--out", dest="out_dir", type=Path, required=True, help="where to write")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    try:
        # No origin is a namespace package: a folder called torch/ in the working directory, say.
        if missing := [
            m
            for m in ("torch", "onnx")
            if getattr(importlib.util.find_spec(m), "origin", None) is None
        ]:
            raise StageError(
                f"no {' or '.join(missing)} here: run tune in train's environment, "
                "uv run --project src/pipeline/train python -m src.pipeline.train.tune ..."
            )
        if sha256_file(SHIPPED / "strike_verdict_cnn.onnx") != SHIPPED_SHA256:
            raise StageError("the shipped model is not 0.14.0's; reinstall the package")
        run(args)
    except StageError as e:
        log.error("%s", e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
