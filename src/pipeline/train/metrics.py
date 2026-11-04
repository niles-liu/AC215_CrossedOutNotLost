"""metrics.json: both models on the same crops, and the ROADMAP's rule for beating the shipped model,
fixed on 11/4 before any run.

A model calls a crop struck at p >= p_hi and leaves it unsure strictly between p_lo and p_hi. hwg's
validation crops are reported by source and class, never pooled across sources (val is 96%
synthetic), with a per-writer breakdown and AUC by source; printed's are pooled, with each stratum
(G0's strike types E1-E6, styles S1-S7 and live decoys N2, N2b, N3).
"""

from collections.abc import Callable, Iterable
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


Holds = Callable[[int, int], bool]  # (change in crops called struck, n) -> whether it holds


def _part(scores: Scores, mask: np.ndarray, p_hi: float, holds: Holds) -> dict[str, Any]:
    """The crops the mask picks, how many each model calls struck, and whether the clause holds
    on them: None with no new model or no crop."""
    n = int(mask.sum())
    called = {m: int((p[mask] >= p_hi).sum()) for m, p in scores.items()}
    change = called["new"] - called["shipped"] if n and "new" in called else None
    return {
        "n": n,
        "shipped": called["shipped"],
        "new": called.get("new"),
        "change_points": None if change is None else round(100 * change / n, 2),
        "holds": None if change is None else holds(change, n),
    }


def _all(verdicts: Iterable[bool | None]) -> bool | None:
    """False if any clause fails, else None if one can't be told, else True."""
    verdicts = list(verdicts)
    return False if False in verdicts else None if None in verdicts else True


def rule(
    val_rows: list[dict[str, Any]],
    val: Scores,
    printed_rows: list[dict[str, Any]],
    printed_scores: Scores,
    p_hi: float,
) -> dict[str, Any]:
    """Each clause with the crops it counts (n, and how many each model calls struck) and whether
    it holds, by exact counts: 0.5 points of n is n / 200 crops."""
    source = np.array([r["source"] for r in val_rows])
    struck = np.array([r["label"] == "struck" for r in val_rows], dtype=bool)
    printed_struck = np.array([r["label"] == "struck" for r in printed_rows], dtype=bool)

    def per_source(text: str, label: bool, sources: tuple[str, str], holds: Holds) -> dict:
        parts = {s: _part(val, (source == s) & (struck == label), p_hi, holds) for s in sources}
        return {"clause": text, **parts, "holds": _all(p["holds"] for p in parts.values())}

    def pooled(text: str, label: bool, holds: Holds) -> dict:
        return {"clause": text, **_part(printed_scores, printed_struck == label, p_hi, holds)}

    clauses = {
        "handwriting_recall": per_source(
            "recall on real strikes is higher than the shipped model's, in each source",
            True,
            ("written", "gobo"),
            lambda d, n: d > 0,
        ),
        "handwriting_false_struck": per_source(
            "the share of real clean words called struck rises by at most 0.5 points, "
            "in each source",
            False,
            ("written", "synthetic"),
            lambda d, n: 200 * d <= n,
        ),
        "print_recall": pooled(
            "recall on printed struck words falls by at most 1 point, pooled",
            True,
            lambda d, n: -100 * d <= n,
        ),
        "print_false_struck": pooled(
            "the share of printed live words called struck rises by at most 1 point, pooled",
            False,
            lambda d, n: 100 * d <= n,
        ),
    }
    return {**clauses, "beats": _all(c["holds"] for c in clauses.values())}
