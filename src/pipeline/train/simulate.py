"""Set recipe 3's k, its written calibration writers, by simulating its held-out draw on recipe 2's.

Recipe 3 in experiments/2026-11-04-fine-tune-decisions.md. It reads what tune reads, hwg's train/
part and printtrain, and only while heldout.json is recipe 2's draw: its 29 fit writers, never hwg's
val/, the printed check or recipe 2's calibration writers. For k = 2, 3 and 4, in replicates r = 0,
1 and 2, it scores every crop out of fold as tune does, training 4-steps2600 (the config recipe 2's
search chose) from seed r; at k = 3 and 4 each fold's fit leaves out the first 1 or 2 of its written
writers in a shuffle drawn from r. k = 2, r = 0 is the search's own run: unless it reproduces
<tune>/configs/4-steps2600.json, nothing is judged. Each draw then takes k of the 7 written fit
writers as pseudo-calibration and 3 of the rest as pseudo-val, with each of the same 100 GoBo draws
(one pseudo-calibration writer from each of the six strata draw.py forms over the 22 GoBo fit
writers, six pseudo-val writers from the rest): train's thresholds() sets p_hi on the
pseudo-calibration, and metrics.rule judges rule v2 on the pseudo-val's crops and all of printtrain.
It prints aggregates only, as one JSON object, then k and go or stop by its rule. Run it once, from
a clean checkout:

    uv run --project src/pipeline/train python -m src.pipeline.train.simulate --in data/hwg \\
        --print-train data/printtrain --tune data/tune > simulate.json
"""

import argparse
import dataclasses
import importlib.util
import itertools
import json
import logging
import math
import random
import sys
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from ..common import StageError, git_commit, require_upstream, sha256_file
from ..hwg.data import writer_key
from . import __main__ as train
from . import draw, inputs, metrics, tune
from .recipe import Recipe

log = logging.getLogger("pipeline.train.simulate")

# Recipe 2's draw, seed 20261105 (588fd65): the folds and fit writers the simulation runs on
HELDOUT_SHA256 = "6070b7dfb6f4fe1af01fb51245750dc3e4a1f28afa18aa852bdf59f3d13b1029"
CONFIG = "4-steps2600"  # the config recipe 2's search chose, every field spelled out below
RECIPE = Recipe(
    steps=2600,
    lr=1e-4,
    batch=64,
    seed=0,
    real=24,
    written_clean=0.25,
    printed=24,
    augment=True,
    reink=True,
)
KS = (2, 3, 4)  # written calibration writers; recipe 2 held out 2
REPLICATES = (0, 1, 2)  # r: each trains from seed r and leaves out writers in a shuffle from r
VAL_WRITTEN = 3  # val has 4 written writers; k = 4 leaves 3 of the 7
STRATA = 6  # GoBo's strata, as draw.py forms them, one pseudo-calibration writer from each
VAL_GOBO = 6  # val's GoBo writers
GOBO_DRAWS = 100
GOBO_SEED = 0


def fit_writers(d: tune.Data) -> tuple[list[list[str]], list[str]]:
    """The written fit writers in each fold, and GoBo's fit writers."""
    written: list[set[str]] = [set() for _ in range(tune.FOLDS)]
    gobo = set()
    for row, f in zip(d.hrows, d.hfold):
        if row["writer"].startswith("written-"):
            written[f].add(row["writer"])
        elif row["writer"].startswith("gobo-"):
            gobo.add(row["writer"])
    return [sorted(ws, key=writer_key) for ws in written], sorted(gobo, key=writer_key)


def left_out(written: list[list[str]], k: int, r: int) -> list[set[str]]:
    """The written writers each fold's fit leaves out at k: the first k - 2 of its own in one shuffle
    of every written fit writer, drawn from r and the same for every k, so k = 4's include k = 3's.
    The shuffle's first writer is then left out of each fit that holds it, as recipe 3's final model
    never trains on a calibration writer. numpy's generator from r: training's streams are spawned
    from r, and the GoBo draws' are random's, so it replays neither."""
    every = sorted((w for ws in written for w in ws), key=writer_key)
    order = [every[i] for i in np.random.default_rng(r).permutation(len(every))]
    return [set([w for w in order if w not in ws][: k - 2]) for ws in written]


def gobo_draws(gobo: list[str], real: dict[str, int]) -> list[tuple[list[str], list[str]]]:
    """The GoBo draws every k and r share, from their own stream seeded with 0: one pseudo-calibration
    writer from each of the strata draw.py forms, picked as draw.py picks one (the first of the
    stratum shuffled), and six pseudo-val writers at random from the rest."""
    rng = random.Random(GOBO_SEED)
    blocks = draw.strata(gobo, real, STRATA)
    draws = []
    for _ in range(GOBO_DRAWS):
        cal, rest = [], []
        for block in blocks:
            shuffled = list(block)
            rng.shuffle(shuffled)
            cal.append(shuffled[0])
            rest += shuffled[1:]
        val = rng.sample(sorted(rest, key=writer_key), VAL_GOBO)
        draws.append((sorted(cal, key=writer_key), sorted(val, key=writer_key)))
    return draws


@dataclass
class Tally:
    """One k's judgments in aggregate: draws and passes in each replicate, each clause's passes, and
    each pseudo-calibration's p_hi and the source that set it."""

    draws: Counter[int] = field(default_factory=Counter)
    beats: Counter[int] = field(default_factory=Counter)  # draws whose verdict is True
    holds: Counter[str] = field(default_factory=Counter)  # draws where the clause holds
    p_hi: list[float] = field(default_factory=list)
    set_by: Counter[str] = field(default_factory=Counter)
    no_p_hi: int = 0  # draws whose pseudo-calibration sets no p_hi, each a fail


def judge(
    d: tune.Data,
    scores: tuple[np.ndarray, np.ndarray],
    written: list[str],
    k: int,
    gobo: list[tuple[list[str], list[str]]],
    r: int,
    tally: Tally,
) -> None:
    """Every draw at k on one replicate's out-of-fold scores (hwg's fit crops', printtrain's): p_hi
    set on its pseudo-calibration by train's thresholds(), rule v2 judged on its pseudo-val and all
    of printtrain by metrics.rule, the shipped model at its own p_hi. A verdict of None is a fail."""
    p, pp = scores
    writer = np.array([row["writer"] for row in d.hrows])
    index = {str(w): np.flatnonzero(writer == w) for w in np.unique(writer)}

    def crops(writers: list[str]) -> tuple[list[dict[str, Any]], metrics.Scores]:
        i = np.sort(np.concatenate([index[w] for w in writers]))
        return [d.hrows[j] for j in i], {"shipped": d.shipped_h[i], "new": p[i]}

    printed = {"shipped": d.shipped_p, "new": pp}
    for gobo_cal, gobo_val in gobo:
        for cal in itertools.combinations(written, k):
            vals = list(itertools.combinations([w for w in written if w not in cal], VAL_WRITTEN))
            tally.draws[r] += len(vals)
            try:
                (_, p_hi), how = train.thresholds(*crops([*cal, *gobo_cal]), d.shipped_at)
            except StageError:
                tally.no_p_hi += len(vals)
                continue
            tally.p_hi.append(p_hi)
            tally.set_by[how["set_by"]] += 1
            at = {"shipped": d.shipped_at[1], "new": p_hi}
            for val in vals:
                verdict = metrics.rule(*crops([*val, *gobo_val]), d.prows, printed, at)
                tally.beats[r] += verdict["beats"] is True
                for name, clause in verdict.items():
                    if name != "beats":
                        tally.holds[name] += clause["holds"] is True


def share(t: Tally) -> Fraction:
    """P(k): the share of draws whose verdict beats the shipped model, averaged over r."""
    return sum((Fraction(t.beats[r], t.draws[r]) for r in t.draws), Fraction(0)) / len(t.draws)


def decide(p: dict[int, Fraction]) -> dict[str, Any]:
    """Recipe 3's rule, fixed before the run: k is whichever of 3 and 4 has the higher P (3 on a
    tie), and recipe 3 goes on only if that P is at least 50% and at least 10 points above P(2),
    compared exactly."""
    k = 3 if p[3] >= p[4] else 4
    half, above = p[k] >= Fraction(1, 2), p[k] - p[2] >= Fraction(1, 10)
    return {"k": k, "at_least_50": half, "at_least_10_above_P2": above, "go": half and above}


def aggregate(t: Tally) -> dict[str, Any]:
    n = sum(t.draws.values())
    p = share(t)
    spread: list[float] = (
        np.quantile(t.p_hi, (0, 0.05, 0.25, 0.5, 0.75, 0.95, 1)).tolist() if t.p_hi else []
    )
    return {
        "draws_per_replicate": [t.draws[r] for r in sorted(t.draws)],
        "P": round(float(p), 4),
        "P_exact": f"{p.numerator}/{p.denominator}",
        "P_by_replicate": [round(t.beats[r] / t.draws[r], 4) for r in sorted(t.draws)],
        "clauses_holding": {c: round(v / n, 4) for c, v in sorted(t.holds.items())},
        "p_hi": {
            q: round(float(v), 4)
            for q, v in zip(("min", "q05", "q25", "median", "q75", "q95", "max"), spread)
        },
        "p_hi_set_by": {s: round(v / len(t.p_hi), 4) for s, v in sorted(t.set_by.items())},
        "no_p_hi": t.no_p_hi,
    }


def reproduction(saved: dict[str, Any], got: dict[str, Any]) -> list[str]:
    """The fields, all but name, recipe and key, where k = 2, r = 0's result differs from the
    search's config: none if it reproduces."""
    want = {k: v for k, v in saved.items() if k not in ("name", "recipe", "key")}
    got = json.loads(json.dumps(got))
    return sorted(
        k for k in want.keys() | got.keys() if k not in want or k not in got or want[k] != got[k]
    )


def run(args: argparse.Namespace) -> dict[str, Any]:
    commit = git_commit()
    if commit is None or commit.endswith("-dirty"):
        raise StageError("simulate from a clean checkout, so its record names the code that ran")
    if not inputs.HELDOUT.is_file() or sha256_file(inputs.HELDOUT) != HELDOUT_SHA256:
        raise StageError(
            f"{inputs.HELDOUT} is not recipe 2's draw (seed 20261105), whose fit writers the "
            "simulation runs on"
        )
    require_upstream(args.tune_dir, "tune")
    config = args.tune_dir / "configs" / f"{CONFIG}.json"
    try:
        saved = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StageError(f"can't read {config} ({e}); nothing to reproduce") from None
    if not isinstance(saved, dict):
        raise StageError(f"{config} is not a config tune wrote; nothing to reproduce")
    log.info("simulate at %s", commit)
    d = tune.load(args.in_dir, args.print_train)
    environment = tune.environment()
    by_fold, gobo_writers = fit_writers(d)
    written = sorted((w for ws in by_fold for w in ws), key=writer_key)
    gobo = gobo_draws(gobo_writers, draw.real_strikes(d.hrows, gobo_writers))
    n = len(written)
    draws = {k: math.comb(n, k) * math.comb(n - k, VAL_WRITTEN) * len(gobo) for k in KS}
    if not all(draws.values()):  # refused here, not as a division by 0 after the training
        raise StageError(f"{n} written fit writers leave a k no draw: {draws}")
    log.info("draws a replicate: %s", ", ".join(f"k = {k}: {v}" for k, v in draws.items()))
    tallies = {k: Tally() for k in KS}
    for r in REPLICATES:
        for k in KS:
            recipe = dataclasses.replace(RECIPE, seed=r)
            p, pp, losses = tune.out_of_fold(d, recipe, left_out(by_fold, k, r))
            if (k, r) == (2, 0):
                if differ := reproduction(saved, {**tune.judge(d, p, pp), "loss_by_tenth": losses}):
                    # What the search's key says it ran on, where that is not this run's
                    key = saved["key"] if isinstance(saved.get("key"), dict) else {}
                    now = {"environment": environment, "inputs": d.inputs}
                    why = [x for x in now if key.get(x) != now[x]]
                    raise StageError(
                        f"k = 2, r = 0 does not reproduce {config} in {', '.join(differ)}"
                        + (f" (and in its key's {' and '.join(why)})" if why else "")
                        + "; nothing is judged"
                    )
                log.info("k = 2, r = 0 reproduces %s", CONFIG)
            judge(d, (p, pp), written, k, gobo, r, tallies[k])
            log.info("k = %d, r = %d: %d draws judged", k, r, tallies[k].draws[r])
    return {
        "commit": commit,
        "heldout.json": HELDOUT_SHA256,
        "inputs": d.inputs,
        "environment": environment,
        "reproduced": CONFIG,
        "recipe": RECIPE.params(),
        "replicates": list(REPLICATES),
        "gobo_draws": GOBO_DRAWS,
        "by_k": {str(k): aggregate(t) for k, t in tallies.items()},
        "decision": decide({k: share(t) for k, t in tallies.items()}),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--in", dest="in_dir", type=Path, required=True, help="hwg's output")
    parser.add_argument("--print-train", type=Path, required=True, help="printtrain's output")
    parser.add_argument(
        "--tune", dest="tune_dir", type=Path, required=True, help="recipe 2's search's output"
    )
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
                f"no {' or '.join(missing)} here: run it in train's environment, uv run "
                "--project src/pipeline/train python -m src.pipeline.train.simulate ..."
            )
        if sha256_file(inputs.SHIPPED / "strike_verdict_cnn.onnx") != inputs.SHIPPED_SHA256:
            raise StageError("the shipped model is not 0.14.0's; reinstall the package")
        summary = run(args)
    except StageError as e:
        log.error("%s", e)
        return 2
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
