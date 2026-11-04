"""metrics.json: both models on the same crops, and ROADMAP.md's rules for beating the shipped model.

A model calls a crop struck at p >= its p_hi and leaves it unsure strictly between its p_lo and p_hi;
each model is judged at its own thresholds. hwg's crops are reported by source and class, never
pooled across sources (val is 96% synthetic), with a per-writer breakdown and AUC by source;
printed's are pooled, with each stratum (G0's strike types E1-E6, styles S1-S7 and live decoys N2,
N2b, N3). Recipe 2's rule judges the new model at its calibrated p_hi against the shipped model at
0.85, as it ships; recipe 1's rule (both at 0.85) is reported beside it.
"""

import math
from collections.abc import Callable, Iterable
from typing import Any

import numpy as np
from pdf_strikethrough import calibration

Scores = dict[str, np.ndarray]  # model name -> each crop's p, in row order
Thresholds = dict[str, tuple[float, float]]  # model name -> (p_lo, p_hi)
ALPHA = 0.05  # the package's training script's: p_hi a 95% recall floor on crops like the held-out
DECOYS = ("N2", "N3")  # N2b's words carry N2 too


def calibrate(struck: np.ndarray, clean: np.ndarray) -> tuple[float, float]:
    """The package's thresholds (training/train_strikenet.py) from held-out scores, unrounded:
    p_hi the split-conformal threshold on the struck crops at ALPHA, p_lo the clean crops'
    1 - ALPHA quantile, at most p_hi. Refuses too few struck crops, which would set p_hi to 0 and
    call every crop struck."""
    alpha = ALPHA
    if len(struck) < math.ceil(1 / alpha) - 1 or not len(clean):
        raise ValueError(
            f"{len(struck)} struck and {len(clean)} clean crops; alpha {alpha} needs at least "
            f"{math.ceil(1 / alpha) - 1} struck and 1 clean"
        )
    p_hi = calibration.conformal_threshold(struck, alpha=alpha)
    return min(float(np.quantile(clean, 1 - alpha)), p_hi), p_hi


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


def group(scores: Scores, mask: np.ndarray, at: Thresholds) -> dict[str, Any]:
    """How many crops the mask picks, and each model's share of them called struck (p >= its p_hi)
    and left unsure (strictly between its p_lo and p_hi)."""
    out: dict[str, Any] = {"n": int(mask.sum()), "at_p_hi": {}, "between": {}}
    for model, p in scores.items():
        if out["n"]:
            p_lo, p_hi = at[model]
            out["at_p_hi"][model] = round(float((p[mask] >= p_hi).mean()), 4)
            out["between"][model] = round(float(((p[mask] > p_lo) & (p[mask] < p_hi)).mean()), 4)
    return out


def _by_class(scores: Scores, rows_mask: np.ndarray, struck: np.ndarray, at: Thresholds) -> dict:
    return {
        "struck": group(scores, rows_mask & struck, at),
        "clean": group(scores, rows_mask & ~struck, at),
    }


def hwg_part(rows: list[dict[str, Any]], scores: Scores, at: Thresholds) -> dict:
    """hwg crops by source and class, with AUC by source, and by writer."""
    source = np.array([r["source"] for r in rows])
    writer = np.array([r["writer"] for r in rows])
    struck = np.array([r["label"] == "struck" for r in rows], dtype=bool)
    by_source = {}
    for s in sorted(set(source)):
        here = source == s
        by_source[s] = {
            **_by_class(scores, here, struck, at),
            "auc": {m: auc(p[here & struck], p[here & ~struck]) for m, p in scores.items()},
        }
    by_writer = {
        w: {
            s: _by_class(scores, (writer == w) & (source == s), struck, at)
            for s in sorted(set(source[writer == w]))
        }
        for w in sorted(set(writer))
    }
    return {"by_source": by_source, "by_writer": by_writer}


def printed(rows: list[dict[str, Any]], scores: Scores, at: Thresholds) -> dict:
    struck = np.array([r["label"] == "struck" for r in rows], dtype=bool)
    every = np.ones(len(rows), dtype=bool)
    strata = sorted({s for r in rows for s in r["strata"]})
    return {
        "pooled": {
            **_by_class(scores, every, struck, at),
            "auc": {m: auc(p[struck], p[~struck]) for m, p in scores.items()},
        },
        "by_stratum": {
            s: group(scores, np.array([s in r["strata"] for r in rows], dtype=bool), at)
            for s in strata
        },
    }


Holds = Callable[[int, int, int], bool]  # (crops the new model calls struck, the shipped, n)


def _part(scores: Scores, mask: np.ndarray, p_hi: dict[str, float], holds: Holds) -> dict:
    """The crops the mask picks, how many each model calls struck at its p_hi, and whether the
    clause holds on them: None with no new model or no crop."""
    n = int(mask.sum())
    called = {m: int((p[mask] >= p_hi[m]).sum()) for m, p in scores.items()}
    told = n and "new" in called
    change = called["new"] - called["shipped"] if told else None
    return {
        "n": n,
        "shipped": called["shipped"],
        "new": called.get("new"),
        "change_points": None if change is None else round(100 * change / n, 2),
        "holds": holds(called["new"], called["shipped"], n) if told else None,
    }


def _all(verdicts: Iterable[bool | None]) -> bool | None:
    """False if any clause fails, else None if one can't be told, else True."""
    verdicts = list(verdicts)
    return False if False in verdicts else None if None in verdicts else True


class _Crops:
    def __init__(self, val_rows: list[dict[str, Any]], printed_rows: list[dict[str, Any]]) -> None:
        self.source = np.array([r["source"] for r in val_rows])
        self.struck = np.array([r["label"] == "struck" for r in val_rows], dtype=bool)
        self.printed_struck = np.array([r["label"] == "struck" for r in printed_rows], dtype=bool)
        self.decoy = np.array([any(s in DECOYS for s in r["strata"]) for r in printed_rows])


def rule(
    val_rows: list[dict[str, Any]],
    val: Scores,
    printed_rows: list[dict[str, Any]],
    printed_scores: Scores,
    p_hi: dict[str, float],
) -> dict[str, Any]:
    """Recipe 2's rule (ROADMAP.md), each model at its p_hi in `p_hi` (the new model's calibrated,
    the shipped model's 0.85 as it ships): each clause with the crops it counts and whether it
    holds, by exact counts. 1 point of n is n / 100 crops."""
    c = _Crops(val_rows, printed_rows)

    def per_source(label: bool, sources: tuple[str, ...], holds: Holds) -> dict[str, dict]:
        return {s: _part(val, (c.source == s) & (c.struck == label), p_hi, holds) for s in sources}

    clean = per_source(False, ("written", "synthetic"), lambda new, old, n: new <= old)
    fewer = [p["new"] < p["shipped"] for p in clean.values() if p["holds"] is not None]
    clauses: dict[str, dict[str, Any]] = {
        "handwriting_false_struck": {
            "clause": "no more real clean words called struck in either source, fewer in one",
            **clean,
            "holds": _all(p["holds"] for p in clean.values()) and (any(fewer) if fewer else None),
        },
    }
    caught = per_source(
        True, ("written", "gobo"), lambda new, old, n: new >= old - max(2, math.ceil(0.03 * n))
    )
    clauses["handwriting_recall"] = {
        "clause": "real strikes caught at least the shipped model's less max(2, ceil(3% of n)), "
        "in each source",
        **caught,
        "holds": _all(p["holds"] for p in caught.values()),
    }
    clauses["print_recall"] = {
        "clause": "recall on printed struck words falls by at most 1 point, pooled",
        **_part(printed_scores, c.printed_struck, p_hi, lambda new, old, n: 100 * (old - new) <= n),
    }
    live = {
        "pooled": _part(
            printed_scores, ~c.printed_struck, p_hi, lambda new, old, n: 100 * (new - old) <= n
        ),
        "decoys": _part(
            printed_scores,
            ~c.printed_struck & c.decoy,
            p_hi,
            lambda new, old, n: 100 * (new - old) <= 2 * n,
        ),
    }
    clauses["print_false_struck"] = {
        "clause": "live printed words called struck rise by at most 1 point pooled, and live "
        "decoys (N2, N3) by at most 2",
        **live,
        "holds": _all(p["holds"] for p in live.values()),
    }
    return {**clauses, "beats": _all(cl["holds"] for cl in clauses.values())}


def rule_recipe_1(
    val_rows: list[dict[str, Any]],
    val: Scores,
    printed_rows: list[dict[str, Any]],
    printed_scores: Scores,
) -> dict[str, Any]:
    """Recipe 1's rule (ROADMAP.md, fixed 11/4 before any run), both models at 0.85: reported."""
    c = _Crops(val_rows, printed_rows)
    p_hi = {"shipped": 0.85, "new": 0.85}

    def per_source(text: str, label: bool, sources: tuple[str, str], holds: Holds) -> dict:
        parts = {s: _part(val, (c.source == s) & (c.struck == label), p_hi, holds) for s in sources}
        return {"clause": text, **parts, "holds": _all(p["holds"] for p in parts.values())}

    clauses = {
        "handwriting_recall": per_source(
            "recall on real strikes is higher than the shipped model's, in each source",
            True,
            ("written", "gobo"),
            lambda new, old, n: new > old,
        ),
        "handwriting_false_struck": per_source(
            "the share of real clean words called struck rises by at most 0.5 points, "
            "in each source",
            False,
            ("written", "synthetic"),
            lambda new, old, n: 200 * (new - old) <= n,
        ),
        "print_recall": {
            "clause": "recall on printed struck words falls by at most 1 point, pooled",
            **_part(
                printed_scores, c.printed_struck, p_hi, lambda new, old, n: 100 * (old - new) <= n
            ),
        },
        "print_false_struck": {
            "clause": "the share of printed live words called struck rises by at most 1 point, "
            "pooled",
            **_part(
                printed_scores, ~c.printed_struck, p_hi, lambda new, old, n: 100 * (new - old) <= n
            ),
        },
    }
    return {**clauses, "beats": _all(cl["holds"] for cl in clauses.values())}
