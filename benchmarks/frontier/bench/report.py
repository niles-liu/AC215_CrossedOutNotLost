"""Results (PREREG.md, Primary endpoints, Statistics, Prompts): the four endpoints, R-best and the
flagship check, the effort ablation, the results tables and the canary's drift check.

    python -m bench report endpoints [test] [--without-failures]
    python -m bench report rbest [ladder]            # R-best, runner-up and image (ladder-tiled)
    python -m bench report flagship-check            # each flagship's R-best against its runner-up
    python -m bench report ablation                  # low effort against the repeats' runs at high
    python -m bench report tables <stage>            # per arm and set, cluster, G0 stratum, the
                                                     # calibration and the cascade -> CSV
    python -m bench report canary                    # drift between each model's canary runs

G2's strict subset, the bills introduced after the cutoff, is reported beside G2 as the set
`G2-strict` (PREREG, G2): in every table and endpoint, outside the Holm families.
"""

import csv
import json
import math
from collections import Counter
from fractions import Fraction

import numpy as np

from bench import plans
from bench.common import RUNS, config, read_jsonl
from bench.score import COUNTS
from bench.stats import bootstrap_ci, f1_sign_flip_p, holm, relabel_p, sign_flip_p, wilson

MIN_STRUCK, MIN_CLUSTERS, ALPHA, POINT = 200, 6, 0.025, 0.01
DRIFT_P = 0.025  # each of the canary's two tests (PREREG, Operations)
CANARY = {"struck_live": "struck", "live_marked": "live"}  # each count, and what it is out of
STRICT = "G2-strict"
QA_ANSWERS = ("live", "struck", "both", "neither", "failed")
BINS = 10  # the reliability diagrams' equal-width bins
MIN_BIN = 10  # a bin with fewer words is shown, not read
# a calibration cluster's sums: words, squared error, then per bin its words, probabilities, struck
NB, SP, SY = (slice(2 + i * BINS, 2 + (i + 1) * BINS) for i in range(3))
KEEP = ("struck", "leakage", "unmarked", "over_marked", "over_absent", "f1")  # a subset's metrics
OUTCOMES = ("struck", "struck_live", "struck_marked", "struck_absent",
            "live", "live_live", "live_marked", "live_absent")  # fmt: skip
WHOLE = ("leakage", "over_marked", "f1")  # the cascade's whole-page metrics
# the effort ablation's tests: per page, the error counts and the sub-tokens they can occur in
TESTED = {"leakage": (("struck_live",), "struck"),
          "unmarked": (("struck_live", "struck_absent"), "struck"),
          "over_marked": (("live_marked",), "live")}  # fmt: skip


def scores(stage: str) -> list[dict]:
    """A stage's score rows, G2's strict bills repeated as the set G2-strict."""
    rows = read_jsonl(RUNS / stage / "scores.jsonl")
    if not rows:
        raise FileNotFoundError(
            f"no scores for {stage}; run `python -m bench harness score {stage}`"
        )
    return rows + [r | {"set": STRICT} for r in rows if r.get("strict")]


def _rate(num: float, den: float) -> float:
    return num / den if den else float("nan")


def metrics(rows: list[dict]) -> dict:
    """Pooled over the rows' sub-tokens (PREREG, Scoring); cost and seconds per page are Q5's,
    the cost unknown (NaN) when any row lacks a price, never a silent zero."""
    c = {k: sum(r.get(k, 0) for r in rows) for k in COUNTS}
    hits, misses = c["struck_marked"], c["struck_live"] + c["struck_absent"]
    tokens, n = c["struck"] + c["live"], len(rows)
    priced = all(r.get("priced", True) for r in rows)
    usd = sum(r.get("cost_usd") or 0 for r in rows) if priced else math.nan
    lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
    return {
        "pages": n,
        "struck": c["struck"],
        "dropped": c["dropped"],  # sub-tokens that normalize to nothing, counted not scored
        "leakage": _rate(c["struck_live"], c["struck"]),
        "over_marked": _rate(c["live_marked"], c["live"]),
        "over_absent": _rate(c["live_absent"], c["live"]),
        "unmarked": _rate(misses, c["struck"]),
        "f1": _rate(2 * hits, 2 * hits + misses + c["live_marked"]),
        "halluc_per_1000": _rate(1000 * c["inserted"], tokens),
        "halluc_digit_per_1000": _rate(1000 * c["inserted_digit"], tokens),
        "cer": _rate(c["cer_num"], c["cer_den"]),
        "wer": _rate(c["wer_num"], c["wer_den"]),
        "failure_rate": _rate(sum(bool(r.get("failed")) for r in rows), n),
        "refusal_rate": _rate(sum(r.get("status") == "refusal" for r in rows), n),
        "parse_failure_rate": _rate(sum(r.get("status") == "parse_error" for r in rows), n),
        "usd_per_1000": _rate(1000 * usd, n),
        "s_per_page": _rate(sum(lat), len(lat)),
    }


# --------------------------------------------------------------------------------- endpoints

RATE = ("struck", "struck_live", "live", "live_marked")  # columns for the rate claims
F1 = ("struck_marked", "struck_live", "struck_absent", "live_marked")


def clusters(
    rows: list[dict], a: str, b: str, set_: str, keys: tuple, drop_failed=False
) -> np.ndarray:
    """Per-cluster sums over the pages both arms scored in one set: `keys` of a, then of b; with
    `drop_failed`, a page either arm failed leaves both sides (the sensitivity analysis). Clusters
    are sorted, so the random sign patterns reproduce."""
    by = {(r["arm"], r["page_id"]): r for r in rows if r["set"] == set_ and "struck" in r}
    sums: dict[str, np.ndarray] = {}
    for arm, pid in by:
        if arm != a or (b, pid) not in by:
            continue
        x, y = by[(a, pid)], by[(b, pid)]
        if drop_failed and (x["failed"] or y["failed"]):
            continue
        row = np.array([x[k] for k in keys] + [y[k] for k in keys], dtype=float)
        sums[x["cluster"]] = sums.get(x["cluster"], 0) + row
    return np.array([sums[k] for k in sorted(sums)]).reshape(-1, 2 * len(keys))


def rate_test(c: np.ndarray, err: str, den: str, bound: float, above: bool) -> dict:
    """One-sided: rate_A − rate_B lies above (or below) `bound`, by the sign-flip test on
    E_A − E_B − bound·S per cluster, clusters with S = 0 left out."""
    k, e, s = len(RATE), RATE.index(err), RATE.index(den)
    d = c[:, e] - c[:, k + e] - bound * c[:, s]
    keep = c[:, s] > 0
    return {"p": sign_flip_p(d[keep] if above else -d[keep]), "clusters": int(keep.sum()),
            "struck": int(c[:, 0].sum())}  # fmt: skip


def rate_ci(c: np.ndarray, err: str, den: str) -> list[float]:
    """rate_A − rate_B, pooled, with its paired cluster bootstrap interval."""
    k, e, s = len(RATE), RATE.index(err), RATE.index(den)
    est = _rate(c[:, e].sum() - c[:, k + e].sum(), c[:, s].sum())
    return [est, *bootstrap_ci(c, lambda x: (x[..., e] - x[..., k + e]) / x[..., s])]


def _f1(x: np.ndarray, at: int) -> np.ndarray:
    """Pooled F1 from (marked, live, absent, false-alarm) columns starting at `at`; 0 when there
    is nothing to score, as in the F1 test."""
    hits, misses, fa = x[..., at], x[..., at + 1] + x[..., at + 2], x[..., at + 3]
    den = 2 * hits + misses + fa
    return np.where(den > 0, 2 * hits / np.where(den > 0, den, 1), 0.0)


def f1_tests(c: np.ndarray) -> tuple[dict, dict, list[float]]:
    """Endpoint 3's two hypotheses (A's pooled F1 above B's, and B's above A's), and F1_A − F1_B
    with its interval."""
    a = np.c_[c[:, 0], c[:, 1] + c[:, 2], c[:, 3]]
    b = np.c_[c[:, 4], c[:, 5] + c[:, 6], c[:, 7]]
    n = {"clusters": len(c), "struck": int(c[:, 0:3].sum())}
    diff = float(_f1(c.sum(axis=0), 0) - _f1(c.sum(axis=0), 4)) if len(c) else math.nan
    ci = [diff, *bootstrap_ci(c, lambda x: _f1(x, 0) - _f1(x, 4))]
    return {"p": f1_sign_flip_p(a, b), **n}, {"p": f1_sign_flip_p(b, a), **n}, ci


def claim(endpoint: int, text: str, set_: str, tests: list[dict], ci=None) -> dict:
    """A claim needing every test to hold: the largest p-value; "insufficient data" under 200
    struck sub-tokens or 6 clusters (PREREG, Primary endpoints)."""
    struck, n = min(t["struck"] for t in tests), min(t["clusters"] for t in tests)
    return {"endpoint": endpoint, "claim": text, "set": set_, "p": max(t["p"] for t in tests),
            "struck": struck, "clusters": n, "ci": ci,
            "insufficient": struck < MIN_STRUCK or n < MIN_CLUSTERS}  # fmt: skip


def endpoints(stage: str = "test", drop_failed: bool = False) -> list[dict]:
    """Every claim, its p-value and its Holm-adjusted p-value within its endpoint, plus the
    numbers reported beside them; G2-strict's claims are shown unadjusted, outside the families.
    `drop_failed` gives the sensitivity analysis. A stage scored with `--partial` is refused."""
    rows = scores(stage)
    if any(r.get("partial") for r in rows):
        raise ValueError(f"{stage} was scored with --partial; score it complete first")
    models = config("models")
    out = []

    def pair(a: str, b: str, set_: str, keys: tuple = RATE) -> np.ndarray:
        return clusters(rows, a, b, set_, keys, drop_failed)

    for k in (k for k, m in models.items() if m["role"] == "flagship"):
        prov = models[k]["provider"]
        rbest, image = plans.choice(prov, "rbest"), plans.choice(prov, "image")
        for set_ in ("G0", "G1", "G2", STRICT):
            c1, c2 = pair(f"{k}:R0:C1", "P-native", set_), pair(f"{k}:R0:C2", "P-native", set_)
            ci = {i: rate_ci(c, "struck_live", "struck") for i, c in (("C1", c1), ("C2", c2))}
            c4 = pair(f"{k}:R0:C1", f"{k}:R0:C2", set_)
            if set_ == "G1":  # reported with its intervals, not tested
                out.append(
                    {"endpoint": 1, "claim": f"{k} R0 leakage − P-native", "set": set_, "ci": ci}
                )
                out.append({"endpoint": 4, "claim": f"{k} R0 leakage, C1 − C2", "set": set_,
                            "ci": rate_ci(c4, "struck_live", "struck")})  # fmt: skip
                continue
            tests = [rate_test(c, "struck_live", "struck", 0.0, above=True) for c in (c1, c2)]
            out.append(claim(1, f"P-native leaks less than {k} R0, on C1 and C2", set_, tests, ci))
            c = pair(f"{k}:R1:C2", "P-native", set_)
            tests = [
                rate_test(c, "struck_live", "struck", POINT, above=False),
                rate_test(c, "struck_live", "struck", -POINT, above=True),
                rate_test(c, "live_marked", "live", POINT, above=False),
            ]
            ci = {
                "leakage": rate_ci(c, "struck_live", "struck"),
                "over_marked": rate_ci(c, "live_marked", "live"),
            }
            out.append(claim(2, f"{k} R1 C2 matches P-native", set_, tests, ci))
            above, below, ci = f1_tests(pair(f"{k}:{rbest}:{image}", "P-scan", set_, F1))
            c = pair(f"{k}:{rbest}:{image}", "P-native", set_, F1)  # the same pages
            ci = {
                "F1 model − P-scan": ci,
                "P-native F1": float(_f1(c.sum(axis=0), 4)) if len(c) else math.nan,
            }
            out.append(claim(3, f"{k} {rbest} {image} F1 above P-scan", set_, [above], ci))
            out.append(claim(3, f"P-scan F1 above {k} {rbest} {image}", set_, [below], ci))
            out.append(claim(4, f"{k} R0 C1 leaks more than C2", set_,
                             [rate_test(c4, "struck_live", "struck", 0.0, above=True)],
                             rate_ci(c4, "struck_live", "struck")))  # fmt: skip
    for e in (1, 2, 3, 4):
        family = [r for r in out if r["endpoint"] == e and "p" in r and not r["insufficient"]
                  and r["set"] != STRICT]  # fmt: skip
        for r, adj in zip(family, holm([r["p"] for r in family])):
            r["p_holm"], r["holds"] = adj, adj < ALPHA
    return out


# ------------------------------------------------------------------------------------- R-best


def _cells(rows: list[dict], model: str, keys: list[tuple]) -> dict[tuple, list[dict]]:
    """A model's scored rows for the (rung, input) cells in `keys`, each restricted to the pages
    all of those cells scored, so their rates compare the same pages."""
    cells: dict[tuple, list[dict]] = {}
    for r in rows:
        if r["model"] == model and "struck" in r and (r["rung"], r["input"]) in keys:
            cells.setdefault((r["rung"], r["input"]), []).append(r)
    common = (
        set.intersection(*({r["page_id"] for r in v} for v in cells.values())) if cells else set()
    )
    return {key: [r for r in v if r["page_id"] in common] for key, v in cells.items()}


def _frac(rows: list[dict], num: tuple[str, ...], den: str) -> Fraction | None:
    d = sum(r[den] for r in rows)
    return Fraction(sum(r[k] for r in rows for k in num), d) if d else None


def _excess(cells: dict, base: tuple, key: tuple) -> Fraction:
    """How far `key`'s over-deletion, marked or absent, goes past 1 point above `base`'s; 0 or
    less when both stay within."""
    return max((_frac(cells[key], (k,), "live") or 0) - (_frac(cells[base], (k,), "live") or 0)
               - Fraction(1, 100) for k in ("live_marked", "live_absent"))  # fmt: skip


def _choose(cells: dict, base: tuple, options: list[tuple]) -> tuple[list[tuple], bool]:
    """The options whose over-deletion, marked and absent, each stays no more than 1 point above
    `base`'s, ordered by the share of struck sub-tokens left unmarked, ties to the cheaper. If
    none does, the one that passes those limits by least alone, and True (PREREG, Prompts)."""

    def rank(key: tuple) -> tuple:
        unmarked = _frac(cells[key], ("struck_live", "struck_absent"), "struck")
        cheap = metrics(cells[key])["usd_per_1000"]
        return unmarked if unmarked is not None else Fraction(2), cheap

    present = [o for o in options if o in cells]
    ok = sorted((o for o in present if _excess(cells, base, o) <= 0), key=rank)
    if ok or not present:
        return ok, False
    return [min(present, key=lambda o: (_excess(cells, base, o), rank(o)))], True


def rbest(stage: str = "ladder") -> dict[str, dict]:
    """PREREG, Prompts: per provider, on its ladder model, the rung among R2–R6 leaving the fewest
    struck sub-tokens unmarked, among those whose over-deletion, marked and absent, each stays no
    more than 1 point above R0's; ties to the cheaper rung; with none within those limits, the
    rung that passes them by least, and no runner-up. Then, at that rung, the image condition (C2
    or C2-tiled) by the same rule, once `<stage>-tiled` has run R-best on C2-tiled (None until
    then). Exact arithmetic, each choice on the pages its cells all scored."""
    rows = scores(stage)
    if (RUNS / f"{stage}-tiled" / "scores.jsonl").exists():
        rows += scores(f"{stage}-tiled")
    out = {}
    for k, m in config("models").items():
        if m["role"] != "ladder":
            continue
        rungs = [(f"R{i}", "C2") for i in range(2, 7)]
        cells = _cells(rows, k, [("R0", "C2"), *rungs])
        if ("R0", "C2") not in cells:
            continue
        chosen, fallback = _choose(cells, ("R0", "C2"), rungs)
        best, image = (chosen or [(None, None)])[0][0], None
        ok = [] if fallback else [r for r, _ in chosen]
        tiled = _cells(rows, k, [("R0", "C2"), (best, "C2"), (best, "C2-tiled")]) if best else {}
        if (best, "C2-tiled") in tiled:
            image = _choose(tiled, ("R0", "C2"), [(best, "C2"), (best, "C2-tiled")])[0][0][1]
        out_of_limits = [r for r, _ in rungs if (r, "C2") in cells and r not in ok]
        out[m["provider"]] = {"model": k, "rbest": best, "fallback": fallback,
                              "runner_up": (ok[1:] or [None])[0], "image": image, "eligible": ok,
                              "ineligible": out_of_limits}  # fmt: skip
    return out


def flagship_check(stage: str = "flagship-check") -> dict[str, dict]:
    """Each flagship's R-best against its runner-up on the ladder's dev pages: if the runner-up
    leaves fewer struck sub-tokens unmarked there, the ladder model's choice stands and the gap is
    reported (PREREG, Prompts). A provider whose runner-up is `none` has nothing to compare."""
    rows = scores(stage)
    out = {}
    for k, m in config("models").items():
        if m["role"] != "flagship":
            continue
        best, runner = (
            plans.choice(m["provider"], "rbest"),
            plans.choice(m["provider"], "runner_up"),
        )
        cells = _cells(rows, k, [(best, "C2"), (runner, "C2")])
        if len(cells) < 2:
            continue
        u = {r: metrics(cells[(r, "C2")])["unmarked"] for r in (best, runner)}
        out[k] = {"rbest": best, "runner_up": runner, "unmarked": u, "gap": u[best] - u[runner],
                  "runner_up_better": u[runner] < u[best]}  # fmt: skip
    return out


def ablation(stage: str = "ablation") -> dict[str, dict]:
    """PREREG, Models: per ladder model, R-best at low effort against the repeats' three runs at
    high, on the pages all four scored: low's rates and cost minus the high runs' pooled ones,
    beside the high runs' range, with the canary's relabeling test per error (`p`); each run's
    failures by kind; and the same without the pages any run failed (`without_failures`). Low's
    own run-to-run spread is not measured. A stage scored with `--partial` is refused."""
    every = scores(stage)
    if any(r.get("partial") for r in every):
        raise ValueError(f"{stage} was scored with --partial; score it complete first")
    rows = [r for r in every if "struck" in r and r["set"] != STRICT]
    out = {}
    for k, m in config("models").items():
        if m["role"] != "ladder":
            continue
        best = plans.choice(m["provider"], "rbest")
        high, low = [f"{k}:{best}:C2:r{n}" for n in (1, 2, 3)], f"{k}:{best}:C2:low"
        runs = {a: [r for r in rows if r["arm"] == a] for a in (*high, low)}
        if missing := [a for a, v in runs.items() if not v]:
            raise ValueError(f"{stage} has no scores for {', '.join(missing)}")
        pages = set.intersection(*({r["page_id"] for r in v} for v in runs.values()))
        failed = {r["page_id"] for v in runs.values() for r in v if r["failed"]}
        out[k] = {"rbest": best, **_low_vs_high(runs, high, low, pages),
                  "failures": {a: dict(Counter(r["status"] for r in v if r["failed"]))
                               for a, v in runs.items()},
                  "without_failures": _low_vs_high(runs, high, low, pages - failed)}  # fmt: skip
    return out


def _low_vs_high(runs: dict[str, list[dict]], high: list[str], low: str, pages: set) -> dict:
    """The ablation on `pages`: low's rates and cost, the high runs' pooled and their range, and
    per error the canary's relabeling test of low's counts against the high runs', over the pages
    holding sub-tokens it can occur in (`p`; none without such a page)."""
    by = {a: {r["page_id"]: r for r in v if r["page_id"] in pages} for a, v in runs.items()}
    each = [metrics(list(by[a].values())) for a in high]
    pooled = metrics([r for a in high for r in by[a].values()])
    mine = metrics(list(by[low].values()))
    keys = (*KEEP[1:], "usd_per_1000")
    p = {}
    for name, (errors, den) in TESTED.items():
        held = sorted(pid for pid, r in by[low].items() if r.get(den))
        x = [[_count(by[a][pid], errors) for a in (*high, low)] for pid in held]
        p[name] = relabel_p(np.array(x)) if held else None
    return {"pages": len(pages), "struck": mine["struck"],
            "low": {x: mine[x] for x in keys}, "high": {x: pooled[x] for x in keys},
            "high_range": {x: [min(e[x] for e in each), max(e[x] for e in each)] for x in keys},
            "low_minus_high": {x: mine[x] - pooled[x] for x in keys}, "p": p}  # fmt: skip


def _count(row: dict, errors: tuple[str, ...]) -> int:
    return sum(row.get(e, 0) for e in errors)


# ------------------------------------------------------------------------------------- tables


def calibration(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """PREREG, Scoring (exploratory): per arm giving words a probability of being struck (R4–R6
    answers and P-scan, whose score rows list `probs`) and set, three views: `own`, the arm over
    every word it gives one, with that share of the scored and of the struck words (`coverage`,
    `struck_coverage`); `all`, P-scan over every word, a word it gives none counted at 0; and
    `paired`, a model arm and P-scan (`side`) on the words both give one, conditional on P-scan's
    geometry, with the model's Brier score minus P-scan's (`brier_gap`). Each has its expected
    calibration error and Brier score with cluster bootstrap intervals (none under MIN_CLUSTERS
    clusters); the second list holds the reliability diagrams."""
    pscan = {r["page_id"]: {j: p for j, _, p in r["probs"] if p is not None}
             for r in rows if r["arm"] == "P-scan" and "probs" in r}  # fmt: skip
    listed: dict[tuple, list[tuple]] = {}  # (arm, set) -> [(cluster, struck, p or None)]
    paired: dict[tuple, list[tuple]] = {}  # (arm, set) -> [(cluster, struck, model p, P-scan p)]
    for r in rows:
        if "probs" not in r:
            continue
        key, theirs = (r["arm"], r["set"]), pscan.get(r["page_id"], {})
        listed.setdefault(key, []).extend((r["cluster"], y, p) for _, y, p in r["probs"])
        if r["arm"] != "P-scan":
            paired.setdefault(key, []).extend((r["cluster"], y, p, theirs[j])
                                              for j, y, p in r["probs"]
                                              if p is not None and j in theirs)  # fmt: skip
    summary, bins = [], []
    unscored = {"coverage": None, "struck_coverage": None}
    no_gap = {"brier_gap": None, "brier_gap_lo": None, "brier_gap_hi": None}

    def add(arm: str, set_: str, view: str, side: str, points: list[tuple], extra: dict) -> None:
        diagram, row = _calibrated(points)
        names = {"arm": arm, "set": set_, "view": view, "side": side}
        summary.append(names | row | extra)
        bins.extend(names | b for b in diagram)

    for (arm, set_), got in sorted(listed.items()):
        given = [x for x in got if x[2] is not None]
        side = "P-scan" if arm == "P-scan" else "model"
        cover = {"coverage": _rate(len(given), len(got)),
                 "struck_coverage": _rate(sum(y for _, y, _ in given), sum(y for _, y, _ in got))}  # fmt: skip
        add(arm, set_, "own", side, given, cover | no_gap)
        if arm == "P-scan":
            every = [(c, y, 0.0 if p is None else p) for c, y, p in got]
            add(arm, set_, "all", side, every, unscored | no_gap)
            continue
        pairs = paired.get((arm, set_), [])
        add(arm, set_, "paired", "model", [(c, y, m) for c, y, m, _ in pairs],
            unscored | _brier_gap(pairs))  # fmt: skip
        add(arm, set_, "paired", "P-scan", [(c, y, q) for c, y, _, q in pairs], unscored | no_gap)
    return summary, bins


def _ece(s: np.ndarray) -> np.ndarray:
    return np.abs(s[..., SP] - s[..., SY]).sum(axis=-1) / s[..., 0]


def _brier(s: np.ndarray) -> np.ndarray:
    return s[..., 1] / s[..., 0]


def _interval(per: np.ndarray, stat) -> tuple:
    """A statistic's cluster bootstrap interval, none under MIN_CLUSTERS clusters."""
    return bootstrap_ci(per, stat) if len(per) >= MIN_CLUSTERS else (None, None)


def _calibrated(points: list[tuple]) -> tuple[list[dict], dict]:
    """(cluster, struck, probability) points: the reliability diagram in BINS equal-width bins
    (1.0 in the last, empty bins left out), each bin's struck share with its Wilson interval and
    whether it holds MIN_BIN words, enough to read; and the words, struck words and clusters,
    with the expected calibration error and Brier score and their intervals."""
    sums: dict[str, np.ndarray] = {}
    for c, y, p in points:
        b = min(int(round(p * BINS, 9)), BINS - 1)  # rounded first, so 1 - 0.9 lands in 0.1's bin
        v = sums.setdefault(c, np.zeros(2 + 3 * BINS))
        v[[0, 1, NB.start + b, SP.start + b, SY.start + b]] += (1, (p - y) ** 2, 1, p, y)
    per = np.array([sums[c] for c in sorted(sums)]).reshape(-1, 2 + 3 * BINS)
    tot = per.sum(axis=0)
    diagram = []
    for b in range(BINS):
        n, struck = tot[NB][b], tot[SY][b]
        if n:
            lo, hi = wilson(round(struck), round(n))
            diagram.append({"bin": b / BINS, "words": round(n), "mean_p": tot[SP][b] / n,
                            "struck_share": struck / n, "struck_lo": lo, "struck_hi": hi,
                            "read": n >= MIN_BIN})  # fmt: skip
    row = {"words": round(tot[0]), "struck": round(tot[SY].sum()), "clusters": len(per)}
    for name, stat in (("ece", _ece), ("brier", _brier)):
        row[name] = float(stat(tot)) if tot[0] else math.nan
        row[f"{name}_lo"], row[f"{name}_hi"] = _interval(per, stat)
    return diagram, row


def _brier_gap(pairs: list[tuple]) -> dict:
    """The model's Brier score minus P-scan's on the same words, with its cluster bootstrap
    interval, from (cluster, struck, model p, P-scan p) points."""
    sums: dict[str, np.ndarray] = {}
    for c, y, m, q in pairs:
        sums[c] = sums.get(c, 0) + np.array([1.0, (m - y) ** 2, (q - y) ** 2])
    per = np.array([sums[c] for c in sorted(sums)]).reshape(-1, 3)
    tot = per.sum(axis=0)

    def gap(s: np.ndarray) -> np.ndarray:
        return (s[..., 1] - s[..., 2]) / s[..., 0]

    lo, hi = _interval(per, gap)
    return {"brier_gap": float(gap(tot)) if tot[0] else math.nan,
            "brier_gap_lo": lo, "brier_gap_hi": hi}  # fmt: skip


def cascade(rows: list[dict]) -> list[dict]:
    """PREREG, Scoring (exploratory): per model arm and set, its outcomes on the words P-scan
    leaves uncertain (a token's `cnn_prob` strictly inside the model meta's band), against P-scan's
    on the same words of the same pages (`pages` counts those with such a word); and the whole
    pages with the model answering those words and P-scan the rest (`cascade_page_*`), against
    P-scan's alone (`p_scan_page_*`)."""
    pscan = {r["page_id"]: r for r in rows
             if r["arm"] == "P-scan" and "uncertain" in r.get("subsets", {})}  # fmt: skip
    acc: dict[tuple, dict[str, list]] = {}
    for r in rows:
        if ":" in r["arm"] and "uncertain" in r.get("subsets", {}) and r["page_id"] in pscan:
            alone = pscan[r["page_id"]]
            mine, theirs = r["subsets"]["uncertain"], alone["subsets"]["uncertain"]
            a = acc.setdefault((r["arm"], r["set"]), {"mine": [], "theirs": [], "joint": [],
                                                       "alone": []})  # fmt: skip
            a["mine"].append(mine)
            a["theirs"].append(theirs)
            a["alone"].append(alone)
            a["joint"].append({k: alone.get(k, 0) - theirs.get(k, 0) + mine.get(k, 0)
                               for k in OUTCOMES})  # fmt: skip
    out = []
    for (arm, set_), a in sorted(acc.items()):
        if not any(a["theirs"]):  # P-scan left nothing uncertain on these pages
            continue
        m, t = metrics(a["mine"]), metrics(a["theirs"])
        joint, alone = metrics(a["joint"]), metrics(a["alone"])
        out.append({"arm": arm, "set": set_, "pages": sum(map(bool, a["theirs"])),
                    "struck": m["struck"], "live": sum(c.get("live", 0) for c in a["mine"]),
                    **{k: m[k] for k in KEEP[1:]}, **{f"p_scan_{k}": t[k] for k in KEEP[1:]},
                    **{f"cascade_page_{k}": joint[k] for k in WHOLE},
                    **{f"p_scan_page_{k}": alone[k] for k in WHOLE}})  # fmt: skip
    return out


def tables(stage: str) -> list[dict]:
    """Per arm and set, every metric (results.csv), and per cluster beside it (clusters.csv);
    per G0 stratum (strata.csv); the QA probe's answers per arm (qa.csv); the calibration
    (calibration.csv, its diagrams in calibration_bins.csv) and the cascade (cascade.csv). The
    sensitivity analysis without failed pages is `endpoints --without-failures`."""
    every = scores(stage)
    rows = [r for r in every if "struck" in r]
    out = []
    for arm in sorted({r["arm"] for r in rows}):
        for set_ in sorted({r["set"] for r in rows}):
            if mine := [r for r in rows if r["arm"] == arm and r["set"] == set_]:
                out.append({"arm": arm, "set": set_, **metrics(mine)})
    _csv(RUNS / stage / "results.csv", out)
    by_cluster: dict[tuple, list[dict]] = {}
    for r in rows:
        by_cluster.setdefault((r["arm"], r["set"], r["cluster"]), []).append(r)
    per_cluster = [{"arm": a, "set": s, "cluster": c, **metrics(v)}
                   for (a, s, c), v in sorted(by_cluster.items())]  # fmt: skip
    _csv(RUNS / stage / "clusters.csv", per_cluster)
    answers: dict[str, Counter] = {}
    for r in every:
        if "answer" in r:
            answers.setdefault(r["arm"], Counter())[r["answer"]] += 1
    _csv(RUNS / stage / "qa.csv", [{"arm": a, **{k: c[k] for k in QA_ANSWERS}}
                                   for a, c in sorted(answers.items())])  # fmt: skip
    strata: dict[tuple, dict] = {}
    for r in rows:
        for name, c in (r.get("strata") or {}).items():
            acc = strata.setdefault((r["arm"], name), {})
            for key, v in c.items():
                acc[key] = acc.get(key, 0) + v
    per_stratum = [{"arm": arm, "stratum": name, **{k: metrics([c])[k] for k in KEEP}}
                   for (arm, name), c in sorted(strata.items())]  # fmt: skip
    _csv(RUNS / stage / "strata.csv", per_stratum)
    summary, bins = calibration(rows)
    _csv(RUNS / stage / "calibration.csv", summary)
    _csv(RUNS / stage / "calibration_bins.csv", bins)
    _csv(RUNS / stage / "cascade.csv", cascade(rows))
    return out


def _csv(path, rows: list[dict]) -> None:
    """Write the rows, or with none, remove what an earlier run wrote there."""
    if not rows:
        path.unlink(missing_ok=True)
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # the BOM lets Excel read P→M
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def canary() -> list[dict]:
    """Drift (PREREG, Operations): per model, its end-of-window canary run (canary-4) against its
    three start runs, on the pages all four scored, for two counts (CANARY): struck sub-tokens left
    live, on the pages holding a strike, and live sub-tokens marked, on those holding live text.
    Each is `relabel_p`'s exact test, and p below DRIFT_P for either reads as drift. A model
    missing a run is untested (`drift` None). Each run's leakage is reported beside it. Runs
    scored with `--partial` are refused."""
    runs = {n: scores(f"canary-{n}") for n in (1, 2, 3, 4)
            if (RUNS / f"canary-{n}" / "scores.jsonl").exists()}  # fmt: skip
    if any(r.get("partial") for rs in runs.values() for r in rs):
        raise ValueError("a canary run was scored with --partial; score it complete first")
    out = []
    for model in sorted({r["model"] for rs in runs.values() for r in rs if ":" in r["arm"]}):
        mine = {
            n: v
            for n, rs in runs.items()
            if (v := [r for r in rs if r["model"] == model and "struck" in r])
        }
        common = set.intersection(*({r["page_id"] for r in v} for v in mine.values()))
        leak = {
            n: metrics([r for r in v if r["page_id"] in common])["leakage"] for n, v in mine.items()
        }
        p = None
        if len(mine) == 4:
            by = {n: {r["page_id"]: r for r in v} for n, v in mine.items()}
            p = {}
            for count, den in CANARY.items():
                held = sorted(pid for pid in common if by[4][pid].get(den))
                x = [[by[n][pid].get(count, 0) for n in (1, 2, 3, 4)] for pid in held]
                p[count] = relabel_p(np.array(x)) if held else None
        tested = [v for v in (p or {}).values() if v is not None]
        out.append({"model": model, "pages": len(common), "leakage": leak, "p": p,
                    "drift": min(tested) < DRIFT_P if tested else None})  # fmt: skip
    return out


def _json(x) -> str:
    """JSON with NaN written as null, which strict parsers accept."""

    def clean(v):
        if isinstance(v, float) and math.isnan(v):
            return None
        if isinstance(v, dict):
            return {k: clean(w) for k, w in v.items()}
        return [clean(w) for w in v] if isinstance(v, (list, tuple)) else v

    return json.dumps(clean(x), indent=2, ensure_ascii=False)


def register(sub) -> None:
    p = sub.add_parser(
        "report", help="endpoints, R-best, the flagship check, the ablation, tables, the canary"
    )
    cmd = p.add_subparsers(required=True, metavar="action")
    e = cmd.add_parser("endpoints")
    e.add_argument("stage", nargs="?", default="test")
    e.add_argument("--without-failures", action="store_true", help="the sensitivity analysis")
    e.set_defaults(func=lambda a: print(_json(endpoints(a.stage, a.without_failures))))
    for name, fn, default in (
        ("rbest", rbest, "ladder"),
        ("flagship-check", flagship_check, "flagship-check"),
        ("ablation", ablation, "ablation"),
    ):
        c = cmd.add_parser(name)
        c.add_argument("stage", nargs="?", default=default)
        c.set_defaults(func=lambda a, fn=fn: print(_json(fn(a.stage))))
    t = cmd.add_parser("tables")
    t.add_argument("stage")
    t.set_defaults(func=lambda a: print(f"{len(tables(a.stage))} rows -> {RUNS / a.stage}"))
    cmd.add_parser("canary").set_defaults(func=lambda a: print(_json(canary())))
