from collections import Counter
from typing import Any

import numpy as np

SATURATED = 0.999
BINS = 20


def summarize(ps: list[float | None], p_lo: float, p_hi: float) -> dict[str, Any]:
    """How the scores spread over [0, 1]: whether they saturate, and how many cells each band of
    the shipped CNN would flag, leave unsure, or clear."""
    scored = np.array([p for p in ps if p is not None], dtype=float)
    n = len(scored)

    def share(mask: np.ndarray) -> float:
        return round(float(mask.sum()) / n, 4) if n else 0.0

    counts, _ = np.histogram(scored, bins=BINS, range=(0.0, 1.0))
    return {
        "n_cells": len(ps),
        "n_scored": n,
        "n_unscorable": len(ps) - n,
        "share_saturated_high": share(scored >= SATURATED),
        "share_saturated_low": share(scored <= 1 - SATURATED),
        "share_struck": share(scored >= p_hi),
        "share_unsure": share((scored > p_lo) & (scored < p_hi)),
        "share_clean": share(scored <= p_lo),
        "n_struck": int((scored >= p_hi).sum()),
        "quantiles": {
            q: round(float(np.quantile(scored, float(q))), 4) if n else None
            for q in ("0.1", "0.25", "0.5", "0.75", "0.9")
        },
        "histogram": {"bins": BINS, "counts": counts.tolist()},
    }


def per_page(scores: list[dict[str, Any]], p_hi: float) -> dict[str, dict[str, int]]:
    cells = Counter(s["page"] for s in scores)
    flagged = Counter(s["page"] for s in scores if s["p"] is not None and s["p"] >= p_hi)
    return {page: {"cells": cells[page], "flagged": flagged[page]} for page in sorted(cells)}
