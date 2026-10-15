"""Results (PREREG.md, Primary endpoints, Statistics, Prompts): the four endpoints, R-best and the
flagship check, the results tables and the canary's drift check.

    python -m bench report endpoints [test] [--without-failures]
    python -m bench report rbest [ladder]            # R-best, runner-up and image (ladder-tiled)
    python -m bench report flagship-check            # each flagship's R-best against its runner-up
    python -m bench report tables <stage>            # per arm and set, per G0 stratum -> CSV
    python -m bench report canary                    # drift between each model's canary runs
"""

import csv
import json
import math
from fractions import Fraction

import numpy as np

from bench import plans
from bench.common import RUNS, config, read_jsonl
from bench.stats import bootstrap_ci, f1_sign_flip_p, holm, sign_flip_p

MIN_STRUCK, MIN_CLUSTERS, ALPHA, POINT = 200, 6, 0.025, 0.01
COUNTS = (
    "struck", "struck_live", "struck_marked", "struck_absent", "live", "live_marked",
    "live_absent", "inserted", "inserted_digit", "cer_num", "cer_den", "wer_num", "wer_den",
)  # fmt: skip


def scores(stage: str) -> list[dict]:
    rows = read_jsonl(RUNS / stage / "scores.jsonl")
    if not rows:
        raise FileNotFoundError(
            f"no scores for {stage}; run `python -m bench harness score {stage}`"
        )
    return rows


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
    numbers reported beside them. `drop_failed` gives the sensitivity analysis."""
    rows = scores(stage)
    models = config("models")
    out = []

    def pair(a: str, b: str, set_: str, keys: tuple = RATE) -> np.ndarray:
        return clusters(rows, a, b, set_, keys, drop_failed)

    for k in (k for k, m in models.items() if m["role"] == "flagship"):
        prov = models[k]["provider"]
        rbest, image = plans.choice(prov, "rbest"), plans.choice(prov, "image")
        for set_ in ("G0", "G1", "G2"):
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
        family = [r for r in out if r["endpoint"] == e and "p" in r and not r["insufficient"]]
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


def _choose(cells: dict, base: tuple, options: list[tuple]) -> list[tuple]:
    """The options whose over-deletion, marked and absent, each stays no more than 1 point above
    `base`'s, ordered by the share of struck sub-tokens left unmarked, ties to the cheaper."""
    limits = {
        k: (_frac(cells[base], (k,), "live") or 0) + Fraction(1, 100)
        for k in ("live_marked", "live_absent")
    }

    def rank(key: tuple) -> tuple:
        unmarked = _frac(cells[key], ("struck_live", "struck_absent"), "struck")
        return unmarked if unmarked is not None else Fraction(2), metrics(cells[key])[
            "usd_per_1000"
        ]

    ok = [
        o
        for o in options
        if o in cells and all((_frac(cells[o], (k,), "live") or 0) <= v for k, v in limits.items())
    ]
    return sorted(ok, key=rank)


def rbest(stage: str = "ladder") -> dict[str, dict]:
    """PREREG, Prompts: per provider, on its ladder model, the rung among R2–R6 leaving the fewest
    struck sub-tokens unmarked, among those whose over-deletion, marked and absent, each stays no
    more than 1 point above R0's; ties to the cheaper rung. Then, at that rung, the image
    condition (C2 or C2-tiled) by the same rule, once `<stage>-tiled` has run R-best on C2-tiled.
    Exact arithmetic, each choice on the pages its cells all scored; `rbest` is None when no rung
    qualifies."""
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
        ok = [r for r, _ in _choose(cells, ("R0", "C2"), rungs)]
        best = ok[0] if ok else None
        images = []
        if best:
            pair = [(best, "C2"), (best, "C2-tiled")]
            images = [
                i for _, i in _choose(_cells(rows, k, [("R0", "C2"), *pair]), ("R0", "C2"), pair)
            ]
        out[m["provider"]] = {"model": k, "rbest": best, "runner_up": (ok[1:] or [None])[0],
                              "image": (images or [None])[0], "eligible": ok,
                              "ineligible": [r for r, _ in rungs if (r, "C2") in cells and r not in ok]}  # fmt: skip
    return out


def flagship_check(stage: str = "flagship-check") -> dict[str, dict]:
    """Each flagship's R-best against its runner-up on the ladder's dev pages: if the runner-up
    leaves fewer struck sub-tokens unmarked there, the ladder model's choice stands and the gap is
    reported (PREREG, Prompts)."""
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


# ------------------------------------------------------------------------------------- tables


def tables(stage: str) -> list[dict]:
    """Per arm and set, every metric (results.csv); per G0 stratum (strata.csv). The sensitivity
    analysis without failed pages is `endpoints --without-failures`."""
    rows = [r for r in scores(stage) if "struck" in r]
    out = []
    for arm in sorted({r["arm"] for r in rows}):
        for set_ in sorted({r["set"] for r in rows}):
            if mine := [r for r in rows if r["arm"] == arm and r["set"] == set_]:
                out.append({"arm": arm, "set": set_, **metrics(mine)})
    _csv(RUNS / stage / "results.csv", out)
    strata: dict[tuple, dict] = {}
    for r in rows:
        for name, c in (r.get("strata") or {}).items():
            acc = strata.setdefault((r["arm"], name), {})
            for key, v in c.items():
                acc[key] = acc.get(key, 0) + v
    keep = ("struck", "leakage", "unmarked", "over_marked", "over_absent", "f1")
    _csv(RUNS / stage / "strata.csv", [{"arm": arm, "stratum": name, **{k: metrics([c])[k] for k in keep}}
                                       for (arm, name), c in sorted(strata.items())])  # fmt: skip
    return out


def _csv(path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # the BOM lets Excel read P→M
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def canary() -> list[dict]:
    """Drift: a model's end-of-window canary leakage outside the range of its three start runs,
    over the runs the model took part in, on the pages all of them scored."""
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
        start = [x for n, x in leak.items() if n < 4 and math.isfinite(x)]
        end = leak.get(4, math.nan)
        drift = bool(start) and math.isfinite(end) and not min(start) <= end <= max(start)
        out.append({"model": model, "pages": len(common), "leakage": leak, "drift": drift})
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
    p = sub.add_parser("report", help="endpoints, R-best, the flagship check, tables, the canary")
    cmd = p.add_subparsers(required=True, metavar="action")
    e = cmd.add_parser("endpoints")
    e.add_argument("stage", nargs="?", default="test")
    e.add_argument("--without-failures", action="store_true", help="the sensitivity analysis")
    e.set_defaults(func=lambda a: print(_json(endpoints(a.stage, a.without_failures))))
    for name, fn, default in (
        ("rbest", rbest, "ladder"),
        ("flagship-check", flagship_check, "flagship-check"),
    ):
        c = cmd.add_parser(name)
        c.add_argument("stage", nargs="?", default=default)
        c.set_defaults(func=lambda a, fn=fn: print(_json(fn(a.stage))))
    t = cmd.add_parser("tables")
    t.add_argument("stage")
    t.set_defaults(func=lambda a: print(f"{len(tables(a.stage))} rows -> {RUNS / a.stage}"))
    cmd.add_parser("canary").set_defaults(func=lambda a: print(_json(canary())))
