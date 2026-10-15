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
from bench.stats import bootstrap_ci, f1_sign_flip_p, holm, sign_flip_p

MIN_STRUCK, MIN_CLUSTERS, ALPHA, POINT = 200, 6, 0.025, 0.01
DRIFT_P = 0.05  # the canary's two-sided test (PREREG, Operations)
STRICT = "G2-strict"
QA_ANSWERS = ("live", "struck", "both", "neither", "failed")
BINS = 10  # the reliability diagrams' equal-width bins
KEEP = ("struck", "leakage", "unmarked", "over_marked", "over_absent", "f1")  # a subset's metrics
OUTCOMES = ("struck", "struck_live", "struck_marked", "struck_absent",
            "live", "live_live", "live_marked", "live_absent")  # fmt: skip
WHOLE = ("leakage", "over_marked", "f1")  # the cascade's whole-page metrics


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
    high, on the pages all four scored: low's rates minus the high runs' pooled ones, beside the
    high runs' range (low's own run-to-run spread is not measured)."""
    rows = [r for r in scores(stage) if "struck" in r and r["set"] != STRICT]
    out = {}
    for k, m in config("models").items():
        if m["role"] != "ladder":
            continue
        best = plans.choice(m["provider"], "rbest")
        high, low = [f"{k}:{best}:C2:r{n}" for n in (1, 2, 3)], f"{k}:{best}:C2:low"
        runs = {a: [r for r in rows if r["arm"] == a] for a in (*high, low)}
        if not all(runs.values()):
            continue
        common = set.intersection(*({r["page_id"] for r in v} for v in runs.values()))
        runs = {a: [r for r in v if r["page_id"] in common] for a, v in runs.items()}
        each = [metrics(runs[a]) for a in high]
        pooled, mine = metrics([r for a in high for r in runs[a]]), metrics(runs[low])
        keys = KEEP[1:]
        out[k] = {"rbest": best, "pages": len(common), "low": {x: mine[x] for x in keys},
                  "high": {x: pooled[x] for x in keys},
                  "high_range": {x: [min(e[x] for e in each), max(e[x] for e in each)]
                                 for x in keys},
                  "low_minus_high": {x: mine[x] - pooled[x] for x in keys}}  # fmt: skip
    return out


# ------------------------------------------------------------------------------------- tables


def calibration(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """PREREG, Scoring (exploratory): per arm whose answers give each word a probability of being
    struck (R4–R6) and set, over the words both it and P-scan gave one on the same pages (P-scan's
    candidates), each side's expected calibration error and Brier score, and its reliability
    diagram: per tenth of probability, the words, their mean probability and the share struck.
    `model_words` and `p_scan_words` count the words each side gave a probability on those pages."""
    pscan = {r["page_id"]: {j: p for j, _, p in r["probs"]}
             for r in rows if r["arm"] == "P-scan" and "probs" in r}  # fmt: skip
    pairs: dict[tuple, list[tuple]] = {}  # (arm, set) -> [(struck, model p, P-scan p)]
    cover: dict[tuple, Counter] = {}
    for r in rows:
        if ":" in r["arm"] and "probs" in r and (theirs := pscan.get(r["page_id"])) is not None:
            key = (r["arm"], r["set"])
            pairs.setdefault(key, []).extend(
                (y, p, theirs[j]) for j, y, p in r["probs"] if j in theirs
            )
            cover.setdefault(key, Counter()).update(
                {"model_words": len(r["probs"]), "p_scan_words": len(theirs)}
            )
    summary, bins = [], []
    for (arm, set_), got in sorted(pairs.items()):
        if not got:
            continue
        row = {"arm": arm, "set": set_, "words": len(got), "struck": sum(y for y, _, _ in got),
               **cover[(arm, set_)]}  # fmt: skip
        for side, at, prefix in (("model", 1, ""), ("P-scan", 2, "p_scan_")):
            points = [(x[0], x[at]) for x in got]
            diagram, row[f"{prefix}ece"], row[f"{prefix}brier"] = _reliability(points)
            bins += [{"arm": arm, "set": set_, "side": side, **b} for b in diagram]
        summary.append(row)
    return summary, bins


def _reliability(points: list[tuple[int, float]]) -> tuple[list[dict], float, float]:
    """(struck, probability) points: the reliability diagram in BINS equal-width bins (1.0 in the
    last, empty bins left out), the expected calibration error and the Brier score."""
    by: dict[int, list[tuple[int, float]]] = {}
    for y, p in points:  # rounded first, so 1 - 0.9 lands in the tenth it names
        by.setdefault(min(int(round(p * BINS, 9)), BINS - 1), []).append((y, p))
    diagram = [{"bin": b / BINS, "words": len(v), "mean_p": sum(p for _, p in v) / len(v),
                "struck_share": sum(y for y, _ in v) / len(v)}
               for b, v in sorted(by.items())]  # fmt: skip
    n = len(points)
    ece = sum(d["words"] * abs(d["mean_p"] - d["struck_share"]) for d in diagram) / n
    return diagram, ece, sum((p - y) ** 2 for y, p in points) / n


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
    """Drift (PREREG, Operations): per model, its end-of-window canary run against the mean of its
    start runs, page by page (struck sub-tokens left live), by a two-sided sign-flip test over the
    pages all its runs scored that hold a strike; p below DRIFT_P reads as drift. Each run's
    leakage is reported beside it. (With three start runs and no drift, an end run falls outside
    their range half the time, so the range alone is no test.)"""
    runs = {n: scores(f"canary-{n}") for n in (1, 2, 3, 4)
            if (RUNS / f"canary-{n}" / "scores.jsonl").exists()}  # fmt: skip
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
        starts, p = [n for n in (1, 2, 3) if n in mine], None
        if 4 in mine and starts:
            by = {n: {r["page_id"]: r for r in mine[n]} for n in (*starts, 4)}
            pages = sorted(pid for pid in common if by[4][pid]["struck"])
            base = {pid: np.mean([by[n][pid]["struck_live"] for n in starts]) for pid in pages}
            d = np.array([by[4][pid]["struck_live"] - base[pid] for pid in pages])
            p = min(1.0, 2 * min(sign_flip_p(d), sign_flip_p(-d)))
        out.append({"model": model, "pages": len(common), "leakage": leak, "p": p,
                    "drift": p is not None and p < DRIFT_P})  # fmt: skip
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
