"""metrics.json: both models on the same crops, and the ROADMAP's rule for beating the shipped model,
fixed on 11/4 before any run.

A model calls a crop struck at p >= p_hi and leaves it unsure strictly between p_lo and p_hi. hwg's
validation crops are reported by source and class, never pooled across sources (val is 96%
synthetic), with a per-writer breakdown and AUC by source; printed's are pooled, with each stratum
(G0's strike types E1-E6, styles S1-S7 and live decoys N2, N2b, N3).
"""

from typing import Any

import numpy as np

Scores = dict[str, np.ndarray]  # model name -> each crop's p, in row order


def auc(struck: np.ndarray, clean: np.ndarray) -> float | None:
    """The chance a struck crop scores above a clean one, a tie counting half; None without both."""
    if not len(struck) or not len(clean):
        return None
    _, inverse, counts = np.unique(
        np.concatenate([struck, clean]), return_inverse=True, return_counts=True
    )
    ranks = (np.cumsum(counts) - (counts - 1) / 2)[inverse]
    u = ranks[: len(struck)].sum() - len(struck) * (len(struck) + 1) / 2
    return round(float(u / (len(struck) * len(clean))), 4)


def group(scores: Scores, mask: np.ndarray, p_lo: float, p_hi: float) -> dict[str, Any]:
    """How many crops the mask picks, and each model's share of them at p >= p_hi and unsure."""
    out: dict[str, Any] = {"n": int(mask.sum()), "at_p_hi": {}, "between": {}}
    for model, p in scores.items():
        if out["n"]:
            out["at_p_hi"][model] = round(float((p[mask] >= p_hi).mean()), 4)
            out["between"][model] = round(float(((p[mask] > p_lo) & (p[mask] < p_hi)).mean()), 4)
    return out


def _by_class(scores: Scores, rows_mask: np.ndarray, struck: np.ndarray, p_lo, p_hi) -> dict:
    return {
        "struck": group(scores, rows_mask & struck, p_lo, p_hi),
        "clean": group(scores, rows_mask & ~struck, p_lo, p_hi),
    }


def hwg_val(rows: list[dict[str, Any]], scores: Scores, p_lo: float, p_hi: float) -> dict:
    source = np.array([r["source"] for r in rows])
    writer = np.array([r["writer"] for r in rows])
    struck = np.array([r["label"] == "struck" for r in rows], dtype=bool)
    by_source = {}
    for s in sorted(set(source)):
        here = source == s
        by_source[s] = {
            **_by_class(scores, here, struck, p_lo, p_hi),
            "auc": {m: auc(p[here & struck], p[here & ~struck]) for m, p in scores.items()},
        }
    by_writer = {
        w: {
            s: _by_class(scores, (writer == w) & (source == s), struck, p_lo, p_hi)
            for s in sorted(set(source[writer == w]))
        }
        for w in sorted(set(writer))
    }
    return {"by_source": by_source, "by_writer": by_writer}


def printed(rows: list[dict[str, Any]], scores: Scores, p_lo: float, p_hi: float) -> dict:
    struck = np.array([r["label"] == "struck" for r in rows], dtype=bool)
    every = np.ones(len(rows), dtype=bool)
    strata = sorted({s for r in rows for s in r["strata"]})
    return {
        "pooled": {
            **_by_class(scores, every, struck, p_lo, p_hi),
            "auc": {m: auc(p[struck], p[~struck]) for m, p in scores.items()},
        },
        "by_stratum": {
            s: group(scores, np.array([s in r["strata"] for r in rows], dtype=bool), p_lo, p_hi)
            for s in strata
        },
    }


def _counts(rows, scores, p_hi, keep) -> dict[str, int]:
    """n crops `keep` picks, and how many of them each model calls struck."""
    mask = np.array([keep(r) for r in rows], dtype=bool)
    return {"n": int(mask.sum()), **{m: int((p[mask] >= p_hi).sum()) for m, p in scores.items()}}


def _part(c: dict[str, int], holds) -> dict[str, Any]:
    """One clause on one set of crops; holds is None when there is no new model or no crop."""
    out: dict[str, Any] = {**c, "new": c.get("new"), "change_points": None, "holds": None}
    if c["n"] and c.get("new") is not None:
        out["change_points"] = round(100 * (c["new"] - c["shipped"]) / c["n"], 2)
        out["holds"] = bool(holds(c["new"] - c["shipped"], c["n"]))
    return out


def _all(parts: list[dict[str, Any]]) -> bool | None:
    verdicts = [p["holds"] for p in parts]
    return None if None in verdicts else all(verdicts)


def rule(
    val_rows: list[dict[str, Any]],
    val: Scores,
    printed_rows: list[dict[str, Any]],
    printed_scores: Scores,
    p_hi: float,
) -> dict[str, Any]:
    """Each clause with the crops it counts (n, and how many each model calls struck) and whether
    it holds, by exact counts: 0.5 points of n is n / 200 crops."""

    def hwg(source: str, label: str) -> dict[str, int]:
        return _counts(val_rows, val, p_hi, lambda r: r["source"] == source and r["label"] == label)

    def pooled(label: str) -> dict[str, int]:
        return _counts(printed_rows, printed_scores, p_hi, lambda r: r["label"] == label)

    clauses: dict[str, Any] = {
        "handwriting_recall": {
            "clause": "recall on real strikes is higher than the shipped model's, in each source",
            **{s: _part(hwg(s, "struck"), lambda d, n: d > 0) for s in ("written", "gobo")},
        },
        "handwriting_false_struck": {
            "clause": "the share of real clean words called struck rises by at most 0.5 points, "
            "in each source",
            **{
                s: _part(hwg(s, "clean"), lambda d, n: 200 * d <= n)
                for s in ("written", "synthetic")
            },
        },
        "print_recall": {
            "clause": "recall on printed struck words falls by at most 1 point, pooled",
            **_part(pooled("struck"), lambda d, n: -100 * d <= n),
        },
        "print_false_struck": {
            "clause": "the share of printed live words called struck rises by at most 1 point, "
            "pooled",
            **_part(pooled("clean"), lambda d, n: 100 * d <= n),
        },
    }
    for c in clauses.values():
        if "holds" not in c:
            c["holds"] = _all([v for v in c.values() if isinstance(v, dict)])
    clauses["beats"] = _all(list(clauses.values()))
    return clauses
